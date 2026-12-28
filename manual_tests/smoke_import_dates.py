"""4.9: actual As-is imports must agree on tag, database and destination."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import date

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, engine
from beets import config
from mutagen.oggopus import OggOpus

assert engine.compact_date(20240229) == date(2024, 2, 29)
for value in (0, 2024, 20230229, 20241301, 20240100, 202401011):
    assert engine.compact_date(value) is None
assert engine.compact_date(20240229, 1, 0) is None
assert engine.compact_date(20240229, 2, 28) is None

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    music = root / "library"
    config["library"] = str(root / "test.db")
    config["directory"] = str(music)
    config["plugins"] = []
    config["threaded"] = False
    config["paths"]["default"] = "$albumartist/$original_year - $album/$track $title"
    config["paths"]["singleton"] = "Singles/$artist/$year - $title"
    for opt in ("move", "resume", "incremental", "autotag"):
        config["import"][opt] = False
    config["import"]["copy"] = True
    config["import"]["write"] = True
    ffmpeg = shutil.which("ffmpeg") or str(Path(paths.BIN_DIR) / "ffmpeg.exe")
    if not Path(ffmpeg).is_file():
        print("ffmpeg unavailable, calendar checks only")
        sys.exit(0)
    template = root / "sample.opus"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                    "sine=duration=2", "-c:a", "libopus", str(template)], check=True)
    lib = engine.open_library()
    try:
        for single, album, original in [(True, "Single", ""), (False, "Album", "1998"),
                                        (False, "EP", "20000229")]:
            src = root / album
            src.mkdir()
            for n in range(1, 2 if single else 4):
                path = src / f"{n}.opus"
                shutil.copyfile(template, path)
                raw = OggOpus(path)
                raw["date"] = "20240229"
                if original:
                    raw["originaldate"] = original
                raw["artist"] = raw["albumartist"] = "Example"
                raw["title"] = album + str(n)
                raw["album"] = album
                raw["tracknumber"] = str(n)
                raw["testtag"] = "keep"
                raw.save()
            for repeat in range(2):
                session = engine.MusikSession(lib, None, [str(src)], single)
                session.run()
                saved = [it for it in lib.items() if it.title.startswith(album)]
                assert len(saved) == (1 if single else 3), len(saved)
                for it in saved:
                    assert (it.year, it.month, it.day) == (2024, 2, 29)
                    year = int(original[:4] or "2024")
                    assert it.original_year == year
                    target = Path(os.fsdecode(it.path))
                    assert target.is_relative_to(music) and str(year) in str(target)
                    tags = OggOpus(target)
                    assert tags["date"] == ["2024-02-29"], (album, tags["date"])
                    assert tags["testtag"] == ["keep"]
                    if original:
                        assert tags["originaldate"] == ["1998" if year == 1998 else "2000-02-29"]
                    assert OggOpus(src / "1.opus")["date"] == ["20240229"]
                assert all(os.path.isfile(it.path) for it in lib.items())
    finally:
        lib._close()
