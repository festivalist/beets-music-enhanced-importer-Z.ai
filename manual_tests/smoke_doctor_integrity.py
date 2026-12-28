"""Story 12.6: real temporary beets rows, no live services or state."""
import errno
import os
import sys
import tempfile
from contextlib import ExitStack, nullcontext
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, doctor, engine, report, fetch, cli, guard
from beets import config
from beets.library import Item


def exercise(root):
    db = root / "library.db"
    settings = dict(directory=str(root), library=str(db))
    for key, value in settings.items():
        config[key].set(value)
    paths._config_data = lambda: settings
    paths.CONFIG_FILE = str(root / "config.yaml")
    Path(paths.CONFIG_FILE).write_text("{}", encoding="utf-8")
    paths.state_dir = lambda: str(root)
    engine.setup_beets = lambda: None
    lib = engine.open_library()
    stack.callback(lib._close)
    engine.open_library = lambda: lib
    fetch.tool_versions = lambda: {}
    doctor.reports_dir = lambda: str(root)
    doctor.state_mod.load = lambda: {}
    doctor.state_mod.save = lambda st: None
    doctor.plex_section_findings = lambda root: []
    doctor.plex_ignore_findings = lambda: []
    doctor._fix_plexignore = lambda: []
    check_audio = doctor.check_audio
    doctor.check_audio = lambda items, *args, **kw: check_audio([], *args, **kw)
    report.write_import_report = lambda st: "isolated"

    def add(name):
        item = Item(path=os.fsencode(root / name))
        lib.add(item)
        return item.id

    track = root / "track.mp3"
    track.touch()
    iid = add(track.name)
    original = os.stat
    for code in (errno.EIO, errno.EACCES):
        def faulty(path, *args, **kwargs):
            if os.fsdecode(path) == str(track):
                raise OSError(code, os.strerror(code))
            return original(path, *args, **kwargs)

        # Windows' native isfile bypasses Python's os.stat.
        with patch("os.stat", faulty), patch("os.path.isfile", side_effect=lambda p: p != str(track)):
            rc = doctor.cmd_doctor(quick=True, fix=True)
            assert lib.get_item(iid) is not None, "doctor removed an inaccessible file"
            assert rc != 0
            result = report.verify({}, fix=True)
            assert result["items_missing_path"] == 0 and result["errors"]
            assert lib.get_item(iid) is not None

    def gate():
        return cli._run(["report", "--verify"])

    assert gate() == 0
    with patch.object(guard, "_check_mount", side_effect=guard.GuardError("no mount")):
        assert gate() != 0 and doctor.cmd_doctor(fix=True) != 0
    missing = add("gone.mp3")
    with lib.transaction() as tx:
        tx.mutate("UPDATE items SET path=? WHERE id=?", (b"track.mp3", iid))
    assert gate() != 0 and doctor.cmd_doctor(quick=True) != 0
    with patch.object(paths, "ingest_lock", return_value=nullcontext(False)):
        assert doctor.cmd_doctor(fix=True) != 0
        assert lib.get_item(missing)

    def move():
        item = lib.get_item(missing)
        item.path = os.fsencode(root / "new.mp3")
        item.store()
        return nullcontext(True)

    with patch.object(paths, "ingest_lock", move):
        assert doctor.cmd_doctor(fix=True) != 0
        assert lib.get_item(missing)

    def restore():
        (root / "new.mp3").touch()
        return nullcontext(True)

    with patch.object(paths, "ingest_lock", restore):
        assert report.verify({}, fix=True)["errors"]
        assert lib.get_item(missing)
    assert gate() == 0
    first = add("lost.mp3")
    second = add("another.mp3")
    result = report.verify({}, fix=True)
    assert result["errors"] and result["removed_dead_items"] == 0
    assert lib.get_item(first) and lib.get_item(second)
    (root / "another.mp3").touch()
    result = report.verify({}, fix=True)
    assert result["removed_dead_items"] == 1, result
    assert not lib.get_item(first) and lib.get_item(second) and gate() == 0
    last = add("last.mp3")
    assert doctor.cmd_doctor(fix=True) != 0
    assert not lib.get_item(last) and doctor.cmd_doctor(quick=True) == 0
    assert lib.get_item(iid) and track.exists()

    # A late error on row two must roll back row one as well.
    for n in range(20):
        name = f"ok-{n}.mp3"
        (root / name).touch()
        add(name)
    one, two = add("one.mp3"), add("two.mp3")
    remove = Item.remove
    calls = []

    def fail_second(item, **kwargs):
        calls.append(item.id)
        if len(calls) == 2:
            raise OSError(errno.EIO, "late failure")
        remove(item, **kwargs)

    with patch.object(Item, "remove", fail_second):
        result = report.verify({}, fix=True)
    assert len(calls) == 2 and result["errors"] and not result["removed_dead_items"]
    assert lib.get_item(one) and lib.get_item(two)


with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
    exercise(Path(folder))
