"""8.11: run cmd.exe against a disposable share and controlled subprocesses."""
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from musik import cleanup, paths, scan


def run(script, *folders, **env):
    return subprocess.run(
        ["cmd.exe", "/d", "/c", script, *folders], cwd=base,
        env=dict(os.environ, MUSIK_DROP=str(base), **env),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, timeout=20)


def prepare(name, old, new):
    source = (ROOT / name).read_text()
    assert old in source
    (base / name).write_text(source.replace(old, new))


with tempfile.TemporaryDirectory(prefix="musik drop ") as tmp:
    base = Path(tmp)
    zone = base / "_incoming" / "windows"
    zone.mkdir(parents=True)
    if os.name != "nt":
        print("Windows batch smoke requires cmd.exe")
        sys.exit(0)

    fake = f'"{sys.executable}" fake.py'
    (base / "fake.py").write_text("""
import os, sys, time
from pathlib import Path
src, dst = map(Path, sys.argv[1:3])
(dst / 'track.mp3').touch()
if src.name == 'interrupt':
    Path('ready').touch()
    while not Path('resume').exists():
        time.sleep(.02)
    sys.exit(9)
sys.exit(int(src.name))
""")
    prepare("drop-here.bat", 'robocopy "%SRC%"', fake + ' "%SRC%"')
    for folder in [*map(str, range(9)), "interrupt", "Rock & Pop!"]:
        (base / folder).mkdir()
    result = run("drop-here.bat", "8", "1")
    assert result.returncode and not (zone / "8").exists(), result.stdout
    assert (zone / "1" / "track.mp3").exists()
    for code in range(8):
        result = run("drop-here.bat", str(code))
        assert result.returncode == 0 and (zone / str(code)).exists(), result.stdout
    assert (zone / "1-2" / "track.mp3").exists()

    before = scan.collect_audio_tree(str(zone))
    with ThreadPoolExecutor(1) as pool:
        copying = pool.submit(run, "drop-here.bat", "interrupt")
        try:
            deadline = time.monotonic() + 10
            while not (base / "ready").exists():
                assert not copying.done() and time.monotonic() < deadline
                time.sleep(.02)
            assert scan.collect_audio_tree(str(zone)) == before
            parts = list(zone.glob(".drop-*"))
            assert len(parts) == 2 and all((p / "track.mp3").exists() for p in parts)
            # Packaging can arrive before audio in a nested folder.
            for part in parts:
                (part / "disc").mkdir()
                (part / "disc" / "cover.nfo").touch()
            cfg = {"directory": str(base), "musik": {"trash_dir": str(base / "_trash"),
                                                     "state_dir": str(base / "state")}}
            output = io.StringIO()
            with patch.object(paths, "_config_data", return_value=cfg), redirect_stdout(output):
                assert cleanup.cmd_cleanup(str(zone), dry_run=True, keep_root=True) == 0, output.getvalue()
            assert "cover.nfo" not in output.getvalue(), output.getvalue()
        finally:
            (base / "resume").touch()
        assert copying.result().returncode and not (zone / "interrupt").exists()

    # Real Robocopy, including shell metacharacters and spaces.
    album = "Rock & Pop!"
    (base / album / "song.flac").write_bytes(b"fixture")
    (base / "drop-here.bat").write_bytes((ROOT / "drop-here.bat").read_bytes())
    result = run("drop-here.bat", album)
    assert result.returncode == 0 and (zone / album / "song.flac").read_bytes() == b"fixture", result.stdout

    (base / "musik.py").write_text("""
import os, sys
with open('calls', 'a') as log:
    print(sys.argv[1], file=log)
sys.exit(1 if sys.argv[1] == os.environ['FAIL'] else 0)
""")
    prepare("import-here.bat", r"%TOOLDIR%\.venv\Scripts\python.exe", sys.executable)
    calls = base / "calls"
    cycle = ["scan", "import", "review", "cleanup", "report"]
    steps = ["session-begin", *cycle, *cycle, "summary"]
    for fail in [*dict.fromkeys(steps), ""]:
        calls.write_text("")
        result = run("import-here.bat", "1", "2", FAIL=fail)
        actual = calls.read_text().splitlines()
        assert bool(result.returncode) == bool(fail), (actual, result.stdout)
        assert actual == (steps if not fail else steps[:steps.index(fail)+1]), actual
