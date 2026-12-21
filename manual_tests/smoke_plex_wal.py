"""14.12: exercise both sync hooks on a disposable SQLite copy, offline."""
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import engine, ingest, playlists, plex
from beets import config

cfg = dict(url="http://plex", token="T", scan_defer_max=30, scan_defer_poll=1)


def exercise(folder):
    db = Path(folder, "copy.db")
    original = Path(folder, "empty.db")
    config["library"] = str(original)
    config["directory"] = folder
    config["plugins"] = []
    engine.open_library()._close()
    config["library"] = str(db)
    with closing(sqlite3.connect(original)) as src, closing(sqlite3.connect(db)) as dst:
        src.backup(dst)
        assert dst.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)

    def run(action):
        def inner(root, before):
            action()
            plex.sync_library(before)
            return 0

        with patch.object(ingest, "_ingest_run", inner):
            assert plex.run_with_sync(ingest.cmd_ingest) == 0

    with (patch.object(plex, "plex_config", return_value=cfg),
          patch.object(plex, "state_dir", return_value=folder),
          patch.object(plex, "_resolve_section", return_value=("7", "Music")),
          patch.object(plex.requests, "get") as sessions,
          patch.object(plex.requests, "post") as post,
          patch.object(plex.time, "sleep", side_effect=AssertionError("unexpected wait"))):
        sessions.return_value.status_code = 200
        sessions.return_value.text = '<MediaContainer size="0"/>'
        post.side_effect = [Mock(status_code=s, text="") for s in (503, 200, 200, 200)]
        old = playlists.library_token()
        with closing(sqlite3.connect(db, isolation_level=None)) as writer:
            def checkpoint():
                assert writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone() == (0, 0, 0)

            run(lambda: writer.execute("SELECT * FROM items").fetchall())
            assert old != playlists.library_token(), "file token must reproduce WAL churn"
            assert not post.called and not sessions.called
            run(lambda: writer.execute("INSERT INTO items(id,title) VALUES (1, 'song')"))
            assert post.call_count == 1 and plex.has_pending_refresh()
            sessions.return_value.text = '<MediaContainer size="1"/>'
            run(checkpoint)
            assert post.call_count == 1 and plex.has_pending_refresh()
            sessions.return_value.text = '<MediaContainer size="0"/>'
            run(lambda: None)
            assert post.call_count == 2 and not plex.has_pending_refresh()
            run(lambda: None)
            assert post.call_count == 2
            run(lambda: writer.execute("UPDATE items SET title='new'"))
            assert post.call_count == 3
            run(checkpoint)
            assert post.call_count == 3
            run(lambda: writer.execute("DELETE FROM items"))
            assert post.call_count == 4
            writer.execute("BEGIN")
            run(lambda: writer.execute("INSERT INTO items(title) VALUES ('rollback')"))
            writer.rollback()
            assert post.call_count == 4
        run(lambda: None)
        assert post.call_count == 4 and not plex.has_pending_refresh()
        if "--bench" in sys.argv:
            with closing(sqlite3.connect(db)) as writer:
                writer.executemany("INSERT INTO items(path,title,artist,album) VALUES (?,?,?,?)",
                                   ((f"Band/Album/{i}.flac".encode(), str(i), "Band", "Album")
                                    for i in range(42000)))
                writer.commit()
            start = time.perf_counter()
            run(lambda: None)
            print(f"42000 items, idle command: {time.perf_counter() - start:.3f}s")
            assert post.call_count == 4


plex.bootstrap()
with TemporaryDirectory() as folder:
    exercise(folder)
