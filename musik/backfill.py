"""One beets invocation for manual_tests/backfill_retry.sh."""

import sys
from pathlib import Path

from . import paths


def main(step: str) -> int:
    if step not in ("lastgenre", "fetchart"):
        return 2
    config = Path(paths.PROJECT_DIR) / "config.yaml"
    if not config.is_file() or Path(paths.CONFIG_FILE).resolve() != config.resolve():
        sys.exit("Backfill braucht dieselbe config.yaml für beets und musik.")
    with paths.ingest_lock() as locked:
        if not locked:
            print(f"{step}: ingest.lock belegt", file=sys.stderr)
            return 75
        # The writer itself owns the lock, even if its shell is stopped.
        # Each attempt has a fresh interpreter, just like python -m beets.
        from beets.ui import main as beet

        return beet([step]) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else 2)
