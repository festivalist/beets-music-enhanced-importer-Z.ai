# -*- coding: utf-8 -*-
"""Smoke test for the 13.1 playback-aware scan deferral in musik/plex.py.

Run:  python manual_tests/smoke_plex_defer.py
No Plex server needed: requests/time are monkeypatched; state is isolated.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musik import plex as PX  # noqa: E402

CFG = {"url": "http://plex:32400", "token": "T", "section": "Musik",
       "playlists": True, "playlist_attempts": 1, "playlist_wait": 0,
       "scan_defer_max": 60.0, "scan_defer_poll": 5.0}

PX.plex_config = lambda: dict(CFG)
PX._resolve_section = lambda cfg: ("7", "Musik")


class FakeResp:
    def __init__(self, status_code=200, text=""):
        self.status_code = status_code
        self.text = text


SESSIONS_ACTIVE = '<MediaContainer size="2"><Track/><Track/></MediaContainer>'
SESSIONS_IDLE = '<MediaContainer size="0"></MediaContainer>'

state = {"sessions": SESSIONS_IDLE, "posts": 0, "clock": 0.0, "sleeps": []}
PX.requests.post = lambda url, **kw: (state.__setitem__("posts", state["posts"] + 1)
                                      or FakeResp(200))
PX.requests.get = lambda url, **kw: (
    FakeResp(200, state["sessions"]) if "/status/sessions" in url
    else FakeResp(200, '<MediaContainer><Directory id="7" type="artist"'
                      ' title="Musik"/></MediaContainer>'))
PX.time.sleep = lambda s: (state["sleeps"].append(s),
                           state.__setitem__("clock", state["clock"] + s))
PX.time.monotonic = lambda: state["clock"]

# 1. idle -> scans immediately, no sleeping
ok, note = PX.refresh_library()
assert ok and state["posts"] == 1 and not state["sleeps"], (ok, note)
print("1 ok:", note)

# 2. playback active -> defers until idle (2 poll rounds), then scans
state.update(posts=0, sleeps=[], sessions=SESSIONS_ACTIVE)


def busy_then_idle(url, **kw):
    if "/status/sessions" not in url:
        return FakeResp(200, "")
    # poll 1: busy, poll 2: busy, poll 3: idle
    n = len(state["sleeps"])
    return FakeResp(200, SESSIONS_ACTIVE if n < 2 else SESSIONS_IDLE)


PX.requests.get = lambda url, **kw: (
    busy_then_idle(url, **kw) if "/status/sessions" in url
    else FakeResp(200, '<MediaContainer><Directory id="7" type="artist"'
                      ' title="Musik"/></MediaContainer>'))
ok, note = PX.refresh_library()
assert ok and state["posts"] == 1, (ok, note)
assert state["sleeps"] == [5.0, 5.0], state["sleeps"]
print("2 ok:", note)

# 3. playback never stops -> skips the scan after scan_defer_max, no POST
state.update(posts=0, sleeps=[], clock=0.0)
PX.requests.get = lambda url, **kw: (
    FakeResp(200, state["sessions"]) if "/status/sessions" in url
    else FakeResp(200, '<MediaContainer><Directory id="7" type="artist"'
                      ' title="Musik"/></MediaContainer>'))
state["sessions"] = SESSIONS_ACTIVE
ok, note = PX.refresh_library()
assert ok and state["posts"] == 0, (ok, note)
assert "übersprungen" in note and "Playback" in note, note
# total waited must not exceed scan_defer_max (60): ceil(60/5)=12 polls
assert sum(state["sleeps"]) <= 60, sum(state["sleeps"])
print("3 ok:", note)

# 4. sessions endpoint fails -> fail-open (scan proceeds)
state.update(posts=0, sleeps=[])
PX.requests.get = lambda url, **kw: (
    FakeResp(500, "boom") if "/status/sessions" in url
    else FakeResp(200, '<MediaContainer><Directory id="7" type="artist"'
                      ' title="Musik"/></MediaContainer>'))
ok, note = PX.refresh_library()
assert ok and state["posts"] == 1, (ok, note)
print("4 ok:", note)

print("ALL PLEX DEFER SMOKE TESTS PASSED")
