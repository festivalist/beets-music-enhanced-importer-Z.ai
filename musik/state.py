"""Run state: which units exist and what happened to them.

state.json is the crash-safe source of truth for resumable runs. It is
written atomically after every unit.
"""

from contextvars import ContextVar
import json
import os
import tempfile
import time

from . import paths

# Written with the status itself so a restarted spool can identify its
# own committed changes even if the worker died before updating the job.
spool_attempt = ContextVar("spool_attempt", default=None)

STATUSES = (
    "pending",       # scanned, not yet attempted
    "auto",          # auto-accepted and imported
    "review",        # low confidence; waiting in review.csv for a decision
    "review-apply",  # successful forced apply (monitor/review); success state
    "unmatched",     # lookups answered, nothing found; left in place
    "network",       # lookup failed (rate limit / network); retry candidate
    "duplicate",     # lost a quality comparison; source moved to _trash
    "ignored",       # excluded by user decision (apply command)
    "error",         # unexpected processing error; see reason
    "asis",          # imported with the files' own tags (no MB match)
)

# Offene Statusse: hier wartet noch Arbeit bzw. eine Nutzer-Entscheidung
# (Spool-Requeue, Review-Apply-Buchhaltung, Monitor-Kopf „offen" —
# Stories 5.11/5.13). Eine Quelle statt der zuvor verteilten Listen.
OPEN_STATUSES = ("pending", "review", "unmatched", "network")


def norm_key(path: str) -> str:
    """The state key for a path: normcase + normpath (Windows-safe).
    Eine Quelle (Story 6.3) für die zuvor ~26 verteilten Aufrufe."""
    return os.path.normcase(os.path.normpath(path))


def path_under(key: str, root: str) -> bool:
    """True when key is root itself or lives underneath it (both expected
    to be norm_keys already)."""
    return key == root or key.startswith(root + os.sep)


def state_file() -> str:
    return os.path.join(paths.state_dir(), "state.json")


def load() -> dict:
    f = state_file()
    if os.path.isfile(f):
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    return {"meta": {"created": time.time()}, "units": {}}


def save(state: dict) -> None:
    d = paths.state_dir()
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=1, ensure_ascii=False)
        os.replace(tmp, state_file())
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def units(state: dict) -> dict:
    return state.setdefault("units", {})


def get_unit(state: dict, path: str) -> dict | None:
    return units(state).get(norm_key(path))


def put_unit(state: dict, unit: dict) -> None:
    units(state)[norm_key(unit["path"])] = unit


def set_status(unit: dict, status: str, reason: str = "") -> None:
    if status not in STATUSES:
        raise ValueError(
            f"unknown unit status {status!r} — STATUSES is the single "
            "source of truth (Story 6.3)"
        )
    unit["status"] = status
    if attempt := spool_attempt.get():
        unit["spool_attempt"] = attempt
    else:
        unit.pop("spool_attempt", None)
    unit["reason"] = reason
    unit["updated"] = time.time()


def record_action(unit: dict, action: str, result: str,
                  note: str = "") -> None:
    """Die letzte Nutzer-Entscheidung mit ihrem Ergebnis an der Unit
    festhalten (Story 5.12). Der Monitor rendert sie in der Review-
    Queue — ein abgelehnter Klick (z. B. As-is an unvollständigen Tags)
    darf nicht mehr still verschwinden, sonst klickt der Nutzer im
    Kreis (Befund 16.12.: 3 vergebliche Asis-Jobs für dieselben Units)."""
    unit["last_action"] = {
        "ts": time.time(),
        "action": action,
        "result": result,
        "note": (note or "")[:200],
    }


def counts(state: dict) -> dict:
    out: dict[str, int] = {}
    for u in units(state).values():
        out[u.get("status", "pending")] = out.get(u.get("status", "pending"), 0) + 1
    return out
