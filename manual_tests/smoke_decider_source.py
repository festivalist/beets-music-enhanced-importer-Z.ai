"""Exercise real beets source extraction, assignment and distance (4.6)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths

home = tempfile.TemporaryDirectory()
os.environ["BEETSDIR"] = home.name
paths.CONFIG_FILE = str(Path(home.name) / "config.yaml")

from beets.autotag import match
from beets.autotag.hooks import AlbumInfo, TrackInfo
from beets.importer.tasks import ImportTask
from beets.library import Item
from mutagen.flac import FLAC
from musik import scan
from musik.session import Decider, NetworkErrorRecorder


def decide(count, artist, album="Home", *, va=False, folder="Zebra"):
    directory = Path(tempfile.mkdtemp(dir=home.name)) / f"{folder} - Home"
    directory.mkdir()
    items, tracks = [], []
    for n in range(1, count + 1):
        title = f"Song {n}"
        credit = f"Guest {n}" if va else artist
        path = directory / f"{n:02}.flac"
        shutil.copyfile(template, path)
        tags = FLAC(path)
        tags["title"], tags["tracknumber"] = title, str(n)
        if credit:
            tags["artist"] = credit
        if artist:
            tags["albumartist"] = artist
        if album:
            tags["album"] = album
        if va:
            tags["compilation"] = "1"
        tags.save()
        items.append(Item.from_path(os.fsencode(path)))
        assert items[-1].length == 180
        tracks.append(TrackInfo(title=title, track_id=f"track-{n}", index=n,
                                artist=credit if va else "Zebra", length=180))
    info = AlbumInfo(tracks=tracks, album_id="test-release", data_source="MusicBrainz",
                     artist="Various Artists" if va else "Zebra", album="Home", va=va)
    task = ImportTask(None, [os.fsencode(directory)], items)
    with patch.object(match.metadata_plugins, "candidates", return_value=[info]) as search:
        task.lookup_candidates([])
        search.assert_called_once()
    assert len(task.candidates) == 1 and len(task.candidates[0].mapping) == count
    unit = scan.make_unit(str(directory), str(directory),
                          [os.fsdecode(i.path) for i in items], "album")
    assert unit["n_files"] == count and not unit["split_into_singletons"]
    decider = Decider(NetworkErrorRecorder(), auto_accept_distance=0.25, unit=unit)
    action, record = decider.decide_album(task)
    distance = float(task.candidates[0].distance)
    print(count, artist, album, round(distance, 4), action, record["guessed"])
    return action, record, distance


try:
    wav = Path(home.name) / "base.wav"
    template = wav.with_suffix(".flac")
    with wave.open(str(wav), "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes(180 * 8000 * 2))
    exe = Path(paths.BIN_DIR) / "flac.exe"
    subprocess.run([str(exe) if exe.exists() else "flac", "--silent",
                    "-o", str(template), str(wav)], check=True)
    conflicts = [decide(count, "Alpha") for count in (4, 12, 24)]
    for action, record, distance in conflicts:
        assert distance <= 0.25 and action == "skip", record
        assert record["status"] == "review" and "artist mismatch" in record["reason"]
        assert record["guessed"] == {"artist": "Alpha", "album": "Home"}
    assert decide(12, "Zebra", folder="Alpha")[0] == "apply"
    assert decide(12, "Various Artists", va=True)[0] == "apply"
    action, record, _ = decide(12, "", "")
    assert action == "skip" and record["guessed"] == {"artist": "Zebra", "album": "Home"}
    action, record, _ = decide(12, "Zebra", "Elsewhere")
    assert action == "skip" and record["guessed"]["album"] == "Elsewhere"
    assert decide(12, "Alpha", folder="Alpha")[0] == "apply-asis"
finally:
    home.cleanup()
