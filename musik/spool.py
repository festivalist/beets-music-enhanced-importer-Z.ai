"""Aktionsspool für den Import-Monitor (Story 9.6).

Schreibende Monitor-Aktionen (review/asis/retry) dürfen nicht still
verfallen, wenn der ingest.lock durch den Dauerbetrieb des Ingest-Timers
belegt ist (Befund 2026-10-20: patience=120 prallt an >1-h-Zyklen ab).
Der Bot legt sie hier ab, und `cmd_ingest` arbeitet den Spool bei jedem
Zyklusbeginn selbst ab — unter dem Lock, den der Ingest ohnehin hält.
Der Ingest bleibt damit die einzige schreibende Instanz; die Job-Records
bekommen das echte Ergebnis statt einer Deferral.

Datei: state/action-spool.json; Einträge
  {"kind": "review"|"asis"|"retry", "job_id": "...", "payload": {...},
   "queued": <epoch>, "attempts": <int>}
Nur der Bot-Prozess schreibt Einträge (threading.Lock + atomarer
Replace); nur der Ingest entnimmt (Rename + Exists-Check gegen die
Clobber-Falle, wenn während der Entnahme ein neuer Eintrag landet).

Story 10.10: Aktionen, deren VORAUSSETZUNG beim Flush noch nicht erfüllt
ist (Unit noch nicht im State / pending — transient), kehren begrenzt
in den Spool zurück statt lautlos zu verfallen; in einem End-Status
(asis/auto/ignored/duplicate/error …) ist die Entscheidung moot und der
Eintrag wird verbraucht. MAX_ATTEMPTS begrenzt die Zyklen.
"""

import json
import os
import tempfile
import threading
import time

from .paths import state_dir

_lock = threading.Lock()

MAX_ATTEMPTS = 5

# Statusse, in denen eine gespoolte Aktion (noch) nicht ausführbar war,
# die Unit-Entscheidung aber überlebt haben soll (transient) — die
# gemeinsame Vokabular-Quelle ist state.OPEN_STATUSES (Story 5.11).


def _file() -> str:
    return os.path.join(state_dir(), "action-spool.json")


def _load() -> list:
    try:
        with open(_file(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return []


def add(kind: str, job_id: str, payload: dict, attempts: int = 0) -> None:
    with _lock:
        entries = _load()
        entries.append({"kind": kind, "job_id": job_id,
                        "payload": payload, "queued": time.time(),
                        "attempts": attempts})
        d = state_dir()
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(entries, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, _file())
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise


def open_actions() -> dict:
    """Lese-Sicht für den Snapshot (bot_http): wie viele Nutzer-
    Entscheidungen liegen offen und wie alt ist die älteste."""
    entries = _load()
    return {
        "open": len(entries),
        "oldest_queued": min((e.get("queued") or 0 for e in entries),
                             default=None) or None,
        "max_attempts": max((e.get("attempts") or 0 for e in entries),
                            default=0),
    }


def take() -> list:
    """Alle Einträge atomar entnehmen. Der leere Spool wird nur
    angelegt, wenn nicht inzwischen (Bot-Seite) schon ein neuerer
    Eintrag geschrieben wurde."""
    with _lock:
        src = _file()
        if not os.path.isfile(src):
            return []
        work = src + ".draining"
        os.replace(src, work)
        try:
            with open(work, encoding="utf-8") as fh:
                entries = json.load(fh)
        except (OSError, ValueError):
            entries = []
        os.remove(work)
        if not os.path.exists(src):
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(src),
                                       suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump([], fh)
            os.replace(tmp, src)
        return entries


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
    entries = take()
    if not entries:
        return 0
    log(f"spool: {len(entries)} Aktion(en) aus dem Monitor-Spool")
    from . import asis as asis_mod
    from . import jobs as jobs_mod
    from . import review as review_mod
    from . import state as state_mod

    def respool(e, open_items, key):
        """Teil des Eintrags mit unerfüllter Voraussetzung zurücklegen.
        Liefert (versuch, verfall-hinweis)."""
        attempts = (e.get("attempts") or 0) + 1
        if attempts > MAX_ATTEMPTS:
            return None, (
                f"verfällt nach {MAX_ATTEMPTS} Zyklen ohne Ausführung — "
                "im Monitor erneut auslösen")
        payload = dict(e.get("payload") or {})
        payload[key] = open_items
        add(e.get("kind"), e.get("job_id"), payload, attempts=attempts)
        return attempts, None

    retried = 0
    for e in entries:
        kind = e.get("kind")
        job_id = e.get("job_id")
        payload = e.get("payload") or {}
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
                    attempts, decay = respool(e, open_rows, "decisions")
                    if decay:
                        summary += (f"\n⚠️ {len(open_rows)} Entscheidung(en) "
                                    f"{decay}")
                        if not applied and not deferred:
                            job_status = "error"
                    else:
                        retried += 1
                        summary += (f"\n⏳ {len(open_rows)} Entscheidung(en) "
                                    f"zurück in den Spool "
                                    f"(Versuch {attempts}/{MAX_ATTEMPTS})")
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
                    attempts, decay = respool(e, open_paths, "unit_paths")
                    if decay:
                        summary += (f"\n⚠️ {len(open_paths)} Unit(s) {decay}")
                        if not done_paths and job_status == "done":
                            job_status = "error"
                    else:
                        retried += 1
                        summary += (f"\n⏳ {len(open_paths)} Unit(s) zurück "
                                    f"in den Spool "
                                    f"(Versuch {attempts}/{MAX_ATTEMPTS})")
                        if done_paths == 0:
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
            summary = (f"❌ Spool-Aktion fehlgeschlagen: "
                       f"{type(exc).__name__}: {str(exc)[:200]}")
            job_status = "error"
        if job_id:
            fields = {"status": job_status, "summary": summary}
            if job_status != "queued":
                fields["finished"] = time.time()
            jobs_mod.update_job(job_id, **fields)
        log(f"spool: [{job_status}] {summary.splitlines()[0][:100]}")
    if retried:
        log(f"spool: [retry] {retried} Aktion(en) zurück in den Spool "
            f"(Versuchszähler gegen {MAX_ATTEMPTS})")
    return len(entries)
