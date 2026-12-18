"""Story 3.4: exercise the real upgrade gate on disposable, generated FLACs."""
import math
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from musik import paths, upgrades as U
paths.bootstrap()
import acoustid
from mutagen.flac import FLAC


def audio(path, seed):
    # Different chord progressions of exactly the same length.
    rng = random.Random(seed)
    rate = 11025
    wav = path.with_suffix(".wav")
    with wave.open(str(wav), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        for _ in range(16):
            freq = 220 * 2 ** (rng.randrange(24) / 12)
            phase = math.tau * freq / rate
            samples = [int(9000 * (math.sin(i * phase) + math.sin(1.5 * i * phase)))
                       for i in range(rate)]
            stream.writeframes(struct.pack(f"<{rate}h", *samples))
    subprocess.run(["flac", "--silent", "-o", str(path), str(wav)], check=True)


def title(path, value):
    tags = FLAC(path)
    tags["title"] = value
    tags.save()


def exercise(root):
    old, new, other = (root / f"{n}.flac" for n in ("original", "candidate", "other"))
    audio(old, 42)
    audio(other, 17)
    shutil.copyfile(old, new)
    candidate = dict(path=str(old), length=16, title="Song", artist="Band",
                     album="Record", albumartist="Various Artists")
    pairs = [(16.0, b"new"), (16.0, b"old")]
    with patch.object(acoustid, "fingerprint_file", side_effect=pairs), patch.object(
            acoustid, "compare_fingerprints", return_value=.95) as compare:
        assert U._fp_similarity(str(new), str(old)) == .95, "fingerprint pairs not compared"
        compare.assert_called_once_with(*pairs)

    def rejected(staged=new, **changes):
        path = staged
        before = path.read_bytes()
        verdict, why = U._gate_file(str(path), {**candidate, **changes})
        assert verdict != "ready" and why, (path, changes, verdict, why)
        assert before == path.read_bytes(), "rejected audio was modified"

    with patch.object(acoustid, "fingerprint_file", return_value=pairs[0]), patch.object(
            acoustid, "compare_fingerprints", return_value=.99) as compare:
        for version in ("Remix", "Radio Edit", "Live at the Arena", "Extended Mix"):
            title(new, f"Song ({version})")
            rejected()
        title(new, "Song (Blue Remix)")
        rejected(title="Song (Red Remix)")
        title(new, "Song")
        rejected(title="Song (Live)")
        rejected(source_title="Song - Club Remix")
        live = root / "Song - Live.flac"
        shutil.copyfile(new, live)
        rejected(live)
        rejected(path="")
        rejected(length=0)
        rejected(length=float("nan"))
        rejected(length=40)
        rejected(path=str(root / "absent.flac"))
        broken = root / "broken.flac"
        broken.write_bytes(b"not audio")
        rejected(broken)
        rejected(path=str(broken))
        rejected(old)
        compare.assert_not_called()
        with patch.dict(sys.modules, acoustid=None):
            rejected()
        compare.return_value = .3
        rejected(other)
        compare.return_value = float("nan")
        rejected()
        compare.side_effect = RuntimeError("decoder failed")
        rejected()
        compare.side_effect = None
        compare.return_value = .99
        with patch.object(FLAC, "save", side_effect=OSError("disk full")):
            rejected()
        with patch.object(FLAC, "save", return_value=None):
            rejected()
        assert U._gate_file(str(new), candidate)[0] == "ready"
        assert FLAC(new)["artist"] == ["Band"]
    if not acoustid.have_chromaprint:
        assert not sys.platform.startswith("linux"), "native libchromaprint required"
        rejected()
        print("No Chromaprint library, verified fail-closed behavior")
        return
    shutil.copyfile(old, new)
    same = U._fp_similarity(str(new), str(old))
    different = U._fp_similarity(str(other), str(old))
    print("Native scores:", same, different)
    assert same is not None and different is not None and different < .7 <= same
    rejected(other)
    assert U._gate_file(str(new), candidate)[0] == "ready"
    assert FLAC(new)["title"] == ["Song"] and FLAC(new)["artist"] == ["Band"]
    assert FLAC(new)["albumartist"] == ["Various Artists"]
    assert "artist" not in FLAC(old)


with tempfile.TemporaryDirectory() as tmp:
    exercise(Path(tmp))
print("upgrade identity checks passed")
