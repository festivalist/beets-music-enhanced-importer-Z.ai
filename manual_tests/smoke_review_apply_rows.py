# -*- coding: utf-8 -*-
"""Smoke test for the per-row review-apply API (Story 9.5, Import-Monitor).

Run:  python manual_tests/smoke_review_apply_rows.py
Exercises review.apply_decisions_rows with a fully mocked engine/beets
layer against a seeded temp state: accept/accept2 force the right
candidate ids, ignore flips status, unknown units/decisions and
non-reviewable statuses are skipped with messages, singleton-override
guard, and the CSV/report writers run against a patched reports dir.
"""

import csv
import os
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import beets  # noqa: E402
import musik.paths as paths_mod  # noqa: E402
from musik import jobs, spool  # noqa: E402
from musik import bot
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
        jobs.state_dir = spool.state_dir = paths_mod.state_dir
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
                (r"C:\r\third", "review", {"singleton": True}),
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

        # A queued choice must never follow its rank to a different release.
        alpha = state_mod.get_unit(st, r"C:\r\alpha")
        stale = {"unit_path": alpha["path"], "decision": "accept",
                 "candidate_id": "orig", "unit_version": "old"}
        result = review_mod.apply_decisions_rows([stale])
        assert not CALLS and (result.applied, result.deferred) == (0, 1), (CALLS, result.messages)
        assert "neu auswählen" in result.messages[0]

        def choose(unit, rank):
            return {"unit_path": unit["path"], "decision": ("accept", "accept2", "accept3")[rank-1],
                    "candidate_id": review_mod.cand_id(unit, rank),
                    "unit_version": review_mod.unit_version(unit)}

        original = choose(alpha, 1)
        beta = state_mod.get_unit(st, r"C:\r\beta")
        # Spool after reordering, old rank-only records and a renewed unit.
        def drain(row):
            jid = jobs.add_job("review", 0)["id"]
            spool.add("review", jid, {"decisions": [row]})
            with paths_mod.ingest_lock() as locked:
                assert locked and spool.drain_and_execute() == 1
            assert not spool.take()
            return jobs.get_job(jid)["summary"]

        changed = state_mod.load()
        state_mod.get_unit(changed, alpha["path"])["candidates"].reverse()
        state_mod.save(changed)
        assert "neu auswählen" in drain(original)
        changed = state_mod.load()
        current = state_mod.get_unit(changed, alpha["path"])
        current["candidates"].reverse()
        current["updated"] += 1
        state_mod.save(changed)
        assert "neu auswählen" in drain(original)
        assert "neu auswählen" in drain({"unit_path": alpha["path"], "decision": "accept"})
        assert not CALLS
        alpha = state_mod.get_unit(state_mod.load(), alpha["path"])

        # 1) accept → Kandidat 1; accept2 → Kandidat 2
        result = review_mod.apply_decisions_rows([choose(alpha, 1)])
        assert result.applied == 1 and result.deferred == 0, (result.applied, result.deferred, result.messages)
        assert "1 angewandt" in drain(choose(beta, 2))
        drain(choose(beta, 2))
        assert len(CALLS) == 2, CALLS
        assert CALLS[0]["forced"]["album_id"] == "cand-1", CALLS
        assert CALLS[1]["forced"]["album_id"] == "beta-2", CALLS
        assert any("angewandt [auto]" in m for m in result.messages), result.messages
        fresh = state_mod.get_unit(state_mod.load(), r"C:\r\alpha")
        assert fresh["status"] == "auto", fresh

        # CSV round trip, including numeric Discogs IDs and K3.
        changed = state_mod.load()
        third = state_mod.get_unit(changed, r"C:\r\third")
        third["candidates"] = [{"id": "one"}, {"id": "two"}, {"id": 345}]
        state_mod.save(changed)
        csv_path = review_mod.write_review_csv(changed)
        with open(csv_path, encoding="utf-8-sig", newline="") as fh:
            row = next(r for r in csv.DictReader(fh) if r["unit_path"] == third["path"])
        row["decision"] = "accept3"
        def write_choice(**changes):
            with open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=review_mod.REVIEW_COLUMNS)
                writer.writeheader()
                writer.writerow({**row, **changes})
        for invalid in ({"unit_version": ""}, {"cand3_id": "two"}):
            write_choice(**invalid)
            assert review_mod.apply_decisions(csv_path) == 1 and len(CALLS) == 2
        write_choice()
        choice = review_mod.read_decisions(csv_path)[0]
        assert choice["candidate_id"] == "345"
        assert review_mod.apply_decisions(csv_path) == 0
        assert CALLS[-1]["forced"]["track_id"] == "345"
        drain(choice)
        assert len(CALLS) == 3

        # 2) ignore → Statuswechsel ohne Engine-Aufruf
        calls_before = len(CALLS)
        result = review_mod.apply_decisions_rows(
            [{"unit_path": r"C:\r\gamma", "decision": "ignore"}])
        assert result.applied == 1 and result.deferred == 0 \
            and len(CALLS) == calls_before, (result.applied, result.deferred, result.messages)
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
        assert (result.applied, result.deferred, result.unchanged) == (0, 1, 3), result
        assert len(result.messages) == 4, result.messages
        assert any("unbekannte Unit" in m for m in result.messages), result.messages
        assert any("nicht reviewbar" in m for m in result.messages), result.messages
        assert any("unbekannte Entscheidung" in m for m in result.messages), result.messages
        assert any("MBID" in m for m in result.messages), result.messages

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
        assert result.applied == 0 and result.deferred == 1, (result.applied, result.deferred, result.messages)
        assert any("zurückgestellt" in m for m in result.messages), result.messages
        fresh = state_mod.get_unit(state_mod.load(), r"C:\r\epsilon")
        assert fresh["status"] == "review", fresh
        # Story 5.12: die abgelehnte Entscheidung ist mit Grund sichtbar
        la = fresh["last_action"]
        assert la["action"] == "override" and la["result"] == \
            "zurückgestellt", la
        assert "not among candidates" in la["note"], la

        # Same read-only failure directly and through the durable spool.
        for queued in (False, True):
            path = os.path.join(tmp, str(queued))
            st = state_mod.load()
            state_mod.put_unit(st, dict(path=path, import_path=path, status="review"))
            state_mod.save(st)
            rows = [dict(unit_path=path, decision="override", override_mbid="x")]
            job = jobs.add_job("review", 0, kind="review", decisions=rows)
            sent = []
            with patch.object(engine_mod, "run_unit_real", side_effect=OSError("read-only")):
                if queued:
                    with patch.object(bot, "_run_exclusive", return_value=False):
                        bot._execute_job(job, sent.append)
                    assert jobs.get_job(job["id"])["status"] == "queued"
                    assert spool.drain_and_execute() == 1
                else:
                    bot._execute_job(job, sent.append)
            stored = jobs.get_job(job["id"])
            assert stored["status"] == "error", stored
            assert "0 angewandt" in stored["summary"] and "1 Fehler" in stored["summary"]
            assert "read-only" in stored["summary"]
            assert queued or sent[-1] == stored["summary"]
            assert state_mod.get_unit(state_mod.load(), path)["status"] == "error"

        # 4) CSVs/Report wurden nach beiden Läufen geschrieben
        assert os.path.isfile(os.path.join(rd, "review.csv")), rd
        assert os.path.isfile(os.path.join(rd, "unidentified.csv")), rd
        assert os.path.isfile(os.path.join(rd, "import-report.md")), rd

    print("smoke_review_apply_rows: alle Assertionen grün")
    return 0


if __name__ == "__main__":
    sys.exit(main())
