# -*- coding: utf-8 -*-
"""Smoke test for the per-row review-apply API (Story 9.5, Import-Monitor).

Run:  python manual_tests/smoke_review_apply_rows.py
Exercises review.apply_decisions_rows with a fully mocked engine/beets
layer against a seeded temp state: accept/accept2 force the right
candidate ids, ignore flips status, unknown units/decisions and
non-reviewable statuses are skipped with messages, singleton-override
guard, and the CSV/report writers run against a patched reports dir.
"""

import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import beets  # noqa: E402
import musik.paths as paths_mod  # noqa: E402
from musik import engine as engine_mod  # noqa: E402
from musik import report as report_mod  # noqa: E402
from musik import review as review_mod  # noqa: E402
from musik import state as state_mod  # noqa: E402

CALLS: list[dict] = []
# Umkonfigurierbar für Fall 5 (Story 5.11: Apply landet wieder in review)
RESULT = {"status": "auto", "reason": ""}


def fake_run_unit_real(lib, unit, decider):
    CALLS.append({"forced": decider[1], "path": unit["path"]})
    return dict(RESULT)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        sd = os.path.join(tmp, "state")
        rd = os.path.join(tmp, "reports")
        os.makedirs(rd)
        paths_mod.state_dir = lambda: sd
        paths_mod.reports_dir = lambda: rd
        report_mod.reports_dir = lambda: rd  # Module-Bindung in report.py

        # beets-Layer mocken (Library/config dürfen kein echtes Setup anfassen)
        class _FakeConf:
            def __getitem__(self, key):
                return SimpleNamespace(
                    as_filename=lambda: os.path.join(tmp, f"{key}.fake"))

        beets.config = _FakeConf()
        import beets.library as beets_library
        beets_library.Library = lambda *a, **k: SimpleNamespace()
        engine_mod.setup_beets = lambda: None
        engine_mod.build_decider = lambda unit, forced=None, lib=None: ("decider", forced)
        engine_mod.run_unit_real = fake_run_unit_real
        engine_mod.netrec = SimpleNamespace(clear=lambda: None)
        engine_mod.merge_result = lambda unit, outcome: None  # Story 6.3: public

        st = {"meta": {}, "units": {}}
        for path, status, extra in (
                (r"C:\r\beta", "review", {}),
                (r"C:\r\gamma", "review", {"singleton": True}),
                (r"C:\r\delta", "auto", {}),
                (r"C:\r\epsilon", "review", {}),
                (r"C:\r\zeta", "review", {"singleton": True}),
        ):
            unit = {"path": path, "status": status, "reason": "",
                    "updated": 0.0, "files": [path + "\\f1"],
                    "import_path": path + "\\imported"}
            unit.update(extra)
            state_mod.put_unit(st, unit)
        state_mod.put_unit(st, {
            "path": r"C:\r\alpha", "status": "review", "reason": "",
            "updated": 0.0, "files": [r"C:\r\alpha\f1"],
            "import_path": r"C:\r\alpha\imported",
            "candidates": [
                {"id": "cand-1", "artist": "A", "album": "Alpha",
                 "year": "2001", "distance": 0.1, "source": "mb"},
                {"id": "cand-2", "artist": "B", "album": "Beta",
                 "year": "2002", "distance": 0.2, "source": "mb"}]})
        state_mod.put_unit(st, {
            "path": r"C:\r\beta", "status": "review", "reason": "",
            "updated": 0.0, "files": [r"C:\r\beta\f1"],
            "import_path": r"C:\r\beta\imported",
            "candidates": [
                {"id": "beta-1", "artist": "C", "album": "Gamma",
                 "year": "2003", "distance": 0.3, "source": "mb"},
                {"id": "beta-2", "artist": "D", "album": "Delta",
                 "year": "2004", "distance": 0.4, "source": "mb"}]})
        state_mod.save(st)

        # 1) accept → Kandidat 1; accept2 → Kandidat 2
        result = review_mod.apply_decisions_rows([
            {"unit_path": r"C:\r\alpha", "decision": "accept"},
            {"unit_path": r"C:\r\beta", "decision": "accept2"},
        ])
        applied, deferred, msgs = result.applied, result.deferred, result.messages
        assert applied == 2 and deferred == 0, (applied, deferred, msgs)
        assert CALLS[0]["forced"]["album_id"] == "cand-1", CALLS
        assert CALLS[1]["forced"]["album_id"] == "beta-2", CALLS
        assert any("angewandt [auto]" in m for m in msgs), msgs
        fresh = state_mod.get_unit(state_mod.load(), r"C:\r\alpha")
        assert fresh["status"] == "auto", fresh

        # 2) ignore → Statuswechsel ohne Engine-Aufruf
        calls_before = len(CALLS)
        result = review_mod.apply_decisions_rows(
            [{"unit_path": r"C:\r\gamma", "decision": "ignore"}])
        applied, deferred, msgs = result.applied, result.deferred, result.messages
        assert applied == 1 and deferred == 0 \
            and len(CALLS) == calls_before, (applied, deferred, msgs)
        gamma = state_mod.get_unit(state_mod.load(), r"C:\r\gamma")
        assert gamma["status"] == "ignored", gamma
        # Story 5.12: die Entscheidung hängt mit Ergebnis an der Unit
        assert gamma["last_action"]["action"] == "ignore", gamma
        assert gamma["last_action"]["result"] == "ignoriert", gamma

        # 3) Abfänger: unbekannte Unit, falsches Vokabular, nicht
        #    reviewbarer Status, Singleton-Override ohne MBID
        result = review_mod.apply_decisions_rows([
            {"unit_path": r"C:\r\fehlt", "decision": "accept"},
            {"unit_path": r"C:\r\delta", "decision": "accept"},
            {"unit_path": r"C:\r\epsilon", "decision": "hokuspokus"},
            {"unit_path": r"C:\r\zeta", "decision": "override",
             "override_artist": "X", "override_album": "Y"},
        ])
        applied, deferred, msgs = result.applied, result.deferred, result.messages
        assert applied == 0 and deferred == 1 and result.unchanged == 3, (applied, deferred, msgs)
        assert len(msgs) == 4, msgs
        assert any("unbekannte Unit" in m for m in msgs), msgs
        assert any("nicht reviewbar" in m for m in msgs), msgs
        assert any("unbekannte Entscheidung" in m for m in msgs), msgs
        assert any("MBID" in m for m in msgs), msgs

        # 5) Story 5.11: ein Apply, dessen Ergebnis wieder in einem
        #    offenen Status landet (z. B. forced id not among candidates
        #    → review), zählt NICHT als „angewandt", sondern als
        #    „zurückgestellt" — die alte Buchhaltung meldete Erfolg und
        #    die Unit stand weiter in der Queue (Untouchables-Befund).
        RESULT["status"] = "review"
        RESULT["reason"] = "forced id x not among candidates"
        result = review_mod.apply_decisions_rows([
            {"unit_path": r"C:\r\epsilon", "decision": "override",
             "override_mbid": "some-mbid"}])
        RESULT["status"], RESULT["reason"] = "auto", ""
        applied, deferred, msgs = result.applied, result.deferred, result.messages
        assert applied == 0 and deferred == 1, (applied, deferred, msgs)
        assert any("zurückgestellt" in m for m in msgs), msgs
        fresh = state_mod.get_unit(state_mod.load(), r"C:\r\epsilon")
        assert fresh["status"] == "review", fresh
        # Story 5.12: die abgelehnte Entscheidung ist mit Grund sichtbar
        la = fresh["last_action"]
        assert la["action"] == "override" and la["result"] == \
            "zurückgestellt", la
        assert "not among candidates" in la["note"], la

        # 5.16: identical failure in the API, bot and timer.
        from musik import bot, jobs, spool
        from unittest.mock import patch
        jobs.state_dir = spool.state_dir = lambda: sd
        rows = [{"unit_path": fresh["path"], "decision": "accept"}]
        with patch.object(engine_mod, "run_unit_real", side_effect=OSError("read-only")), \
                patch.object(bot, "_run_exclusive", side_effect=lambda fn, **kw: (fn(), True)[1]):
            for route in ("api", "bot", "spool"):
                state_mod.set_status(fresh, "review", "")
                state_mod.put_unit(st, fresh)
                state_mod.save(st)
                job = jobs.add_job(route, 0)
                job.update(decisions=rows, kind="review")
                if route == "api":
                    result = review_mod.apply_decisions_rows(rows)
                    assert result.failed == 1 and result.applied == 0
                else:
                    if route == "bot":
                        sent = []
                        bot._execute_job(job, sent.append)
                    else:
                        spool.add("review", job["id"], {"decisions": rows})
                        assert spool.drain_and_execute() == 1
                    saved = jobs.get_job(job["id"])
                    assert saved["status"] == "error" and "read-only" in saved["summary"], saved
                    assert saved["steps"]["Review"]["failed"] == 1
                    assert saved["summary"].splitlines()[0] == sent[-1].splitlines()[0]
                unit = state_mod.get_unit(state_mod.load(), fresh["path"])
                assert unit["status"] == "error" and unit["last_action"]["result"] == "fehlgeschlagen"

        # 4) CSVs/Report wurden nach beiden Läufen geschrieben
        assert os.path.isfile(os.path.join(rd, "review.csv")), rd
        assert os.path.isfile(os.path.join(rd, "unidentified.csv")), rd
        assert os.path.isfile(os.path.join(rd, "import-report.md")), rd

    print("smoke_review_apply_rows: alle Assertionen grün")
    return 0


if __name__ == "__main__":
    sys.exit(main())
