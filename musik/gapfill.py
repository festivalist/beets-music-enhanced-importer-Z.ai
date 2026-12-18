"""Shared file and metadata identity checks for upgrade targets."""
import os
import re
from . import paths, scan, state


def tokens(value: str) -> list[str]:
    # Keep order, repeats, non-ASCII letters and parenthesized versions.
    return re.findall(r"[^\W_]+", value.casefold())


class LibraryFiles:
    """The same physical file can only prove one position. Exclude staging
    and quarantine even when they are inside the configured library."""

    def __init__(self, lib):
        self.root = state.norm_key(os.path.realpath(os.fsdecode(lib.directory)))
        self.excluded = [state.norm_key(os.path.realpath(p))
                         for p in (paths.incoming_path(), paths.trash_path())]

    def identity(self, item):
        path = os.path.realpath(os.fsdecode(item.path))
        key = state.norm_key(path)
        if (not state.path_under(key, self.root)
                or any(state.path_under(key, p) for p in self.excluded)
                or not os.path.isfile(scan.openable(path)) or not scan.readable_file(path)):
            return None
        try:
            stat = os.stat(scan.openable(path))
        except OSError:
            return None
        return (stat.st_dev, stat.st_ino) if stat.st_ino else key
