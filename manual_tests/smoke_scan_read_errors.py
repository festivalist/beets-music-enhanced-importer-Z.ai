"""6.14: real WAV files, transient access failures and stale scan evidence."""
import errno
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths, scan, engine, trash, trash_journal, asis, state


def audio(path):
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 8000, 0, "NONE", ""))
        f.writeframes(bytes(16000))


def unit():
    result = scan.make_unit(str(folder), str(folder), [str(a), str(b)], "album")
    return json.loads(json.dumps(result))


def once(error):
    original = scan.mutagen.File
    failures = [error]

    def read(path, *args, **kwargs):
        if os.path.samefile(path, b) and failures:
            raise failures.pop()
        return original(path, *args, **kwargs)

    return patch.object(scan.mutagen, "File", side_effect=read)


with tempfile.TemporaryDirectory() as tmp:
    paths._config_data = lambda: {"musik": {"trash_dir": str(Path(tmp) / "_trash")}}
    folder = Path(tmp) / "album"
    folder.mkdir()
    a, b = folder / "a.wav", folder / "b.wav"
    audio(a)
    audio(b)
    for error in (OSError(errno.EIO, "I/O"), PermissionError(errno.EACCES, "denied"),
                  scan.mutagen.MutagenError(OSError(errno.EIO, "wrapped")),
                  RuntimeError("unexpected parser failure")):
        with once(error):
            u = unit()
        assert scan.readable_file(str(b))
        with patch.object(trash, "trash_files", return_value=[]) as move:
            engine.trash_unreadable(u, "import")
            move.assert_not_called()
        assert u["status"] == "error" and str(b) in u["read_errors"], u
        assert not u["unreadable_files"]
        with patch.object(engine, "MusikSession") as session:
            outcome = engine.run_unit_real(None, u, None)
            engine.merge_result(u, outcome)
            assert u["status"] == "error" and "rescan" in u["reason"]
            session.assert_not_called()
        saved = {"album": unit()}
        scan.merge_unit(saved, "album", u)
        assert saved["album"]["status"] == "error"
        scan.merge_unit(saved, "album", unit())
        assert saved["album"]["status"] == "pending"
        assert not saved["album"]["read_errors"] and saved["album"]["n_files"] == 2

    def broken():
        b.write_bytes(b"not a wave file")
        u = unit()
        assert u["status"] == "pending" and u["unreadable_files"] == [str(b)], u
        assert u["files"] == [str(a)] and u["path"] == str(folder)
        return u

    for mode in ("recovered", "replaced", "legacy", "access", "parser"):
        u = broken()
        if mode == "recovered":
            audio(b)
        elif mode == "replaced":
            # Same bytes, same mtime, different file identity.
            other = folder / "replacement"
            other.write_bytes(b.read_bytes())
            os.utime(other, ns=(b.stat().st_atime_ns, b.stat().st_mtime_ns))
            os.replace(other, b)
        elif mode == "legacy":
            del u["corrupt_evidence"]
        with patch.object(trash, "trash_files") as move:
            if mode == "access":
                with once(PermissionError(errno.EACCES, "denied")):
                    engine.trash_unreadable(u, "asis")
            elif mode == "parser":
                with patch.object(scan, "_format_error", return_value="different error"):
                    engine.trash_unreadable(u, "import")
            else:
                engine.trash_unreadable(u, "import")
            move.assert_not_called()
        assert b.exists() and u["status"] == "error" and u["read_errors"], mode

    # Recovery during a session must not be overwritten by its success.
    for mode in ("import", "asis"):
        u = broken()
        with patch.object(engine, "setup_beets"), patch.object(engine, "open_library"), \
                patch.object(engine, "restrict_sources"), patch.object(engine, "fill_empty_original_years", return_value=0), \
                patch.object(state, "load", return_value={"units": {"album": u}}), \
                patch.object(state, "save"), patch.object(asis, "tags_complete", return_value=(True, "")), \
                patch("musik.session.va_gate_unit", return_value=("", "")), \
                patch("musik.session.MusikSession.run", side_effect=lambda: audio(b)) as run, \
                patch.object(trash, "trash_files") as move:
            if mode == "import":
                engine.merge_result(u, engine.run_unit_real(None, u, None))
            else:
                assert asis.cmd_asis(include_pending=True) == 0
            run.assert_called_once()
            move.assert_not_called()
        assert u["status"] == "error" and scan.readable_file(str(b)), u

    u = broken()
    prepare = trash_journal.prepare

    def replace_before_move(*args, **kwargs):
        data = prepare(*args, **kwargs)
        audio(b)
        return data

    with patch.object(trash_journal, "prepare", side_effect=replace_before_move):
        assert engine.trash_unreadable(u, "asis") == 0
    assert u["status"] == "error" and scan.readable_file(str(b))
    assert trash_journal.pending() is None

    u = broken()
    assert engine.trash_unreadable(u, "import") == 1
    archived = list((Path(tmp) / "_trash" / "corrupt").rglob(b.name))
    assert len(archived) == 1 and archived[0].read_bytes() == b"not a wave file"
    assert not b.exists() and scan.readable_file(str(a))
    print("6.14: access failures, rescan, replacement and confirmed quarantine OK")
