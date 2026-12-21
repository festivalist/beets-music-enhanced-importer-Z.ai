"""15.5: measure the completed job's file, including Opus without a badge."""

from contextlib import closing
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import tip_jobs as worker, tips, upgrades
from musik.tip_tracks import Track


def smoke(root):
    day = "2026-01-01"
    issue = dict(date=day, run_id="be9452a1-0ef0-46a9-8c64-94da6caf05db",
                 tips=[dict(artist="Artist", title="Song", kind="track", genre="Rock",
                            source="https://test.bandcamp.com/track/song")])
    with closing(tips.open_db(tips.REMOTE)) as db:
        tips.record(db, issue, "pi")
    with patch.object(worker.mg, "_api", return_value={"settings": {"min_audio_bitrate": "256"}}):
        assert worker.mg.minimum_kbps() == 256
    with patch.object(worker.mg, "_api", side_effect=worker.mg.MGUnavailable()):
        assert worker.mg.minimum_kbps() == 192
    for fmt, bps, claim, flagged in [
            ("Opus", 117906, 0, True), ("Opus", 192000, 0, False),
            ("Opus", 191999, 0, True), ("Opus", 0, 0, False),
            ("MP3", 224000, 320, True), ("AAC", 256000, 320, False),
            ("FLAC", 98000, 320, False), ("ALAC", 100000, 0, False)]:
        with patch.object(worker, "MediaFile", return_value=SimpleNamespace(format=fmt, bitrate=bps)):
            assert bool(worker._upgrade("file", 192, claim)) == flagged

    stage = root / "musicgrabber" / "Singles"
    stage.mkdir(parents=True)
    target = stage / "song.opus"
    if shutil.which("ffmpeg"):
        for name, bitrate in [("song", "118k"), ("newer", "256k")]:
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=5", "-c:a", "libopus", "-vbr", "off",
                            "-b:a", bitrate, str(stage / (name + ".opus"))], check=True)
    else:
        print("ffmpeg missing, skipped real Opus delivery")
        return
    before = target.read_bytes()
    with (closing(worker.connect()) as db,
          patch.object(worker.paths, "incoming_path", return_value=root),
          patch.object(worker, "resolve", return_value=[Track("Artist", "Song")]),
          patch.object(worker, "owned", return_value=False),
          patch.object(worker, "candidate", return_value=("token", {"quality": "OPUS"})),
          patch.object(worker.mg, "download", return_value="job") as download,
          patch.object(worker.mg, "wait_for_job", return_value={"final_path": "/music/Singles/song.opus"}) as wait):
        summary = worker.acquire(db, day, None)
        assert "1 geladen" in summary and "Song · Opus" in summary and "Minimum 192" in summary, summary
        assert worker.acquire(db, day, None) == summary
        download.assert_called_once()
        wait.assert_called_once()
        assert target.read_bytes() == before
        wait.return_value = {"final_path": "/music/../outside.opus"}
        (root / "outside.opus").write_bytes(before)
        assert worker.settle(db, "other") == "unconfirmed"
    with closing(worker.connect()) as db:
        assert worker._upgrade_note(db, day) in summary
        (bps,), = db.execute("SELECT bps FROM tip_upgrades").fetchall()
        assert 115000 < bps < 125000
        item = SimpleNamespace(format="Opus", bitrate=bps, id=1, artist="Artist", title="Song",
                               albumartist="", album="", track=1, path=target)
        lib = SimpleNamespace(directory=root, items=lambda: [item])
        candidates, _ = upgrades.scan_candidates(lib, 200)
        assert [c["id"] for c in candidates] == [1]


with tempfile.TemporaryDirectory() as folder, patch.object(tips, "REMOTE", Path(folder) / "tips.db"):
    smoke(Path(folder))
print("tip quality ok")
