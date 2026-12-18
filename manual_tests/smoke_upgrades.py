# -*- coding: utf-8 -*-
"""Smoke test für Story 3.3 (Track-Upgrades lossy → besser).

Run:  python manual_tests/smoke_upgrades.py
Netzfrei: beets-Lib, MusicGrabber und Dateiverarbeitung sind Fakes. Der
Batch-Executor bekommt lock_runner/apply_fn injiziert
und der Identitäts-Gate (Dauer/Fingerprint/Stamp) wird an den Nahtstellen
gepatcht. Deckt: Scanner (Schwelle, Format-Filter, Junk-Ausnahme,
Sortierung), Batch-Planung (Größe, Behalten ausgenommen), Entscheidungen
(persistieren über Rescan), Batch-Flow (fremde ID / kept-user / namesake /
staged → partial → Wiederaufnahme / no-source / gone), Lock-Verweigerung
(ingest-pending, kein Re-Download), MG-Ausfall (kein Track berührt),
fehlende Referenz (native Gate-Tests in smoke_upgrade_identity.py)
und bot_http-Aktionen (Validierung + Enqueue + Executor).
"""

import json
import os
import sys
import tempfile
import uuid
import wave

# Windows-Konsolen sind oft cp1252 — Emoji in den Summary-Zeilen dürfen
# den Lauf nicht killen (dasselbe Reconfigure wie cli.main; die Suite
# setzt zusätzlich PYTHONUTF8=1, direkte Läufe hier ohne Env).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import musik.bot as B  # noqa: E402
import musik.bot_http as BH  # noqa: E402
import musik.paths as paths_mod  # noqa: E402
import musik.trash as trash_mod  # noqa: E402
import musik.upgrades as U  # noqa: E402


class It:
    """Beets-Item-Ersatz mit genau den Attributen, die upgrades liest."""

    def __init__(self, iid, artist, title, fmt, kbps, length=200.0,
                 album="Alb", track=1):
        self.id = iid
        self.artist = artist
        self.title = title
        self.format = fmt
        self.bitrate = kbps * 1000
        self.length = length
        self.album = album
        self.track = track
        self.albumartist = artist
        self.path = os.path.join("C:\\lib", artist, f"{title}.{fmt.lower()}")


class Lib:
    directory = os.path.abspath("fixture-library")

    def __init__(self, items):
        self._items = items

    def items(self):
        return list(self._items)


class FakeMG:
    """MG-Ersatz: legt je Download eine echte Staging-Datei an (der Gate/
    Isolate/Scan-Flow braucht reale Pfade) — außer für Queries mit 'NoSrc'
    (keine Ergebnisse)."""

    def __init__(self, inc, fail_names=()):
        self.inc = inc
        self.queries = []
        self.fail_names = set(fail_names)

    def mg_config(self):
        return {"enabled": True}

    def available(self):
        return True

    def ensure_staging_layout(self):
        pass

    def search(self, q, limit=10):
        self.queries.append(q)
        if "NoSrc" in q:
            return "tok", []
        artist, title = q.split(" - ", 1)
        return "tok", [{
            "video_id": "v1", "title": title, "artist": artist,
            "source": "testflac", "source_url": "",
            "quality": "FLAC 1000 kbps", "quality_tier": 6,
            "relevance": 10, "duration_secs": 200, "is_playlist": False,
        }]

    def ranked_results(self, q, results):
        return [r for r in results if r["video_id"]]

    def download(self, result, search_token=""):
        folder = os.path.join(self.inc, "musicgrabber", "Singles",
                              result["artist"] or "Unknown")
        os.makedirs(folder, exist_ok=True)
        safe = "".join(c if c.isalnum() or c in " -_'&()!.+" else "_"
                       for c in result["title"])
        name = f"{result['artist']} - {safe}.wav"
        with wave.open(os.path.join(folder, name), "wb") as fh:
            fh.setparams((1, 2, 8000, 0, "NONE", ""))
            fh.writeframes(b"\0\0" * 8000)
        self.job_path = f"/music/Singles/{result['artist']}/{name}"
        return uuid.uuid4().hex

    def wait_for_job(self, job_id, timeout=None, progress=None):
        return {"status": "completed", "id": job_id, "file_path": self.job_path}


def _patch_paths(sd, rd, inc):
    paths_mod.state_dir = lambda: sd
    paths_mod.reports_dir = lambda: rd
    paths_mod.incoming_dir = lambda: inc
    U.state_dir = lambda: sd      # Modul-Bindung in upgrades.py
    U.reports_dir = lambda: rd


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        sd = os.path.join(tmp, "state")
        rd = os.path.join(tmp, "reports")
        inc = os.path.join(tmp, "incoming")
        for d in (sd, rd, inc):
            os.makedirs(d, exist_ok=True)
        _patch_paths(sd, rd, inc)
        trash_calls: list = []

        def fake_trash(files, reason, detail=""):
            trash_calls.append((tuple(files), reason))
            return list(files)

        trash_mod.trash_files = fake_trash
        gate_calls: list = []
        real_gate = U._gate_file   # Original sichern (Sektion 12 restauriert)

        # -- 1) Scanner: Schwelle, Format-Filter, Junk, Sortierung --------
        lib1 = Lib([
            It(1, "LoArt", "LoTitle", "MP3", 128, 200.0),
            It(2, "OkArt", "OkTitle", "MP3", 320, 200.0),     # über Schwelle
            It(3, "LossArt", "LossTitle", "FLAC", 900, 200.0),  # lossless
            It(4, "", "JunkTitle", "MP3", 96, 200.0),          # Junk: Artist
            It(5, "JunkArt", "", "AAC", 96, 200.0),            # Junk: Title
            It(6, "ZeroArt", "ZeroTitle", "Opus", 0, 200.0),   # Bitrate 0
            It(7, "AArt", "ATitle", "AAC", 130, 180.0),
            It(8, "Dup", "DupTitle", "MP3", 160, 200.0),
        ])
        cands, meta = U.scan_candidates(lib1, threshold_kbps=200)
        ids = [c["id"] for c in cands]
        assert ids == [1, 7, 8], ids  # 128k < 130k < 160k: schlechteste zuerst
        assert meta["junk"] == 2, meta
        assert cands[0]["kbps"] == 128 and cands[0]["format"] == "MP3"

        # -- 2) Scan + Plan: Batches nach Größe, Report da -----------------
        lines, failed = U.cmd_scan(lib=lib1)
        assert failed == 0, lines
        st = U.load()
        assert len(st["candidates"]) == 3 and st["threshold_kbps"] == 200
        assert st["batch_size"] == U.DEFAULTS["batch_size"]
        assert [b["n"] for b in st["batches"]] == [3], st["batches"]
        bid = st["batches"][0]["id"]
        assert bid.startswith("upg-") and bid.endswith("b001"), bid
        report = os.path.join(rd, "upgrade-report.md")
        assert os.path.isfile(report), report
        with open(report, encoding="utf-8") as fh:
            assert "LoArt" in fh.read() and "JunkArt" not in fh.read()

        # -- 3) Behalten-Entscheidung: Rescan erhält sie --------------------
        lines, failed = U.cmd_decide([7], "keep")
        assert failed == 0, lines
        st = U.load()
        assert next(c for c in st["candidates"]
                    if c["id"] == 7)["decision"] == "keep"
        U.plan(st)
        assert all(7 not in [c["id"] for c in b["items"]]
                   for b in st["batches"]), "keep im Batch"
        lines, failed = U.cmd_scan(lib=lib1)  # Rescan
        st = U.load()
        assert next(c for c in st["candidates"]
                    if c["id"] == 7)["decision"] == "keep", "überlebt Rescan"
        bid = next(b["id"] for b in st["batches"] if b["status"] == "queued")

        # -- 4) bot_http-Aktionen: Validierung + Enqueue; Decide-Executor ---
        captured: dict = {}

        def fake_enqueue(text, **fields):
            captured.clear()
            captured.update(fields)
            captured["text"] = text
            return 200, {"queued": "j1"}

        BH._enqueue_job = fake_enqueue
        code, out = BH.handle_action({"action": "upgrade_batch",
                                      "batch_id": "upg-unbekannt"})
        assert code == 400 and "unbekannter Batch" in out["error"], (code, out)
        code, out = BH.handle_action({"action": "upgrade_batch",
                                      "batch_id": bid})
        assert code == 200 and captured["kind"] == "upgrade_batch", (code, out)
        code, out = BH.handle_action({"action": "upgrade_decide",
                                      "item_ids": [999]})
        assert code == 400, (code, out)
        code, out = BH.handle_action({"action": "upgrade_decide",
                                      "item_ids": [1, 8],
                                      "decision": "keep"})
        assert code == 200 and captured["kind"] == "upgrade_decide", \
            (code, out)
        B._execute_upgrade_decide({"id": "j1", "chat_id": 0, **captured},
                                  lambda s: None)
        code, out = BH.handle_action({"action": "upgrade_decide",
                                      "item_ids": [1], "decision": "quatsch"})
        assert code == 400, (code, out)
        code, out = BH.handle_action({"action": "upgrade_scan"})
        assert code == 200 and captured["kind"] == "upgrade_scan", (code, out)
        st = U.load()
        assert sorted(c["id"] for c in st["candidates"]
                      if c["decision"] == "keep") == [1, 7, 8], st["candidates"]
        code, out = BH.handle_action({"action": "upgrade_decide",
                                      "item_ids": [1, 8, 7], "decision": None})
        assert code == 200, (code, out)
        B._execute_upgrade_decide({"id": "j1", "chat_id": 0, **captured},
                                  lambda s: None)
        st = U.load()
        assert not any(c.get("decision") for c in st["candidates"])

        # frischer Plan mit allen 3 frei; dann Behalten NACH der Planung
        # (kept-user-Pfad) + Freigabe von 7 für den Gate-Test unten
        U.cmd_scan(lib=lib1)
        st = U.load()
        bid = next(b["id"] for b in st["batches"] if b["status"] == "queued")
        assert [c["id"] for c in
                next(b for b in st["batches"]
                     if b["status"] == "queued")["items"]] == [1, 7, 8]
        U.cmd_decide([7], "keep")   # Entscheidung NACH der Planung

        # -- 5) Snapshot-Summary + detail -----------------------------------
        s = U.summary()
        assert s["total"] == 3 and s["kept"] == 1 and s["batches"], s
        assert "candidates" not in s, "Summary muss leicht bleiben"
        assert len(U.detail()["candidates"]) == 3

        # -- 6) Batch-Flow mit Gate: fremde ID / kept-user / namesake /
        #       staged → partial --------------------------------------------
        mg = FakeMG(inc)
        apply_runs = []

        def lock_ok(fn, patience=0.0):
            fn()
            return True

        def fake_apply(unit_paths):
            apply_runs.append(list(unit_paths))
            for path in unit_paths:
                os.remove(path)  # consumed without proof of the target row

        def fake_gate(path, cand):
            assert cand["source_title"] == cand["title"]
            gate_calls.append(cand["id"])
            if cand["artist"] == "Dup":
                return "namesake", "Test-Namensvetter"
            return "ready", ""

        U._gate_file = fake_gate

        lines, failed = U.cmd_batch(
            bid, progress=lambda l, i, t: None, lock_runner=lock_ok,
            mg_mod=mg, apply_fn=fake_apply,
            lib=Lib([
                It(100, "LoArt", "LoTitle", "FLAC", 900, 200.0)]))
        assert failed == U.BatchCode.ERROR, lines
        st = U.load()
        b = next(x for x in st["batches"] if x["id"] == bid)
        res = b["results"]
        assert res["replaced"] == 0 and res["gone"] == 1, res  # foreign ID 100
        assert res["namesake"] == 1, res           # 8 → Gate verwirft
        assert res["kept_user"] == 1, res          # 7 → Behalten nach Planung
        assert res["staged"] == 0, res             # 8s Datei wurde getrasht,
        # 1s Datei vom Fake-Import entfernt → keine Reststände
        assert b["status"] == "parked", b["status"]
        assert any("in Quarantäne" in l for l in lines), lines
        assert gate_calls == [1, 8], gate_calls    # 7 wurde nie geladen
        assert len(apply_runs) == 1, apply_runs
        assert any(tr[1] == "upgrade-namesake" for tr in trash_calls), \
            trash_calls
        c1 = next(c for c in b["items"] if c["id"] == 1)
        assert c1["status"] == "ready" and c1["staged_path"], c1
        assert not os.path.isfile(c1["staged_path"]), "Import entfernt Datei"
        c8 = next(c for c in b["items"] if c["id"] == 8)
        assert c8["status"] == "namesake" and c8.get("namesake_reason")

        # -- 7) fertigen Batch nicht erneut anstoßen ------------------------
        code, out = BH.handle_action({"action": "upgrade_batch",
                                      "batch_id": bid})
        assert code == 400 and "nicht anstoßbar" in out["error"], (code, out)

        # -- 8) staged → partial → Wiederaufnahme OHNE Re-Download ----------
        # The parked IDs remain reserved. Use three independent fresh targets.
        U.cmd_scan(lib=Lib(lib1.items() + [
            It(20, "GoneArt", "GoneTitle", "MP3", 150),
            It(21, "NewArt", "First", "MP3", 150),
            It(22, "OtherArt", "Second", "MP3", 150)]))
        st = U.load()
        bid2 = next(b["id"] for b in st["batches"] if b["status"] == "queued")

        mg2 = FakeMG(inc)  # search/FakeMG recordiert Queries selbst
        # Alle drei liefern Dateien; der asis-Fake lässt im ERSTEN Lauf
        # GoneArt liegen → partial; der zweite Lauf importiert nach
        # (keine neuen Downloads).

        def fake_apply2(unit_paths):
            first_run = len(apply_runs) < 2
            apply_runs.append(list(unit_paths))
            for path in unit_paths:
                if not first_run or "GoneArt" not in path:
                    os.remove(path)

        def accept(path, cand):
            gate_calls.append(cand["id"])
            return "ready", ""

        U._gate_file = accept
        lines, failed = U.cmd_batch(
            bid2, progress=lambda l, i, t: None, lock_runner=lock_ok,
            mg_mod=mg2, apply_fn=fake_apply2,
            lib=Lib([]))
        st = U.load()
        b2 = next(x for x in st["batches"] if x["id"] == bid2)
        assert b2["results"].get("staged") == 1, b2["results"]
        assert failed == U.BatchCode.PARTIAL and b2["status"] == "partial", b2
        n_queries_first = len(mg2.queries)
        checked = len(gate_calls)
        assert n_queries_first == 3, mg2.queries

        lines, failed = U.cmd_batch(
            bid2, progress=lambda l, i, t: None, lock_runner=lock_ok,
            mg_mod=mg2, apply_fn=fake_apply2,
            lib=Lib([]))
        assert len(mg2.queries) == n_queries_first, "kein Re-Download!"
        assert gate_calls[checked:] == [20], "staged file must be verified again"
        st = U.load()
        b2 = next(x for x in st["batches"] if x["id"] == bid2)
        assert failed == U.BatchCode.ERROR and b2["status"] == "parked", b2
        assert b2["results"]["staged"] == 0, b2["results"]
        assert b2["results"]["gone"] >= 1, "GoneArt-Datei weg, Lib leer"

        # -- 9) Lock verweigert → ingest-pending, nichts geladen ------------
        U.cmd_scan(lib=Lib([It(9, "XArt", "XTitle", "MP3", 128, 200.0)]))
        st = U.load()
        bid3 = next(b["id"] for b in st["batches"] if b["status"] == "queued")
        mg3 = FakeMG(inc)

        def lock_busy(fn, patience=0.0):
            return False

        lines, failed = U.cmd_batch(bid3, lock_runner=lock_busy, mg_mod=mg3)
        assert failed == U.BatchCode.PENDING, lines
        assert mg3.queries == [], "Download darf ohne Lock nicht starten"
        st = U.load()
        b3 = next(x for x in st["batches"] if x["id"] == bid3)
        assert b3["status"] == "ingest-pending", b3
        assert any("ingest-pending" in l for l in lines), lines

        # -- 10) no-source als dokumentiertes Ergebnis -----------------------
        U.cmd_scan(lib=Lib([It(5, "NoSrc Art", "NoSrc Title", "MP3",
                               96, 200.0)]))
        st = U.load()
        bid4 = next(b["id"] for b in st["batches"] if b["status"] == "queued")
        mg4 = FakeMG(inc)
        # A failed search leaves the position open for the next invocation.
        from unittest.mock import patch
        for error in ("HTTP 401", "HTTP 429", "timeout"):
            with patch.object(mg4, "search", side_effect=TimeoutError(error)) as search:
                lines, failed = U.cmd_batch(bid4, lock_runner=lock_ok,
                                            mg_mod=mg4, apply_fn=fake_apply, lib=Lib([]))
                assert failed and error in str(lines), lines
                assert search.call_count == 1
                interrupted = next(b for b in U.load()["batches"] if b["id"] == bid4)
                assert interrupted["status"] == "error"
                assert interrupted["items"][0].get("status") is None
        from musik.musicgrabber import MGJobFailed, MGJobTimeout
        picks = [{"artist": "NoSrc Art", "title": "NoSrc Title", "video_id": str(i),
                  "source": "test"} for i in range(4)]
        for exc, attempts in ((MGJobFailed("rejected"), 3), (MGJobTimeout("timeout"), 1)):
            # Isolate each failed delivery. An unresolved timeout retains
            # its marker and must never feed the empty-search case below.
            with tempfile.TemporaryDirectory() as isolated, \
                    patch.object(U, "state_dir", return_value=isolated), \
                    patch.object(mg4, "search", return_value=("tok", picks)), \
                    patch.object(mg4, "download", side_effect=["a", "b", "c"]) as start, \
                    patch.object(mg4, "wait_for_job", side_effect=exc):
                U.save(st)
                lines, failed = U.cmd_batch(bid4, lock_runner=lock_ok,
                                            mg_mod=mg4, apply_fn=fake_apply, lib=Lib([]))
                assert failed and str(exc) in str(lines), lines
                assert start.call_count == attempts
                if isinstance(exc, MGJobTimeout):
                    assert U.delivery_marker().exists()
                    assert U.cmd_batch(bid4, lock_runner=lock_ok, mg_mod=mg4)[1]
                    assert start.call_count == 1
        lines, failed = U.cmd_batch(bid4, lock_runner=lock_ok, mg_mod=mg4,
                                    apply_fn=fake_apply,
                                    lib=Lib([]))
        assert failed == 0, lines
        st = U.load()
        b4 = next(x for x in st["batches"] if x["id"] == bid4)
        assert b4["results"]["no_source"] == 1, b4["results"]
        assert b4["status"] == "done", b4["status"]

        # -- 11) MG nicht erreichbar: Batch bricht sauber --------------------
        U.cmd_scan(lib=Lib([It(11, "YArt", "YTitle", "MP3", 128, 200.0)]))
        st = U.load()
        bid5 = next(b["id"] for b in st["batches"] if b["status"] == "queued")

        class DownMG(FakeMG):
            def available(self):
                return False

        lines, failed = U.cmd_batch(bid5, lock_runner=lock_ok,
                                    mg_mod=DownMG(inc), lib=Lib([]))
        assert failed == 1, lines
        assert any("fehlgeschlagen" in l for l in lines), lines
        st = U.load()
        b5 = next(x for x in st["batches"] if x["id"] == bid5)
        assert b5["status"] == "error", b5
        assert all(i.get("status") is None for i in b5["items"]), \
            "kein Track angefasst"

        # -- 12) Real gate: no duration fallback on a missing reference.
        # Native audio and the pyacoustid contract live in smoke_upgrade_identity.
        U._gate_file = real_gate
        assert U._gate_file(os.path.join(inc, "missing.m4a"),
                            {"length": 200.0, "artist": "A", "title": "T"})[0] != "ready"



    print("smoke_upgrades: alle Assertionen grün")
    return 0


if __name__ == "__main__":
    sys.exit(main())
