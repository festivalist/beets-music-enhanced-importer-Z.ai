"""12.9: restore from a live WAL database using only isolated fixtures."""
from contextlib import closing, redirect_stdout
import errno
from io import StringIO
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import patch
import zipfile

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, backup


def restore(archive, value):
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {"beets-library.db", "config.yaml", "state.json",
                                     "discogs_token.json", "beatport_token.json"}
        assert z.read("state.json") == b'{"units":{}}'
        assert yaml.safe_load(z.read("config.yaml"))["library"] == str(database)
        restored = z.extract("beets-library.db", tmp)
        with closing(sqlite3.connect(restored)) as db:
            assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert db.execute("SELECT id FROM items").fetchall() == [(value,)]


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    database = root / "library.db"
    dest = root / "backups"
    config = root / "config.yaml"
    config.write_text(yaml.safe_dump({"library": str(database), "directory": tmp,
                      "musik": {"backup_dir": str(dest), "state_dir": tmp}}), encoding="utf-8")
    (root / "state.json").write_text('{"units":{}}')
    for name in ("discogs_token.json", "beatport_token.json", "bot-jobs.json",
                 "telegram_token.json", "playlists/list.json", "track.flac"):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_bytes(b"{}")
    paths.CONFIG_FILE = backup.CONFIG_FILE = str(config)
    backup.PROJECT_DIR = tmp
    backup.DISCOGS_TOKEN_FILE = str(root / "discogs_token.json")
    with closing(sqlite3.connect(database)) as db, patch.object(
            backup.time, "strftime", return_value="20261218-121314"):
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE items (id INTEGER NOT NULL CHECK(id > 0))")
        db.execute("INSERT INTO items VALUES (42)")
        db.commit()
        assert Path(str(database) + "-wal").stat().st_size
        assert backup.cmd_snapshot() == 0
        first, = dest.glob("*.zip")
        restore(first, 42)
        original = first.read_bytes()
        with patch.object(zipfile.ZipFile, "write", side_effect=OSError(errno.ENOSPC, "full")):
            assert backup.cmd_snapshot(keep=1) == 1
        assert first.read_bytes() == original, "ENOSPC replaced the previous snapshot"
        restore(first, 42)

        with patch.object(zipfile.ZipFile, "write", side_effect=KeyboardInterrupt):
            try:
                backup.cmd_snapshot(keep=1)
            except KeyboardInterrupt:
                pass
            else:
                raise AssertionError("interrupt was swallowed")

        with patch.object(backup.os, "replace", side_effect=PermissionError("blocked")):
            assert backup.cmd_snapshot(keep=1) == 1

        write = zipfile.ZipFile.write

        def faulty_write(z, path, arcname):
            if arcname == "beets-library.db":
                z.writestr(arcname, b"not SQLite")
            else:
                write(z, path, arcname)

        with patch.object(zipfile.ZipFile, "write", faulty_write):
            assert backup.cmd_snapshot(keep=1) == 1
        with patch.object(zipfile.ZipFile, "write", return_value=None):
            assert backup.cmd_snapshot(keep=1) == 1
        # A readable SQLite file can still fail integrity_check.
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute("UPDATE items SET id=-1")
        db.commit()
        db.execute("PRAGMA ignore_check_constraints=OFF")
        assert db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
        assert backup.cmd_snapshot(keep=1) == 1
        assert list(dest.iterdir()) == [first] and first.read_bytes() == original

        db.execute("UPDATE items SET id=43")
        db.commit()
        assert backup.cmd_snapshot(keep=2) == 0
        second, = set(dest.glob("*.zip")) - {first}
        restore(first, 42)
        restore(second, 43)
        assert first.read_bytes() == original

        # Older archives can be valid. A broken or incomplete ZIP never
        # consumes a retention slot and isn't deleted by rotation.
        legacy = dest / "musik-snapshot-20260101-000000.zip"
        legacy.write_bytes(original)
        broken = dest / "musik-snapshot-20261101-010101.zip"
        broken.write_bytes(b"broken")
        incomplete = dest / "musik-snapshot-20261218-121314.zip"
        with zipfile.ZipFile(incomplete, "w") as z, zipfile.ZipFile(first) as good:
            z.writestr("beets-library.db", good.read("beets-library.db"))
        with redirect_stdout(StringIO()) as out:
            assert backup.cmd_snapshot(list_only=True) == 0
        assert "3 snapshot(s)" in out.getvalue(), out.getvalue()
        assert set(backup._list_snapshots(dest)) == {legacy.name, first.name, second.name}
        db.execute("UPDATE items SET id=44")
        db.commit()
        assert backup.cmd_snapshot(keep=2) == 0
        assert broken.read_bytes() == b"broken" and incomplete.exists()
        assert not legacy.exists() and not first.exists()
        valid = backup._list_snapshots(dest)
        assert len(valid) == 2 and valid[0] == second.name, valid
        restore(second, 43)
        restore(dest / valid[1], 44)

        # Before the first import, state and both optional tokens may be absent.
        for name in ("discogs_token.json", "beatport_token.json", "state.json"):
            (root / name).rename(root / (name + ".disabled"))
        assert backup.cmd_snapshot(keep=1) == 0
        latest, = backup._list_snapshots(dest)
        with zipfile.ZipFile(dest / latest) as z:
            assert set(z.namelist()) == {"beets-library.db", "config.yaml"}
        print("12.9: DB, config, optional state and source tokens restored. "
              "Back up jobs, playlists and audio separately.")
