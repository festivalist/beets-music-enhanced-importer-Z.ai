"""Job store for the Telegram bot worker (`musik bot`).

One JSON file under state/, guarded by a lock (bot handlers and the
worker thread both touch it). Jobs run strictly one at a time.
"""

import contextlib
import json
import os
import threading
import time
import uuid

from .paths import file_lock, state_dir, sync_dir

# Album downloads can finish without proof of a library import (2.10).
FINISHED_STATUSES = ("done", "partial", "error", "unverified")
MAX_REMEMBERED = 100


class JobStoreError(RuntimeError):
    """The queue cannot safely be read or changed."""


class _LockedJobs(list):
    """Only the live transaction that read this list may commit it."""
    owner = None


def _revision():
    try:
        info = os.stat(_job_file())
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def _validate(jobs):
    seen = set()
    for job in jobs:
        jid = job.get("id")
        if (not isinstance(jid, str) or not jid or jid in seen
                or not isinstance(job.get("status"), str) or not job["status"]):
            raise JobStoreError("bot-jobs.json: ungültiger Auftrag oder doppelte ID")
        seen.add(jid)


def _job_file() -> str:
    return os.path.join(state_dir(), "bot-jobs.json")


def _read(filename: str) -> list[dict]:
    try:
        with open(filename, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return []
    if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
        raise ValueError(f"invalid job list: {filename}")
    return data


@contextlib.contextmanager
def _store():
    # Separate from ingest.lock: a busy importer must not block a handoff.
    try:
        with file_lock(_job_file() + ".lock", wait=10) as locked:
            if not locked:
                raise JobStoreError("bot-jobs.json: Schreibsperre belegt")
            revision = _revision()
            jobs = _LockedJobs(_read(_job_file()))
            _validate(jobs)
            jobs.owner = (os.getpid(), threading.get_ident())
            jobs.revision = revision
            try:
                _migrate_spool(jobs)
                yield jobs
            finally:
                jobs.owner = None
    except (OSError, ValueError, KeyError) as exc:
        raise JobStoreError(f"Jobspeicher nicht verfügbar ({type(exc).__name__})") from exc


def load_jobs() -> list[dict]:
    with _store() as jobs:
        return jobs


def _migrate_spool(jobs: list[dict]) -> None:
    """Import pre-9.13 files once. A crash before rename is idempotent."""
    for suffix in (".draining", ""):
        filename = os.path.join(state_dir(), "action-spool.json" + suffix)
        if not os.path.exists(filename):
            continue
        by_id = {j["id"]: j for j in jobs}
        for entry in _read(filename):
            jid = entry["job_id"]
            if not jid or not isinstance(entry["payload"], dict):
                raise ValueError(f"invalid spool entry in {filename}")
            job = by_id.get(jid)
            if job is None:
                # The old cap could evict a pending OR completed action.
                # Preserve the payload, but never replay a possible duplicate.
                job = {"id": jid, "kind": entry["kind"], "chat_id": 0,
                       "created": entry["queued"], "text": "Import-Monitor",
                       "status": "error", "finished": time.time(),
                       "legacy_action": entry,
                       "summary": "Alter Spool ohne Jobnachweis. Bitte Bestand prüfen."}
                jobs.append(job)
                by_id[jid] = job
                continue
            # 10.10 marked a mixed as-is job done even while retrying the
            # remaining paths. Only its explicit continuation may survive.
            partial_retry = (job["status"] == "done" and entry["kind"] == "asis"
                             and entry.get("attempts", 0) > 0
                             and "zurück in den Spool" in job.get("summary", ""))
            if job.get("spool") or (job["status"] in FINISHED_STATUSES and not partial_retry):
                continue
            job.update(status="queued", finished=None, spool=entry)
        _save(jobs)
        os.replace(filename, filename + ".migrated")


def _save(jobs: list[dict]) -> None:
    if (not isinstance(jobs, _LockedJobs)
            or jobs.owner != (os.getpid(), threading.get_ident())
            or jobs.revision != _revision()):
        raise JobStoreError("bot-jobs.json: veralteter Stand, neu laden")
    _validate(jobs)
    os.makedirs(state_dir(), exist_ok=True)
    tmp = _job_file() + ".tmp"
    expired = {j["id"] for j in _recent(jobs)[MAX_REMEMBERED:]}
    kept = [j for j in jobs if j["id"] not in expired]
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(kept, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, _job_file())
    jobs.revision = _revision()
    jobs[:] = kept
    sync_dir(state_dir())


def add_job(text: str, chat_id: int, **fields) -> dict:
    """Persist the job and its dispatch payload in a single queue write."""
    job = {
        **fields,
        "id": uuid.uuid4().hex[:8],
        "text": text,
        "chat_id": chat_id,
        "status": "queued",
        "created": time.time(),
        "started": None,
        "finished": None,
        "summary": "",
    }
    with _store() as jobs:
        jobs.append(job)
        _save(jobs)
    return job


def update_job(job_id: str, *, allowed=None, expected_spool=None, **fields) -> dict | None:
    """Compare ownership and write in the same critical section."""
    with _store() as jobs:
        for job in jobs:
            if job["id"] == job_id:
                if (allowed is not None and job["status"] not in allowed
                        or job.get("spool") != expected_spool):
                    return None
                job.update(fields)
                if job.get("spool") is None:
                    job.pop("spool", None)
                _save(jobs)
                return job
    return None


def get_job(job_id: str) -> dict | None:
    """Einen Job per Id lesen (Read-API des Stores; Konsument u. a.
    smoke_spool — der 6.3-Audit-"Totcode"-Verdacht galt nur Produktions-
    code)."""
    for job in load_jobs():
        if job["id"] == job_id:
            return job
    return None


def _recent(jobs):
    # Completion order can differ from submission order for deferred jobs.
    return sorted((j for j in reversed(jobs) if j["status"] in FINISHED_STATUSES),
                  key=lambda j: j.get("finished") or j.get("created") or 0,
                  reverse=True)


def queue_stats(jobs=None) -> dict:
    if jobs is None:
        jobs = load_jobs()
    running = [j for j in jobs if j["status"] == "running"]
    queued = [j for j in jobs if j["status"] == "queued"]
    return {
        "queued": len(queued),
        "running": len(running),
        "running_job": running[0] if running else None,
        "next_job": queued[0] if queued else None,
        "recent": _recent(jobs)[:5],
    }


def recover_interrupted() -> tuple[list[dict], list[dict]]:
    """Boot-time repair for the in-memory worker queue (Story 11.6,
    extended by Story 2.7).

    The queue lives only in memory, so after a restart every 'running'
    record is a zombie (its thread died with the process — live case:
    job e3eba9be sat 12.8 days on 'running' after a manual restart) and
    every 'queued' record would be silently dropped. Mark the zombies as
    error with an honest summary and return (killed, requeued) so the
    caller can notify the affected chats and re-enqueue the queued jobs
    in file order.

    Story 2.7 — bounce instead of 'send the link again': a killed FETCH
    job whose staging folder survives (recorded via on_job_dir before the
    download ran) is re-enqueued with resume=True — the worker continues
    it WITHOUT re-downloading. Same for a staging folder that is already
    gone but whose playlist state never made it to Plex (the ingest timer
    imported the audio, the playlist build/upload was lost with the
    process). Only truly lost jobs (no staging, no pending playlist)
    keep the 'send the link again' message.
    """
    killed: list[dict] = []
    requeued: list[dict] = []

    def bounces(job: dict) -> bool:
        if job.get("kind"):
            return False  # asis/album/retry/ingest/review: managed kinds
        staging = job.get("staging_dir")
        if staging and os.path.isdir(staging):
            return True
        if staging:
            # audio already imported elsewhere (ingest timer): the resume
            # then only completes the playlist upload — worth a bounce when
            # that upload never happened
            from .playlists import state_for_job

            pl_id = os.path.basename(os.path.normpath(staging))
            for pl in state_for_job(pl_id):
                if pl.get("plex_pending") or not pl.get("plex", {}).get("uploaded"):
                    return True
        return False

    with _store() as jobs:
        changed = False
        for job in jobs:
            if job.get("spool"):
                continue  # Ingest owns this ID, even across a bot restart.
            if job["status"] == "running":
                if bounces(job):
                    job["status"] = "queued"
                    job["resume"] = True
                    job["summary"] = ("Bot-Neustart hat den Job unterbrochen "
                                      "— Fortsetzung ohne erneuten Download.")
                    requeued.append(job)
                else:
                    job["status"] = "error"
                    job["finished"] = time.time()
                    job["summary"] = ("Bot-Neustart hat den Job unterbrochen "
                                      "— Link erneut schicken.")
                    killed.append(job)
                changed = True
            elif job["status"] == "queued":
                requeued.append(job)
        if changed:
            _save(jobs)
    return killed, requeued
