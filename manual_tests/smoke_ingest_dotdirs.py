"""Smoke test (Story 10.1): Versteckte Verzeichnisse sind für den Ingest unsichtbar.

MusicGrabber 4.4 arbeitet pro Download-Job in `{music_dir}/.mg_staging/<job>/`
= `_incoming/musicgrabber/.mg_staging/…`. Ohne Guard würde der Ingest
halbfertige Downloads als Units sehen und Cleanup könnte laufenden
Jobs ihre Metadaten entziehen. Regel (global): Verzeichnisse
mit Dot-Präfix werden vom Ingest weder eingelesen noch angefasst.
"""
import os
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

root = os.path.join(tempfile.gettempdir(), "musik_dotdirs_test")
shutil.rmtree(root, ignore_errors=True)

def touch(*parts):
    p = os.path.join(root, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        # minimal valid 8-bit mono PCM WAV so scan's readability check passes
        data = b"\x80" * 64
        header = (
            b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE"
            + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 8000, 1, 8)
            + b"data" + struct.pack("<I", len(data))
        )
        f.write(header + data)
    return p

# --- Szene: MG-Staging neben einem fertigen Drop (exakt das 4.4-Bild) ---
real = touch("Albums", "The Beatles", "1965 - Help!", "01 - Help.wav")
staged = touch(".mg_staging", "job-abc", "Singles", "An Artist", "01 - Half Done.wav")
touch(".mg_staging", "job-abc", ".meta.json")
touch(".mg_staging", "job-def", "cover.nfo")
touch("Albums", "The Beatles", "1965 - Help!", "cover.nfo")  # junk-Sweep-Futter

from musik import scan

# 1) classify: nur die echte Unit — nichts aus .mg_staging
units, notes = scan.classify(root)
assert len(units) == 1, f"erwartet 1 Unit, got {len(units)}: {units}"
assert "The Beatles" in units[0]["path"] and ".mg_staging" not in units[0]["path"]
assert all(".mg_staging" not in f for u in units for f in u["files"])
print("classify ok: .mg_staging erzeugt keine Units")

# 2) collect_audio_tree: nur sichtbare Audio-Dateien
tree = scan.collect_audio_tree(root)
assert tree == [os.path.normcase(os.path.normpath(real))] or tree == [real], f"collect_audio_tree falsch: {tree}"
print("collect_audio_tree ok: versteckte Audio-Dateien unsichtbar")

# Cleanup is exercised through the real ingest in smoke_cleanup_staging.
assert os.path.isfile(staged)
assert os.path.isfile(os.path.join(root, ".mg_staging", "job-def", "cover.nfo"))

shutil.rmtree(root, ignore_errors=True)
print("INGEST DOT-DIRS SMOKE TEST PASSED")
