"""Aktionsspool für den Import-Monitor (Story 9.6).

Schreibende Monitor-Aktionen (review/asis/retry) dürfen nicht still
verfallen, wenn der ingest.lock durch den Dauerbetrieb des Ingest-Timers
belegt ist (Befund 2026-10-20: patience=120 prallt an >1-h-Zyklen ab).
Der Bot legt sie hier ab, und `cmd_ingest` arbeitet den Spool bei jedem
Zyklusbeginn selbst ab — unter dem Lock, den der Ingest ohnehin hält.
Der Ingest bleibt damit die einzige schreibende Instanz; die Job-Records
bekommen das echte Ergebnis statt einer Deferral.

Der Spool liegt direkt am Job in bot-jobs.json. Die Übergabe, ein
Folgeversuch und die Quittung samt Ergebnis sind je ein atomarer
Job-Wechsel. Die kurze Store-Sperre bleibt während des Imports frei.

Story 10.10: Aktionen, deren VORAUSSETZUNG beim Flush noch nicht erfüllt
ist (Unit noch nicht im State / pending — transient), kehren begrenzt
in den Spool zurück statt lautlos zu verfallen; in einem End-Status
(asis/auto/ignored/duplicate/error …) ist die Entscheidung moot und der
Eintrag wird verbraucht. MAX_ATTEMPTS begrenzt die Zyklen.
"""

import os
import time

from . import jobs, state as state_mod
from .outcomes import Result
from .paths import file_lock

MAX_ATTEMPTS = 5


def add(kind: str, job_id: str, payload: dict, attempts: int = 0, *, summary="") -> bool:
    """Hand off an existing ID once. Never resurrect an expired job."""
    entry = {"kind": kind, "job_id": job_id, "payload": payload,
             "queued": time.time(), "attempts": attempts}
    return jobs.update_job(job_id, allowed=("queued", "running"), status="queued",
                           spool=entry, summary=summary, finished=None) is not None


def take() -> list:
    """Snapshot only. The durable entry survives until result or retry commit."""
    return sorted((j["spool"] for j in jobs.load_jobs() if j.get("spool")),
                  key=lambda e: e["queued"])


def open_actions(records=None) -> dict:
    """Lese-Sicht für den Snapshot (bot_http): wie viele Nutzer-
    Entscheidungen liegen offen und wie alt ist die älteste."""
    entries = take() if records is None else [j["spool"] for j in records if j.get("spool")]
    return {
        "open": len(entries),
        "oldest_queued": min((e.get("queued") or 0 for e in entries),
                             default=None) or None,
        "max_attempts": max((e.get("attempts") or 0 for e in entries),
                            default=0),
    }


def flip_retry(paths: list[str]) -> int:
    """network/unmatched-Units zurück auf pending setzen (Kern der
    Retry-Aktion; ohne Pfadfilter = alle network/unmatched-Units). Mit
    expliziten Pfaden sind auch error-Units retrybar (Story 9.11: nach
    einem Fix den Lauf wiederholen — die Sammel-Aktion bleibt
    konservativ). Aufrufer koordiniert den ingest.lock."""

    targets = {state_mod.norm_key(p) for p in paths}
    retryable = ("network", "unmatched", "error") if targets \
        else ("network", "unmatched")
    st = state_mod.load()
    n = 0
    for u in state_mod.units(st).values():
        up = state_mod.norm_key(u.get("path") or "")
        if targets and up not in targets:
            continue
        if u.get("status") in retryable:
            state_mod.set_status(u, "pending", "")
            n += 1
    if attempt := state_mod.spool_attempt.get():
        st.setdefault("meta", {})["spool_retry"] = {"attempt": attempt, "count": n}
    state_mod.save(st)
    return n


def drain_and_execute(log=print) -> int:
    """Vom Ingest bei ZYKLUSBEGINN aufrufen (wir stehen unter dem
    ingest.lock): alle gespoolten Aktionen ausführen und die zugehörigen
    Job-Records mit dem echten Ergebnis fortschreiben.

    Story 10.10: Aktionen mit unerfüllter Voraussetzung (Unit noch
    unbekannt oder pending — transient) kehren mit attempts+1 in den
    Spool zurück, bis zu MAX_ATTEMPTS Zyklen; danach verfallen sie mit
    explizitem Hinweis. End-Statusse (importiert/ignored/error …)
    verbrauchen die Entscheidung — dort ist sie moot oder bereits
    ausgeführt."""
    # A second drainer cannot mistake a live attempt for a crashed one.
    with file_lock(os.path.join(jobs.state_dir(), "spool-drain.lock")) as locked:
        return _drain(log) if locked else 0


def retry_result(paths, count):
    result = Result(applied=count, unchanged=max(0, len(set(paths)) - count))
    result.messages.append(f"{count} Unit(s) auf pending gesetzt.")
    return result


def _recover(entry):
    """Never replay an ambiguous external write. Check the same attempt in state."""
    from . import state

    st = state.load()
    attempt = entry["applying"]
    payload = entry["payload"]
    if entry["kind"] == "retry":
        receipt = st.get("meta", {}).get("spool_retry") or {}
        if receipt.get("attempt") == attempt:
            return retry_result(payload.get("unit_paths") or [], receipt["count"]).finish(
                "Retry", "Status prüfen")
    else:
        paths = ([r["unit_path"] for r in payload["decisions"]]
                 if entry["kind"] == "review" else payload.get("unit_paths", []))
        units = [state.get_unit(st, p) or {} for p in paths]
        complete = {"asis", "duplicate"} if entry["kind"] == "asis" else {
            "auto", "review-apply", "ignored", "duplicate", "unmatched"}
        if units and all(u.get("spool_attempt") == attempt and u.get("status") in complete
                         for u in units):
            result = Result(**entry.get("counts", {}))
            duplicates = sum(u["status"] == "duplicate" for u in units)
            result.applied += len(units) - duplicates
            result.unchanged += duplicates
            return result.finish("Wiederhergestellt", "Bestand prüfen")
    return "error", (f"Ausführung von {entry['job_id']} unterbrochen, Ergebnis unklar. "
                     "Keine automatische Wiederholung. Bitte Bestand und Auftrag prüfen.")


def _finish(entry, status, summary, retry=None):
    if not jobs.update_job(entry["job_id"], expected_spool=entry, spool=retry,
                           status="queued" if retry else status, summary=summary,
                           finished=None if retry else time.time()):
        raise RuntimeError(f"Spool-Zuständigkeit verloren: {entry['job_id']}")


def _drain(log):
    entries = take()
    if not entries:
        return 0
    log(f"spool: {len(entries)} Aktion(en) aus dem Monitor-Spool")
    from . import asis as asis_mod
    from . import review as review_mod

    def respool(e, open_items, key):
        """Teil des Eintrags mit unerfüllter Voraussetzung zurücklegen.
        Liefert (Folgeeintrag, Verfall-Hinweis)."""
        attempts = (e.get("attempts") or 0) + 1
        if attempts > MAX_ATTEMPTS:
            return None, (
                f"verfällt nach {MAX_ATTEMPTS} Zyklen ohne Ausführung — "
                "im Monitor erneut auslösen")
        payload = dict(e.get("payload") or {})
        payload[key] = open_items
        return dict(e, payload=payload, attempts=attempts), None

    retried = 0
    for e in entries:
        kind = e.get("kind")
        job_id = e["job_id"]
        if e.get("applying"):
            status, summary = _recover(e)
            _finish(e, status, summary)
            log(f"spool: [{status}] {summary}")
            continue
        payload = e["payload"]
        attempt = f"{job_id}:{e.get('attempts', 0)}"
        claimed = dict(e, applying=attempt)
        if not jobs.update_job(job_id, expected_spool=e, spool=claimed):
            continue
        retry = None
        token = state_mod.spool_attempt.set(attempt)
        try:
            if kind in ("review", "asis"):
                if kind == "review":
                    key = "decisions"
                    result = review_mod.apply_decisions_rows(payload.get(key) or [])
                    title = "Review (nachgereicht)"
                    action = "Fehler prüfen und erneut versuchen" if result.failed else "Review prüfen"
                else:
                    key = "unit_paths"
                    result = asis_mod.import_units(payload.get(key) or [])
                    title, action = "As-is", "Bestand prüfen"
                # Preserve completed rows but never replay a failed write.
                previous = e.get("counts", {})
                result.applied += previous.get("applied", 0)
                result.failed += previous.get("failed", 0)
                result.unchanged += previous.get("unchanged", 0)
                result.deferred += previous.get("deferred", 0)
                job_status, summary = result.finish(title, action)
                if result.retry:
                    retry, decay = respool(e, result.retry, key)
                    if decay:
                        summary += f"\n⚠️ {len(result.retry)} Entscheidung(en) {decay}"
                        job_status = "partial" if result.applied else "error"
                    else:
                        retry["counts"] = dict(applied=result.applied, failed=result.failed,
                                               unchanged=result.unchanged,
                                               deferred=result.deferred - len(result.retry))
                        retried += 1
                        summary = (f"⏳ {len(result.retry)} erneut eingeplant "
                                   f"(Versuch {retry['attempts']}/{MAX_ATTEMPTS})\n{summary}")
                        job_status = "queued"
            elif kind == "retry":
                paths = payload.get("unit_paths") or []
                job_status, summary = retry_result(paths, flip_retry(paths)).finish(
                    "Retry", "Status prüfen")
            else:
                summary = f"unbekannte Spool-Aktion {kind!r}"
                job_status = "error"
        except Exception as exc:
            retry = None
            summary = (f"❌ Spool-Aktion fehlgeschlagen: "
                       f"{type(exc).__name__}: {str(exc)[:200]}")
            job_status = "error"
        finally:
            state_mod.spool_attempt.reset(token)

        _finish(claimed, job_status, summary, retry)
        log(f"spool: [{job_status}] {summary.splitlines()[0][:100]}")
    if retried:
        log(f"spool: [retry] {retried} Aktion(en) zurück in den Spool "
            f"(Versuchszähler gegen {MAX_ATTEMPTS})")
    return len(entries)
