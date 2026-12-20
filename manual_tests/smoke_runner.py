"""6.13: run a disposable checkout containing fake local data through the runner."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DATA = ("config.yaml", "beets-library.db", "library.blb", "state/state.json",
        "reports/local.md", "cookies.txt", "telegram_token.json", "musicgrabber/.env")


def probe():
    sys.path.insert(0, str(ROOT))
    from musik import paths

    assert Path.cwd().resolve() == ROOT == Path(paths.PROJECT_DIR).resolve()
    assert Path(os.environ["BEETSDIR"]).resolve() == ROOT
    assert Path(paths.CONFIG_FILE).resolve() == ROOT / "config.yaml"
    assert Path(paths.state_dir()).resolve() == ROOT / "state"
    assert Path(paths.reports_dir()).resolve() == ROOT / "reports"
    assert "MUSIK_DROP" not in os.environ
    for name in DATA:
        target = ROOT / name
        assert not target.exists(), name
        target.parent.mkdir(exist_ok=True)
        target.write_text("test data")
    # Use audit events so a broken guard cannot send a packet to the Internet.
    for event, args in [("socket.getaddrinfo", ("example.invalid", 443, 0, 0, 0)),
                        ("socket.connect", (None, ("192.0.2.1", 443))),
                        ("socket.sendto", (None, ("2001:db8::1", 53)))]:
        try:
            sys.audit(event, *args)
        except PermissionError:
            continue
        raise AssertionError(f"unblocked {event}")
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        with socket.create_connection(server.getsockname(), timeout=2):
            server.accept()[0].close()


def exercise():
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "developer checkout"
        tests = source / "manual_tests"
        tests.mkdir(parents=True)
        (source / "musik").mkdir()
        for name in ("musik/__init__.py", "musik/paths.py", "manual_tests/run_smokes.py",
                     "manual_tests/_smoke_network.py"):
            shutil.copyfile(ROOT / name, source / name)
        for name in DATA:
            path = source / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("sentinel")
        for suffix in ("one", "two"):
            shutil.copyfile(__file__, tests / f"smoke_probe_{suffix}.py")
        env = dict(os.environ, MUSIK_CONFIG_FILE=str(source / "config.yaml"),
                   MUSIK_DROP=str(source), PYTHONPATH=str(source), BEETSDIR=str(source))
        result = subprocess.run([sys.executable, "manual_tests/run_smokes.py", "probe"],
                                env=env, cwd=source, capture_output=True, text=True, timeout=60)
        assert all((source / name).read_text() == "sentinel" for name in DATA)
        assert result.returncode == 0 and "2/2" in result.stdout, result


if __name__ == "__main__":
    if Path(__file__).name.startswith("smoke_probe_"):
        probe()
    else:
        exercise()
