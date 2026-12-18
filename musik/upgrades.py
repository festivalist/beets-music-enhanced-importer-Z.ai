"""Track-Upgrades lossy → bestverfügbare Qualität (Story 3.3).

Scanner, Batch-Planer und Batch-Executor für Bibliotheks-Tracks unterhalb
der Qualitätsschwelle. Report-first: der Scan schreibt NIE die Bibliothek —
er listet Kandidaten, plant Batches und hält Nutzer-Entscheidungen
(Behalten) fest. Der Batch-Executor beschafft neu (dieselbe MG-Suche wie
Freitext-Bot-Anfragen, lossless-first, Cover-Guard). Ein Qualitätsgewinn
aktualisiert nur die zuvor geprüfte beets-ID. Albumzuordnung bleibt erhalten.

Zuständigkeits-Trennung (wie überall): beets bleibt die einzige
schreibende Instanz der Bibliothek. Der Batch reserviert neue Dateien im
Staging und dokumentiert ihre Zuordnung in upgrades.json. Entscheidungen (Batch
anstoßen, Track behalten) liegen beim Nutzer — im Import-Monitor.
"""

import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
from collections import defaultdict

from .paths import musik_config, reports_dir, state_dir

# Konfigurierbar über config.yaml `musik: upgrades:`; Defaults im Code,
# weil config.yaml gitignored und maschinenspezifisch ist (Pi).
DEFAULTS = {
    "threshold_kbps": 200,      # < Schwelle = Upgrade-Kandidat
    "batch_size": 109,          # Tracks je Nachladen-Batch (Nutzer-Vorgabe)
    "ingest_patience": 7200.0,  # Sek. Wartezeit auf den ingest.lock
}

# beets item.format-Werte, die als lossy gelten (FLAC/ALAC/APE/WAV nie).
LOSSY_FORMATS = {"MP3", "AAC", "MP4", "Opus", "Ogg", "OGG", "Vorbis",
                 "WMA", "MPC", "ASF"}




def upgrades_config() -> dict:
    cfg = dict(DEFAULTS)
    cfg.update(musik_config().get("upgrades") or {})
    return cfg


def heavy_window_open(now: time.struct_time | None = None) -> bool:
    """13.2: schwere Beschaffungs-Batches (Upgrade-Nachladen) nur im
    konfigurierten Fenster `musik: heavy_window` (z. B. '22:00-08:00')
    starten — außerhalb bleibt der Batch queued und wird vom nächsten
    Zyklus erneut versucht. Ohne Konfiguration oder bei kaputtem Wert
    immer offen: das Fenster darf Arbeit nie blockieren."""
    raw = (musik_config().get("heavy_window") or "")
    try:
        a, b = (x.strip() for x in raw.split("-", 1))
        h, m = a.split(":")
        start = int(h) * 60 + int(m)
        h, m = b.split(":")
        end = int(h) * 60 + int(m)
        assert 0 <= start < 24 * 60 and 0 <= end < 24 * 60
    except (ValueError, AssertionError):
        return True  # nicht konfiguriert / kaputt -> fail-open
    now = now or time.localtime()
    cur = now.tm_hour * 60 + now.tm_min
    if start <= end:
        return start <= cur < end
    return cur >= start or cur < end  # Fenster über Mitternacht


# ---------------------------------------------------------------------------
# Scan + Kandidaten
# ---------------------------------------------------------------------------

def scan_candidates(lib=None, threshold_kbps: int | None = None):
    """Kandidaten = lossy Items unter der Schwelle, sortiert schlechteste
    zuerst. Items ohne Artist oder Title sind Junk (per MG-Suche nicht
    auffindbar) und werden ausgezählt, nicht gelistet. Reine Lese-Sicht."""
    if lib is None:
        from . import engine
        lib = engine.open_library()
    threshold_kbps = int(threshold_kbps
                         or upgrades_config()["threshold_kbps"])
    from .track_upgrade import binding
    cands: list[dict] = []
    junk = 0
    for it in lib.items():
        fmt = it.format or ""
        kbps = int(getattr(it, "bitrate", 0) or 0) // 1000
        if fmt not in LOSSY_FORMATS or not 0 < kbps < threshold_kbps:
            continue
        artist = (it.artist or "").strip()
        title = (it.title or "").strip()
        if not artist or not title:
            junk += 1
            continue
        cands.append({
            "id": int(it.id),
            "target": binding(it),
            "artist": artist,
            "albumartist": (it.albumartist or "").strip(),
            "album": (it.album or "").strip(),
            "track": int(it.track or 0),
            "title": title,
            "format": fmt,
            "kbps": kbps,
            "length": round(float(getattr(it, "length", 0) or 0), 1),
            "path": os.path.join(os.fsdecode(lib.directory), os.fsdecode(it.path)),
        })
    cands.sort(key=lambda c: (c["kbps"], c["artist"].lower(),
                              c["album"].lower(), c["track"]))
    return cands, {"threshold_kbps": threshold_kbps, "junk": junk}


def plan(state: dict) -> dict:
    """Batches frisch planen: Kandidaten ohne Behalten-Entscheid kommen in
    Stapel der konfigurierten Größe; bereits laufende/abgeschlossene
    Batches bleiben als Historie, offene (queued) verfallen zugunsten des
    neuen Plans."""
    size = int(state.get("batch_size") or upgrades_config()["batch_size"])
    kept_batches = [b for b in state.get("batches", [])
                    if b.get("status") != "queued"]
    batches = []
    free = [c for c in state.get("candidates", [])
            if c.get("decision") != "keep"]
    stamp = int(state.get("scanned_ts") or time.time())
    for i in range(0, len(free), size):
        chunk = free[i:i + size]
        # Fortlaufende Nummer über ALLE Batches (Historie inklusive): zwei
        # Scans in derselben Sekunde dürfen keine gleichlautenden IDs
        # erzeugen (Befund im Smoke: done + queued mit identischem bid).
        bid = f"upg-{stamp}-b{len(kept_batches) + len(batches) + 1:03d}"
        batches.append({
            "id": bid,
            "n": len(chunk),
            "status": "queued",
            "queued_ts": None,
            "started_ts": None,
            "finished_ts": None,
            "items": chunk,
            "results": {},
        })
    state["batches"] = kept_batches + batches
    for b in batches:
        for c in b["items"]:
            c["batch"] = b["id"]
    return state


def cmd_scan(lib=None, progress=None) -> tuple[list[str], int]:
    """Scan + Report + Batch-Plan; Behalten-Entscheidungen (je item id)
    überleben den Rescan. Liefert (Summary-Zeilen, failed 0/1)."""
    cfg = upgrades_config()
    try:
        from . import trash_journal as journal
        if op := journal.pending(journal.switch_path()):
            raise ValueError(f"Zuerst offenen Wechsel abschließen: {op['kind']} "
                             f"{op.get('batch', '')}")
        cands, meta = scan_candidates(lib, cfg["threshold_kbps"])
    except Exception as e:
        return ([f"❌ Upgrade-Scan fehlgeschlagen: "
                 f"{type(e).__name__}: {str(e)[:200]}"], 1)
    old = load()
    kept_decisions = {c["id"]: c.get("decision")
                      for c in old.get("candidates", [])
                      if c.get("decision")}
    for c in cands:
        c["decision"] = kept_decisions.get(c["id"])
        c["batch"] = None
        c["status"] = None
    state = {
        "scanned_ts": time.time(),
        "threshold_kbps": meta["threshold_kbps"],
        "batch_size": int(cfg["batch_size"]),
        "junk_excluded": meta["junk"],
        "candidates": cands,
        "batches": old.get("batches", []),
    }
    plan(state)
    save(state)
    path = write_report(state)
    total = len(cands)
    kept = sum(1 for c in cands if c.get("decision") == "keep")
    n_batches = sum(1 for b in state["batches"] if b["status"] == "queued")
    lines = [
        f"🔍 Upgrade-Scan: {total} Kandidaten < {meta['threshold_kbps']} kbps"
        f" (lossy), {meta['junk']} Junk-Items ausgenommen"
        + (f", {kept} behalten" if kept else ""),
        f"📦 Plan: {n_batches} Batch/Batches à ≤ {state['batch_size']} "
        "— Entscheidungen im Import-Monitor",
        f"📄 Report: {path}",
    ]
    if progress:
        progress("\n".join(lines))
    return lines, 0


def write_report(state: dict) -> str:
    """reports/upgrade-report.md: Summary, Batch-Plan, Kandidaten
    (schlechteste zuerst) inkl. Behalten-Markierung."""
    path = os.path.join(reports_dir(), "upgrade-report.md")
    cands = state.get("candidates", [])
    by_fmt: dict = {}
    for c in cands:
        by_fmt[c["format"]] = by_fmt.get(c["format"], 0) + 1
    lines = [
        "# Upgrade report (Story 3.3)",
        "",
        f"Kandidaten: lossy < {state.get('threshold_kbps')} kbps — "
        f"{len(cands)} Stück"
        + (f", {state.get('junk_excluded')} Junk-Items ohne Artist/Title "
           "ausgenommen" if state.get("junk_excluded") else ""),
        "",
        "| format | tracks |",
        "|---|---|",
    ]
    for f in sorted(by_fmt):
        lines.append(f"| {f} | {by_fmt[f]} |")
    lines += ["", f"## Batch-Plan (à ≤ {state.get('batch_size')})", "",
              "| batch | tracks | status |", "|---|---|---|"]
    for b in state.get("batches", []):
        res = b.get("results") or {}
        status = b.get("status", "queued")
        if res:
            status += (f" — {res.get('replaced', 0)} ersetzt, "
                       f"{res.get('kept', 0)} behalten, "
                       f"{res.get('no_source', 0)} ohne Quelle"
                       + (f", {len(res.get('dup_risk', []))} prüfen"
                          if res.get("dup_risk") else ""))
        lines.append(f"| {b['id']} | {b['n']} | {status} |")
    lines += ["", "## Kandidaten (schlechteste zuerst)", "",
              "| kbps | format | artist | album | # | title | entscheidung |",
              "|---|---|---|---|---|---|---|"]
    for c in cands:
        lines.append(
            "| {kbps} | {format} | {artist} | {album} | {track} | {title} "
            "| {dec} |".format(
                kbps=c["kbps"], format=c["format"], artist=c["artist"],
                album=c["album"], track=c["track"], title=c["title"],
                dec="behalten" if c.get("decision") == "keep" else "-",
            ))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def cmd_decide(item_ids: list, decision) -> tuple[list[str], int]:
    """Nutzer-Entscheid je Kandidat: 'keep' (behalten, nicht nachladen)
    oder None (wieder freigeben). Schreibt nur upgrades.json."""
    st = load()
    by_id = {c["id"]: c for c in st.get("candidates", [])}
    done, missing = [], []
    for iid in item_ids:
        try:
            key = int(iid)
        except (TypeError, ValueError):
            missing.append(iid)
            continue
        c = by_id.get(key)
        if c is None:
            missing.append(iid)
            continue
        c["decision"] = "keep" if decision == "keep" else None
        done.append(f"{c['artist']} - {c['title']}")
    if done:
        save(st)
    label = "behalten" if decision == "keep" else "freigegeben"
    lines = [f"⬆️ {len(done)} Kandidat(en) {label}."]
    if missing:
        lines.append(f"⚠️ unbekannte/veraltete Item-Ids übersprungen: "
                     f"{missing[:5]}")
    return lines, 1 if missing and not done else 0


# ---------------------------------------------------------------------------
# Batch-Executor (nur Bot/Monitor) — beschafft, verifiziert, importiert
# ---------------------------------------------------------------------------

# Der GANZE Batch läuft unter dem ingest.lock (inkl. Downloads!): sonst
# importiert der 15-min-Timer die Dateien während der ~1,5-h-Download-
# Phase als Ein-Track-Alben über die MB-Albensuche — Befund 18.11.:
# Karaoke-/Tribute-Treffer landeten auto-accepted in der Lib, während der
# 2.3/2.8-Dupe-Gate (Singleton/Asis-Pfad) gar nicht erst fragen konnte.

def cmd_batch(batch_id: str, progress=None, lock_runner=None,
              mg_mod=None, apply_fn=None,
              lib=None) -> tuple[list[str], int]:
    """Einen Batch abarbeiten — alles unter dem ingest.lock:
    (1) je Kandidat MG-Suche + Download (best-3-Walk wie der Bot;
    kein Download = dokumentiertes „ohne Quelle", kein Fehler),
    (2) Identitäts-Gate je Datei: Dauer ±5 s gegen den Bestands-Track
    + Audio-Fingerprint-Vergleich (fpcalc/pyacoustid) gegen die ALTE
    Datei — Namensvetter/Karaoke werden verworfen, BEVOR sie importieren
    können; danach werden Artist/Title-Tags aus dem Kandidaten (= dem
    Bestands-Track) in die Datei geschrieben (KK-Lektion: MG schreibt
    teils Unknown/Quellen-Tags — die Identität gehört dem Bestand),
    (3) ID-gebundener Wechsel für bestätigte Einzeldateien, inklusive Plex-Refresh,
    (4) statusgetreue Auswertung. Reststände im Staging → Status
    „partial"; erneutes Anstoßen holt nur Import + Auswertung nach."""
    st = load()
    batch = next((b for b in st.get("batches", [])
                  if b.get("id") == batch_id), None)
    if batch is None:
        return [f"❌ Upgrade-Batch {batch_id!r} unbekannt (Rescan? "
                "Neuen Batch-Plan im Monitor holen)"], 1
    if batch.get("status") not in ("queued", "error", "ingest-pending",
                                   "partial"):
        return [f"ℹ️ Batch {batch_id} läuft bereits oder ist fertig "
                f"({batch.get('status')})."], 0

    items = batch.get("items", [])
    batch["status"] = "running"
    batch["started_ts"] = batch.get("started_ts") or time.time()
    save(st)

    lines: list[str] = []
    box: list = []
    runner = lock_runner
    if runner is None:
        from .bot import _run_exclusive as runner

    def body() -> None:
        if any(c.get("batch") != batch_id for c in items):
            raise ValueError("Upgrade-Position gehört zu anderem Batch")
        box.append(_batch_body(st, items, progress, mg_mod, apply_fn, lib, lines))

    try:
        locked = runner(body,
                        patience=float(upgrades_config()["ingest_patience"]))
    except Exception as e:
        batch["status"] = "error"
        batch["finished_ts"] = time.time()
        save(st)
        return [f"❌ Batch {batch_id} fehlgeschlagen: "
                f"{type(e).__name__}: {str(e)[:200]}"], 1
    if not locked:
        batch["status"] = "ingest-pending"
        save(st)
        lines.append("⏳ ingest.lock dauerhaft belegt — Batch als "
                     "ingest-pending gemerkt. Erneut anstoßen holt nur "
                     "Import + Auswertung nach (kein Re-Download).")
        return lines, 0

    results = box[0] if box else {}
    batch["results"] = results
    batch["status"] = "partial" if results.get("staged") else "done"
    batch["finished_ts"] = time.time()
    save(st)
    lines.append(_results_line(batch_id, len(items), results))
    if results.get("staged"):
        lines.append("ℹ️ Reststände im Staging — Batch erneut anstoßen "
                     "holt nur Import + Auswertung nach.")
    return lines, 0


def _batch_body(st, items, progress, mg_mod, apply_fn, lib, lines) -> dict:
    """Der eigentliche Batch-Ablauf — läuft UNTER dem ingest.lock."""
    from . import track_upgrade
    from . import trash as trash_mod
    from .paths import incoming_dir

    from .trash_journal import digest, pending as pending_switch, switch_path

    incoming = Path(incoming_dir()).resolve()
    if lib is None:
        from . import engine
        lib = engine.open_library()
    touched = {}
    recovered = False
    if apply_fn is None and (op := pending_switch(switch_path())):
        c = next((i for i in items if i["id"] == op["item_id"]), None)
        if op["kind"] != "upgrade" or not c or op["batch"] != c["batch"]:
            raise ValueError(f"Offenen Wechsel zuerst abschließen: {op['kind']} "
                             f"{op.get('batch', '')}")
        for pl in track_upgrade.resume(lib, c, op, lambda: save(st)):
            touched[pl.get("state_file") or pl["job_id"]] = pl
        recovered = c.get("status") == "replaced"
    used_jobs = {str(d["job_id"]) for batch in st["batches"] for item in batch["items"]
                 if (d := item.get("delivery"))}

    # -- 1) Downloads --------------------------------------------------------
    if any(i.get("status") is None for i in items):
        if mg_mod is None:
            from . import musicgrabber as mg_mod
        if not mg_mod.mg_config().get("enabled", True):
            raise RuntimeError("MusicGrabber deaktiviert")
        if not mg_mod.available():
            raise RuntimeError("MusicGrabber nicht erreichbar")
        mg_mod.ensure_staging_layout()
        to_dl = [i for i in items if i.get("status") is None]
        # Behalten-Entscheidungen, die NACH der Batch-Planung gefallen sind,
        # gelten auch für den laufenden Batch — die Batch-Items sind
        # Snapshots, der aktuelle Entscheid-Stand liegt bei den Kandidaten.
        dec_now = {c.get("id"): c.get("decision")
                   for c in st.get("candidates", [])}
        for c in to_dl:
            if dec_now.get(c.get("id")) == "keep":
                c["status"] = "kept-user"
        to_dl = [i for i in to_dl if i.get("status") is None]
        for idx, c in enumerate(to_dl, 1):
            if apply_fn is None:
                track_upgrade.target(lib, c)
            note = _acquire_one(c, mg_mod, incoming, used_jobs)
            c.update(note)
            save(st)
            if progress:
                progress(f"⬆️ {idx}/{len(to_dl)}: {c['artist']} - "
                         f"{c['title']} · {note['status']}"
                         + (f" [{c['source']} {c['quality']}]"
                            if c.get("source") else ""),
                         idx, len(to_dl))
        dl_ok = sum(1 for i in items if i.get("status") == "downloaded")
        no_src = sum(1 for i in items if i.get("status") == "no-source")
        lines.append(f"⬇️ nachgeladen: {dl_ok}/{len(items)}"
                     + (f" ({no_src} ohne brauchbare Quelle)"
                        if no_src else ""))
        save(st)

    # Each file is already private. Never search Singles again or let a
    # previous ready flag stand in for proof after a restart.
    ready = []
    references = {}
    pending = [i for i in items if i.get("status") in ("downloaded", "ready")]
    claimed = set()
    for idx, c in enumerate(pending, 1):
        path = _owned_file(c, incoming, claimed)
        if path is None:
            continue  # already consumed, reconcile below
        why = _title_conflict(c, path)
        if not why and apply_fn is None:
            track_upgrade.target(lib, c)
            references[c["id"]] = digest(c["path"])
        verdict, why = ("namesake", why) if why else _gate_file(path, c)
        if verdict == "skip":
            raise ValueError(why)
        if verdict != "ready":
            if not trash_mod.trash_files([path], "upgrade-namesake", why):
                raise OSError(f"Quarantäne nicht bestätigt: {path}")
            c["status"] = "namesake"
            c["namesake_reason"] = why
        else:
            c["status"] = "ready"
            # Mutagen can rewrite the file on save. Bind the post-tag bytes.
            c["delivery"]["sha256"] = digest(path)
            ready.append(c)
        save(st)
        if progress:
            progress(f"🔍 {idx}/{len(pending)}: {c['artist']} - "
                     f"{c['title']} · {verdict}"
                     + (f" ({why})" if why else ""), idx, len(pending))
    if pending:
        rejected = sum(i.get("status") == "namesake" for i in items)
        lines.append(f"🔍 Identitäts-Gate: {len(ready)} bereit, "
                     f"{rejected} in Quarantäne")

    if ready:
        paths = [_owned_file(c, incoming, set()) for c in ready]
        if not all(paths):
            raise ValueError("Upgrade-Datei vor Import verschwunden")
        if apply_fn is not None:
            apply_fn(paths)
        else:
            owners = defaultdict(list)
            for item in lib.items():
                owners[Path(os.fsdecode(item.path)).resolve()].append(item.id)
            for c, path in zip(ready, paths):
                changed = track_upgrade.replace(lib, c, path, references[c["id"]], owners,
                                                lambda: save(st))
                save(st)
                for pl in changed:
                    touched[pl.get("state_file") or pl["job_id"]] = pl
    if recovered or any(c["status"] == "replaced" for c in ready):
        from . import plex, playlists
        _, note = plex.refresh_library()
        if note:
            lines.append(note)
        lines.extend(playlists.upload(list(touched.values())))
    return _reconcile(lib, items)


def _title_conflict(cand, path):
    from .gapfill import tokens
    from .scan import tag_of

    title, artist = tokens(cand["title"]), tokens(cand["artist"])
    names = (title, artist + title, title + artist)
    for label in (cand.get("job_title"), tag_of(path, "title"), Path(path).stem):
        if label and tokens(label) not in names:
            return f"Abweichender Auftragstitel: {label}"
    return ""


def _owned_file(cand, incoming, claimed):
    """Only reopen this item's own private receipt. Never guess a replacement."""
    from .trash_journal import digest

    delivery = cand.get("delivery") or {}
    path = Path(cand.get("staged_path") or "")
    job_id = delivery.get("job_id")
    if (not job_id or job_id in claimed or path in claimed
            or delivery.get("owner") != [cand.get("batch"), cand["id"]]
            or delivery.get("source") != cand.get("source")
            or delivery.get("path") != str(path)
            or path.parent.parent != incoming
            or not path.parent.name.startswith(".upgrade-")
            or path.resolve() != path):
        raise ValueError(f"Upgrade ohne eindeutigen Dateibezug: #{cand['id']}")
    claimed.update((job_id, path))
    try:
        path.lstat()
    except FileNotFoundError:
        if cand["status"] == "ready":
            return None
        raise
    if digest(path) != delivery["sha256"]:
        raise ValueError(f"Upgrade-Datei ausgetauscht: {path}")
    return str(path)


def delivery_marker():
    return Path(state_dir()) / "upgrade-delivery.json"


def _acquire_one(cand, mg_mod, incoming, used_jobs):
    """Reserve the new file named by MG before requesting the next job."""
    from . import musicgrabber as mg, scan
    from .gapfill import tokens
    from .trash_journal import digest

    query = f"{cand['artist']} - {cand['title']}"
    # Let cmd_batch record failures and leave this item open for a retry.
    token, results = mg_mod.search(query, limit=10)
    ranked = mg_mod.ranked_results(query, results)
    artist, title = tokens(cand["artist"]), tokens(cand["title"])
    matches = [r for r in ranked if artist and title and r.get("video_id")
               and r.get("source") and tokens(r.get("artist") or "") == artist
               and tokens(r.get("title") or "") == title]
    singles = incoming / "musicgrabber" / "Singles"
    for attempt, pick in enumerate(matches[:3], 1):
        existing = set(map(Path, scan.collect_audio_tree(str(singles))))
        # Until the final path is known even a timeout can leave an active
        # download. Do not let a subsequent timer ingest such a delivery.
        marker = delivery_marker()
        request = {"batch": cand["batch"], "item": cand["id"],
                   "source": pick["source"], "video_id": pick["video_id"]}
        with marker.open("x", encoding="utf-8") as fh:
            json.dump(request, fh)
            fh.flush()
            os.fsync(fh.fileno())
            job_id = mg_mod.download(pick, token)
            fh.seek(0)
            json.dump(dict(request, job_id=job_id), fh)
            fh.flush()
            os.fsync(fh.fileno())
        if not job_id or str(job_id) in used_jobs:
            raise ValueError(f"MG-Auftrag fehlt oder bereits vergeben: {job_id}")
        try:
            job = mg_mod.wait_for_job(job_id)
        except mg.MGJobTimeout:
            raise
        except mg.MGJobFailed:
            if set(map(Path, scan.collect_audio_tree(str(singles)))) != existing:
                raise
            marker.unlink()
            if attempt == min(3, len(matches)):
                raise
            continue
        if job.get("status") != "completed":
            raise ValueError(f"MG-Auftrag nicht abgeschlossen: {job_id}")
        path = mg.reserve_file(job, job_id, existing, pick, "Singles", ".upgrade-", incoming)
        if not path:
            raise ValueError(f"Keine eindeutige neue MG-Datei für Auftrag {job_id}")
        used_jobs.add(str(job_id))
        delivery = {"owner": [cand["batch"], cand["id"]], "job_id": str(job_id),
                    "source": pick["source"],
                    "video_id": pick["video_id"], "file_path": job["file_path"],
                    "path": path, "sha256": digest(path)}
        marker.unlink()
        return {"status": "downloaded", "delivery": delivery, "staged_path": path,
                "source_title": pick["title"], "job_title": job.get("title"),
                "source": pick["source"], "quality": pick.get("quality") or ""}
    return {"status": "no-source"}


# -- Identitäts-Gate ---------------------------------------------------------

def _fp_similarity(path_new: str, path_old: str, *, seconds=0) -> float | None:
    """pyacoustid decodes both (duration, compressed fingerprint) pairs."""
    from .scan import openable

    try:
        import acoustid

        # Do not let the 120 s default hide a different ending.
        options = {"maxlength": math.ceil(seconds)} if seconds else {}
        new = acoustid.fingerprint_file(openable(path_new), **options)
        old = acoustid.fingerprint_file(openable(path_old), **options)
        for duration, fingerprint in (new, old):
            if not fingerprint or not math.isfinite(duration) or duration <= 0:
                return None
        if abs(new[0] - old[0]) > 5:
            return None
        score = float(acoustid.compare_fingerprints(new, old))
        return score if 0 <= score <= 1 else None
    except Exception:
        # Missing native library, invalid compressed data or decoder failure.
        return None


_VERSION = re.compile(
    r"\b(?:remix|mix|edit|live|acoustic|demo|instrumental|karaoke|extended|"
    r"radio|unplugged|dub|sped up|slowed|nightcore|remaster(?:ed)?)\b", re.I)


def _version_conflict(cand, audio, path):
    """Check original labels before the library tags can overwrite them."""
    def markers(text):
        return set(_VERSION.findall((text or "").replace("_", " ").casefold()))

    def normalized(text):
        return " ".join(re.findall(r"[^\W_]+", text.casefold()))

    expected = markers(cand["title"])
    reference = normalized(cand["title"])
    filename = os.path.splitext(os.path.basename(path))[0]
    labels = [cand.get("source_title"), *audio.get("title", []), filename]
    for label in labels:
        found = markers(label)
        if found and (found != expected or f" {reference} " not in f" {normalized(label)} "):
            return label
    if expected and not any(markers(label) == expected for label in labels):
        return cand["title"]
    return None


def _gate_file(path: str, cand: dict) -> tuple[str, str]:
    """Only verified audio with successfully persisted library tags is ready."""
    import mutagen
    from .scan import file_duration, is_audio, openable

    if not is_audio(path):
        return "skip", "keine Audiodatei"
    old = cand.get("path")
    if not old or not os.path.isabs(old) or not cand.get("artist") or not cand.get("title"):
        return "namesake", "Bestandsreferenz fehlt"
    try:
        if os.path.samefile(openable(path), openable(old)):
            return "skip", "Staging-Datei ist der Bestand"
        want = float(cand.get("length") or 0)
        reference = file_duration(old)
        audio = mutagen.File(openable(path), easy=True)
        duration = float(audio.info.length) if audio is not None else 0
        lengths = (want, reference, duration)
        if not all(n and math.isfinite(n) and n > 0 for n in lengths):
            return "namesake", "Dauer nicht überprüfbar"
        if max(lengths) - min(lengths) > 5:
            return "namesake", f"Dauer {duration:.1f}s weicht vom Bestand ab"
        conflict = _version_conflict(cand, audio, path)
        if conflict:
            return "namesake", f"Abweichende Version: {conflict}"
    except Exception as exc:
        return "namesake", f"Audiodatei oder Referenz nicht prüfbar: {exc}"

    sim = _fp_similarity(path, old, seconds=max(lengths))
    if sim is None:
        return "namesake", "Fingerprint nicht überprüfbar"
    if sim < 0.7:
        return "namesake", f"Fingerprint weicht ab ({sim:.2f})"
    try:
        _stamp_tags(path, cand)
    except Exception as exc:
        return "namesake", f"Tags nicht bestätigt: {exc}"
    return "ready", ""


def _stamp_tags(path: str, cand: dict) -> None:
    """Save and read back the identity, including compilation album artist."""
    import mutagen
    from .scan import openable

    tags = {"artist": cand["artist"], "title": cand["title"],
            "albumartist": cand.get("albumartist") or cand["artist"],
            "album": cand.get("album") or cand["title"]}
    audio = mutagen.File(openable(path), easy=True)
    for field, value in tags.items():
        audio[field] = value
    audio.save()
    verified = mutagen.File(openable(path), easy=True)
    for field, value in tags.items():
        if verified.get(field) != [value]:
            raise ValueError(f"{field} nach dem Schreiben abweichend")


def _reconcile(lib, items):
    """Only the committed target can count as a replacement."""
    counts = dict.fromkeys(("replaced", "kept", "namesake", "staged",
                            "no_source", "gone", "kept_user"), 0)
    counts.update(dup_risk=[], staged_names=[])
    for c in items:
        status = (c.get("status") or "gone").replace("-", "_")
        if status == "replaced":
            current = lib.get_item(c["id"])
            if (not current or os.fsdecode(current.path) != c["replacement_path"]
                    or not os.path.isfile(c["replacement_path"])):
                status = "gone"
        elif status in ("downloaded", "ready"):
            status = "gone"
            if os.path.isfile(c.get("staged_path") or ""):
                status = "staged"
                counts["staged_names"].append(f"{c['artist']} - {c['title']}")
        counts[status] += 1
    return counts


def _results_line(batch_id: str, total: int, res: dict) -> str:
    parts = [f"{res.get('replaced', 0)} ersetzt",
             f"{res.get('kept', 0)} behalten (Quelle nicht besser)"]
    if res.get("namesake"):
        parts.append(f"{res['namesake']} in Quarantäne")
    if res.get("kept_user"):
        parts.append(f"{res['kept_user']} behalten (Nutzer)")
    parts.append(f"{res.get('no_source', 0)} ohne Quelle")
    if res.get("gone"):
        parts.append(f"{res['gone']} nicht mehr auffindbar")
    if res.get("staged"):
        parts.append(f"{res['staged']} noch im Staging")
    line = (f"✅ Batch {batch_id}: " + " · ".join(parts)
            + f" / {total} Tracks")
    if res.get("dup_risk"):
        line += (f"\n⚠️ prüfen ({len(res['dup_risk'])} Mehrfach-Kopien):\n"
                 + "\n".join(f"- {d}" for d in res["dup_risk"][:5]))
    return line


# ---------------------------------------------------------------------------
# State (state/upgrades.json) — atomar; schreibend ist nur der Bot-Worker
# (Jobs laufen seriell), HTTP-Handler liest nur.
# ---------------------------------------------------------------------------

def _file() -> str:
    return os.path.join(state_dir(), "upgrades.json")


def load() -> dict:
    try:
        with open(_file(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save(state: dict) -> None:
    d = state_dir()
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, _file())
        from .trash_journal import sync_dir
        sync_dir(d)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def reconcile_stale() -> list[str]:
    """Boot-Zeit-Reparatur für Batch-Zombies (Story 13.4): der Bot-Prozess
    ist die einzige Instanz, die Upgrade-Batches ausführt (Bot-Job,
    serieller Worker) — startet er, ist jedes `running` in
    state/upgrades.json ein Zombie, dessen Thread mit dem alten Prozess
    gestorben ist (Befund 14.12.: systemd-Stop-Timeout tötete den Bot
    während b011; der Batch hing endlos auf `running`, Retry-Ketten
    bekamen „running — nicht anstoßbar"). Flip auf `ingest-pending`:
    erneutes Anstoßen holt nur Import + Auswertung nach (kein
    Re-Download), der Pfad ist resümierbar. Gibt die reparierten
    Batch-IDs zurück."""
    st = load()
    healed: list[str] = []
    for batch in st.get("batches", []):
        if batch.get("status") == "running":
            batch["status"] = "ingest-pending"
            batch["zombie_healed_ts"] = time.time()
            healed.append(batch.get("id") or "?")
    if healed:
        save(st)
    return healed


def summary() -> dict:
    """Leichte Sicht für den 5-s-Snapshot (keine Kandidaten-Liste)."""
    st = load()
    cands = st.get("candidates", [])
    return {
        "scanned_ts": st.get("scanned_ts"),
        "threshold_kbps": st.get("threshold_kbps"),
        "batch_size": st.get("batch_size"),
        "total": len(cands),
        "kept": sum(1 for c in cands if c.get("decision") == "keep"),
        "batches": [
            {"id": b.get("id"), "n": b.get("n"), "status": b.get("status"),
             "results": b.get("results") or {}}
            for b in st.get("batches", [])
        ],
    }


def detail() -> dict:
    """Kompletter Zustand für GET /api/upgrades (on-demand im Tab)."""
    return load()


def cmd_cli() -> int:
    """`musik upgrades`: Scan + Report + Batch-Plan, Ausgabe auf stdout."""
    lines, failed = cmd_scan()
    for ln in lines:
        print(ln)
    return 1 if failed else 0
