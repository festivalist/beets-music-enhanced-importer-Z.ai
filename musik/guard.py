"""`musik guard`: refuse destructive work on paths the library still uses.

Incident 2026-12-03 (Story 7.7): batch cleanup scripts `rmtree`'d source
folders whose name equaled the canonical album artist — beets had written
the imported files to the SAME path, so the sweep destroyed library data.
The rule that came out of it: before deleting anything under the library
root (outside configured incoming/trash zones), check the beets DB; one
matching row vetoes the deletion.

`musik guard <pfad>` is that check as a command: exit 1 with the first
hit samples when DB rows live under the path (or when the path is or
contains the library root itself), exit 0 otherwise.
"""

import os


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.realpath(os.path.abspath(p))))


def _is_under(child: str, parent: str) -> bool:
    return child == parent or child.startswith(parent + os.sep)


def _safe_zones(root: str) -> list[str]:
    from .paths import musik_config

    cfg = musik_config()
    zones = [
        cfg.get("incoming_dir") or os.path.join(root, "_incoming"),
        cfg.get("trash_dir") or os.path.join(root, "_trash"),
    ]
    return [_norm(z) for z in zones if z]


def check_path(path: str, limit: int = 10) -> tuple[int, list[str]]:
    """Veto check against the beets DB.

    Returns (exit_code, sample_hits). exit 1 = DB rows live under `path`
    or `path` contains the library root (deletion would destroy library
    data); exit 0 = safe (outside the library, in a configured staging/
    trash zone, or no DB rows under it).
    """
    from .paths import library_root

    target = _norm(path)
    root = _norm(library_root())

    # Never allow deleting the library root itself or any parent containing it.
    if _is_under(root, target):
        return 1, [root]
    if not _is_under(target, root):
        return 0, []
    for zone in _safe_zones(root):
        if _is_under(target, zone):
            return 0, []

    hits = db_rows_under(target, limit=max(1, limit))
    return (1, hits) if hits else (0, [])


def db_rows_under(target: str, limit: int = 10) -> list[str]:
    """Absolute item paths (normalized like `_norm`) that lie under
    `target`, at most `limit`. THE DB check behind `musik guard` — also
    used where the guard's safe-zone shortcut must not apply: the trash
    itself is a safe zone, yet nothing the beets DB still points at may
    be deleted there."""
    from .engine import open_library

    lib = open_library()
    hits: list[str] = []
    try:
        for item in lib.items():
            raw = os.fsdecode(bytes(item.path))
            if not os.path.isabs(raw):
                raw = os.path.join(os.fsdecode(lib.directory), raw)
            ipath = _norm(raw)
            if _is_under(ipath, target):
                hits.append(ipath)
                if len(hits) >= limit:
                    break
    finally:
        lib._close()
    return hits


def cmd_guard(path: str, limit: int = 10) -> int:
    cap = max(1, limit)
    code, hits = check_path(path, limit=cap)
    if code == 0:
        print(f"guard: OK - no DB rows under {path}")
        return 0
    more = f" (showing first {cap})" if len(hits) >= cap else ""
    print(f"guard: VETO - protected library path or DB row(s) under {path}{more}")
    for h in hits:
        print("  ", h)
    print("delete nothing here - move to a quarantine folder instead")
    return 1
