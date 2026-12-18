"""Audio quality scoring: used to decide which duplicate copy survives."""

import os
import stat
import subprocess
import math
import shutil

import mutagen

from .scan import openable

# Rough fidelity tiers: lossless > modern lossy > mp3-era lossy.
FORMAT_TIER = {
    ".flac": 6, ".ape": 6, ".wv": 6, ".alac": 6,
    ".aiff": 5, ".aif": 5, ".wav": 5,
    ".opus": 4, ".ogg": 4, ".oga": 4,
    ".m4a": 3, ".aac": 3, ".mpc": 3, ".m4b": 3,
    ".mp3": 2, ".wma": 1, ".asf": 1,
}


def score(path: str) -> tuple:
    """Comparable quality tuple for one audio file. Higher is better."""
    ext = os.path.splitext(path)[1].lower()
    tier = FORMAT_TIER.get(ext, 0)
    bitrate = sample_rate = bits = 0
    try:
        # openable(): >260-char Windows paths must still score — a swallowed
        # read error here would silently rank a lossless file tier 0 and
        # trash the wrong duplicate.
        m = mutagen.File(openable(path))
        if m is not None:
            info = m.info
            bitrate = int(getattr(info, "bitrate", 0) or 0)
            sample_rate = int(getattr(info, "sample_rate", 0) or 0)
            bits = int(getattr(info, "bits_per_sample", 0) or 0)
    except Exception:
        pass
    return (tier, bits, sample_rate, bitrate)


def score_files(paths: list[str]) -> tuple:
    """Quality of a unit/album = its best file."""
    best = (0, 0, 0, 0)
    for p in paths:
        s = score(p)
        if s > best:
            best = s
    return best


def better(new_paths: list[str], old_paths: list[str]) -> bool:
    """True only if the new copy is strictly better than the old one."""
    return score_files(new_paths) > score_files(old_paths)


INVALID = (0, 0, 0, 0)


def _verified_score(path: str) -> tuple:
    """Comparable quality tuple for one audio file. Higher is better."""
    ext = os.path.splitext(path)[1].lower()
    tier = FORMAT_TIER.get(ext, 0)
    try:
        m = mutagen.File(openable(path))
        if m is None:
            return INVALID
        info = m.info
        if not math.isfinite(info.length) or info.length <= 0 or not tier:
            return INVALID
        bitrate = int(getattr(info, "bitrate", 0) or 0)
        sample_rate = int(getattr(info, "sample_rate", 0) or 0)
        bits = int(getattr(info, "bits_per_sample", 0) or 0)
        if sample_rate <= 0 and bitrate <= 0:
            return INVALID
    except Exception:
        return INVALID
    return (tier, bits, sample_rate, bitrate)


def _decodes(name):
    """Mutagen can parse headers even when the audio payload is broken."""
    if name.lower().endswith(".flac"):
        from .doctor import _decode_test
        exe = shutil.which("flac")
        return bool(exe) and _decode_test(exe, ["-t", "--totally-silent"], name) is None
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", name,
         "-map", "0:a:0", "-f", "null", "-"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def verified_scores(paths, *, decode=True):
    """All participants must be readable, distinct and free of link aliases."""
    seen = set()
    scores = []
    try:
        for path in paths:
            name = openable(path)
            st = os.lstat(name)
            identity = (st.st_dev, st.st_ino)
            if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
                    or not st.st_ino or identity in seen
                    or os.path.normcase(os.path.realpath(name)) !=
                    os.path.normcase(os.path.abspath(name))):
                return []
            seen.add(identity)
            value = _verified_score(path)
            if value == INVALID or (decode and not _decodes(name)):
                return []
            after = os.stat(name)
            if (not os.path.samestat(st, after) or st.st_size != after.st_size
                    or st.st_mtime_ns != after.st_mtime_ns):
                return []
            scores.append(value)
    except (OSError, ValueError):
        return []
    return scores


def verified_better(new_paths: list[str], old_paths: list[str]) -> bool | None:
    """None means neither side may be discarded."""
    scores = verified_scores(new_paths + old_paths)
    if not scores or not new_paths or not old_paths:
        return None
    return max(scores[:len(new_paths)]) > max(scores[len(new_paths):])


def describe(s: tuple) -> str:
    tier, bits, rate, br = s
    return f"tier{tier}/{bits or '-'}bit/{rate or '-'}Hz/{br // 1000 if br else '-'}kbps"
