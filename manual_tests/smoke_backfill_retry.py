"""Story 5.15. Run the Bash entry point with a private beets double."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


# This file also serves as the temporary beets.ui and the sleep observer.
def main(args):
    from musik import paths

    step, = args
    assert Path(os.environ["BEETSDIR"]) == Path.cwd()
    assert Path(paths.state_dir()) == Path.cwd() / "private state"
    check_lock(False)
    calls = Path("calls")
    with calls.open("a") as out:
        print(step, file=out)
    if step == "lastgenre" and os.environ.get("FAIL_ONCE") and len(calls.read_text().splitlines()) == 1:
        sys.exit("database is locked")
    sys.exit(int(os.environ[step]))


def check_lock(free):
    result = subprocess.run([sys.executable, "-m", "beets.ui", "check"])
    assert result.returncode == (0 if free else 75), result


def exercise():
    from run_smokes import _find_bash

    src = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        for folder in ("musik", "beets", "manual_tests"):
            (root / folder).mkdir()
        for name in ("musik/__init__.py", "musik/paths.py", "musik/backfill.py",
                     "manual_tests/backfill_retry.sh"):
            shutil.copyfile(src / name, root / name)
        (root / "beets/__init__.py").touch()
        shutil.copyfile(__file__, root / "beets/ui.py")
        (root / "config.yaml").write_text(json.dumps({"musik": {"state_dir": str(root / "private state")}}))
        # Verify the lock from separate processes during each wait.
        sleeper = root / "observer.sh"
        sleeper.write_text('sleep() { "$MUSIK_PYTHON" -m beets.ui sleep; }\n', newline="\n")
        env = dict(os.environ, MUSIK_CONFIG_FILE=str(root / "config.yaml"),
                   MUSIK_PYTHON=Path(sys.executable).as_posix(), MUSIK_BACKFILL_ATTEMPTS="2",
                   MUSIK_BACKFILL_DELAY="0", MUSIK_BACKFILL_LOG="test.log",
                   MUSIK_BACKFILL_PROBE="", BASH_ENV="observer.sh")
        env.pop("FAIL_ONCE", None)
        env.pop("HELD", None)

        def run(genre, art, expected, steps, waits, **extra):
            for name in ("calls", "waits"):
                (root / name).write_text("")
            result = subprocess.run([_find_bash(), "manual_tests/backfill_retry.sh"],
                                    cwd=root, env=dict(env, lastgenre=str(genre), fetchart=str(art), **extra),
                                    capture_output=True, text=True, timeout=40)
            assert result.returncode == expected, result
            assert (root / "calls").read_text().splitlines() == steps.split(), result
            assert len((root / "waits").read_text()) == waits, result
            assert f"lastgenre={genre} fetchart={art}" in result.stdout, result
            return result

        # A separate holder must exclude both commands, including retries.
        holder = subprocess.Popen([sys.executable, "-m", "beets.ui", "hold"], cwd=root,
                                  env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            assert holder.stdout.readline().strip() == b"held"
            busy = run(75, 75, 75, "", 2, HELD="1")
            assert "ingest.lock belegt" in busy.stderr
        finally:
            holder.communicate(b"\n", timeout=10)
        run(0, 0, 0, "lastgenre lastgenre fetchart", 1, FAIL_ONCE="1")
        run(75, 0, 75, "lastgenre lastgenre fetchart", 1)
        run(0, 75, 75, "lastgenre fetchart fetchart", 1)
        run(2, 1, 2, "lastgenre fetchart", 0)
        run(0, 0, 3, "lastgenre fetchart", 0, MUSIK_BACKFILL_PROBE="beets/ui.py")


if __name__ == "__main__":
    if Path(__file__).name != "ui.py":
        exercise()
    elif len(sys.argv) == 1:
        sys.exit(3)
    else:
        from musik import paths
        if sys.argv[1] == "sleep":
            check_lock(not os.environ.get("HELD"))
            with open("waits", "a") as out:
                out.write(".")
        else:
            with paths.ingest_lock() as locked:
                if not locked:
                    sys.exit(75)
                if sys.argv[1] == "hold":
                    print("held", flush=True)
                    input()
