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
from .results import Result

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


NAMES = {"review": "Review", "asis": "As-is", "retry": "Retry"}


def execute(kind, items, progress=None):
    """Run a monitor action under the caller's lock, directly or from disk."""
    from . import asis, review

    if kind == "review":
        return review.apply_decisions_rows(items)
    if kind == "asis":
        return asis.import_units(items, progress=progress)
    if kind == "retry":
        n = flip_retry(items)
        return Result(applied=n, unchanged=max(0, len(set(items)) - n),
                      messages=[f"{n} Unit(s) auf pending"])
    raise ValueError(f"Unbekannte Aktion {kind!r}")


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
    from . import jobs as jobs_mod

    retried = 0
    for e in entries:
        kind = e.get("kind")
        job_id = e.get("job_id")
        payload = e.get("payload") or {}
        name = NAMES.get(kind, "Spool")
        try:
            key = "decisions" if kind == "review" else "unit_paths"
            result = execute(kind, payload.get(key) or [])
            prior = payload.get("prior", {})
            for field in result.counts():
                setattr(result, field, getattr(result, field) + prior.get(field, 0))

            pending = len(result.retry)
            attempts = (e.get("attempts") or 0) + 1
            if pending and attempts <= MAX_ATTEMPTS:
                # Carry only consumed outcomes. Pending items will be counted
                # once by their next attempt, including a possible expiry.
                consumed = result.counts()
                consumed["deferred"] -= pending
                add(kind, job_id, {key: result.retry, "prior": consumed}, attempts=attempts)
                retried += 1
                fields = result.fields(name, f"Automatischer Versuch {attempts}/{MAX_ATTEMPTS}")
                fields.update(status="queued", spooled=True)
            else:
                action = ""
                if pending:
                    result.deferred -= pending
                    result.failed += pending
                    action = "Auftrag verfällt — im Monitor erneut auslösen"
                fields = result.fields(name, action)
        except Exception as exc:
            fields = Result(failed=1, messages=[f"{type(exc).__name__}: {exc}"]).fields(name)
        fields["summary"] += "\n(nachgereicht)"
        job_status = fields["status"]
        if job_status != "queued":
            fields.update(finished=time.time(), spooled=False)
        if job_id:
            jobs_mod.update_job(job_id, **fields)
        summary = fields["summary"]
        log(f"spool: [{job_status}] {summary.splitlines()[0][:100]}")
    if retried:
        log(f"spool: [retry] {retried} Aktion(en) zurück in den Spool "
            f"(Versuchszähler gegen {MAX_ATTEMPTS})")
    return len(entries)
