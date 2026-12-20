"""14.10: compare the 6.10 scan and indexed lookup on a disposable beets DB."""
import gc
import os
from pathlib import Path
import sqlite3
from statistics import median
import sys
import tempfile
import time
import tracemalloc
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, engine, session
from beets import config
from beets.dbcore.db import Results
from beets.library import Item


def scan(lib, pair):
    return lib.items()


def decide(lib, artist, title, **extra):
    s = session.MusikSession.__new__(session.MusikSession)
    s.lib = lib
    s.deferred_duplicate = ""
    s.duplicate_losers = []
    source = SimpleNamespace(artist=artist, title=title, path=os.fsencode(new),
                             length=200, **extra)
    skip = s._singleton_dupe(SimpleNamespace(item=source), None)
    return skip, s.deferred_duplicate, s.duplicate_losers


def check(artist, title, ids, action, **extra):
    def run(lookup):
        selected = []
        compared = []

        def observed(lib, pair):
            for item in lookup(lib, pair):
                if [session._singleton_name(item.artist),
                        session._singleton_name(item.title)] == pair:
                    selected.append(item.id)
                yield item

        def quality(src, dst):
            compared.append((src, dst))
            return False if Path(dst[0]).is_file() else None

        with patch.object(session, "_singleton_candidates", observed), \
                patch.object(session.quality, "better", quality):
            result = decide(lib, artist, title, **extra)
        return sorted(selected), compared, result

    reference = run(scan)
    actual = run(session._singleton_candidates)
    assert actual == reference, (reference, actual)
    selected, compared, (skip, reason, losers) = actual
    assert selected == ids, actual
    assert ("review" if reason else "duplicate" if skip else "pass") == action, actual
    assert losers == ([str(new)] if action == "duplicate" else []), actual
    if action == "duplicate":
        assert compared == [([str(new)], [str(held)])], actual


def measure(lookup, repeat):
    count = 0
    original = Results._make_model

    def counted(*args, **kwargs):
        nonlocal count
        count += 1
        return original(*args, **kwargs)

    def trial():
        nonlocal count
        lib._musik_singletons = None
        gc.collect()
        count = 0
        start = time.perf_counter()
        for i in range(repeat):
            assert decide(lib, "Absent", "Missing") == (False, "", [])
            if i == 0:
                cached = lib._musik_singletons
            elif lookup is not scan:
                assert cached is not None and lib._musik_singletons is cached
        elapsed = time.perf_counter() - start
        assert count == (2000 * repeat if lookup is scan else 0), count
        return elapsed

    with patch.object(session, "_singleton_candidates", lookup), \
            patch.object(Results, "_make_model", counted):
        elapsed = median(trial() for _ in range(3))
        # Measure Python allocations separately so tracing doesn't inflate timings.
        tracemalloc.start()
        try:
            trial()
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
    print(f"{lookup.__name__} x{repeat}: {count} models, {elapsed*1000:.1f} ms, "
          f"{peak / 1024:.0f} KiB peak")


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    new, held = base / "new.flac", base / "held.mp3"
    new.touch()
    held.touch()
    db = base / "test.db"
    config["library"] = str(db)
    config["directory"] = tmp
    config["plugins"] = []
    lib = engine.open_library()
    try:
        conn = lib._connection()
        conn.execute("PRAGMA journal_mode=WAL")
        check("水", "空", [], "pass")
        seed = Item(artist="水", title="空", path=os.fsencode(held), length=200)
        lib.add(seed)
        check("水", "空", [seed.id], "duplicate")
        check("甲", "乙", [], "pass")
        held.rename(base / "away")
        check("水", "空", [seed.id], "review")
        (base / "away").rename(held)
        check("水", "空", [seed.id], "duplicate")
        seed.artist, seed.title = "Café", "Quartz (Live)"
        seed.store()
        check("水", "空", [], "pass")
        check("CAFE\u0301", " quartz (live) ", [seed.id], "duplicate")
        check("Café", "Quartz", [], "pass")
        check("Café", "Quartz (Live)", [seed.id], "review", album_id=42)
        with lib.transaction():
            conn.execute("UPDATE items SET title='Transient'")
            check("Café", "Transient", [seed.id], "duplicate")
            conn.rollback()
        check("Café", "Transient", [], "pass")
        other = sqlite3.connect(db)
        try:
            # Commit between reading cached IDs and fetching the candidate.
            fetch = lib.items

            def concurrent_change(query=None):
                rows = fetch(query)
                if query is not None:
                    with other:
                        other.execute("UPDATE items SET title='Changed'")
                return rows

            with patch.object(lib, "items", concurrent_change):
                assert decide(lib, "Café", "Quartz (Live)") == (False, "", [])
            check("Café", "Changed", [seed.id], "duplicate")
            with other:
                other.execute("UPDATE items SET title='Quartz', albumartist='Various Artists'")
            check("Café", "Quartz (Live)", [], "pass")
            check("Café", "Quartz", [seed.id], "review", albumartist="Solo")
            with other:
                second = other.execute("INSERT INTO items (artist,title,length,path) "
                                       "SELECT artist,title,length,path FROM items").lastrowid
            check("Café", "Quartz", [seed.id, second], "review")
            with other:
                other.execute("DELETE FROM items WHERE id=?", (second,))
            check("Café", "Quartz", [seed.id], "duplicate")
        finally:
            other.close()

        # Copy one complete row 1,999 times, as in the original benchmark.
        cols = ",".join('"' + row[1] + '"' for row in conn.execute(
            "PRAGMA table_info(items)") if row[1] != "id")
        with conn:
            conn.executemany(f"INSERT INTO items ({cols}) SELECT {cols} FROM items WHERE id=?",
                             [(seed.id,)] * 1999)
        check("Café", "Quartz", [r[0] for r in conn.execute(
            "SELECT id FROM items ORDER BY id LIMIT 2")], "review")
        for repeat in (1, 4):
            for lookup in (scan, session._singleton_candidates):
                measure(lookup, repeat)
    finally:
        lib._close()
