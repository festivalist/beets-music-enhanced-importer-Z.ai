"""Telegram bot service (`musik bot`).

Send the bot a Spotify/YouTube link (or 'artist - title' search text);
it downloads via spotDL/SomeDL, runs the full musik import chain and
reports back — no local network access needed (long polling).

Setup:
1. Create a bot with @BotFather, put its token into telegram_token.json
   next to config.yaml: {"token": "123456:ABC-DEF..."}
2. Allow your chat: send the bot any message once, it replies with your
   chat id; add that id to config.yaml under `musik: bot_allowlist: [123]`.
3. `musik bot` and leave it running (systemd on the Pi).

This bot is independent of the ZCode desktop Telegram relay.
"""

import asyncio
import json
import os
import sys
import threading
import time
import traceback

from collections import Counter

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from . import asis as asis_mod
from . import engine
from . import fetch
from . import jobs as jobs_mod
from . import plex as plex_mod
from . import playlists as playlists_mod
from . import state as state_mod
from .outcomes import Result
from .paths import PROJECT_DIR, bootstrap, musik_config
from .scan import artist_values, tags_complete

MAX_MESSAGE_LEN = 400

# Story 5.9: fingerprint of the on-disk code at process start. The bot
# imports many modules only when a job needs them — a git pull while the
# queue keeps running left the old process loading NEW modules into the
# OLD import state and batch b012 died on `ImportError: cannot import
# name 'ensure_plexignore'` (four pulls without a restart, 15./16.12.).
_CODE_STATE_AT_START: dict | None = None
# Exit code for the ordered self-restart: EX_TEMPFAIL — systemd's
# `Restart=on-failure` restarts the unit, jobs survive on disk via
# jobs.recover_interrupted() in the fresh process.
RESTART_EXIT = 75


def code_state() -> dict[str, tuple[int, int]]:
    """mtime_ns + size of every ``musik/*.py`` — the package whose
    modules a job can import late (ingest, plex, …). MusicGrabber code
    lives in its container (HTTP from here), so a git pull can never
    mix it into this process."""
    state: dict[str, tuple[int, int]] = {}
    pkg = os.path.join(PROJECT_DIR, "musik")
    if not os.path.isdir(pkg):
        return state
    for name in sorted(os.listdir(pkg)):
        if not name.endswith(".py"):
            continue
        try:
            st = os.stat(os.path.join(pkg, name))
        except OSError:
            continue
        state[f"musik/{name}"] = (st.st_mtime_ns, st.st_size)
    return state


def code_changed_since(state: dict | None) -> bool:
    """True when the on-disk code differs from ``state`` (a pull landed)."""
    if not state:
        return False
    return code_state() != state


def _self_restart_now() -> None:
    """Kill the process so systemd restarts us (Restart=on-failure,
    RestartSec=15). Deliberately abrupt like a crash (Story 11.6 model):
    no job is running at the gate, queued jobs keep status 'queued' in
    the store and are re-enqueued by recover_interrupted()."""
    print("bot: Selbst-Restart wegen Codewechsel (Story 5.9) …", flush=True)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(RESTART_EXIT)


async def _restart_for_code_update(app, job: dict) -> None:
    """Ordered self-restart instead of running a job in mixed code:
    announce, then exit non-zero (systemd takes it from there)."""
    print("bot: Codestand geändert seit Prozessstart (git pull während "
          "laufender Queue) — geordneter Selbst-Restart; Job(s) bleiben "
          "in der Persistenz auf queued (Story 5.9)", flush=True)
    chat_id = job.get("chat_id")
    if chat_id:
        try:
            await asyncio.wait_for(app.bot.send_message(
                chat_id=chat_id, text=(
                    "🔄 Neuer Codestand erkannt (Deploy bei laufender "
                    "Warteschlange) — der Bot startet geordnet neu und "
                    "nimmt die wartenden Jobs danach automatisch an."
                )), timeout=10)
        except Exception as e:  # never block the restart on a telegram hiccup
            print(f"bot: restart-notify failed: {e}")
    _self_restart_now()


def _token_file() -> str:
    return musik_config().get("telegram_tokenfile") or os.path.join(
        PROJECT_DIR, "telegram_token.json"
    )


def _load_token() -> str | None:
    try:
        with open(_token_file(), encoding="utf-8") as fh:
            token = (json.load(fh) or {}).get("token", "").strip()
        return token or None
    except (OSError, ValueError):
        return None


def _allowlist() -> list[int]:
    return [int(x) for x in (musik_config().get("bot_allowlist") or [])]


def _chat_id(update: Update) -> int | None:
    return update.effective_chat.id if update.effective_chat else None


def _authorized(update: Update) -> bool:
    cid = _chat_id(update)
    return cid is not None and cid in _allowlist()


HELP_TEXT = (
    "Schick mir einfach:\n"
    "• einen Spotify-Link (Album, Playlist, Track, Artist)\n"
    "• einen YouTube/YT-Music-Link\n"
    "• oder Suchtext: „artist - title“ (läuft zuerst über MusicGrabber — "
    "mehrere Quellen inkl. Lossless, Qualitäts-Auswahl; Fallback: YouTube)\n\n"
    "Ich lade die Tracks herunter, tagge und importiere sie in die "
    "Musikbibliothek und melde mich, wenn sie fertig sind.\n\n"
    "Nach einer Track-Suche biete ich per Knopfdruck das passende Album / "
    "die EP an (bis zu 5 Kandidaten, Original zuerst, die neueste "
    "Veröffentlichung immer dabei, bevorzugt Lossless) — ein Tipp genügt.\n\n"
    "/asis — liegengeschlafene Einheiten (Review etc.) auflisten und "
    "per Knopfdruck auf eigene Tags importieren\n"
    "/status — Warteschlange und letzte Ergebnisse"
)


# --------------------------------------------------------------------------
# worker (runs in a thread; one job at a time)
# --------------------------------------------------------------------------

def _run_exclusive(fn, patience: float = 120.0) -> bool:
    """Share the CLI/timer writer lock, including nested bot actions."""
    from .paths import ingest_lock

    with ingest_lock(wait=patience) as locked:
        if locked:
            fn()
        return locked


def _is_free_text(query: str) -> bool:
    """True for plain search text (no Spotify/YouTube link) — those go to
    MusicGrabber first; links keep the spotDL/SomeDL chain."""
    try:
        pairs = fetch.classify(query)
    except Exception:
        return False
    return bool(pairs) and all(kind == "search" for kind, _value in pairs)


def _finish(job, send, result, title, action):
    status, summary = result.finish(title, action)
    jobs_mod.update_job(job["id"], status=status, finished=time.time(), summary=summary)
    send(summary)
    return status


def _ingest_result(pick=None):
    from . import ingest

    result = Result()

    def run():
        before = playlists_mod.snapshot_ids()
        started = time.time()
        rc = ingest.cmd_ingest()
        if rc:
            result.failed = 1
            result.messages.append(f"Import fehlgeschlagen (RC {rc})")
            return
        after = playlists_mod.snapshot_ids()
        added = after - before if before is not None and after is not None else set()
        statuses = []
        if pick and added:
            # The shared ingest can also have imported unrelated downloads.
            lib = engine.open_library()
            added = {iid for iid in added if (item := lib.get_item(iid))
                     and os.path.isfile(item.path)
                     and all((getattr(item, key) or "").casefold() == pick[key].casefold()
                             for key in ("artist", "title"))}
        elif not pick:
            statuses = [u["status"] for u in state_mod.units(state_mod.load()).values()
                        if (u.get("updated") or 0) >= started]
        result.count_import(len(added), statuses)
        if not added:
            result.messages.append("Kein neuer beets-Zugang bestätigt.")

    if not _run_exclusive(run):
        result.deferred = 1
        result.messages.append("Ingest belegt. Timer übernimmt offene Dateien.")
    return result


def _try_musicgrabber(job: dict, query: str, send) -> bool:
    """Route a free-text search through MusicGrabber (multi-source, quality
    tiers, MusicBrainz duration check) and import the result immediately.
    Returns False (with a notice) when MG cannot deliver — the caller then
    runs the usual spotDL/SomeDL fallback."""
    from . import musicgrabber as mg

    if not mg.mg_config().get("enabled", True):
        return False
    try:
        if not mg.available():
            send("ℹ️ MusicGrabber nicht erreichbar — Fallback über YouTube-Kette")
            return False
        # MG writes into Singles//Albums/ without mkdir — self-heal the
        # staging skeleton before queueing anything (ENOENT incident)
        mg.ensure_staging_layout()
        send(f"🔍 MusicGrabber-Suche: {query[:120]}")
        token, results = mg.search(query, limit=10)
        ranked = mg.ranked_results(query, results)
        if not ranked:
            send("ℹ️ MusicGrabber: keine Ergebnisse — Fallback über YouTube-Kette")
            return False
        # walk the ranked candidates: MG's quality/duration gate can reject
        # rank 1 (live case: a 97-kbps jiosaavn copy) — the next source
        # often delivers instead of falling back to lossy YouTube
        pick = None
        last_err = ""
        t0 = time.time()
        for cand in ranked[:3]:
            job_id = mg.download(cand, token)
            try:
                mg.wait_for_job(job_id)
                pick = cand
                break
            except mg.MGJobFailed as e:
                last_err = str(e)[:150]
                print(f"bot: musicgrabber candidate rejected: {last_err}")
        if pick is None:
            send(f"⚠️ MusicGrabber fehlgeschlagen ({last_err}) — "
                 "Fallback über YouTube-Kette")
            return False
        quality = f" | {pick['quality']}" if pick["quality"] else ""
        send(f"⬇️ via MusicGrabber [{pick['source']}{quality}]:\n"
             f"{pick['artist'][:60]} - {pick['title'][:80]}")
        # Story 10.3: the claimed quality badge vs. the delivered file
        try:
            quality_note = mg.verify_delivered_quality(pick, since_ts=t0 - 60)
        except Exception as e:
            print(f"bot: quality verify failed (ignored): {e}")
            quality_note = None
        if quality_note:
            send(quality_note)
        # file is in the MG staging area -> import now, no 15-min-timer wait
        send("📦 geladen — Import & Tagging laufen…")
        result = _ingest_result(pick)
        result.messages.append(f"{pick['artist'][:50]} - {pick['title'][:70]} [{pick['source']}{quality}]")
        if quality_note:
            result.messages.append(quality_note)
        _finish(job, send, result, "MusicGrabber", "Bestand prüfen")
        # "whole album instead?" buttons — after the summary, so the track
        # result reads first; silent best-effort (never breaks the job)
        _maybe_album_offer(job, query, pick, send)
        return True
    except mg.MGJobFailed as e:
        send(f"⚠️ MusicGrabber fehlgeschlagen ({str(e)[:150]}) — "
             "Fallback über YouTube-Kette")
        return False
    except mg.MGUnavailable as e:
        send(f"⚠️ MusicGrabber nicht erreichbar ({str(e)[:100]}) — "
             "Fallback über YouTube-Kette")
        return False


def _deliver_fetch(fetch_jobs, send) -> Result:
    """One result for both new and resumed downloads."""
    result = Result()
    for fj in fetch_jobs:
        if not fj.ok or fj.errors or not fj.files:
            result.failed += 1
            result.messages.append(f"Download RC {fj.returncode}, {len(fj.files)} Datei(en)")
        if fj.files:
            send(f"📦 {len(fj.files)} Track(s) geladen — Import & Tagging laufen…")
            try:
                fetch._import_job(fj)  # _locked_fetch owns staging through delivery
            except Exception as exc:
                result.failed += 1
                result.messages.append(f"Import fehlgeschlagen: {exc}")
                continue
            result.count_import(fj.added, [status for status, _ in fj.outcomes])
            if fj.added:
                ok, note = plex_mod.refresh_library()
                if note:
                    send(("🎧 " if ok else "⚠️ ") + note)
        elif fj.kind == "youtube" and playlists_mod.is_playlist_query(fj.query):
            fj.playlists = playlists_mod.build(fj, playlists_mod.prepare(fj), None)
        if playlists_mod.is_playlist_query(fj.query) and not fj.playlists:
            result.failed += 1
            result.messages.append("Keine Playlist erstellt.")
        lines = playlists_mod.upload(fj.playlists)
        for pl in fj.playlists:
            if not pl.get("matched") or any("video_id" in t and not t.get("dest")
                                            for t in pl.get("tracks", [])):
                result.failed += 1
            elif pl.get("plex_pending") or pl.get("upload_failed"):
                result.deferred += 1
        result.messages.extend(lines)
        result.messages.append(fetch.summarize_job(fj))
    return result


def _finish_fetch(job, send, fetch_jobs):
    result = _deliver_fetch(fetch_jobs, send) if fetch_jobs else Result(failed=1)
    action = "Download prüfen" if result.failed else "Bestand und Review prüfen"
    return _finish(job, send, result, "Fetch", action)


def _locked_fetch(job, send, fn):
    """Own staging from the first inspection through download and import."""
    try:
        if _run_exclusive(lambda: fn(job, send)):
            return
        result = Result(deferred=1, messages=["Ingest nach 120 s noch belegt."])
        _finish(job, send, result, "Fetch", "Später erneut senden")
    except Exception as exc:
        traceback.print_exc()
        message = f"Fetch fehlgeschlagen: {type(exc).__name__}: {str(exc)[:300]}"
        _finish(job, send, Result(failed=1, messages=[message]), "Fetch", "Quelle prüfen")


def _execute_fetch_resume(job: dict, send) -> None:
    _locked_fetch(job, send, _resume_locked)


def _resume_locked(job: dict, send) -> None:
    """Continuation of a job the restart killed (Story 2.7 bounce of the
    11.6 recovery) — WITHOUT asking the user to send the link again.

    - staging folder with audio: download continues IN THE SAME FOLDER
      (the tools skip files they already wrote), then the normal import
      chain incl. playlist build/upload.
    - staging folder gone/empty: the units were imported in the meantime
      (ingest timer) — only the playlist upload was lost with the old
      process; upload the existing playlist state.
    - neither: honest error — this one is really lost.
    """
    jobs_mod.update_job(job["id"], status="running", started=time.time())
    query = job["text"].strip()
    staging = job.get("staging_dir") or ""
    print(f"bot: job {job['id']} resume: {query[:120]}")
    send(f"🔄 Bot-Neustart aufgearbeitet — Job wird fortgesetzt, bereits "
         f"geladene Dateien werden nicht erneut heruntergeladen:\n"
         f"{query[:200]}")
    try:
        fj_dir = fetch.job_from_dir(staging) if staging and \
            os.path.isdir(staging) else None
        if fj_dir is not None and fj_dir.files:
            # context query (marker) wins over the job text: it is the
            # exact original request of THIS folder
            resume_query = fj_dir.query or query
            fetch_jobs = fetch.run_fetch([resume_query], resume_dir=staging)
            _finish_fetch(job, send, fetch_jobs)
            # free text fell back to the spotDL/SomeDL chain (MG could not
            # deliver) — the album offer belongs to the REQUEST, so it
            # fires here too (same rule as the normal path)
            if _is_free_text(query):
                _maybe_album_offer(job, query, {}, send)
            return
        # staging gone or emptied: the audio was imported meanwhile
        pl_id = os.path.basename(os.path.normpath(staging)) if staging else ""
        states = playlists_mod.state_for_job(pl_id) if pl_id else []
        if any(t.get("dest") for pl in states
               for t in pl.get("tracks", [])):
            ok, note = plex_mod.refresh_library()
            if ok and note:
                send(f"🎧 {note}")
            elif note:
                send(f"⚠️ {note}")
            lines = playlists_mod.upload(states)
            pending = sum(bool(pl.get("plex_pending")) for pl in states) if lines else 0
            result = Result(applied=len(states) - pending if lines else 0, deferred=pending,
                            unchanged=0 if lines else len(states), messages=lines)
            _finish(job, send, result, "Playlist", "Plex prüfen")
            return
        msg = ("❌ Vom unterbrochenen Job ist weder ein Staging-Ordner mit "
               "Dateien übrig noch ein ausstehender Playlist-Zustand — "
               "Link erneut schicken.")
        send(msg)
        jobs_mod.update_job(job["id"], status="error", finished=time.time(),
                            summary=msg)
        print(f"bot: job {job['id']} resume: nothing left")
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ Resume fehlgeschlagen: {type(e).__name__}: {str(e)[:300]}"
        send(msg)
        jobs_mod.update_job(job["id"], status="error", finished=time.time(),
                            summary=msg)
        print(f"bot: job {job['id']} resume error")


def _execute_job(job: dict, send) -> None:
    """Run one job end to end; `send` delivers progress messages."""
    if not jobs_mod.update_job(job["id"], allowed=("queued",),
                               status="running", started=time.time()):
        return  # Duplicate delivery, finished or already owned by ingest.
    if job.get("resume"):
        _execute_fetch_resume(job, send)
        return
    if job.get("kind") == "asis":
        _execute_asis(job, send)
        return
    # Older queued offers persisted the album payload but not the kind.
    if job.get("kind") == "album" or (not job.get("kind") and job.get("album")):
        _execute_album(job, send)
        return
    if job.get("kind") == "retry":
        _execute_retry(job, send)
        return
    if job.get("kind") == "ingest":
        _execute_ingest(job, send)
        return
    if job.get("kind") == "review":
        _execute_review(job, send)
        return
    if job.get("kind") == "upgrade_scan":
        _execute_upgrade_scan(job, send)
        return
    if job.get("kind") == "upgrade_batch":
        _execute_upgrade_batch(job, send)
        return
    if job.get("kind") == "upgrade_decide":
        _execute_upgrade_decide(job, send)
        return
    _locked_fetch(job, send, _fetch_locked)


def _fetch_locked(job, send):
    query = job["text"].strip()
    print(f"bot: job {job['id']} running: {query[:120]}")
    if _is_free_text(query) and _try_musicgrabber(job, query, send):
        return
    send(f"⬇️ Download läuft:\n{query[:200]}")
    try:
        fetch_jobs = fetch.run_fetch(
            [query],
            # record the staging dir BEFORE the long download runs — it is
            # what makes a restart bounce resumable (Story 2.7)
            on_job_dir=lambda fj: jobs_mod.update_job(
                job["id"], staging_dir=fj.job_dir),
        )
        if not fetch_jobs:
            msg = "Keine unterstützte Quelle erkannt — Spotify- oder YouTube-Link schicken."
            send(msg)
            jobs_mod.update_job(job["id"], status="error", finished=time.time(),
                                summary=msg)
            return
        _finish_fetch(job, send, fetch_jobs)
        # free text fell back to the spotDL/SomeDL chain (MG could not
        # deliver) — the album offer belongs to the REQUEST, not to the
        # engine, so it fires here too (live case 2026-10-09: MG staging
        # ENOENT → fallback import → user wondered about the missing offer)
        if _is_free_text(query):
            _maybe_album_offer(job, query, {}, send)
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ Job fehlgeschlagen: {type(e).__name__}: {str(e)[:300]}"
        send(msg)
        jobs_mod.update_job(job["id"], status="error", finished=time.time(),
                            summary=msg)
        print(f"bot: job {job['id']} error")


def _spool_or_note(kind: str, job: dict, payload: dict, send) -> None:
    """Lock dauerhaft belegt (Ingest-Dauerbetrieb): Aktion in den Spool
    — der nächste Ingest-Zyklusstart führt sie aus und setzt das echte
    Ergebnis in den Job-Record. Die Übergabe erfolgt in einem Schreibzugriff."""
    from . import spool as spool_mod

    summary = ("📋 Ingest beschäftigt — Aktion ist eingeplant und wird "
               "beim nächsten Import-Zyklus ausgeführt.")
    if spool_mod.add(kind, job["id"], payload, summary=summary):
        send(summary)
    elif not jobs_mod.get_job(job["id"]):
        raise RuntimeError(f"Spool-Übergabe ohne gespeicherten Job: {job['id']}")


def _execute_asis(job: dict, send) -> None:
    """Import the job's units as-is (own tags); report per-unit outcomes.
    Läuft unter dem ingest.lock; bei Dauerbelegung geht die Aktion in
    den Spool (Story 9.6) statt ohne Koordination zu schreiben."""
    paths = job.get("unit_paths") or []
    box: list = []

    def run() -> None:
        box.append(asis_mod.import_units(paths, progress=send))

    try:
        locked = _run_exclusive(run, patience=120)
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ as-is fehlgeschlagen: {type(e).__name__}: {str(e)[:200]}"
        jobs_mod.update_job(job["id"], status="error",
                            finished=time.time(), summary=msg)
        send(msg)
        return
    if locked:
        _finish(job, send, box[0], "As-is", "Bestand prüfen")
    else:
        _spool_or_note("asis", job, {"unit_paths": paths}, send)


def _execute_retry(job: dict, send) -> None:
    """Network/unmatched-Units zurück auf pending setzen — der nächste
    Ingest-Lauf versucht sie erneut. Dasselbe Koordinationsmuster wie
    überall im Bot: state.json nur unter dem ingest.lock schreiben;
    bei Dauerbelegung geht die Aktion in den Spool (Story 9.6)."""
    from . import spool as spool_mod

    paths = job.get("unit_paths") or []
    box: list = []

    def flip() -> None:
        box.append(spool_mod.flip_retry(paths))

    try:
        locked = _run_exclusive(flip, patience=120)
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ Retry fehlgeschlagen: {type(e).__name__}: {str(e)[:200]}"
        jobs_mod.update_job(job["id"], status="error",
                            finished=time.time(), summary=msg)
        send(msg)
        return
    if locked:
        _finish(job, send, spool_mod.retry_result(paths, box[0]), "Retry", "Status prüfen")
    else:
        _spool_or_note("retry", job, {"unit_paths": paths}, send)


def _execute_ingest(job: dict, send) -> None:
    """Manueller Ingest-Lauf — exakt derselbe Aufruf wie der Timer
    (cmd_ingest unter dem ingest.lock)."""

    send("🔄 Ingest-Lauf angestoßen …")
    try:
        result = _ingest_result()
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ Ingest fehlgeschlagen: {type(e).__name__}: {str(e)[:200]}"
        jobs_mod.update_job(job["id"], status="error",
                            finished=time.time(), summary=msg)
        send(msg)
        return
    _finish(job, send, result, "Ingest", "Staging prüfen")


def _execute_review(job: dict, send) -> None:
    """Review-Entscheidungen aus dem Import-Monitor ausführen —
    apply_decisions_rows unter dem ingest.lock (kann die Bibliothek
    schreiben, also dieselbe Koordination wie jeder Import)."""
    from . import review as review_mod

    rows = job.get("decisions") or []
    box: list = []

    def run() -> None:
        box.append(review_mod.apply_decisions_rows(rows))

    try:
        locked = _run_exclusive(run, patience=120)
    except Exception as e:
        traceback.print_exc()
        msg = (f"❌ Review-Apply fehlgeschlagen: {type(e).__name__}: "
               f"{str(e)[:200]}")
        jobs_mod.update_job(job["id"], status="error",
                            finished=time.time(), summary=msg)
        send(msg)
        return
    if locked:
        action = "Fehler prüfen und erneut versuchen" if box[0].failed else "Review prüfen"
        _finish(job, send, box[0], "Review", action)
    else:
        _spool_or_note("review", job, {"decisions": rows}, send)


# -- Story 3.3: Track-Upgrades (Scanner, Batch, Entscheidungen) ------------

def _execute_upgrade_scan(job: dict, send) -> None:
    """Upgrade-Kandidaten scannen + Report + Batch-Plan (liest die beets
    DB nur; upgrades.json/Report sind die Schreib-Ziele)."""
    from . import upgrades as upgrades_mod

    send("🔍 Upgrade-Scan läuft …")
    try:
        lines, failed = upgrades_mod.cmd_scan()
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ Upgrade-Scan fehlgeschlagen: {type(e).__name__}: {str(e)[:200]}"
        jobs_mod.update_job(job["id"], status="error",
                            finished=time.time(), summary=msg)
        send(msg)
        return
    summary = "\n".join(lines)[:1500]
    jobs_mod.update_job(job["id"], status="error" if failed else "done",
                        finished=time.time(), summary=summary)
    send(summary)


def _execute_upgrade_batch(job: dict, send) -> None:
    """Upgrade-Batch ausführen: MG-Downloads und ID-gebundene Trackwechsel
    unter dem ingest.lock, danach Auswertung.
    Progress geht in den Job-Record (Monitor-Poll) — Telegram-Zeilen nur
    gedrosselt und nur für Chat-Jobs."""
    from . import upgrades as upgrades_mod

    bid = (job.get("batch_id") or "").strip()
    chat_id = job.get("chat_id") or 0
    last_send = [0.0]

    def progress(line: str, idx: int, total: int) -> None:
        jobs_mod.update_job(job["id"], summary=line[:1500])
        now = time.time()
        if chat_id and (idx % 10 == 0 or now - last_send[0] >= 60):
            last_send[0] = now
            send(f"⬆️ Upgrade-Batch ({idx}/{total}):\n{line}")

    try:
        lines, code = upgrades_mod.cmd_batch(bid, progress=progress,
                                             lock_runner=_run_exclusive)
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ Upgrade-Batch fehlgeschlagen: {type(e).__name__}: {str(e)[:300]}"
        jobs_mod.update_job(job["id"], status="error",
                            finished=time.time(), summary=msg)
        send(msg)
        return
    summary = "\n".join(lines)[:1500]
    status = {0: "done", upgrades_mod.BATCH_PARTIAL: "partial",
              upgrades_mod.BATCH_BUSY: "partial"}.get(code, "error")
    jobs_mod.update_job(job["id"], status=status, finished=time.time(), summary=summary)
    send(summary)


def _execute_upgrade_decide(job: dict, send) -> None:
    """Behalten/Freigeben je Upgrade-Kandidat (schreibt nur
    upgrades.json; die Job-Queue serialisiert gegen den Batch-Executor)."""
    from . import upgrades as upgrades_mod

    try:
        lines, failed = upgrades_mod.cmd_decide(job.get("item_ids") or [],
                                                job.get("decision"))
    except Exception as e:
        traceback.print_exc()
        msg = f"❌ Upgrade-Entscheid fehlgeschlagen: {type(e).__name__}: {str(e)[:200]}"
        jobs_mod.update_job(job["id"], status="error",
                            finished=time.time(), summary=msg)
        send(msg)
        return
    summary = "\n".join(lines)[:1500]
    jobs_mod.update_job(job["id"], status="error" if failed else "done",
                        finished=time.time(), summary=summary)
    send(summary)


def _asis_candidates() -> list[dict]:
    """Units waiting in review/unmatched/network/pending whose files can
    import on their own tags, annotated with a human label."""
    out = []
    st = state_mod.load()
    for u in state_mod.units(st).values():
        if u.get("status") not in ("review", "unmatched", "network", "pending"):
            continue
        present = [f for f in (u.get("files") or []) if os.path.isfile(f)]
        if not present:
            continue
        u = dict(u)
        u["files"] = present
        u["n_files"] = len(present)
        ok, _why = tags_complete(u)
        if not ok:
            continue
        tags = [t for t in artist_values(present) if t]
        if tags:
            artist = Counter(tags).most_common(1)[0][0].title()
        else:
            artist = (u.get("guessed") or {}).get("artist") \
                or os.path.basename(u.get("import_path") or "?")
        u["label"] = f"{artist} · {u['n_files']} Tracks ({u['status']})"
        out.append(u)
    out.sort(key=lambda u: u["path"])
    return out[:10]


# --------------------------------------------------------------------------
# album offer (free-text track request → "whole album instead?" buttons)
# --------------------------------------------------------------------------

# pending offers: callback key -> payload; wiped on restart (stale taps get
# an alert, same contract as asis_map). Guarded because the worker thread
# writes and the async callback handler reads.
_ALBUM_OFFERS: dict[str, dict] = {}
_ALBUM_LOCK = threading.Lock()
_ALBUM_SEQ = [0]
_ALBUM_OFFER_MAX = 30  # forget ancient offers, not today's


def _album_artist_mbid(lib, artist: str, title: str) -> str | None:
    """Optional arid: hint for the recording search. A name match cannot
    identify the file created by this request, even if it is the newest."""
    from beets.dbcore.query import AndQuery, StringQuery

    from .similar import UUID_RE

    try:
        query = AndQuery([StringQuery("artist", artist),
                          StringQuery("title", title)])
        ids = {engine.first_mbid(item.mb_artistid)
               for item in lib.items(query) if item.album_id is None}
        if len(ids) == 1:
            mbid = ids.pop()
            if UUID_RE.fullmatch(mbid):
                return mbid
    except Exception:
        traceback.print_exc()
    return None


def _maybe_album_offer(job: dict, query: str, pick: dict, send) -> None:
    """After a successful free-text track import: offer the containing
    albums/EPs as buttons (MusicBrainz candidates; up to 5, canonical
    first — score, reissue weight, year ascending — with the NEWEST always
    included; user rules 2026-10-09). The offer is pure
    best-effort: any problem means no offer, never a failed track job."""
    from . import musicgrabber as mg
    from .releases import track_album_candidates

    if not mg.mg_config().get("album_offer", True):
        return
    try:
        if " - " in query:
            artist, title = query.split(" - ", 1)
        else:
            artist = pick.get("artist") or ""
            title = pick.get("title") or ""
        artist, title = artist.strip(), title.strip()
        if not artist or not title:
            return
        lib = engine.open_library()
        cands = track_album_candidates(
            artist, title, library=lib,
            artist_mbid=_album_artist_mbid(lib, artist, title))
        if not cands:
            return
    except Exception:
        traceback.print_exc()
        return

    with _ALBUM_LOCK:
        _ALBUM_SEQ[0] += 1
        seq = _ALBUM_SEQ[0]
        while len(_ALBUM_OFFERS) >= _ALBUM_OFFER_MAX:
            _ALBUM_OFFERS.pop(next(iter(_ALBUM_OFFERS)))
    rows = []
    for i, c in enumerate(cands):
        icon = "💽" if c.get("type") == "ep" else "💿"
        mark = " ✓" if c.get("in_library") else ""
        year = f" ({c['year']})" if c.get("year") else ""
        label = f"{icon} {c['title'][:40]}{year}{mark}"
        key = f"{seq}:{i}"
        with _ALBUM_LOCK:
            _ALBUM_OFFERS[key] = {
                "rg_mbid": c["rg_mbid"], "artist": c.get("artist") or artist,
                "album_title": c["title"], "year": c.get("year") or "",
                "type": c.get("type") or "album",
                "track_artist": artist, "track_title": title,
                "chat_id": job["chat_id"],
            }
        rows.append([InlineKeyboardButton(label, callback_data=f"album:{key}")])
    with _ALBUM_LOCK:
        _ALBUM_OFFERS[f"{seq}:no"] = {"dismiss": True, "chat_id": job["chat_id"]}
    rows.append([InlineKeyboardButton("✖ Nur den Track behalten",
                                      callback_data=f"album:{seq}:no")])
    send(f"„{title[:60]}“ liegt auf — das Ganze laden?\n"
         "(MusicGrabber, mehrere Quellen, bevorzugt Lossless; "
         "✓ = Release-Gruppe in der Bibliothek gelistet)",
         markup=InlineKeyboardMarkup(rows))


def _execute_album(job: dict, send) -> None:
    """An offer never retires the requested single, even for legacy jobs."""
    from . import album_import, musicgrabber as mg

    a = job.get("album") or {}
    group = a.get("rg_mbid") or ""
    label = f"{a.get('artist', '?')} - {a.get('album_title', '?')}"
    if not group:
        msg = f"❌ Album-Job ohne Release-Group (Bot-Neustart?) — {label}"
        send(msg)
        jobs_mod.update_job(job["id"], status="error", finished=time.time(),
                            summary=msg)
        return
    try:
        send(f"🔍 löse das Release auf: {label[:120]}")
        summary = mg.resolve_release_group(group)
        artist = summary.get("artist") or a.get("artist") or "?"
        title = summary.get("album_title") or a.get("album_title") or "?"
        release = summary["release_mbid"]
        edition = album_import.reference(release, group)
        # MG only knows its staging folder. Once beets has this edition,
        # even a repeat tap must never queue the whole album again.
        existing = album_import.albums(engine.open_library(), release)
        result = None
        if not existing:
            result = _download_album(job, send, artist, title, summary)
        status, lines, check = _ingest_album(send, edition, result)
        if result is not None:
            lines.extend(_album_download_lines(result, summary))
        lines[0] += f" — {title[:80]}"
        summary_text = "\n".join(lines)[:1500]
        send(summary_text)
        jobs_mod.update_job(job["id"], status=status, finished=time.time(),
                            summary=summary_text, album_check=dict(check, release=release))
        print(f"bot: job {job['id']} {status} (album)")
    except mg.MGUnavailable as e:
        _album_failed(job, send, label, f"MusicGrabber nicht erreichbar ({str(e)[:150]})")
    except mg.MGJobFailed as e:
        _album_failed(job, send, label, str(e)[:200])
    except Exception as e:  # never leave the job stuck in "running"
        traceback.print_exc()
        _album_failed(job, send, label,
                      f"{type(e).__name__}: {str(e)[:200]}")


def _download_album(job, send, artist, title, summary):
    from . import musicgrabber as mg

    mg.ensure_staging_layout()
    d = mg.download_album(artist, title, summary["release_mbid"])
    total = d.get("track_count") or summary.get("track_count") or 0
    jobs_mod.update_job(job["id"], mg_import={"import_id": d["import_id"],
                                             "total": total})
    send(f"⬇️ Album-Download läuft: {title[:80]} — {total} Track(s) via MusicGrabber")
    last_note = -60.0  # monotonic is uptime, allow the first poll immediately

    def progress(st):
        nonlocal last_note
        now = time.monotonic()
        if now - last_note < 60:
            return
        last_note = now
        done, tot = st.get("completed", 0), st.get("total_tracks", total)
        failed = st.get("failed", 0)
        extra = f", {failed} fehlgeschlagen" if failed else ""
        send(f"⏱ {done}/{tot} Track(s) geladen{extra}")

    result = mg.wait_for_import(d["import_id"], progress=progress)
    result.setdefault("total_tracks", total)
    return result


def _album_download_lines(result, summary):
    count = result.get("total_tracks") or summary.get("track_count") or "?"
    lines = [f"MusicGrabber hat {result.get('completed') or 0}/{count} geladen."]
    failed_tracks = [t for t in result.get("tracks") or []
                     if (t.get("status") or "").lower() == "failed"]
    failed = result.get("failed") or len(failed_tracks)
    if failed:
        names = ", ".join(t.get("song") or t.get("title") or "?"
                          for t in failed_tracks[:5])[:280]
        lines.append(f"Beim Album-Download waren {failed} nicht lieferbar" +
                     (f" — {names}" if names else ""))
    if result.get("dupe_skipped"):
        lines.append(f"♻️ {result['dupe_skipped']} von MusicGrabber als Duplikat übersprungen")
    return lines


def _ingest_album(send, edition, result):
    """Re-read beets under the same lock as ingest and targeted gap fills.
    Exit 0 of a multi-root ingest alone says nothing about this edition."""
    from . import album_import, ingest as ingest_mod

    downloaded = int((result or {}).get("completed") or 0)
    unverified = ("unverified", ["Album ungeprüft",
                                 "Keine eindeutige Referenz oder Edition."], {})
    if not edition and not downloaded:
        return unverified

    outcome = unverified

    def run():
        nonlocal outcome
        if downloaded:
            rc = ingest_mod.cmd_ingest()
            if rc != 0:
                outcome = "error", [f"Ingest fehlgeschlagen (Exit {rc})"], {}
                return
        if edition:
            outcome = album_import.check_and_fill(engine.open_library(), edition, send)

    if downloaded:
        send("📦 Starte Import & Tagging, sobald der Ingest frei ist …")
    try:
        if not _run_exclusive(run, patience=120):
            return "unverified", ["Album ungeprüft",
                                  "⏳ Ingest belegt. Der nächste Timer-Lauf "
                                  "prüft das Staging."], {}
    except Exception as e:
        traceback.print_exc()
        return "error", [f"Ingest fehlgeschlagen ({type(e).__name__}) — {str(e)[:200]}"], {}
    return outcome


def _album_failed(job: dict, send, label: str, reason: str) -> None:
    """No silent engine downgrade: albums stay lossless-first on MG; the
    Spotify-album link remains the lossy alternative the user can choose."""
    msg = (f"❌ Album-Download fehlgeschlagen ({label[:80]}): {reason}\n"
           "Alternativ: Spotify-Album-Link schicken (läuft über die "
           "spotDL-Kette).")
    send(msg)
    jobs_mod.update_job(job["id"], status="error", finished=time.time(),
                        summary=msg)
    print(f"bot: job {job['id']} error (album)")


def _defer_to_heavy_window(job: dict, app, loop) -> bool:
    """13.2: schwere Upgrade-Batches nur im konfigurierten Heavy-Fenster
    (`musik: heavy_window`, z. B. '22:00-08:00') starten. Außerhalb legt
    ein Daemon-Thread den Job zurück in die Queue, sobald das Fenster
    öffnet (Queue ist memory-only, deshalb kein File-Status-Spiel — bei
    einem Bot-Restart re-enqueued recover_interrupted den Job sowieso)."""
    from . import upgrades as upgrades_mod

    if job.get("kind") != "upgrade_batch" or upgrades_mod.heavy_window_open():
        return False
    bid = (job.get("batch_id") or "").strip()
    note = (f"Upgrade-Batch {bid}: außerhalb des Heavy-Fensters "
            f"(musik: heavy_window) — Start wird verzögert")
    print(f"bot: job {job['id']} deferred to heavy window")
    jobs_mod.update_job(job["id"], status="queued", summary=note[:1500])

    def _requeue() -> None:
        while not upgrades_mod.heavy_window_open():
            time.sleep(300)
        print(f"bot: job {job['id']} heavy window open — requeueing")
        loop.call_soon_threadsafe(
            lambda: app.bot_data["queue"].put_nowait(job))

    threading.Thread(target=_requeue, daemon=True).start()
    return True


def _run_job(job: dict, app, loop) -> None:
    chat_id = job["chat_id"]

    def send(text: str, markup=None) -> None:
        if not chat_id:
            return  # Import-Monitor-Job (HTTP): kein Telegram-Push
        try:
            fut = asyncio.run_coroutine_threadsafe(
                app.bot.send_message(chat_id=chat_id, text=text[:4000],
                                     reply_markup=markup), loop
            )
            fut.result(timeout=60)
        except Exception as e:  # never let a telegram hiccup kill a job
            print(f"bot: send failed: {e}")

    if job.get("kind") == "tips":
        from . import tip_jobs
        tip_jobs.execute(job)
        return
    if _defer_to_heavy_window(job, app, loop):
        return
    # Story 5.6: a job ends like a CLI command — Plex learns what it
    # changed. The Import-Monitor's review apply imports right here in
    # this process, without the CLI dispatch; the jobs that refresh on
    # their own (asis, album, ingest) stay silent in the hook.
    plex_mod.run_with_sync(_execute_job, job, send)


async def _worker(app) -> None:
    queue: asyncio.Queue = app.bot_data["queue"]
    loop = asyncio.get_running_loop()
    while True:
        job = await queue.get()
        # Story 5.9: a pull that landed while the queue kept running must
        # never meet this process's old imports halfway (b012 died on
        # exactly that). Don't run the job — restart cleanly; the job
        # keeps status 'queued' in the store and is re-enqueued by
        # recover_interrupted() in the fresh process. This gate sees
        # every execution path: Telegram links, callbacks and the
        # Import-Monitor's HTTP jobs all come through this single queue.
        if code_changed_since(_CODE_STATE_AT_START):
            await _restart_for_code_update(app, job)
        try:
            await asyncio.to_thread(_run_job, job, app, loop)
        except Exception:
            traceback.print_exc()
        finally:
            queue.task_done()


def _restart_notice(texts: list[str]) -> str:
    """Build the chat message for jobs killed by a restart (Story 11.6)."""
    shown = "\n".join(f"• {t[:80]}" for t in texts[:5])
    more = f"\n… +{len(texts) - 5} weitere" if len(texts) > 5 else ""
    return (f"⚠️ Der Bot wurde neu gestartet — {len(texts)} Job(s) wurden "
            f"unterbrochen. Bitte erneut schicken:\n{shown}{more}")


async def _cookie_watch(app) -> None:
    """Story 1.2 tooling: revalidate the YouTube cookie on a timer and
    notify the allowlist chats on the fresh→stale edge (downloads fall
    back to 128 kbps when the session is gone)."""
    from . import cookies as cookies_mod
    from . import fetch as fetch_mod

    path = fetch_mod.cookie_path(fetch_mod.fetch_config())
    prev = None
    while True:
        try:
            result = await asyncio.to_thread(cookies_mod.check, path)
            state = result.get("state")
            expired = prev == "fresh" and state == "stale"
            if state in ("fresh", "stale"):
                prev = state
            if expired:
                for chat in dict.fromkeys(_allowlist()):
                    try:
                        await app.bot.send_message(
                            chat_id=chat, text=(
                                "⚠️ YouTube-Cookie abgelaufen — Downloads "
                                "fallen auf 128 kbps zurück. Bitte neue "
                                "cookies.txt nach ~/musik/cookies.txt legen "
                                "(Anleitung: PI-SETUP „Cookie refreshen“)."))
                    except Exception as e:
                        print(f"bot: cookie-notify failed for chat {chat}: {type(e).__name__}")
        except Exception as exc:
            print(f"bot: cookie check failed: {type(exc).__name__}")
        await asyncio.sleep(cookies_mod.CHECK_INTERVAL)


async def _start_local(app) -> list[asyncio.Task]:
    """Start once, before Telegram's first getMe and any bootstrap retries."""
    queue: asyncio.Queue = asyncio.Queue()
    app.bot_data["queue"] = queue
    # Story 11.6: the queue is memory-only — repair the store BEFORE the
    # worker starts, so zombies don't haunt the monitor and queued jobs
    # survive the restart instead of vanishing silently.
    killed, requeued = jobs_mod.recover_interrupted()
    for job in requeued:
        queue.put_nowait(job)
    # Resolve interrupted batches before the serial worker starts.
    from . import upgrades as upgrades_mod

    healed = upgrades_mod.reconcile_stale()
    if healed:
        print(f"bot: interrupted batches checked (paused or parked): "
              f"{', '.join(healed)}")
    app.bot_data["interrupted"] = killed
    http_cfg = musik_config().get("bot_http") or {}
    if http_cfg.get("enabled", True):
        from . import bot_http

        bot_http.start(app, asyncio.get_running_loop(),
                       app.bot_data["queue"],
                       host=http_cfg.get("host", ""),
                       port=int(http_cfg.get("port",
                                             bot_http.DEFAULT_PORT)))
    from . import tip_jobs

    def recipients():
        return _allowlist() if app.bot_data.get("telegram_ready") else []

    print("bot: lokale Warteschlange bereit, verbinde mit Telegram …", flush=True)
    return [asyncio.create_task(_worker(app)),
            asyncio.create_task(tip_jobs.watch(app, recipients)),
            asyncio.create_task(_cookie_watch(app))]


async def _post_init(app) -> None:
    # initialize() already fetched the bot identity. A second getMe here
    # would sit outside the transport's bootstrap retry loop.
    app.bot_data["telegram_ready"] = True
    print(f"bot: listening as @{app.bot.username} (long polling, Ctrl+C to stop)")
    killed = app.bot_data.pop("interrupted")
    if killed:
        print(f"bot: restart killed {len(killed)} job(s)")
        by_chat: dict[int, list[str]] = {}
        for job in killed:
            chat = job.get("chat_id")
            if chat:
                by_chat.setdefault(chat, []).append(job.get("text", ""))
        for chat, chat_texts in by_chat.items():
            try:
                await app.bot.send_message(chat_id=chat,
                                           text=_restart_notice(chat_texts))
            except Exception as e:
                print(f"bot: restart-notify failed for chat {chat}: {e}")


# --------------------------------------------------------------------------
# handlers
# --------------------------------------------------------------------------

async def _deny(update: Update) -> None:
    cid = _chat_id(update)
    # surfaced in the service log so the operator can lift the id into
    # bot_allowlist without asking the user to copy it around
    print(f"bot: unauthorized message from chat {cid} "
          f"(@{(update.effective_user or None) and update.effective_user.username})",
          flush=True)
    await update.effective_message.reply_text(
        f"🚫 Nicht autorisiert.\n"
        f"Deine Chat-ID ist {cid} — trage sie in config.yaml ein unter\n"
        f"musik: bot_allowlist: [{cid}]\nund starte den Bot neu."
    )


async def _cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        await _deny(update)
        return
    await update.effective_message.reply_text(
        f"Moin! 👋\n\n{HELP_TEXT}"
    )


async def _cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        await _deny(update)
        return
    await update.effective_message.reply_text(HELP_TEXT)


def _running_progress() -> str:
    """Live progress for the running fetch job: files landed so far in the
    staging dir plus the downloader's own `N/M` count from the newest log
    (SomeDL prints `7/12`, spotDL similar). Best-effort — newest dir/log
    is the active job because only one job runs at a time."""
    import glob
    import re as _re

    from .paths import incoming_dir, reports_dir
    from .scan import collect_audio_tree

    out = []
    try:
        dirs = sorted(
            (d for d in glob.glob(os.path.join(incoming_dir(), "fetch-*"))
             if os.path.isdir(d)),
            key=os.path.getmtime,
        )
        if dirs:
            out.append(f"   📥 {len(collect_audio_tree(dirs[-1]))} Datei(en) geladen")
    except OSError:
        pass
    try:
        logs = sorted(
            glob.glob(os.path.join(reports_dir(), "fetch", "*.log")),
            key=os.path.getmtime,
        )
        if logs:
            with open(logs[-1], "rb") as fh:
                fh.seek(max(0, os.path.getsize(logs[-1]) - 4096))
                tail = fh.read().decode("utf-8", "replace")
            m = _re.findall(r"(\d+)\s*/\s*(\d+)", tail)
            if m:
                out.append(f"   ⏱ Fortschritt: {m[-1][0]}/{m[-1][1]}")
    except OSError:
        pass
    return "\n".join(out)


def _mg_import_progress(mg_import: dict) -> str:
    """Live 'N/M Tracks' line for a running album job (MusicGrabber's own
    per-track counters — the fetch-log tail doesn't exist for MG jobs)."""
    from . import musicgrabber as mg

    try:
        st = mg.import_status(mg_import.get("import_id"))
        done = st.get("completed", 0)
        total = st.get("total_tracks", mg_import.get("total") or "?")
        extra = f", {st['failed']} fehlgeschlagen" if st.get("failed") else ""
        return f"   ⏱ {done}/{total} Track(s) geladen{extra} (MusicGrabber)"
    except Exception:
        return ""


def _ingest_busy(state_dir: str) -> bool | None:
    """Probe the same writer lock as the timer, without waiting."""
    from .paths import ingest_lock

    if not os.path.isdir(state_dir):
        return False
    try:
        with ingest_lock(directory=state_dir) as locked:
            return not locked
    except OSError:
        return None


def _rel_age(ts: float, now: float | None = None) -> str:
    now = now if now is not None else time.time()
    d = max(0.0, now - ts)
    if d < 90:
        return "gerade eben"
    if d < 5400:
        return f"vor {int(d // 60)} min"
    if d < 172800:
        return f"vor {int(d // 3600)} h"
    return f"vor {int(d // 86400)} d"


def _ingest_state_lines(state_dir: str | None = None) -> str:
    """Timer-Ingest-Stand für /status (Story 9.2): Unit-Counts, letzte
    Änderung, Lock-Probe und Review-Stau aus state.json — derselben Datei,
    die der Ingest schreibt. "" bei fehlender/leerer state.json."""
    from .paths import state_dir as _state_dir

    d = state_dir or _state_dir()
    sf = os.path.join(d, "state.json")
    if not os.path.isfile(sf):
        return ""
    try:
        with open(sf, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        return ""
    counts = state_mod.counts(st)
    total = sum(counts.values())
    if not total:
        return ""
    order = ("auto", "review", "error", "pending", "unmatched",
             "network", "duplicate", "ignored")
    parts = [f"{n} {name}" for name in order if (n := counts.get(name))]
    updated = [u.get("updated") for u in state_mod.units(st).values()
               if u.get("updated")]
    age = _rel_age(max(updated)) if updated else "unbekannt"
    busy = _ingest_busy(d)
    busy_txt = (" · 🔄 Ingest läuft gerade" if busy
                else " · Lock-Status unbekannt"
                if busy is None else "")
    lines = [f"🗄 Ingest-Stand: {total} Unit(s) — {', '.join(parts)}"
             f"{busy_txt} · letzte Änderung {age}"]
    if counts.get("review"):
        lines.append(f"⚠️ Review-Stau: {counts['review']} Unit(s) warten "
                     "auf eine Entscheidung")
    return "\n".join(lines)


async def _cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        await _deny(update)
        return
    stats = jobs_mod.queue_stats()
    lines = []
    if stats["running_job"]:
        r = stats["running_job"]
        lines.append(f"🔄 läuft: {r['text'][:80]}")
        if r.get("mg_import"):
            try:
                info = await asyncio.to_thread(_mg_import_progress,
                                               r["mg_import"])
                if info:
                    lines.append(info)
            except Exception:
                pass
        else:
            prog = _running_progress()
            if prog:
                lines.append(prog)
    else:
        lines.append("💤 gerade läuft nichts")
    ingest_state = await asyncio.to_thread(_ingest_state_lines)
    if ingest_state:
        lines.append(ingest_state)
    lines.append(f"⏳ in Warteschlange: {stats['queued']}")
    for j in stats["recent"]:
        icon = {"done": "✅", "partial": "⚠️", "unverified": "⚠️"}.get(j["status"], "❌")
        summary = j.get("summary") or ""
        head = summary.splitlines()[0][:150] if summary else j["text"][:60]
        lines.append(f"{icon} {head}")
        # the playlist result (🎵 … N/N zugeordnet) lives on a later line —
        # surface it so /status answers "10/30 importiert?" directly
        for extra in summary.splitlines():
            if "🎵" in extra or "Plex-Playlist" in extra:
                lines.append(f"     {extra.strip()[:90]}")
                break
    await update.effective_message.reply_text("\n".join(lines))


async def _cmd_asis(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        await _deny(update)
        return
    cands = await asyncio.to_thread(_asis_candidates)
    if not cands:
        await update.effective_message.reply_text(
            "Nichts angetan: keine Einheiten mit vollständigen Tags in "
            "review/unmatched/pending. (/status zeigt, was zuletzt lief)")
        return
    mapping = context.bot_data.setdefault("asis_map", {})
    mapping.clear()
    rows = []
    for i, u in enumerate(cands, 1):
        mapping[str(i)] = u["path"]
        rows.append([InlineKeyboardButton(
            f"{i}. {u['label']}", callback_data=f"asis:{i}")])
    if len(cands) > 1:
        rows.append([InlineKeyboardButton(
            "✅ ALLE importieren", callback_data="asis:all")])
    await update.effective_message.reply_text(
        "Diese Einheiten können auf eigene Tags importiert werden "
        "(as-is) — antippen:\n"
        "Playlists landen dabei Track-für-Track in ihren echten Alben; "
        "eine zugehörige Plex-Playlist wird automatisch ergänzt.",
        reply_markup=InlineKeyboardMarkup(rows))


async def _on_asis_callback(update: Update,
                            context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not _authorized(update):
        await query.answer("🚫 nicht autorisiert", show_alert=True)
        return
    sel = (query.data or "").split(":", 1)[-1]
    mapping = context.bot_data.get("asis_map") or {}
    if sel == "all":
        paths = list(mapping.values())
    else:
        one = mapping.get(sel)
        paths = [one] if one else []
    if not paths:
        await query.answer("Veraltete Liste (Bot wurde neu gestartet) — "
                           "schick /asis erneut", show_alert=True)
        return
    await query.answer()
    job = jobs_mod.add_job(f"/asis {len(paths)} unit(s)", _chat_id(update),
                           kind="asis", unit_paths=paths)
    await context.bot_data["queue"].put(job)
    await update.effective_message.reply_text(
        f"✅ as-is-Import angenommen ({len(paths)} Einheit(en)) — "
        "du bekommst das Ergebnis hier.")


async def _on_album_callback(update: Update,
                             context: ContextTypes.DEFAULT_TYPE) -> None:
    """Album-offer button tap: dismiss, or enqueue the album download as a
    regular queue job (serial worker stays fair; the tap pops the offer so
    double-taps cannot double-queue)."""
    query = update.callback_query
    if not _authorized(update):
        await query.answer("🚫 nicht autorisiert", show_alert=True)
        return
    key = ":".join((query.data or "").split(":")[1:3])
    with _ALBUM_LOCK:
        offer = _ALBUM_OFFERS.pop(key, None)
    if offer is None:
        await query.answer("Angebot ist veraltet (Bot neu gestartet) — "
                           "schick den Track erneut", show_alert=True)
        return
    if offer.get("dismiss"):
        await query.answer("OK")
        try:
            await query.edit_message_text("✅ Nur den Track — wie gewünscht.")
        except Exception:
            pass  # editing old messages can fail; the tap is what counts
        return
    await query.answer()
    label = (f"{offer['artist']} - {offer['album_title']}"
             + (f" ({offer['year']})" if offer.get("year") else ""))
    try:
        await query.edit_message_text(
            f"⬇️ {label[:120]} — Album-Download angenommen, "
            "läuft als Nächstes über MusicGrabber.")
    except Exception:
        pass
    job = jobs_mod.add_job(f"Album: {label[:150]}", _chat_id(update),
                           kind="album", album=offer)
    await context.bot_data["queue"].put(job)


async def _on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        await _deny(update)
        return
    text = (update.effective_message.text or "").strip()
    if not text:
        return
    if len(text) > MAX_MESSAGE_LEN:
        text = text[:MAX_MESSAGE_LEN]
    job = jobs_mod.add_job(text, _chat_id(update))
    await context.bot_data["queue"].put(job)
    stats = jobs_mod.queue_stats()
    pos = "läuft jetzt" if stats["running_job"] is None and stats["queued"] <= 1 \
        else f"Position {stats['queued']}"
    await update.effective_message.reply_text(
        f"✅ Job {job['id']} angenommen ({pos})"
    )


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

def _serve(app) -> None:
    # PTB drives this same loop during initialize and webhook removal.
    # Keep local tasks independent of Application.start()/stop().
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        tasks = loop.run_until_complete(_start_local(app))
        try:
            app.run_polling(allowed_updates=Update.ALL_TYPES,
                            bootstrap_retries=-1, close_loop=False)
        finally:
            for task in tasks:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
    finally:
        asyncio.set_event_loop(None)
        loop.close()


def cmd_bot() -> int:
    bootstrap()
    # Story 5.9: capture BEFORE the polling loop starts — a pull during
    # the process's lifetime (however early) must look like a change.
    global _CODE_STATE_AT_START
    _CODE_STATE_AT_START = code_state()
    token = _load_token()
    if not token:
        print(f"bot: kein Token gefunden.")
        print(f"  1. Bei @BotFather einen Bot anlegen (/newbot).")
        print(f"  2. Token in {_token_file()} eintragen:")
        print('       {"token": "123456:ABC-DEF..."}')
        return 1
    if not _allowlist():
        print("bot: WARNUNG — bot_allowlist ist leer, niemand ist autorisiert.")
        print("     Sende dem Bot eine Nachricht; er antwortet mit deiner Chat-ID.")
    missing = [k for k, v in fetch.tool_versions().items() if not v]
    if missing:
        print(f"bot: fetch tools fehlen: {', '.join(missing)} — erst install.bat laufen lassen")
        return 1

    app = (
        Application.builder()
        .token(token)
        .post_init(_post_init)
        .build()
    )
    app.add_handler(CommandHandler("start", _cmd_start))
    app.add_handler(CommandHandler("help", _cmd_help))
    app.add_handler(CommandHandler("status", _cmd_status))
    app.add_handler(CommandHandler("asis", _cmd_asis))
    app.add_handler(CallbackQueryHandler(_on_asis_callback, pattern=r"^asis:"))
    app.add_handler(CallbackQueryHandler(_on_album_callback, pattern=r"^album:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _on_message))

    _serve(app)
    return 0
