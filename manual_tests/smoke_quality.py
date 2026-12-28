# -*- coding: utf-8 -*-
"""Quality, alias and failure checks (6.11) and long-path routing (6.2).

Run:  python manual_tests/smoke_quality.py
A swallowed mutagen read error on a >260-char Windows path would score a
lossless file tier 0 — and the duplicate resolver would trash the wrong
copy. This verifies score() routes through scan.openable().
"""

import os
import sys
import tempfile
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musik import quality as Q  # noqa: E402

from musik import session

with tempfile.TemporaryDirectory() as folder:
    good = os.path.join(folder, "good.wav")
    with wave.open(good, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes(16000))
    missing = os.path.join(folder, "missing.flac")
    corrupt = os.path.join(folder, "broken.flac")
    Path(corrupt).write_bytes(b"broken")
    assert Q.score(missing) < Q.score(good), (Q.score(missing), Q.score(good))
    assert Q.score_files([good]) == Q.score(good)
    with patch.object(Q, "_decodes", return_value=False):
        assert Q.score_files([good]) == Q.INVALID
    assert Q.score(corrupt) == Q.score(missing) == (0, 0, 0, 0)
    assert Q.score_files([good, missing]) == Q.score(missing)
    assert Q.score_files([good, good]) == Q.score(missing)
    held = SimpleNamespace(artist="Alpha", title="Quartz", length=1, path=good)
    s = session.MusikSession.__new__(session.MusikSession)
    s.lib = SimpleNamespace(items=lambda: [held])
    alias = os.path.join(folder, ".", "good.wav")
    for path in (missing, corrupt, good, alias):
        s.duplicate_losers = []
        s.deferred_duplicate = ""
        task = SimpleNamespace(item=SimpleNamespace(**dict(vars(held), path=path)),
                               is_album=False)
        assert s._singleton_dupe(task, None) and s.deferred_duplicate
        assert not s.duplicate_losers
        assert s.get_duplicate_action(task, [held]) == session.DuplicateAction.SKIP
    with patch.object(Q.mutagen, "File", side_effect=PermissionError()):
        assert Q.score(good) == (0, 0, 0, 0)
    with patch("musik.trash.trash_files", return_value=[]) as move:
        s.duplicate_losers = [alias]
        s.deferred_duplicate = ""
        s.archive_duplicates({"import_path": folder}, "alias")
        move.assert_not_called()
        assert s.deferred_duplicate
        copy = os.path.join(folder, "copy.wav")
        Path(copy).write_bytes(Path(good).read_bytes())
        s.deferred_duplicate = ""
        s.duplicate_losers = []
        task.item.path = copy
        assert s._singleton_dupe(task, None) and s.duplicate_losers == [copy]
        s.archive_duplicates({"import_path": folder}, "empty move")
        assert s.deferred_duplicate and Path(copy).exists()
        move.assert_called_once()
    assert Path(good).exists()

# 2) a >240-char path must reach mutagen WITH the \\?\ prefix on Windows
#    (openable() only prefixes long paths — short ones pass through as-is)
tmp = tempfile.mkdtemp()
target = os.path.join(tmp, "x" * 200 + ".flac")
open(Q.openable(target), "wb").close()
captured = []
real_file = Q.mutagen.File


def fake_file(p, *a, **kw):
    captured.append(p)
    return None


Q.mutagen.File = fake_file
try:
    Q.score(target)
finally:
    Q.mutagen.File = real_file
assert captured, "mutagen.File was never called"
if os.name == "nt":
    assert captured[0].startswith("\\\\?\\"), f"no long-path prefix: {captured[0]}"
else:
    assert captured[0] == target
print(f"2) mutagen receives openable()-routed path OK ({captured[0][:40]}...)")

# 3) a genuinely >260-char path must not raise out of score()
deep = os.path.join(tmp, *(("d" * 40,) * 6))
long_path = os.path.join(deep, "f" * 50 + ".flac")
try:
    if os.name == "nt":
        os.makedirs(Q.openable(deep))
        open(Q.openable(long_path), "wb").close()
    else:
        os.makedirs(deep)
        open(long_path, "wb").close()
    s = Q.score(long_path)
    assert len(s) == 4
    print(f"3) >260-char path scores without crash OK {s}")
except OSError as e:
    print(f"3) skipped — cannot create long path here ({e})")

print("smoke_quality: all assertions passed")
