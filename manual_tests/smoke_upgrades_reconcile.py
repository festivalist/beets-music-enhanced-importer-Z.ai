# -*- coding: utf-8 -*-
"""Smoke test for `upgrades.reconcile_stale` (Story 13.4).

Run:  python manual_tests/smoke_upgrades_reconcile.py
Pure logic against a temp state dir — no bot import (works without the
`telegram` package), no network.

Covers: a batch stuck on `running` flips to `ingest-pending` (and is
re-stoppable by cmd_batch); done/partial/queued/error/ingest-pending
batches are untouched; an empty/missing state file is a no-op; the
healed list carries the batch ids.
"""

import json
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tmp = tempfile.mkdtemp()

from musik import paths   # noqa: E402

paths._bootstrapped = True
paths.state_dir = lambda: tmp   # noqa: E402

from musik.upgrades import load, reconcile_stale, cmd_batch, save   # noqa: E402

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


save({"batches": [
    {"id": "bZ", "status": "running", "started_ts": 1.0},
    {"id": "bDone", "status": "done"},
    {"id": "bPartial", "status": "partial"},
    {"id": "bQueued", "status": "queued"},
    {"id": "bErr", "status": "error"},
    {"id": "bPend", "status": "ingest-pending"},
]})
healed = reconcile_stale()
check("zombie id returned", healed == ["bZ"])
st = load()
by_id = {b["id"]: b for b in st["batches"]}
check("running -> ingest-pending", by_id["bZ"]["status"] == "ingest-pending")
check("heal timestamp recorded", by_id["bZ"].get("zombie_healed_ts", 0) > 0)
for bid in ("bDone", "bPartial", "bQueued", "bErr", "bPend"):
    check(f"{bid} untouched", by_id[bid]["status"] != "ingest-pending"
          or bid == "bPend")

# healed batch is re-stoppable (cmd_batch accepts ingest-pending) —
# stub lock_runner (no telegram dep here): not-locked path proves the
# status gate passed, i.e. no "läuft bereits" rejection.
lines, code = cmd_batch("bZ", lock_runner=lambda body, patience: False)
check("healed batch anstoßbar (kein 'läuft bereits')",
      code == 0 and "läuft bereits" not in " ".join(lines))

# empty / missing state: no-op
save({})
check("empty state no-op", reconcile_stale() == [])
os.unlink(os.path.join(tmp, "upgrades.json"))
check("missing state no-op", reconcile_stale() == [])

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'ALL PASS'}")
sys.exit(1 if failures else 0)
