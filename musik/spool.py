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

from . import jobs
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
    from . import state as state_mod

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


def _recover(entry):
    """Never replay an ambiguous external write. Check the same attempt in state."""
    from . import state

    st = state.load()
    attempt = entry["applying"]
    payload = entry["payload"]
    if entry["kind"] == "retry":
        receipt = st.get("meta", {}).get("spool_retry") or {}
        if receipt.get("attempt") == attempt:
            return "done", f"Retry bestätigt: {receipt['count']} Unit(s) auf pending gesetzt."
    else:
        paths = ([r["unit_path"] for r in payload["decisions"]]
                 if entry["kind"] == "review" else payload.get("unit_paths", []))
        units = [state.get_unit(st, p) or {} for p in paths]
        complete = {"asis"} if entry["kind"] == "asis" else {
            "auto", "review-apply", "ignored", "duplicate", "unmatched"}
        if units and all(u.get("spool_attempt") == attempt and u.get("status") in complete
                         for u in units):
            return "done", "Gespeichertes Ergebnis bestätigt: " + ", ".join(u["status"] for u in units)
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
    from . import state as state_mod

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
            if kind == "review":
                rows = payload.get("decisions") or []
                applied, deferred, msgs = \
                    review_mod.apply_decisions_rows(rows)
                summary = (f"📋 Review (nachgereicht): {applied} "
                           f"angewandt"
                           + (f", {deferred} zurückgestellt"
                              if deferred else "")
                           + "\n" + "\n".join(msgs[:10]))
                job_status = "done"
                # Row-Level: Rows für unbekannte/pending Units waren noch
                # nicht ausführbar (transient) — zurücklegen. Rows, die
                # der Apply bearbeitet hat (inkl. "nicht reviewbar" in
                # einem End-Status), sind konsumiert: ihr Ergebnis ist
                # das apply-Ergebnis, kein Retry (der Forced-Pfad ist
                # deterministisch).
                st = state_mod.load()
                open_rows = [
                    r for r in rows
                    if (lambda u: u is None
                        or u.get("status") == "pending")(
                        state_mod.get_unit(st, r.get("unit_path") or ""))]
                if open_rows:
                    retry, decay = respool(e, open_rows, "decisions")
                    if decay:
                        summary += (f"\n⚠️ {len(open_rows)} Entscheidung(en) "
                                    f"{decay}")
                        if not applied and not deferred:
                            job_status = "error"
                    else:
                        retried += 1
                        summary += (f"\n⏳ {len(open_rows)} Entscheidung(en) "
                                    f"zurück in den Spool "
                                    f"(Versuch {retry['attempts']}/{MAX_ATTEMPTS})")
                        job_status = "queued"
            elif kind == "asis":
                paths = payload.get("unit_paths") or []
                lines, failed = asis_mod.import_units(paths)
                summary = "\n".join(lines)[:1500] or "fertig"
                job_status = "error" if failed else "done"
                # Pfad-Level: Units, die das tags_complete/State-Gate
                # noch abweist (weiterhin review/pending/… oder unbekannt),
                # leben als Entscheidung weiter — genau der Befund aus
                # Story 10.10 (Valli): der Import griff nie, die
                # Entscheidung verfiel lautlos. Importierte Units und
                # End-Statusse sind konsumiert.
                st = state_mod.load()
                open_paths = [
                    p for p in paths
                    if (lambda u: u is None
                        or u.get("status") in state_mod.OPEN_STATUSES)(
                        state_mod.get_unit(st, p))]
                done_paths = len(paths) - len(open_paths)
                if open_paths:
                    retry, decay = respool(e, open_paths, "unit_paths")
                    if decay:
                        summary += (f"\n⚠️ {len(open_paths)} Unit(s) {decay}")
                        if not done_paths and job_status == "done":
                            job_status = "error"
                    else:
                        retried += 1
                        summary += (f"\n⏳ {len(open_paths)} Unit(s) zurück "
                                    f"in den Spool "
                                    f"(Versuch {retry['attempts']}/{MAX_ATTEMPTS})")
                        job_status = "queued"
            elif kind == "retry":
                n = flip_retry(payload.get("unit_paths") or [])
                summary = (f"🔁 {n} Unit(s) auf pending — dieser Lauf "
                           "versucht sie erneut.")
                job_status = "done"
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
