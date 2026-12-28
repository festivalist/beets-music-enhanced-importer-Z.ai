"""6.15: Windows path syntax only. Never open a network share."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik.scan import openable
from beets.util import syspath


def check(path, expected):
    actual = openable(path)
    assert actual == expected, (actual[:40], expected[:40])
    assert openable(actual) == actual, actual


check("Album", os.path.abspath("Album"))
if os.name == "nt":
    for root in ("\\\\server.invalid\\Musik\\", "C:\\Musik\\"):
        short = root + "Björk\\水.flac"
        check(short, short)
        check(syspath(short), syspath(short))
        for size in (240, 241, 300):
            prefix = root + "a" * 100 + "\\"
            path = prefix.ljust(size - len(".flac"), "空") + ".flac"
            assert len(path) == size
            expected = syspath(path) if size > 240 else path
            check(path, expected)
            check(syspath(path), syspath(path))
        supplementary = root + "🎵" * 120 + ".flac"
        check(supplementary, syspath(supplementary))
else:
    check("//server/Musik/" + "水" * 250, os.path.abspath("//server/Musik/" + "水" * 250))
print("6.15: absolute paths, Unicode and repeated conversion OK")
