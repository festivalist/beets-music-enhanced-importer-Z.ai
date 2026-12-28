# -*- coding: utf-8 -*-
"""Run the whole smoke suite (manual_tests/smoke_*.py) as subprocesses.

Run:  python manual_tests/run_smokes.py [name-filter ...]
Story 6.6: ein Einstiegspunkt für CI und für den Pi-Nachlauf — jede
Smoke-Datei läuft isoliert (eigener Interpreter, utf-8 erzwingen),
Output erscheint nur bei Fehlern komplett. Exit 1, wenn ein Smoke fails.

Story 6.13: Each test gets a disposable project and home. Only source
files and the requested test are copied. Python networking is limited
to loopback. A smoke needing config.yaml uses _smoke_support.py.
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _find_bash() -> str:
    """bash for .sh smokes. On Windows the PATH 'bash' is often WSL's
    System32 stub (no distro -> instant fail); prefer Git Bash."""
    found = shutil.which("bash")
    if found and not (os.name == "nt" and "system32" in found.lower()):
        return found
    if os.name == "nt":
        for cand in (
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "PortableGit", "bin", "bash.exe"),
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files (x86)\Git\bin\bash.exe",
        ):
            if os.path.isfile(cand):
                return cand
    return found or "bash"


# Include local edits and new modules, even outside Git (e.g. a Pi archive).
# Never copy an entire project directory, venv, state or credential file.
SOURCES = (
    "musik.py", "musik/*.py", "musik/monitor.html", "install.sh",
    "install.d/*.sh", "install.d/lib/*.sh", "install.d/lib/*.py",
    "install.d/lib/musik-ingest-timer", "install.d/lib/musik-fs-snapshot",
    "musicgrabber/.env.example", "musicgrabber/docker-compose.yml",
    "drop-here.bat", "import-here.bat", "manual_tests/_smoke_*.py",
    "manual_tests/run_smokes.py", "manual_tests/backfill_retry.sh",
    "manual_tests/monitor_jobs.cjs",
)


def _sources(root):
    for pattern in SOURCES:
        for path in root.glob(pattern):
            if path.is_file() and path.resolve() == path:
                yield path.relative_to(root)


def _run_one(root, sources, name, private, tools):
    project = private / "src"
    home = private / "home"
    home.mkdir()
    for relative in (*sources, Path("manual_tests") / name):
        source = root / relative
        if source.resolve() != source:
            raise ValueError(f"linked smoke input: {relative}")
        dest = project / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)

    # Don't inherit PYTHONPATH, service credentials, proxies or shell startup
    # scripts. Keep the venv interpreter, not the checkout's package imports.
    guard = private / "guard"
    guard.mkdir()
    shutil.copyfile(project / "manual_tests/_smoke_network.py", guard / "sitecustomize.py")
    env = {key: os.environ[key] for key in (
        "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE",
        "LANG", "LC_ALL", "USER", "USERNAME", "PROCESSOR_ARCHITECTURE",
    ) if key in os.environ}
    env.update(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home),
               LOCALAPPDATA=str(home), TMP=str(home), TEMP=str(home), TMPDIR=home.as_posix(),
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONNOUSERSITE="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(guard),
               BEETSDIR=str(project), MUSIK_CONFIG_FILE=str(project / "config.yaml"),
               TEST_PY=Path(sys.executable).as_posix(), NO_PROXY="*")
    bash = _find_bash()
    if os.name == "nt" and os.path.isabs(bash):
        env["PATH"] = os.path.dirname(bash) + os.pathsep + env["PATH"]
    if tools.is_dir():
        env["PATH"] = str(tools) + os.pathsep + env["PATH"]
    interpreter = bash if name.endswith(".sh") else sys.executable
    return subprocess.run([interpreter, str(project / "manual_tests" / name)],
                          cwd=project, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def main(argv: list[str]) -> int:
    filters = [a.lower() for a in argv]
    smokes = sorted(
        f for f in os.listdir(HERE)
        if f.startswith("smoke_") and f.endswith((".py", ".sh"))
        and all(x in f.lower() for x in filters)
    )
    if not smokes:
        print("no smoke files matched:", filters or "(all)")
        return 2

    root = Path(ROOT).resolve()
    sources = list(_sources(root))
    failed: list[str] = []
    timings: list[tuple[str, float]] = []
    tools = root / "bin"
    suite = tempfile.gettempdir()
    for name in smokes:
        start = time.monotonic()
        # smoke_quality deliberately creates paths beyond MAX_PATH.
        # Use extended paths for cleanup only, keeping Git Bash compatible.
        parent = suite
        if os.name == "nt" and not suite.startswith("\\\\"):
            parent = "\\\\?\\" + suite
        with tempfile.TemporaryDirectory(prefix="musik-", dir=parent) as private:
            proc = _run_one(root, sources, name, Path(suite) / Path(private).name, tools)
        dur = time.monotonic() - start
        timings.append((name, dur))
        if proc.returncode != 0:
            failed.append(name)
            print(f"FAIL  {name}  ({dur:.1f}s)")
            out = (proc.stdout or "") + (proc.stderr or "")
            tail = out.strip().splitlines()[-30:]
            for line in tail:
                print("      " + line)
        else:
            print(f"pass  {name}  ({dur:.1f}s)")

    print("-" * 60)
    print(f"{len(smokes) - len(failed)}/{len(smokes)} smoke file(s) passed"
          f" in {sum(d for _, d in timings):.1f}s")
    if failed:
        print("failed:", ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
