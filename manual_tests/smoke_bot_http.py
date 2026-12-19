# -*- coding: utf-8 -*-
"""Smoke test for the bot's LAN-HTTP endpoint (Story 9.1, Import-Monitor).

Run:  python manual_tests/smoke_bot_http.py
Starts the real ThreadingHTTPServer on an ephemeral port with a real
asyncio loop (like the bot would), against a seeded temp state.json and
patched path bindings. Checks the GET snapshot (counts, review list,
backlog), the POST actions (asis enqueue + validation, retry enqueue +
executor flip, ingest trigger, review-Answer 9.5, bot_restart-Pause 13.8
mit Kill-Hook statt echtem os._exit) and error codes.
"""

import asyncio
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import musik.bot as B  # noqa: E402
import musik.bot_http as BH  # noqa: E402
import musik.jobs as jobs_mod  # noqa: E402
import musik.paths as paths_mod  # noqa: E402
import musik.state as state_mod  # noqa: E402
import musik.upgrades as upgrades_mod  # noqa: E402


def _seed_state(sd: str) -> None:
    os.makedirs(sd, exist_ok=True)
    now = time.time()
    st = {"meta": {}, "units": {}}
    for path, status, reason, n_files in (
            (r"C:\lib\auto-album", "auto", "", 1),
            (r"C:\lib\review-album", "review", "low conf", 2),
            (r"C:\lib\network-album", "network", "rate limit", 1),
            (r"C:\lib\error-album", "error", "AttributeError: x", 1),
            (r"C:\lib\error2-album", "error", "boom", 1)):
        state_mod.put_unit(st, {
            "path": path, "status": status, "reason": reason,
            "updated": now - n_files * 30,
            "files": [f"{path}\\f{i}" for i in range(n_files)]})
    state_mod.save(st)


def _get(port: str, path: str, method: str = "GET") -> tuple[int, dict, dict]:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            body = r.read().decode("utf-8")
            return r.status, (json.loads(body) if body.strip() else {}), \
                dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8")), dict(e.headers)


def _post(port: str, path: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        sd = os.path.join(tmp, "state")
        inc = os.path.join(tmp, "incoming")
        os.makedirs(inc, exist_ok=True)
        for name in ("one.mp3", "two.flac"):
            open(os.path.join(inc, name), "wb").close()

        # Patches ZUERST (alle state_dir/incoming_dir-Bindungen → tmp),
        # dann seedet der Test über die echte state-API in tmp
        paths_mod.state_dir = lambda: sd
        paths_mod.incoming_dir = lambda: inc
        jobs_mod.state_dir = lambda: sd  # Module-Bindung in jobs.py
        _seed_state(sd)
        # Review-Unit mit Kandidaten anreichern (Snapshot/Action-Tests)
        st = state_mod.load()
        ru = state_mod.get_unit(st, r"C:\lib\review-album")
        ru["candidates"] = [{"id": "cand-1", "artist": "A One",
                             "album": "Alpha", "year": "2001",
                             "distance": 0.1, "source": "mb",
                             "n_tracks": 12},
                            {"id": 12345, "artist": "A Two",
                             "album": "Beta", "year": "2002",
                             "distance": 0.2, "source": "mb"}]
        # Story 5.12: letzte Entscheidung hängt an der Unit und wandert
        # durch den Snapshot in die Review-Queue
        ru["last_action"] = {"ts": time.time(), "action": "asis",
                             "result": "abgelehnt",
                             "note": "incomplete tags in f1"}
        state_mod.save(st)

        loop = asyncio.new_event_loop()
        threading.Thread(target=loop.run_forever, daemon=True).start()
        queue = asyncio.Queue()
        srv = BH.start(None, loop, queue, host="127.0.0.1", port=0)
        port = srv.server_address[1]

        def qget() -> dict:
            fut = asyncio.run_coroutine_threadsafe(queue.get(), loop)
            return fut.result(timeout=5)

        try:
            # 0) CORS + Preflight (Story 9.4: Monitor-Tab liest cross-port)
            code, _snap, hdr = _get(port, "/api/status")
            assert hdr.get("Access-Control-Allow-Origin") == "*", hdr
            code, _out, hdr = _get(port, "/api/status", method="OPTIONS")
            assert code == 204, code
            assert hdr.get("Access-Control-Allow-Methods") == \
                "GET, POST, OPTIONS", hdr

            # 1) GET-Snapshot
            code, snap, _hdr = _get(port, "/api/status")
            assert code == 200, code
            assert snap["ingest"]["total"] == 5, snap["ingest"]
            # Story 5.13: offen (pending/review/unmatched/network) als
            # eigene Zahl neben dem Pool-Gesamtstand — der Kopf zeigt
            # Fortschritt statt einer nie schrumpfenden Summe
            assert snap["ingest"]["open"] == 2, snap["ingest"]
            assert snap["ingest"]["counts"].get("review") == 1, snap
            assert snap["ingest"]["busy"] in (True, False, None)
            assert len(snap["review"]) == 1, snap["review"]
            assert snap["review"][0]["path"].endswith("review-album")
            # Story 9.10: n_tracks wandert durch den Snapshot (Tab zeigt
            # sie an den Kandidaten-Buttons); fehlendes Feld → null
            assert snap["review"][0]["candidates"][0]["n_tracks"] == 12, \
                snap["review"][0]["candidates"]
            assert snap["review"][0]["candidates"][1]["n_tracks"] is None, \
                snap["review"][0]["candidates"]
            assert snap["review"][0]["last_action"]["result"] == \
                "abgelehnt", snap["review"][0]
            assert snap["backlog"]["audio_files"] == 2, snap["backlog"]
            assert snap["jobs"]["queued"] == 0, snap["jobs"]
            # Story 1.2 tooling: Cookie-Status im Snapshot (Cache, nie Netz)
            assert isinstance(snap.get("cookie"), dict), snap.get("cookie")
            assert "state" in snap["cookie"], snap["cookie"]

            # 1b) Story 11.7: der Monitor wird vom Bot selbst ausgeliefert
            # (MG 4.4.1+ CSP connect-src 'self' macht den Overlay-Tab tot)
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/monitor")
            with urllib.request.urlopen(req, timeout=5) as r:
                page = r.read().decode("utf-8")
                assert r.status == 200
                assert r.headers["Content-Type"].startswith("text/html")
            assert "/api/status" in page and "monitorContent" in page, \
                "monitor.html eingebettet?"
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/")
            with urllib.request.urlopen(req, timeout=5) as r:
                assert r.status == 200 and r.url.endswith("/monitor"), \
                    (r.status, r.url)  # / leitet auf /monitor

            # 2) asis-Aktion: validiert, canonical, chat_id 0, persistiert
            code, out = _post(port, "/api/action", {
                "action": "asis",
                "unit_paths": [r"C:\lib\review-album"]})
            assert code == 200, (code, out)
            job = qget()
            assert job["kind"] == "asis", job
            assert job["chat_id"] == 0, job
            assert job["unit_paths"] == [r"C:\lib\review-album"], job
            stored = [j for j in jobs_mod.load_jobs()
                      if j["id"] == out["queued"]]
            assert stored and stored[0]["kind"] == "asis", stored

            # 3) asis-Validierung: fremder Pfad → 400, nichts enqueued
            code, out = _post(port, "/api/action", {
                "action": "asis", "unit_paths": [r"C:\lib\nope"]})
            assert code == 400, (code, out)
            assert "nicht wählbar" in out["error"], out

            # 4) retry: enqueue + Executor-Flip network → pending
            code, out = _post(port, "/api/action", {
                "action": "retry",
                "unit_paths": [r"C:\lib\network-album"]})
            assert code == 200, (code, out)
            rjob = qget()
            assert rjob["kind"] == "retry", rjob
            sent: list[str] = []
            B._execute_retry(rjob, sent.append)
            fresh = state_mod.get_unit(state_mod.load(),
                                       r"C:\lib\network-album")
            assert fresh["status"] == "pending", fresh
            assert any("auf pending" in s for s in sent), sent

            # 4b) Retry mit EXPLIZITEM Pfad nimmt error-Units mit (Story
            #     9.11: nach einem Fix den Lauf wiederholen); Sammel-Retry
            #     ohne Pfade bleibt network/unmatched-only
            code, out = _post(port, "/api/action", {
                "action": "retry", "unit_paths": [r"C:\lib\error-album"]})
            assert code == 200, (code, out)
            ejob = qget()
            assert ejob["kind"] == "retry", ejob
            B._execute_retry(ejob, sent.append)
            fresh = state_mod.get_unit(state_mod.load(),
                                       r"C:\lib\error-album")
            assert fresh["status"] == "pending", fresh
            assert fresh["reason"] == "", fresh
            code, out = _post(port, "/api/action", {"action": "retry"})
            assert code == 200, (code, out)
            bjob = qget()
            B._execute_retry(bjob, sent.append)
            fresh = state_mod.get_unit(state_mod.load(),
                                       r"C:\lib\error2-album")
            assert fresh["status"] == "error", fresh

            # 5) ingest-Trigger nur enqueue (kein Echtlauf im Test)
            code, out = _post(port, "/api/action", {"action": "ingest"})
            assert code == 200, (code, out)
            ijob = qget()
            assert ijob["kind"] == "ingest", ijob

            # 6) review-Aktion (Story 9.5): gültige Entscheidung → 200 +
            #    kind-review-Job; ohne decisions / unbekanntes Vokabular → 400
            code, out = _post(port, "/api/action", {"action": "review"})
            assert code == 400 and "decisions fehlt" in out["error"], (code, out)
            shown = snap["review"][0]
            assert [c["id"] for c in shown["candidates"]] == ["cand-1", "12345"]
            selection = {"unit_path": shown["path"], "decision": "accept",
                         "candidate_id": shown["candidates"][0]["id"],
                         "unit_version": shown["unit_version"]}
            for change in ({"candidate_id": None}, {"candidate_id": "12345"},
                           {"unit_version": "old"}, {"unit_version": None}):
                code, out = _post(port, "/api/action", {
                    "action": "review", "decisions": [{**selection, **change}]})
                assert code == 409 and "neu auswählen" in out["error"], out
            code, out = _post(port, "/api/action", {
                "action": "review",
                "decisions": [selection]})
            assert code == 200, (code, out)
            revjob = qget()
            assert revjob["kind"] == "review", revjob
            assert revjob["decisions"][0]["candidate_id"] == "cand-1"
            assert revjob["decisions"][0]["unit_version"] == shown["unit_version"]
            assert revjob["decisions"][0]["decision"] == "accept", revjob
            assert revjob["decisions"][0]["unit_path"].endswith(
                "review-album"), revjob
            code, out = _post(port, "/api/action", {
                "action": "review",
                "decisions": [{"unit_path": r"C:\lib\review-album",
                               "decision": "hokuspokus"}]})
            assert code == 400 and "nicht ausführbar" in out["error"], (code, out)
            code, out = _post(port, "/api/action", {"action": "hokuspokus"})
            assert code == 400, (code, out)
            code, _out, _hdr = _get(port, "/api/nope")
            assert code == 404, code

            # 7) Story 13.8: bot_restart (Pause der 13.4-Abnahme) — nur
            #    ein Batch im Status `running` ist pausierbar; der Kill
            #    ist ein verzögerter Prozess-Ende, KEIN Queue-Job
            #    (der serielle Worker würde ihn erst NACH dem Batch
            #    ausführen). _KILLER ersetzt den echten os._exit.
            upgrades_mod.state_dir = lambda: sd  # Module-Bindung
            BH.RESTART_KILL_DELAY = 0.05
            fired: list[int] = []
            BH._KILLER = lambda: fired.append(1)
            upgrades_mod.save({
                "scanned_ts": time.time(), "candidates": [],
                "batches": [
                    {"id": "upg-1-b013", "n": 3, "status": "running"},
                    {"id": "upg-1-b014", "n": 2, "status": "queued"}]})
            code, out = _post(port, "/api/action", {"action": "bot_restart"})
            assert code == 400 and "batch_id fehlt" in out["error"], \
                (code, out)
            code, out = _post(port, "/api/action", {
                "action": "bot_restart", "batch_id": "upg-1-nope"})
            assert code == 400 and "unbekannter Batch" in out["error"], \
                (code, out)
            code, out = _post(port, "/api/action", {
                "action": "bot_restart", "batch_id": "upg-1-b014"})
            assert code == 400 and "laufender Batch" in out["error"], \
                (code, out)
            assert fired == [], fired  # Validierung schlägt vor dem Kill
            code, out = _post(port, "/api/action", {
                "action": "bot_restart", "batch_id": "upg-1-b013"})
            assert code == 200, (code, out)
            assert out.get("queued") is None, out  # kein Job → keine id
            assert "Fortsetzen" in out.get("text", ""), out
            time.sleep(0.5)
            assert fired == [1], fired  # verzögerter Kill, genau einmal
            assert queue.qsize() == 0, queue.qsize()  # nichts in der Queue
            # nichts in die Job-Persistenz geschrieben
            assert not [j for j in jobs_mod.load_jobs()
                        if "Pause" in (j.get("text") or "")], \
                "bot_restart darf keinen Job anlegen"

            # 7b) Monitor-Seite enthält die 13.8-Marker (Pause-Knopf,
            #     Fortsetzen, Status-Signatur-Refresh)
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/monitor")
            with urllib.request.urlopen(req, timeout=5) as r:
                page = r.read().decode("utf-8")
                assert r.status == 200
            for marker in ("data-upgpause", "Fortsetzen",
                           "bot_restart", "upgSigOf", "upgdone",
                           "last_action", "ing.open"):
                assert marker in page, marker
            # 9.14: an old running job stays addressable past the 30-row cutoff.
            records = [{"id": str(i), "text": "test", "status": "queued"}
                       for i in range(101)]
            records[0]["status"] = "running"
            store = os.path.join(sd, "bot-jobs.json")
            with open(store, "w", encoding="utf-8") as fh:
                json.dump(records, fh)
            code, out, _ = _get(port, "/api/status")
            assert code == 200 and len(out["jobs_all"]) == 101, len(out["jobs_all"])
            assert out["jobs"]["running_job"]["id"] == "0"
            assert out["jobs"]["queued"] == 100
            with open(store, "wb") as fh:
                fh.write(b"[broken")
            code, out, _ = _get(port, "/api/status")
            assert code == 503 and "Jobspeicher" in out["error"], (code, out)
            code, out = _post(port, "/api/action", {"action": "ingest"})
            assert code == 503 and "Jobspeicher" in out["error"], (code, out)
            with open(store, "rb") as fh:
                assert fh.read() == b"[broken"
            assert queue.empty()
        finally:
            srv.shutdown()
            loop.call_soon_threadsafe(loop.stop)

    print("smoke_bot_http: alle Assertionen grün")
    return 0


if __name__ == "__main__":
    sys.exit(main())
