"""Story 3.6. Use real beets duplicates and temporary audio, never the live DB."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths

home = tempfile.TemporaryDirectory()
root = Path(home.name)
os.environ["BEETSDIR"] = home.name
paths.CONFIG_FILE = str(root / "config.yaml")
music = root / "library"
incoming = root / "_incoming"
paths._config_data = lambda: {"musik": {"incoming_dir": str(incoming),
    "state_dir": str(root / "state"), "trash_dir": str(root / "_trash")}}
from musik import dedupe, engine, trash
from musik.session import MusikSession
from beets import config
from beets.importer.actions import Action, DuplicateAction
from beets.importer.tasks import ImportTask, SingletonImportTask
from beets.library import Album, Item

config["directory"] = str(music)
config["library"] = str(root / "test.db")
lib = engine.open_library()


def track(folder, n, edition="edition", kind="album", suffix=".wav"):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (str(n) + suffix)
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes([n, 0]) * 8000)
    return Item(path=os.fsencode(path), album="Example", albumartist="Alpha",
                title=f"Quartz {n}", artist="Alpha", track=n, disc=1, length=1,
                mb_albumid=edition, mb_trackid=f"recording-{n}", albumtype=kind,
                format="MP3", bitrate=96000)


def main():
    held = lib.add_album([track(music / "held", i, suffix=".mp3") for i in (1, 2, 3)])
    original = {i.id: i.path for i in held.items()}
    new = track(incoming / "one", 1)
    task = ImportTask(None, [new.path], [new])
    task.set_choice(Action.ASIS)
    matches = list(task.find_duplicates(lib))
    assert [a.id for a in matches] == [held.id], matches
    session = MusikSession(lib, None, [], False)
    with patch.object(trash, "trash_files") as moves, patch.object(Item, "remove") as drop, \
            patch.object(Album, "remove") as remove_album:
        result = session.get_duplicate_action(task, matches)
        assert not (moves.called or drop.called or remove_album.called), (moves.call_args, drop.call_count)
        assert result == DuplicateAction.SKIP and not session.duplicate_losers
        single = SingletonImportTask(None, new)
        assert session._singleton_dupe(single, None)
        assert session.deferred_duplicate and not session.duplicate_losers
        moves.assert_not_called()
        drop.assert_not_called()
    assert {i.id: i.path for i in held.items()} == original
    for label, total, edition, kind, expected in (
            ("full", 3, "edition", "album", True),
            ("bonus", 4, "edition", "album", False),
            ("other", 3, "edition-b", "album", False),
            ("ep", 3, "edition", "ep", False),
            ("short", 2, "edition", "album", False)):
        tracks = [track(incoming / label, n, edition, kind) for n in range(1, total + 1)]
        assert dedupe.covers_album(tracks, held.items()) == expected, label
        if label == "full":
            tracks[-1].mb_trackid = "alternative-take"
            assert not dedupe.covers_album(tracks, held.items())
        if label == "bonus":
            assert not dedupe.covers_album(held.items(), tracks)
    second = lib.add_album([track(music / "single", 1)])
    for member in (list(held.items())[0], list(second.items())[0]):
        member["acoustid_fingerprint"] = "shared-full-test-fingerprint"
        member.store()
    with patch.object(engine, "open_library", return_value=lib), \
            patch.object(trash, "trash_files") as moves:
        assert dedupe.cmd_dedupe() == 0
        assert dedupe.cmd_dedupe(fingerprint=True, apply=True) == 0
        moves.assert_not_called()
    assert len(list(second.items())) == 1
    assert {i.id: i.path for i in held.items()} == original

    # 6.11: a missing/corrupt high tier cannot displace the only readable row.
    from musik import trash_journal as journal
    survivor = track(music / "kept", 8)
    other = track(music / "other", 8, suffix=".flac")
    for row in (survivor, other):
        row["acoustid_fingerprint"] = "same-full-singleton"
        lib.add(row)
    path = Path(os.fsdecode(other.path))
    path.write_bytes(b"corrupt")
    with patch.object(trash, "trash_files") as moves:
        assert dedupe._dedupe_fingerprint(lib, apply=True) == 0
        other.path = os.fsencode(path.with_name("missing.flac"))
        other.store()
        assert dedupe._dedupe_fingerprint(lib, apply=True) == 0
        other.path = survivor.path
        other.store()
        assert dedupe._dedupe_fingerprint(lib, apply=True) == 0
        moves.assert_not_called()
    assert lib.get_item(survivor.id) and Path(os.fsdecode(survivor.path)).is_file()
    other.path = track(music / "other", 8, suffix=".mp3").path
    other.store()
    with patch.object(trash, "trash_files", return_value=[]):
        try:
            dedupe._dedupe_fingerprint(lib, apply=True)
        except OSError as exc:
            assert "not confirmed" in str(exc), exc
        else:
            raise AssertionError("accepted empty move result")
    assert lib.get_item(other.id) and lib.get_item(survivor.id)
    assert journal.pending(journal.switch_path())
    with patch.object(Item, "remove", side_effect=OSError("DB failure")):
        try:
            dedupe._dedupe_fingerprint(lib, apply=True)
        except OSError as exc:
            assert "DB failure" in str(exc)
        else:
            raise AssertionError("ignored failed row removal")
    assert lib.get_item(survivor.id) and Path(os.fsdecode(survivor.path)).is_file()
    assert dedupe._dedupe_fingerprint(lib, apply=True) == 0
    assert lib.get_item(other.id) is None and lib.get_item(survivor.id)
    assert not journal.pending(journal.switch_path())


try:
    main()
finally:
    lib._close()
    home.cleanup()
print("album upgrade checks passed")
