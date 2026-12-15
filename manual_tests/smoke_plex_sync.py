# -*- coding: utf-8 -*-
"""Smoke test for Story 5.6: Plex learns about EVERY library change.

Before 5.6 only the ingest (and only when items were ADDED), asis and the
bot asked Plex to rescan. `musik import/retry/apply/review/dedupe`, pure
removals and a scan skipped during playback relied on Plex' own plan scan
(ToDo 14.3: up to 20 min, with a rarer plan scan up to a day). The skip
message promised "the next ingest run catches up" — but that run only
scanned when it imported something new.

Run:  python manual_tests/smoke_plex_sync.py
No network: requests are patched, the DB token is a variable, the clock
is fake, the state dir is a temp dir.

Wiring covered too: the CLI dispatch and every bot job run through
`plex.run_with_sync` (the Import-Monitor's review apply imports in the
bot process, no CLI involved), an ingest run that dies leaves the
pending scan, Ctrl+C paths and argparse exits behave.
"""

import contextlib
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp(prefix="smoke-plexsync-")
from musik import cli as C  # noqa: E402
from musik import playlists as PL  # noqa: E402
from musik import plex as P  # noqa: E402

CFG = {"url": "http://plex:32400", "token": "T", "section": "Musik",
       "scan_defer_max": 30.0, "scan_defer_poll": 10.0}
TOK = {"v": "t1"}            # the beets DB token
POSTS = []                   # DB token of every scan request
SESS = {"n": 0}              # active playback sessions
HTTP = {"status": 200}
CLOCK = {"t": 0.0}           # fake time: every sleep advances it
SLEEPS = []                  # playback-gap polling waits


class Resp:
    def __init__(self, status=200, text=""):
        self.status_code = status
        self.text = text


P.requests.get = lambda url, **kw: Resp(200, '<MediaContainer size="%d"/>' % SESS["n"])
P.requests.post = lambda url, **kw: (POSTS.append(TOK["v"]), Resp(HTTP["status"]))[1]
P.plex_config = lambda: CFG
P._resolve_section = lambda cfg: ("7", "Musik")
P.state_dir = lambda: tmp
PL.library_token = lambda: TOK["v"]
P.time.monotonic = lambda: CLOCK["t"]
P.time.sleep = lambda s: (SLEEPS.append(s), CLOCK.__setitem__("t", CLOCK["t"] + s))


def new_process():
    """The next musik invocation: no memory of earlier attempts."""
    P._LAST_ATTEMPT["token"] = P._NEVER
    SLEEPS.clear()
    CLOCK["t"] = 0.0


# 1) DB unchanged -> nothing is asked
new_process()
ok, note = P.sync_library("t1")
assert ok is False and note == "" and POSTS == [], (ok, note, POSTS)
print("1) DB unchanged -> no Plex request OK")

# 2) DB changed -> exactly one request; the hook stays silent afterwards
TOK["v"] = "t2"
ok, note = P.sync_library("t1")
assert ok and "angesto" in note and POSTS == ["t2"], (ok, note, POSTS)
ok, note = P.sync_library("t1")
assert ok is False and note == "" and POSTS == ["t2"], "one request per DB state"
print("2) DB changed -> one request, not two OK")

# 3) a command that refreshed itself (asis, bot) is not asked a second time
new_process()
TOK["v"] = "t3"
POSTS.clear()
ok, note = P.refresh_library()
assert ok and POSTS == ["t3"]
ok, note = P.sync_library("t2")
assert ok is False and POSTS == ["t3"], (ok, note, POSTS)
print("3) self-refreshing command: hook adds nothing OK")

# 4) token unknown before the command -> fail open (one request)
new_process()
TOK["v"] = "t4"
POSTS.clear()
ok, note = P.sync_library(None)
assert ok and POSTS == ["t4"], (ok, note, POSTS)
print("4) unknown token before -> request (fail open) OK")

# 5) playback active: a change made in THIS run waits for a gap (13.1),
#    gives up, and is remembered as pending. Catching it up later never
#    waits — an idle timer run must not sit on the ingest lock.
new_process()
TOK["v"] = "t5"
POSTS.clear()
SESS["n"] = 2
ok, note = P.sync_library("t4")
assert ok and "bersprungen" in note and POSTS == [] and SLEEPS == [10.0, 10.0, 10.0], (ok, note, SLEEPS)
assert P.has_pending_refresh(), "a skipped scan must be remembered"
ok, note = P.sync_library("t4")            # the CLI hook after such an ingest
assert ok is False and POSTS == [] and SLEEPS == [10.0, 10.0, 10.0], "no second wait per process"
new_process()                              # next timer run, still nothing new
ok, note = P.sync_library("t5")
assert ok and "bersprungen" in note and POSTS == [] and SLEEPS == [], \
    "pending + playback -> look once, never wait"
assert P.has_pending_refresh(), "still pending while someone is listening"
SESS["n"] = 0                              # playback over
new_process()
ok, note = P.sync_library("t5")
assert ok and POSTS == ["t5"] and not P.has_pending_refresh(), (ok, note, POSTS)
ok, note = P.sync_library("t5")
assert ok is False and note == "" and POSTS == ["t5"]
print("5) playback skip -> pending -> caught up later without waiting OK")

# 6) request fails -> pending, one attempt per process, retried next run
new_process()
TOK["v"] = "t6"
POSTS.clear()
HTTP["status"] = 500
ok, note = P.refresh_library()
assert ok is False and "HTTP 500" in note and P.has_pending_refresh(), (ok, note)
ok, note = P.sync_library("t5")
assert ok is False and POSTS == ["t6"], (ok, note, POSTS)
HTTP["status"] = 200
new_process()
ok, note = P.sync_library("t6")
assert ok and POSTS == ["t6", "t6"] and not P.has_pending_refresh(), (ok, note, POSTS)
print("6) failed request -> pending -> retried next run OK")

# 7) Plex not configured -> silent, nothing written
new_process()
TOK["v"] = "t7"
POSTS.clear()
P.plex_config = lambda: None
ok, note = P.sync_library("t6")
assert ok is False and note == "" and POSTS == [] and not P.has_pending_refresh(), (ok, note)
assert P.defer_sync("t6") is False
P.plex_config = lambda: CFG
print("7) Plex not configured -> silent OK")

# 8) a command that dies after changing the DB: remembered, not requested
P._clear_pending()
assert P.defer_sync("t7") is False and not P.has_pending_refresh(), "nothing changed"
TOK["v"] = "t8"
assert P.defer_sync("t7") is True and P.has_pending_refresh() and POSTS == []
# ...unless this process already tried a scan for that same DB state (a
# failed ingest whose end-of-run hook ran): its own note stays as it is
new_process()
TOK["v"] = "t8b"
SESS["n"] = 1                                   # the attempt is skipped
P.refresh_library(max_wait=0)
SESS["n"] = 0
marker = open(P._pending_file(), encoding="utf-8").read()
assert P.defer_sync("t8") is False, "already attempted for this DB state"
assert open(P._pending_file(), encoding="utf-8").read() == marker, "note overwritten"
P._clear_pending()
print("8) crashed command after a DB change -> pending, no request OK")

# 9) CLI wiring: mutating commands run through the hook (token taken BEFORE
#    the command, its exit code kept, a crash leaves the pending scan);
#    read-only ones never touch it
RUNS = []


def fake_run(argv):
    RUNS.append((list(argv), TOK["v"]))
    if argv and argv[0] == "import":      # a real import changes the DB
        TOK["v"] += "+db"
    return 5


C._run = fake_run
new_process()
TOK["v"] = "t9"
POSTS.clear()
P._clear_pending()
assert C.main(["import", "--limit", "3"]) == 5
assert RUNS == [(["import", "--limit", "3"], "t9")], RUNS
assert POSTS == ["t9+db"], POSTS
POSTS.clear()
TOK["v"] = "t10"
assert C.main(["stats"]) == 5 and POSTS == [] and RUNS[-1][0] == ["stats"]
assert C.main(["doctor", "--quick"]) == 5 and POSTS == [], "ran, DB unchanged -> no scan"


def dying_run(argv):
    TOK["v"] += "+crash"                  # changed something, then died
    raise KeyboardInterrupt


C._run = dying_run
try:
    C.main(["review"])
    raise AssertionError("the command's exception must propagate")
except KeyboardInterrupt:
    pass
assert POSTS == [] and P.has_pending_refresh(), "crash -> pending, no request on the way out"
P._clear_pending()

# 9b) Ctrl+C inside the command (exit code 130): the scan is asked for at
#     once — nobody is left to wait for a playback gap
def interrupted_run(argv):
    TOK["v"] += "+db"
    return 130


C._run = interrupted_run
new_process()
POSTS.clear()
SESS["n"] = 1
assert C.main(["import"]) == 130
assert POSTS == [] and SLEEPS == [], (POSTS, SLEEPS)
assert P.has_pending_refresh(), "skipped at once, but remembered"
P._clear_pending()


# 9c) a wait is announced — and Ctrl+C during it leaves the pending scan
def wait_then_interrupt(seconds):
    raise KeyboardInterrupt


C._run = fake_run
new_process()
TOK["v"] = "t9c"
POSTS.clear()
SESS["n"] = 1
P.time.sleep = wait_then_interrupt
said = io.StringIO()
try:
    with contextlib.redirect_stdout(said):
        C.main(["import"])
    raise AssertionError("Ctrl+C must propagate")
except KeyboardInterrupt:
    pass
P.time.sleep = lambda s: (SLEEPS.append(s), CLOCK.__setitem__("t", CLOCK["t"] + s))
assert "warte bis zu 30 s" in said.getvalue(), said.getvalue()
assert POSTS == [] and P.has_pending_refresh(), "aborted wait -> pending"
SESS["n"] = 0
P._clear_pending()


# 9d) argparse exits (--help, usage error): nothing ran, nothing recorded
def usage_error(argv):
    raise SystemExit(2)


C._run = usage_error
new_process()
TOK["v"] = None                          # token unknown: fail-open would bite
try:
    C.main(["import", "--no-such-flag"])
    raise AssertionError("SystemExit must propagate")
except SystemExit as e:
    assert e.code == 2
assert not P.has_pending_refresh(), "a command that never ran leaves no marker"
TOK["v"] = "t9d"


# 9e) the hook itself failing never touches the result
def broken_sync(before, wait=True):
    raise RuntimeError("config on fire")


real_sync = P.sync_library
P.sync_library = broken_sync
C._run = fake_run
new_process()
TOK["v"] = "t11"
rc = C.main(["import"])                  # DB changed, the hook itself fails
assert rc == 5, "a finished command keeps its exit code"
P.sync_library = real_sync
for cmd in ("import", "retry", "apply", "review", "dedupe", "cleanup", "asis", "ingest",
            "fetch", "report", "doctor", "trash"):
    assert cmd in C._MUTATING, cmd
for cmd in ("scan", "stats", "guard", "snapshot", "plex", "bot", "upgrades", "setup",
            "similar", "releases", "retag"):
    assert cmd not in C._MUTATING, cmd
print("9) CLI: hook on mutating commands only, exit code kept, crash -> pending OK")

# 10) bot wiring: every job ends in the same hook — the Import-Monitor's
#     review apply imports right here in this process, no CLI involved
from musik import bot as B  # noqa: E402

JOBS = []


def review_apply(job, send):
    JOBS.append(job["id"])
    TOK["v"] += "+db"                    # apply_decisions_rows imported


def dying_job(job, send):
    TOK["v"] += "+crash"
    raise RuntimeError("beets died")


B._defer_to_heavy_window = lambda job, app, loop: False
B._execute_job = review_apply
new_process()
TOK["v"] = "t12"
POSTS.clear()
P._clear_pending()
B._run_job({"id": "j1", "kind": "review", "chat_id": 0}, None, None)
assert JOBS == ["j1"] and POSTS == ["t12+db"], (JOBS, POSTS)
# one job is one command: what an earlier job tried does not keep the
# next one from catching up a pending scan
P._set_pending("Plex-Scan übersprungen: 1 aktive Playback-Session(s)")
P._LAST_ATTEMPT["token"] = TOK["v"]      # the earlier job already tried
B._execute_job = lambda job, send: JOBS.append(job["id"])
B._run_job({"id": "j2", "kind": "ingest", "chat_id": 0}, None, None)
assert JOBS[-1] == "j2" and POSTS == ["t12+db", "t12+db"], (JOBS, POSTS)
assert not P.has_pending_refresh(), "caught up"
B._execute_job = dying_job
try:
    B._run_job({"id": "j3", "kind": "review", "chat_id": 0}, None, None)
    raise AssertionError("the job's exception must propagate")
except RuntimeError:
    pass
assert P.has_pending_refresh() and len(POSTS) == 2, "crash -> pending, no request"
P._clear_pending()
print("10) bot: every job ends in the hook, one job = one command OK")

# 11) an ingest run that dies after a DB change leaves the pending scan,
#     whoever called it (timer, CLI, bot, upgrade batch)
from musik import ingest as ING  # noqa: E402

real_ingest_run = ING._ingest_run


def dying_ingest(root, tok_before):
    TOK["v"] += "+db"
    raise OSError("disk gone")


ING._ingest_run = dying_ingest
new_process()
TOK["v"] = "t13"
POSTS.clear()
P._clear_pending()
try:
    ING.cmd_ingest()
    raise AssertionError("the ingest's exception must propagate")
except OSError:
    pass
assert P.has_pending_refresh() and POSTS == [], (POSTS,)
P._clear_pending()
ING._ingest_run = lambda root, tok_before: 0
ING.cmd_ingest()
assert not P.has_pending_refresh() and POSTS == [], "nothing changed -> no marker"
ING._ingest_run = real_ingest_run
print("11) ingest: dying after a DB change -> pending, no request OK")

print("ALL PLEX SYNC SMOKE TESTS PASSED")
