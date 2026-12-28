"""Stories 2.5/10.1/12.5: cleanup boundaries, active staging and real DB vetoes."""

import io
import os
import sqlite3
import sys
import tempfile
from contextlib import ExitStack, closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from musik import cleanup, paths, state


def put(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"fixture")
    return path


def run(root, **kwargs):
    output = io.StringIO()
    with redirect_stdout(output):
        rc = cleanup.cmd_cleanup(str(root), **kwargs)
    return rc, output.getvalue()


def decide(folder, status="auto", files=()):
    st = state.load()
    unit = {"path": str(folder), "files": [str(f) for f in files]}
    state.set_status(unit, status)
    state.put_unit(st, unit)
    state.save(st)


with tempfile.TemporaryDirectory(prefix="cleanup-") as tmp:
    os.environ["BEETSDIR"] = tmp
    base = Path(tmp)
    library = base / "library"
    incoming = library / "_incoming"
    staging = incoming / "musicgrabber"
    trash = library / "_trash"
    db = library / "beets-library.db"
    song = put(library / "Artist" / "Album" / "track.mp3")
    backup = put(library / "_backups" / "previous.zip")
    partial = put(staging / ".mg_staging" / "job" / "working.part")
    cfg = {"directory": str(library), "library": str(db),
           "musik": {"trash_dir": str(trash), "state_dir": str(base / "state")}}
    paths._config_data = lambda: cfg

    from beets import config
    from beets.library import Item
    from musik.engine import open_library

    config["library"] = str(db)
    config["directory"] = str(library)
    lib = open_library()
    try:
        lib.add(Item(title="Track", path=os.fsencode(song)))
    finally:
        lib._close()

    rc, preview = run(library, dry_run=True)
    stage_rc, stage_preview = run(incoming, keep_root=True, dry_run=True)
    assert rc == 1 and "would archive:" not in preview and "working.part" not in stage_preview, (
        preview, stage_preview)
    assert stage_rc == 0
    print("1) library root vetoes and active staging is absent from preview")

    put(trash / "old" / "note.txt")
    cover = put(library / "Artist" / "Other" / "cover.jpg")
    decide(cover.parent)
    decide(partial.parent)
    for root in (base, library, library / "Artist", cover.parent, backup.parent,
                 trash, trash / "old", partial.parent, partial.parent.parent):
        for dry in (True, False, False):
            rc, out = run(root, dry_run=dry)
            assert rc == 1 and "would archive:" not in out, (root, out)
    assert all(f.is_file() for f in (song, backup, partial, cover))
    print("2) ancestors, stock, backup, quarantine and direct dot paths veto")

    external = base / "External"
    album = external / "Artist" / "Album"
    nfo = put(album / "info.nfo")
    art = put(album / "cover.jpg")
    decide(album, "review-apply")
    for dest in (external, external / "nested", album, library / "Artist"):
        assert run(external, trash_base=str(dest))[0] == 1
    with patch.dict(cfg["musik"], trash_dir=str(external / "nested")):
        assert run(external)[0] == 1
    with patch.dict(cfg["musik"], backup_dir=str(album)):
        assert run(external)[0] == 1
    assert nfo.exists() and art.exists() and not (external / "nested").exists()
    print("3) overlapping configured and override destinations veto before creation")

    # Emulate both a source alias and a child link without Windows privileges.
    alias = incoming / "alias"
    alias.mkdir()
    decide(alias)
    realpath = os.path.realpath

    def redirect(path, **kw):
        return realpath(cover.parent if Path(path) == alias else path, **kw)

    with patch.object(os.path, "realpath", redirect):
        assert run(alias)[0] == 1
        assert run(incoming, keep_root=True)[0] == 0
        assert alias.is_dir() and cover.is_file()
    print("4) direct and nested aliases stay untouched")

    # A DB row for a missing track still protects the whole source.
    with closing(sqlite3.connect(db)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("INSERT INTO items(path) VALUES (?)", (os.fsencode(album / "moved.mp3"),))
        writer.commit()
        for dry in (True, False, False):
            rc, out = run(external, dry_run=dry)
            assert rc == 1 and "guard veto" in out and "would archive:" not in out, out
        assert nfo.is_file() and art.is_file()
        writer.execute("DELETE FROM items WHERE path = ?", (os.fsencode(album / "moved.mp3"),))
        writer.commit()
    with patch.dict(cfg, library=str(base / "missing.db")):
        assert run(external)[0] == 1 and nfo.exists()

    rc, out = run(external, dry_run=True)
    assert rc == 0 and str(nfo) in out and str(art) in out and art.is_file(), out
    assert not (trash / "manifest.csv").exists()
    # A downloader may start another job while the library is being read.
    def arrival(*args, **kwargs):
        put(album / "new.part")
        return 0, []

    with patch.object(cleanup.guard, "check_path", arrival):
        assert run(external)[0] == 1
        assert nfo.exists() and art.exists() and (album / "new.part").exists()
    (album / "new.part").rename(base / "saved.part")
    decide(album, "review-apply")
    assert run(external)[0] == 0 and not external.exists()
    assert len(list((trash / "source-cleanup").rglob("info.nfo"))) == 1
    assert len(list((trash / "source-cleanup").rglob("cover.jpg"))) == 1
    print("5) WAL and mismatched DB veto, completed external source archives once")

    multi = incoming / "windows" / "Double"
    put(multi / "CD1" / "tracks.sfv")
    put(multi / "CD2" / "lyrics.lrc")
    put(multi / ".albuminfo")
    transfer = put(multi / "CD2" / "new.flac.part")
    decide(multi, "auto", [multi / disc / "song.flac" for disc in ("CD1", "CD2")])
    assert run(multi)[0] == 0 and (multi / "CD1" / "tracks.sfv").exists()
    transfer.rename(base / "transfer.part")
    decide(multi, "auto", [multi / disc / "song.flac" for disc in ("CD1", "CD2")])
    assert run(multi)[0] == 0 and not multi.exists()
    assert len(list((trash / "source-cleanup").rglob(".albuminfo"))) == 1

    job = incoming / "fetch-example"
    put(job / "_fetch_job.json")
    put(job / "playlist.m3u8")
    decide(job, "duplicate")
    assert run(job)[0] == 0 and not job.exists()
    assert len(list((trash / "source-cleanup").rglob("_fetch_job.json"))) == 1

    # The real cmd_ingest runs twice with one review file still present.
    # Only unrelated import/network work is stubbed.
    from musik import asis, engine, fetch, ingest, musicgrabber, playlists, plex, scan, spool

    musicgrabber.ensure_staging_layout()
    anchors = [staging / name for name in ("Albums", "Playlists", "Singles")]
    assert all(d.is_dir() for d in anchors)
    done = put(staging / "Singles" / "Done" / "cover.jpg")
    decide(done.parent, "asis")
    nested = staging / "Albums" / "other-root"
    nested.mkdir()
    decide(nested)
    cfg["musik"]["ingest"] = {"roots": [str(staging), str(nested)]}
    hidden = put(staging / ".mg_staging" / "job" / "cover.nfo")
    hidden_empty = staging / ".mg_staging" / "fresh"
    hidden_empty.mkdir()
    decide(hidden_empty)
    active = put(staging / "work" / "downloading.part")
    beside = put(active.parent / "release.nfo")
    decide(active.parent)
    review = put(staging / "review" / "pending.mp3")
    review_info = put(review.parent / "info.nfo")
    decide(review.parent, "review", [review])
    unrelated = put(staging / "unknown" / "notes.txt")
    ignored = put(staging / "ignored" / "extra.sfv")
    decide(ignored.parent, "ignored")
    stale = put(staging / "reused" / "new.jpg")
    decide(stale.parent)
    os.utime(stale, (stale.stat().st_atime, stale.stat().st_mtime + 60))
    referenced = put(staging / "Albums" / "Referenced" / "album.nfo")
    decide(referenced.parent)
    protected = (partial, hidden, active, beside, review, review_info, unrelated,
                 ignored, stale, backup, cover, song)
    with ExitStack() as stack:
        for module, name, result in (
                (spool, "drain_and_execute", None), (playlists, "snapshot_ids", set()),
                (playlists, "repath", []), (playlists, "upload", []),
                (plex, "sync_library", (True, "ok")), (plex, "ensure_plexignore", []),
                (ingest, "_watchlist_playlist_plans", []), (scan, "cmd_scan", 0),
                (fetch, "prepare_units", []), (engine, "cmd_import", 0), (asis, "cmd_asis", 0)):
            stack.enter_context(patch.object(module, name, return_value=result))
        with closing(sqlite3.connect(db)) as writer:
            row = referenced.relative_to(library).as_posix().encode()
            writer.execute("INSERT INTO items(path) VALUES (?)", (row,))
            writer.commit()
            for _ in range(2):
                ingest.cmd_ingest(str(staging))
                assert referenced.exists() and done.exists()
                assert all(p.exists() for p in protected)
            writer.execute("DELETE FROM items WHERE path = ?", (row,))
            writer.commit()
        for _ in range(2):
            assert ingest.cmd_ingest(str(staging)) == 0
            assert all(p.exists() for p in protected)
            assert all(p.is_dir() for p in [staging, *anchors, nested, hidden_empty])
            assert not done.parent.exists() and not referenced.parent.exists()
    manifest = (trash / "manifest.csv").read_text(encoding="utf-8-sig")
    assert manifest.count("source-cleanup,") == 9, manifest
    print("6) real ingest honors DB veto, anchors, active and unconfirmed files on reruns")
