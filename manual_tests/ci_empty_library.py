"""Initialize only the disposable library of a fresh CI installation."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import paths


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("CI fixture only")
    paths.bootstrap()
    from musik import engine

    root = Path.home() / "Music"
    db = root / "beets-library.db"
    database, directory = engine.library_paths()
    if (Path(database) != db or Path(directory) != root or root.is_symlink()
            or not root.is_dir() or os.path.lexists(db)):
        raise SystemExit("Expected a fresh installation in ~/Music")
    lib = engine.open_library()
    if not db.is_file() or len(lib.items()):
        raise SystemExit("Expected an empty beets database")


if __name__ == "__main__":
    main()
