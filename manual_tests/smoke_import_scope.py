"""4.7: retry only the initial selection and never repair unrelated albums."""
from contextlib import ExitStack
from copy import deepcopy
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import Mock, patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths

home = tempfile.TemporaryDirectory()
root = Path(home.name)
os.environ["BEETSDIR"] = home.name
paths.CONFIG_FILE = str(root / "config.yaml")
from musik import asis, engine, report, review, scan, state
from beets import config
from beets.importer.tasks import ImportTask, SingletonImportTask
from beets.library import Item

music = root / "library"
config["library"] = str(root / "test.db")
config["directory"] = str(music)
config["plugins"] = []
config["threaded"] = False
config["paths"]["default"] = "$albumartist/$original_year - $album/$track $title"
config["paths"]["singleton"] = "Singles/$artist/$original_year - $title"
for option in ("resume", "incremental", "move", "write", "timid"):
    config["import"][option] = False
config["import"]["copy"] = True
config["import"]["autotag"] = True


def unit(name, status):
    path = str(root / name)
    return dict(path=path, import_path=path, status=status, files=[])


def batch(*units):
    return {"units": {state.norm_key(u["path"]): u for u in units}}


def selection():
    want = unit("want/a", "pending")
    limited = unit("want/b", "pending")
    excluded = unit("want/c", "network")
    outside = unit("other", "network")
    unmatched = unit("unmatched", "unmatched")
    st = batch(want, limited, excluded, outside, unmatched)
    untouched = deepcopy([limited, excluded, outside, unmatched])
    calls = []

    def run(lib, u, decider):
        calls.append(u["path"])
        status = "network" if len(calls) <= 2 else "auto"
        return {"status": status, "results": [{"status": status}]}

    with patch.object(state, "load", return_value=st), patch.object(engine, "run_unit_real", run):
        assert engine.cmd_import(only=str(root / "want"), excludes=[excluded["path"]],
                                 limit=1, rounds=3) == 0
        assert calls == [want["path"]] * 3, calls
        assert [limited, excluded, outside, unmatched] == untouched
        assert want["status"] == "auto"
        # A fresh selection per round would accidentally admit the second
        # network unit as soon as the first one succeeds.
        calls.clear()
        assert engine.cmd_import(statuses=["network"], limit=1, rounds=3) == 0
        assert calls == [outside["path"]] * 3 and excluded["status"] == "network"
        outside["status"] = "network"
        calls.clear()
        assert engine.cmd_retry(rounds=0) == 0
        assert set(calls) == {outside["path"], excluded["path"]} and len(calls) == 2, calls
        calls.clear()
        assert engine.cmd_retry(rounds=0, include_unmatched=True) == 0
        assert len(calls) == 3 and unmatched["path"] in calls, calls


def track(folder, title, year, original=0):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (title + ".wav")
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes(16000))
    item = Item.from_path(os.fsencode(path))
    item.artist = item.albumartist = "Alpha"
    item.album, item.title, item.year = folder.name, title, year
    item.original_year, item.track = original, 1
    item.write()
    return item


def years(lib):
    old = track(music / "Old", "Legacy", 1980)
    held = lib.add_album([old])
    stale = unit("earlier", "asis")
    wanted = unit("wanted", "pending")
    before = Path(os.fsdecode(old.path)).read_bytes()
    with patch.object(state, "load", return_value=batch(stale, wanted)), \
            patch.object(engine, "run_unit_real", return_value={"status": "auto", "results": [{}]}):
        assert engine.cmd_import(only=wanted["path"], rounds=0) == 0
    assert not lib.get_album(held.id).original_year, "unrelated album changed"
    for explicit, single, name, original in (
            (False, False, "Album", 0), (False, True, "Single", 0),
            (True, False, "Reissue", 1999), (True, True, "Explicit", 0),
            (True, False, "Fallback", 0)):
        config["threaded"] = single
        folder = root / name
        item = track(folder, name, 2025, original)
        u = scan.make_unit(str(folder), str(folder), [os.fsdecode(item.path)],
                           "loose" if single else "album")
        decider = Mock()
        decide = decider.decide_item if single else decider.decide_album
        def choose(task):
            assert not task.items[0].original_year, "source changed before decision"
            if decide.call_count == 1:
                return "skip", {"status": "network"}
            return "apply-asis", {"status": "asis"}

        decide.side_effect = choose
        task_type = SingletonImportTask if single else ImportTask
        with patch.object(state, "load", return_value=batch(stale, u)), \
                patch.object(engine, "build_decider", return_value=decider), \
                patch.object(task_type, "lookup_candidates", return_value=None), \
                patch.object(asis, "tags_complete", return_value=(True, "")):
            if explicit:
                assert asis.cmd_asis(only=str(folder), include_pending=True) == 0
            else:
                assert engine.cmd_import(only=str(folder), rounds=1) == 0
                assert decide.call_count == 2
        assert u["status"] == "asis", u
        saved, = [i for i in lib.items() if i.title == name]
        assert saved.original_year == (original or 2025), (name, saved.original_year)
        assert str(saved.original_year) in os.fsdecode(saved.path), saved.path
        assert Path(os.fsdecode(saved.path)).is_file()
        if not single:
            assert lib.get_album(saved.album_id).original_year == saved.original_year
        assert config["import"]["autotag"].get(bool)
        assert not lib.get_album(held.id).original_year
    assert not lib.get_item(old.id).original_year and lib.get_item(old.id).path == old.path
    assert Path(os.fsdecode(old.path)).read_bytes() == before


lib = engine.open_library()
try:
    with ExitStack() as stack:
        for module, name in ((state, "save"), (review, "write_review_csv"),
                             (review, "write_unidentified_csv"), (report, "write_import_report"),
                             (engine, "restrict_sources"), (engine.time, "sleep")):
            stack.enter_context(patch.object(module, name))
        stack.enter_context(patch.object(engine, "open_library", return_value=lib))
        stack.enter_context(patch.object(engine, "preflight", return_value={
            "musicbrainz": True, "discogs": True, "notes": []}))
        selection()
        years(lib)
finally:
    lib._close()
    home.cleanup()
