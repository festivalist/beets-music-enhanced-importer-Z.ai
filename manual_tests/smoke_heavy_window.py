# -*- coding: utf-8 -*-
"""Smoke test for the 13.2 heavy-window gate (musik/upgrades.py).

Run:  python manual_tests/smoke_heavy_window.py
Pure logic: config + struct_time are patched; no network, no library.
"""

import os
import sys
import time as time_mod

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musik import upgrades as UP  # noqa: E402


def t(h, m):
    return time_mod.struct_time((2026, 12, 14, h, m, 0, 0, 348, 0))


CFG = {}
UP.musik_config = lambda: CFG

# no window configured -> always open (never blocks work)
assert UP.heavy_window_open() is True
assert UP.heavy_window_open(t(14, 0)) is True

# normal (non-wrapping) window 02:00-05:00
CFG["heavy_window"] = "02:00-05:00"
assert UP.heavy_window_open(t(2, 0)) is True
assert UP.heavy_window_open(t(4, 59)) is True
assert UP.heavy_window_open(t(5, 0)) is False
assert UP.heavy_window_open(t(14, 0)) is False
assert UP.heavy_window_open(t(1, 59)) is False

# wrapping window 22:00-08:00 (the default night window)
CFG["heavy_window"] = "22:00-08:00"
assert UP.heavy_window_open(t(22, 0)) is True
assert UP.heavy_window_open(t(3, 30)) is True
assert UP.heavy_window_open(t(7, 59)) is True
assert UP.heavy_window_open(t(8, 0)) is False
assert UP.heavy_window_open(t(21, 59)) is False

# malformed values -> fail-open (never block)
for bad in ("garbage", "25:00-08:00", "22:00", "-", "  "):
    CFG["heavy_window"] = bad
    assert UP.heavy_window_open(t(14, 0)) is True, bad
CFG["heavy_window"] = None
assert UP.heavy_window_open(t(14, 0)) is True

print("ALL HEAVY WINDOW SMOKE TESTS PASSED")
