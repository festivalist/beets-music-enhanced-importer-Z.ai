"""12.7 — audio coverage, decoder deadlines and positive-cache provenance."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import doctor


class Item:
    def __init__(self, path):
        self.path = os.fsencode(path)

    def get(self, name):
        return "old fingerprint"


with tempfile.TemporaryDirectory() as tmp:
    wav, flac = Path(tmp, "a.wav"), Path(tmp, "b.flac")
    wav.write_bytes(b"old")
    flac.write_bytes(b"bad")
    items = [Item(wav), Item(flac)]
    key = os.path.normcase(str(wav))
    legacy = {key: f"{int(wav.stat().st_mtime)}:3"}
    tools = {}
    with patch.object(doctor, "FLAC_EXE", ""), patch.object(doctor, "FPCALC", ""), \
            patch("shutil.which", side_effect=tools.get), patch("subprocess.run") as run:
        bad, notes, cache = doctor.check_audio(items, legacy, quick=True)
        assert not run.called and not bad and len(notes) == 2 and not cache, (notes, cache)
        tools.update(fpcalc="/usr/bin/fpcalc", flac="/usr/bin/flac")
        ok = SimpleNamespace(returncode=0, stdout="FINGERPRINT=test", stderr="")
        failure = SimpleNamespace(returncode=1, stdout="", stderr="bad stream")
        run.side_effect = [ok, failure]
        t = 1700000000100000000
        os.utime(wav, ns=(t, t))
        bad, notes, cache = doctor.check_audio(items, {key: "1700000000:3"}, quick=True)
        assert run.call_count == 2 and len(bad) == 1 and not notes and list(cache) == [key]
        assert run.call_args_list[0].args[0][0] == tools["fpcalc"]
        assert all(0 < c.kwargs["timeout"] <= 120 for c in run.call_args_list)
        assert "fpcalc" in str(cache[key])
        run.reset_mock()
        run.side_effect = None
        run.return_value = ok
        assert doctor.check_audio(items[:1], cache, True) == ([], [], cache)
        assert not run.called
        wrong = {key: cache[key].replace("fpcalc-sample", "flac-test")}
        assert doctor.check_audio(items[:1], wrong, True) == ([], [], cache)
        assert run.call_count == 1
        run.reset_mock()
        doctor.check_audio(items[:1], cache, False)
        assert run.call_count == 1
        wav.write_bytes(b"new")
        os.utime(wav, ns=(t, t + 100000000))
        _, _, fresh = doctor.check_audio(items[:1], cache, True)
        assert run.call_count == 2 and fresh != cache
        run.side_effect = subprocess.TimeoutExpired("fpcalc", 120)
        bad, notes, cache = doctor.check_audio(items[:1], fresh, False)
        assert not bad and "timeout" in notes[0] and not cache
        run.side_effect = PermissionError("access denied")
        bad, notes, cache = doctor.check_audio(items[:1], {}, True)
        assert not bad and notes and not cache

        run.side_effect = None
        run.return_value = SimpleNamespace(returncode=0, stdout="FINGERPRINT=", stderr="")
        bad, notes, cache = doctor.check_audio(items[:1], {}, True)
        assert not bad and notes and not cache

        def change_during_test(*args, **kwargs):
            wav.write_bytes(b"changed")
            return ok

        run.side_effect = change_during_test
        bad, notes, cache = doctor.check_audio(items[:1], {}, True)
        assert not bad and notes and not cache

    # Optional integration check with actual tools and synthetic audio only.
    encoder = doctor._audio_tool(doctor.FLAC_EXE, "flac")
    if encoder and doctor._audio_tool(doctor.FPCALC, "fpcalc"):
        with wave.open(str(wav), "wb") as stream:
            stream.setparams((1, 2, 44100, 0, "NONE", ""))
            # Longer than fpcalc's default sample, even for EOF-sensitive builds.
            stream.writeframes(bytes(44100 * 2 * 125))
        good = Path(tmp, "good.flac")
        subprocess.run([encoder, "-s", "-o", str(good), str(wav)], check=True, timeout=30)
        stats = {}
        batch = items + [Item(good)]
        bad, notes, cache = doctor.check_audio(batch, {}, False, stats=stats)
        assert len(bad) == 1 and str(flac) in bad[0] and not notes, (bad, notes)
        assert len(cache) == 2 and stats == {"flac": 2, "fpcalc": 1, "cached": 0}
        doctor.check_audio(batch, cache, True, stats=stats)
        assert stats == {"flac": 1, "fpcalc": 0, "cached": 2}

print("doctor audio OK")
