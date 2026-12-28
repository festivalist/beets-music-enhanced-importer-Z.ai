# -*- coding: utf-8 -*-
"""Smoke test for Story 2.7: fetch playlist recovery + real names.

Run:  python manual_tests/smoke_playlist_recovery.py
Netzfrei (Story 6.6 suite): Spotify-oEmbed and Plex are mocked; the live
oEmbed probe was done during the story (37i9dQZF1DXcBWIGoYBM5M ->
"Today's Top Hits"). Matrix per ToDo 2.7: Spotify/YT link (names),
Interrupt+Recovery (bounce + ingest plans + resume), renaming idempotent
(re-upload replaces via stable m3u path).
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp(prefix="smoke-plrec-")
st_dir = os.path.join(tmp, "state")
os.makedirs(st_dir)

from musik import paths as paths_mod  # noqa: E402

_real_musik_config = paths_mod.musik_config


def fake_cfg():
    cfg = dict(_real_musik_config())
    cfg["state_dir"] = st_dir
    return cfg


paths_mod.musik_config = fake_cfg

import musik.bot as B  # noqa: E402
import musik.fetch as F  # noqa: E402
import musik.jobs as J  # noqa: E402
import musik.playlists as P  # noqa: E402

incoming = os.path.join(tmp, "incoming")
os.makedirs(incoming)


def fake_incoming():
    return incoming


paths_mod.incoming_dir = fake_incoming
F.incoming_dir = fake_incoming

# ---------------------------------------------------------------- 1) marker
job_dir = os.path.join(incoming, "fetch-20261118-120000-spotify-37i9dQZF1")
os.makedirs(job_dir)
F.write_context(job_dir, "spotify",
                "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
ctx = F.read_context(job_dir)
assert ctx["kind"] == "spotify" and "37i9dQZF1DXcBWIGoYBM5M" in ctx["query"]
for name in ("A - Eins.m4a", "B - Zwei.m4a"):
    with open(os.path.join(job_dir, name), "w") as fh:
        fh.write("x")
fj = F.job_from_dir(job_dir)
assert fj.kind == "spotify" and fj.query == ctx["query"], (fj.kind, fj.query)
assert fj.job_id == os.path.basename(job_dir)
assert [os.path.basename(f) for f in fj.files] == ["A - Eins.m4a", "B - Zwei.m4a"]
print("1) context marker + job_from_dir OK")

# pre-marker folder: kind from dir name, query unrecoverable
old_dir = os.path.join(incoming, "fetch-20261117-090000-youtube-PLxyz")
os.makedirs(old_dir)
with open(os.path.join(old_dir, "C - Drei.m4a"), "w") as fh:
    fh.write("x")
fj_old = F.job_from_dir(old_dir)
assert fj_old.kind == "youtube" and fj_old.query == "", (fj_old.kind, fj_old.query)
print("   pre-marker fallback (kind from dir name) OK")

# ------------------------------------------------- 2) prepare: gates+names
oembed_calls = []


def fake_oembed(url):
    oembed_calls.append(url)
    return "Klare Kante"


P._spotify_oembed_name = fake_oembed

# sidecar wins, oEmbed not consulted; sidecar evidence also works without
# a query (pre-marker resume)
with open(os.path.join(old_dir, "Meine Liste.m3u8"), "w", encoding="utf-8") as fh:
    fh.write("#EXTM3U\n#EXTINF:200,C - Drei\nC - Drei.m4a\n")
specs = P.prepare(fj_old)
assert specs and specs[0]["name"] == "Meine Liste", specs
assert oembed_calls == [], oembed_calls
print("2a) sidecar evidence without query (pre-marker resume) OK")

# album link, no sidecar -> no playlist
alb_dir = os.path.join(incoming, "fetch-20261118-130000-spotify-AlbumX")
os.makedirs(alb_dir)
with open(os.path.join(alb_dir, "A - Track.m4a"), "w") as fh:
    fh.write("x")
fj_alb = F.job_from_dir(alb_dir)
F.write_context(alb_dir, "spotify", "https://open.spotify.com/album/abc123")
fj_alb.query = "https://open.spotify.com/album/abc123"
assert P.prepare(fj_alb) is None
print("2b) album link spawns no playlist OK")

# spotify playlist without sidecar: real name via oEmbed, mtime order
pl_dir = os.path.join(incoming, "fetch-20261118-140000-spotify-37i9dQZF1YYY")
os.makedirs(pl_dir)
files = []
for nm, age in (("b - Zwei.m4a", 300), ("a - Eins.m4a", 200)):
    p = os.path.join(pl_dir, nm)
    with open(p, "w") as fh:
        fh.write("x")
    os.utime(p, (age, age))
    files.append(p)


class SpotifyJob:
    job_id = os.path.basename(pl_dir)
    job_dir = pl_dir
    query = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
    kind = "spotify"
    files = files


F.write_context(pl_dir, "spotify", SpotifyJob.query)


specs = P.prepare(SpotifyJob)
assert specs and specs[0]["name"] == "Klare Kante", specs
assert [e["file"] for e in specs[0]["entries"]] == ["a - Eins.m4a", "b - Zwei.m4a"]
assert oembed_calls == [SpotifyJob.query]
print("2c) spotify fallback name via oEmbed + mtime order OK")

# ------------------------------------------------ 3) m3u path is stable
P.m3u_dir = lambda: os.path.join(tmp, "m3u")
os.makedirs(os.path.join(tmp, "m3u"), exist_ok=True)
P._lib = lambda: None
lib_items = [
    {"id": 1, "path": os.path.join(tmp, "lib", "01 Eins.m4a"),
     "title": "Eins", "artist": "A", "albumartist": "A"},
    {"id": 2, "path": os.path.join(tmp, "lib", "02 Zwei.m4a"),
     "title": "Zwei", "artist": "B", "albumartist": "B"},
    # stale row with a dead staging path (KK-GOTCHA): must never match
    {"id": 3, "path": os.path.join(incoming, "fetch-x", "Eins.m4a"),
     "title": "Eins", "artist": "A", "albumartist": "A"},
]
for it in lib_items:
    if os.path.isfile(it["path"]):
        continue
    if "fetch-x" not in it["path"]:
        os.makedirs(os.path.dirname(it["path"]), exist_ok=True)
        with open(it["path"], "w") as fh:
            fh.write("x")
P._library_items = lambda: lib_items
stale = [it for it in P._items_since(None) if "fetch-x" in it["path"]]
assert stale == [], stale
print("3a) stale rows with dead paths filtered OK")


class BuildJob:
    job_id = SpotifyJob.job_id
    job_dir = pl_dir
    query = SpotifyJob.query


entries = [{"file": "a - Eins.m4a", "artist": "A", "title": "Eins"},
           {"file": "b - Zwei.m4a", "artist": "B", "title": "Zwei"}]
states = P.build(BuildJob(), [{"name": "Klare Kante", "entries": entries}],
                 ids_before=set())
m3u_v1 = states[0]["m3u"]
assert os.path.isfile(m3u_v1)

# same job re-built under a DIFFERENT (renamed) spec: same m3u file, so a
# Plex re-upload REPLACES instead of spawning a second playlist
states = P.build(BuildJob(), [{"name": "Klare Kante (2026)", "entries": entries}],
                 ids_before=set())
assert states[0]["m3u"] == m3u_v1, (states[0]["m3u"], m3u_v1)
print("3b) rename keeps the m3u path stable OK")

# --------------------------------------- 4) upload rename of spotify-<id>
plex_calls = []


def fake_upload(m3u, title=None):
    plex_calls.append(title)
    return True, f"Plex-Playlist „{title}“: 2 Track(s) verfügbar"


import musik.plex as plex_mod  # noqa: E402

plex_mod.upload_playlist = fake_upload

legacy = {
    "job_id": "fetch-20261101-100000-spotify-2mLkxxxxxx",
    "job_dir": os.path.join(incoming, "fetch-20261101-100000-spotify-2mLkxxxxxx"),
    "state_file": "fetch-20261101-100000-spotify-2mLkxxxxxx",
    "name": "spotify-2mLkxxxxxx",
    "query": "https://open.spotify.com/playlist/2mLkxxxxxx",
    "tracks": [{"file": "a - Eins.m4a", "artist": "A", "title": "Eins",
                "dest": lib_items[0]["path"]}],
    "m3u": m3u_v1,
}
P._save_state(legacy)
msgs = P.upload([legacy])
assert any("umbenannt" in m for m in msgs), msgs
assert legacy["name"] == "Klare Kante"
assert legacy["m3u"] == m3u_v1  # same file -> Plex replaces
assert plex_calls == ["Klare Kante"], plex_calls
stored = P._load_state(legacy["state_file"])
assert stored["name"] == "Klare Kante"
print("4) legacy spotify-<id> renamed once, upload replaces OK")

# second upload: renamed already -> no second oEmbed call (idempotent)
oembed_calls.clear()
msgs = P.upload([legacy])
assert oembed_calls == [], oembed_calls
print("   rename idempotent across repeat uploads OK")

# ------------------------------------------------------------ 5) by job id
assert [pl["job_id"] for pl in P.state_for_job(legacy["job_id"])] == \
    [legacy["job_id"]]
multi = dict(legacy, job_id=f"{legacy['job_id']}--Extra", state_file="extra-x",
             name="Extra")
P._save_state(multi)
assert len(P.state_for_job(legacy["job_id"])) == 2
assert P.state_for_job("fetch-does-not-exist") == []
print("5) state_for_job (exact + multi-sidecar variants) OK")

# ------------------------------------- 6) recover_interrupted: the bounce
def seed(jobs):
    with open(os.path.join(st_dir, "bot-jobs.json"), "w", encoding="utf-8") as fh:
        json.dump(jobs, fh, ensure_ascii=False)


def base_job(jid, status="running", **extra):
    d = {"id": jid, "text": "https://open.spotify.com/playlist/xyz",
         "chat_id": 1, "status": status, "created": 1000.0,
         "started": 1001.0, "finished": None, "summary": ""}
    d.update(extra)
    return d


live_staging = os.path.join(incoming, "fetch-20261118-150000-spotify-live")
os.makedirs(live_staging)
gone_staging = os.path.join(incoming, "fetch-20261118-160000-spotify-gone")
pending_pl = {"job_id": os.path.basename(gone_staging), "name": "Klare Kante",
              "tracks": [{"file": "a", "title": "Eins", "dest": lib_items[0]["path"]}]}
uploaded_pl = dict(pending_pl, job_id="uploaded-job")
uploaded_pl["plex"] = {"uploaded": 123.0, "message": "ok"}
pending_pl.update(m3u=m3u_v1, plex_pending=True, plex={"uploaded": 122.0})
P._save_state(pending_pl)
P._save_state(uploaded_pl)

P.state_for_job_orig = P.state_for_job


def fake_state_for_job(job_id):
    if job_id == os.path.basename(gone_staging):
        return [pending_pl]
    if job_id == "uploaded-job":
        return [uploaded_pl]
    return P.state_for_job_orig(job_id)


P.state_for_job = fake_state_for_job

seed([
    base_job("live", staging_dir=live_staging),
    base_job("pending", staging_dir=gone_staging),
    base_job("uploaded", staging_dir=os.path.join(incoming, "fetch-nope")),
    base_job("album", kind="album", staging_dir=live_staging),
    base_job("lost"),
    base_job("q1", status="queued"),
    base_job("done", status="done", text="old"),
])
killed, requeued = J.recover_interrupted()
assert [j["id"] for j in killed] == ["uploaded", "album", "lost"], killed
assert [j["id"] for j in requeued] == ["live", "pending", "q1"], requeued
stored = {j["id"]: j for j in J.load_jobs()}
for jid in ("live", "pending"):
    assert stored[jid]["status"] == "queued" and stored[jid]["resume"] is True
    assert "ohne erneuten Download" in stored[jid]["summary"]
for jid in ("uploaded", "album", "lost"):
    assert stored[jid]["status"] == "error"
    assert "Link erneut schicken" in stored[jid]["summary"]
assert stored["done"]["status"] == "done"
print("6) recover_interrupted: bounce (staging/pending playlist), kill (lost/managed) OK")

P.state_for_job = P.state_for_job_orig

# ------------------------------------- 7) resume execution (decision paths)
# the interrupted job's staging holds files + its context marker
F.write_context(live_staging, "spotify",
                "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
with open(os.path.join(live_staging, "A - Eins.m4a"), "w") as fh:
    fh.write("x")
seed([base_job("live", status="queued", resume=True,
               staging_dir=live_staging),
      base_job("pending", status="queued", resume=True,
               staging_dir=gone_staging),
      base_job("lost", status="queued", resume=True,
               staging_dir=os.path.join(incoming, "fetch-lost-lost"))])

run_fetch_calls = []
real_run_fetch = F.run_fetch


def fake_run_fetch(inputs, resume_dir=None, **kw):
    run_fetch_calls.append((list(inputs), resume_dir))
    fj = F.FetchJob(job_id=os.path.basename(resume_dir), kind="spotify",
                    tool="spotdl", query=inputs[0], job_dir=resume_dir,
                    log_path=os.path.join(tmp, "fake.log"))
    fj.files, fj.returncode, fj.added = ["track"], 0, 1
    fj.outcomes = [("auto", "A - Eins")]
    fj.files = ["Eins.m4a"]
    fj.returncode = 0
    return [fj]


F.run_fetch = fake_run_fetch


def fake_import(fjob):
    fjob.added = 1
    fjob.playlists = [{"matched": 1, "name": "Test", "tracks": [{"dest": "a"}]}]
    return []


F._import_job = fake_import

sent: list[str] = []
B.plex_mod.refresh_library = lambda: (True, "Plex aktualisiert")
msgs = B._deliver_fetch(fake_run_fetch(["q"], resume_dir=live_staging), sent.append)
assert msgs.applied == 1 and msgs.messages[0].startswith("q"), msgs
from unittest.mock import patch

failed_job = F.FetchJob("empty", "youtube", "somedl",
                        "https://youtube.com/playlist?list=PLx", live_staging, "",
                        timed_out=True, returncode=-9)
with patch.object(P, "prepare", return_value=[{}]), \
        patch.object(P, "build", return_value=[{"matched": 1, "name": "Bestand",
                                               "tracks": [{"dest": "a"}]}]), \
        patch.object(P, "upload", return_value=["geliefert"]) as upload, \
        patch.object(J, "update_job") as update, patch.object(F, "_import_job") as imp:
    B._finish_fetch({"id": "empty"}, sent.append, [failed_job])
    assert update.call_args.kwargs["status"] == "error"
    assert "Zeitlimit" in sent[-1] and "geliefert" in sent[-1]
    imp.assert_not_called()
    upload.assert_called_once()
print("7a) _deliver_fetch shared path OK")

# resume with staging: continues download IN PLACE (no new job dir)
B._execute_fetch_resume(stored["live"], sent.append)
call = run_fetch_calls[-1]
assert call[1] == live_staging, call          # same dir, no re-request
assert "37i9dQZF1DXcBWIGoYBM5M" in call[0][0]  # marker query
stored = {j["id"]: j for j in J.load_jobs()}
assert stored["live"]["status"] == "done", stored["live"]
assert any("nicht erneut heruntergeladen" in m for m in sent)
print("7b) resume with staging: run_fetch(resume_dir=staging) OK")

# resume without staging but pending playlist state: upload only
B.plex_mod.upload_playlist = fake_upload
B.playlists_mod.state_for_job = fake_state_for_job
B._execute_fetch_resume(stored["pending"], sent.append)
stored = {j["id"]: j for j in J.load_jobs()}
assert stored["pending"]["status"] == "done", stored["pending"]
assert "2 Track(s) verfügbar" in sent[-1] and not pending_pl["plex_pending"]
B.plex_mod.upload_playlist = lambda *a, **kw: (False, "1/2 Tracks übernommen")
B._execute_fetch_resume(stored["pending"], sent.append)
assert "1/2" in sent[-1] and "nachgeholt" not in sent[-1]
assert pending_pl["plex_pending"]
assert J.get_job("pending")["status"] == "partial"
B.plex_mod.upload_playlist = fake_upload
print("7c) resume without staging: playlist upload only OK")

# resume with nothing left: honest error
B._execute_fetch_resume(stored["lost"], sent.append)
stored = {j["id"]: j for j in J.load_jobs()}
assert stored["lost"]["status"] == "error"
assert any("erneut schicken" in m for m in sent)
print("7d) resume with nothing left: honest error OK")

B.playlists_mod.state_for_job = P.state_for_job_orig

# --------------------------------------- 8) ingest plans for fetch dirs
import musik.ingest as ing  # noqa: E402

ing._mg_playlist_plans = lambda root: []
plans = ing._fetch_playlist_plans(incoming)
by_id = {p["job"].job_id: p for p in plans}
assert os.path.basename(job_dir) in by_id, sorted(by_id)
plan = by_id[os.path.basename(job_dir)]
assert plan["specs"][0]["entries"], plan
assert os.path.basename(pl_dir) in by_id     # spotify fallback with oEmbed
assert os.path.basename(alb_dir) not in by_id  # album link: no plan
print("8) ingest collects fetch playlist plans (albums excluded) OK")

# run_fetch refuses resume with multiple inputs — the REAL run_fetch, with
# the toolchain reported present: its tools check comes before the guard,
# and CI has no ffmpeg (the suite's only red smoke left on 15.12.2026)
saved_tools = F.tool_versions
F.tool_versions = lambda: {"spotdl": "x", "somedl": "x", "ffmpeg": "x"}
try:
    real_run_fetch(["https://open.spotify.com/playlist/x",
                    "https://youtu.be/x"], resume_dir=job_dir)
    raise SystemExit("resume with 2 inputs must fail")
except ValueError:
    print("9) resume_dir+multi-input guard OK")
finally:
    F.tool_versions = saved_tools

# --------------------------------------- 10) repath (Story 2.8b)
lib_dir2 = os.path.join(tmp, "lib2")
os.makedirs(lib_dir2, exist_ok=True)
live_path = os.path.join(lib_dir2, "01 Eins (Upgrade).m4a")
with open(live_path, "w") as fh:
    fh.write("x")
still_there = os.path.join(lib_dir2, "03 Bleibt.m4a")
with open(still_there, "w") as fh:
    fh.write("x")

rp_dir = os.path.join(tmp, "m3u")
rp_m3u = os.path.join(rp_dir, "Upgrade Liste.m3u")
rp_state = {
    "job_id": "fetch-upgrade-job",
    "name": "Upgrade Liste",
    "state_file": "fetch-upgrade-job",
    "tracks": [
        {"file": "a.m4a", "artist": "A", "title": "Eins",
         "dest": os.path.join(lib_dir2, "01 Eins ALT.m4a")},   # dead: replaced
        {"file": "b.m4a", "artist": "B", "title": "Zwei",
         "dest": os.path.join(lib_dir2, "02 Zwei ALT.m4a")},   # dead: no copy
        {"file": "c.m4a", "artist": "C", "title": "Bleibt",
         "dest": still_there},                                  # healthy
    ],
    "m3u": rp_m3u,
}
P._save_state(rp_state)

rep_items = [
    {"id": 11, "path": live_path, "title": "Eins", "artist": "A",
     "albumartist": "A"},
    {"id": 13, "path": still_there, "title": "Bleibt", "artist": "C",
     "albumartist": "C"},
]
P._library_items = lambda: rep_items
touched = P.repath()
rp = [pl for pl in touched if pl.get("name") == "Upgrade Liste"]
assert len(rp) == 1, touched
tr = rp[0]["tracks"]
assert tr[0]["dest"] == live_path, tr[0]          # re-matched to the upgrade
assert tr[1].get("dest") is None, tr[1]           # no surviving copy
assert tr[2]["dest"] == still_there, tr[2]        # healthy untouched
assert os.path.isfile(rp_m3u)
content = open(rp_m3u, encoding="utf-8").read()
assert "01 Eins (Upgrade).m4a" in content
assert "02 Zwei ALT" not in content and "Bleibt" in content
assert P._load_state("fetch-upgrade-job")["tracks"][0]["dest"] == live_path
print("10) repath: dead dests re-resolved, healthy untouched, m3u stable OK")

# once every dest is healthy again, a second pass touches nothing
touched2 = P.repath()
assert touched2 == [], touched2
print("   repath leaves healthy states alone OK")

# ------------------------------ 11) watchlist plans (Story 2.9a)
import musik.musicgrabber as MG  # noqa: E402

MG.available = lambda: True
_MG_API = {
    "GET /api/watched-playlists": {"playlists": [
        {"id": "aaa", "name": "Techno Beats Mix", "enabled": 1,
         "use_playlists_dir": 0},
        {"id": "bbb", "name": "KK", "enabled": 1,
         "use_playlists_dir": 1},          # dir=1: watchlist spec still wins
        {"id": "ccc", "name": "Aus", "enabled": 0,
         "use_playlists_dir": 0},          # disabled -> skipped
    ]},
    "GET /api/watched-playlists/aaa/tracks": {"tracks": [
        {"artist": "Maddix", "title": "Rave Therapy"},
        {"artist": "Creeds", "title": "Push Up"},
        {"artist": "", "title": ""},       # skipped: no title
    ]},
    "GET /api/watched-playlists/bbb/tracks": {"tracks": [
        {"artist": "Kettcar", "title": "Landungsbrücken"},
    ]},
}


def fake_api(method, path, json_body=None, timeout=None):
    return _MG_API[f"{method} {path}"]


MG._api = fake_api
P.library_token = lambda: "t1"       # 14.5: the gate asks the DB-file token
wplans = ing._watchlist_playlist_plans(incoming)
assert [p["job"].job_id for p in wplans] == \
    ["mg-Techno Beats Mix", "mg-KK"], wplans
plan = wplans[0]
assert plan["specs"][0]["name"] == "Techno Beats Mix"
assert [e["title"] for e in plan["specs"][0]["entries"]] == \
    ["Rave Therapy", "Push Up"]          # API order preserved
print("11) watchlist plans from MG API (all enabled, disabled skipped) OK")

# steady state (state complete + fully matched) is not planned again
P._save_state({"job_id": "mg-KK", "name": "KK",
               "mapping_version": P.MAPPING_VERSION,
               "state_file": "mg-KK",
               "tracks": [{"file": "Kettcar - Landungsbrücken",
                           "artist": "Kettcar", "title": "Landungsbrücken",
                           "dest": live_path}]})
wplans = ing._watchlist_playlist_plans(incoming)
assert [p["job"].job_id for p in wplans] == ["mg-Techno Beats Mix"], wplans
print("    steady-state watchlist skipped OK")

# heal gate: state incomplete (fewer tracks than API) -> planned again
P._save_state({"job_id": "mg-Techno Beats Mix", "name": "Techno Beats Mix",
               "state_file": "mg-Techno Beats Mix",
               "tracks": [{"file": "Maddix - Rave Therapy",
                           "artist": "Maddix", "title": "Rave Therapy",
                           "dest": live_path}]})
wplans = ing._watchlist_playlist_plans(incoming)
assert [p["job"].job_id for p in wplans] == \
    ["mg-Techno Beats Mix"], wplans      # KK stays steady-state-skipped
assert len(wplans[0]["specs"][0]["entries"]) == 2   # full API order again
print("    incomplete/heal state replanned OK")

# unreachable MG -> no plans, no crash
MG.available = lambda: False
assert ing._watchlist_playlist_plans(incoming) == []
MG.available = lambda: True


def bad_api(method, path, json_body=None, timeout=None):
    raise MG.MGUnavailable("down")


MG._api = bad_api
assert ing._watchlist_playlist_plans(incoming) == []
print("    unavailable/failing MG degrades to [] OK")

print("ALL SMOKE TESTS PASSED")
