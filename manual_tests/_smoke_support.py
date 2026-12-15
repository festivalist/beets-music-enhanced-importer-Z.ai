# -*- coding: utf-8 -*-
"""Shared bits for the smoke suite. Every smoke runs with manual_tests/
on sys.path, so `from _smoke_support import …` works; the runner only
executes files named smoke_*.
"""

import contextlib
import os


@contextlib.contextmanager
def lent_config_yaml(library_dir: str):
    """The CLI refuses to run without a config.yaml (setup gate). A fresh
    checkout — CI, an isolated copy on the Pi — has none, so a smoke that
    goes through the real `cli._run` borrows one for the call. An existing
    file is never touched. Yields True when a file was lent.

    CI was red on exactly this from Story 12.1 (2026-12-04) until
    2026-12-15: smoke_guard failed on every run and nobody read it."""
    from musik.paths import CONFIG_FILE

    if os.path.isfile(CONFIG_FILE):
        yield False
        return
    with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
        fh.write(f"directory: {library_dir}\n")
    try:
        yield True
    finally:
        os.remove(CONFIG_FILE)
