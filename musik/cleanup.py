"""Archive packaging only for completed, inactive import sources (Story 12.5)."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from . import guard, paths, state, trash
from .backup import backup_path
from .fetch import CONTEXT_FILE
from .guard import _is_under, _norm
from .scan import is_hidden

_DONE = {"auto", "asis", "review-apply", "duplicate"}
_PACKAGING = {".nfo", ".sfv", ".log", ".m3u", ".m3u8", ".txt", ".cue",
              ".jpg", ".jpeg", ".png", ".webp", ".lrc", ".md5"}


def _overlap(a: str, b: str) -> bool:
    return _is_under(a, b) or _is_under(b, a)


def _unalias(path: str) -> str:
    """Allow the configured library link (OMV), never a redirect below it."""
    logical = state.norm_key(os.path.abspath(path))
    library = state.norm_key(os.path.abspath(paths.library_root()))
    expected = logical
    if _is_under(logical, library):
        expected = state.norm_key(os.path.join(_norm(library), os.path.relpath(logical, library)))
    if _norm(path) != expected:
        raise ValueError(f"redirected path: {path}")
    return expected


def source_boundaries(root: str, trash_base: str | None = None) -> tuple[str, str]:
    """Validate an explicit source before ingest and before cleanup."""
    source = _unalias(root)
    library = _norm(paths.library_root())
    incoming = _unalias(paths.incoming_path())
    quarantine = _unalias(paths.trash_path())
    dest = _unalias(trash_base or paths.trash_path())
    backup = _norm(backup_path())
    if not os.path.isdir(root) or Path(source).parent == Path(source):
        raise ValueError(f"not a source folder: {root}")
    if any(is_hidden(p) for p in Path(root).parts):
        raise ValueError(f"hidden staging path: {root}")
    if _is_under(_norm(os.path.expanduser("~")), source) or _is_under(library, source):
        raise ValueError(f"source contains the library or user profile: {root}")
    if _is_under(source, library) and (
            not _is_under(incoming, library) or incoming == library
            or not _is_under(source, incoming)):
        raise ValueError(f"library content outside incoming: {root}")
    if any(_overlap(source, p) for p in (dest, quarantine, backup, _norm(paths.state_dir()))):
        raise ValueError(f"source overlaps trash, backup or state: {root}")
    if (_is_under(library, dest) or _overlap(dest, backup)
            or (dest != quarantine and (_overlap(dest, library) or _overlap(dest, quarantine)))):
        raise ValueError(f"unsafe trash destination: {dest}")
    _unalias(os.path.join(trash_base or paths.trash_path(), "source-cleanup"))
    _unalias(os.path.join(paths.trash_path(), "manifest.csv"))
    return source, dest


def _decisions(root: Path) -> tuple[dict[Path, float], set[Path]]:
    """Only unit folders and their actual disc folders own packaging.
    Ancestors may become empty, but do not inherit permission to move files.
    """
    decided = {}
    ancestors = set()
    for key, unit in state.units(state.load()).items():
        folder = Path(unit.get("path") or key)
        if unit.get("kind") in ("playlist", "loose"):
            folder = folder.parent
        if not folder.is_relative_to(root):
            continue
        folders = {folder}
        for filename in unit.get("files") or ():
            parent = Path(filename).parent
            if parent.is_relative_to(folder):
                folders.add(parent)
        stamp = unit.get("updated")
        if (unit.get("status") not in _DONE or not isinstance(stamp, (int, float))
                or not stamp > 0):
            stamp = 0
        for current in folders:
            # One unresolved unit in a shared folder vetoes that folder.
            decided[current] = min(decided.get(current, stamp), stamp)
            while current != root and current.parent not in ancestors:
                current = current.parent
                ancestors.add(current)
    return decided, ancestors


@dataclass
class _Action:
    folder: Path
    identity: tuple[int, int]
    files: dict[str, tuple[int, int, int]]
    remove: bool

    def verify(self) -> None:
        """Earlier actions have now removed any planned child directories."""
        _unalias(str(self.folder))
        current = self.folder.stat()
        if ((current.st_dev, current.st_ino) != self.identity
                or set(self.folder.iterdir()) != {Path(f) for f in self.files}
                or any(_signature(os.lstat(f)) != sig for f, sig in self.files.items())):
            raise ValueError(f"source changed before cleanup: {self.folder}")


def _signature(info: os.stat_result) -> tuple[int, int, int]:
    return info.st_ino, info.st_size, info.st_mtime_ns


def _plan(root: Path, keep_root: bool) -> list[_Action]:
    """Bottom-up, single pass. Anything unrecognised keeps the folder alive."""
    decided, ancestors = _decisions(root)
    incoming = Path(paths.incoming_path())
    mg = incoming / "musicgrabber"
    anchors = {incoming, mg, *(mg / name for name in ("Albums", "Singles", "Playlists"))}
    configured = (paths.musik_config().get("ingest") or {}).get("roots") or []
    if isinstance(configured, str):
        configured = [configured]
    anchors.update(Path(str(p).strip()) for p in configured if str(p).strip())
    plan = []

    def visit(folder: Path) -> bool:
        if folder in decided and not decided[folder]:
            return False
        if folder not in decided and folder not in ancestors:
            return False
        if folder != root and os.path.ismount(folder):
            return False
        stamp = decided.get(folder, 0)
        start = len(plan)
        files = {}
        clear = True
        child_removed = False
        physical = _norm(str(folder))
        with os.scandir(folder) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                path = folder / entry.name
                expected = os.path.join(physical, os.path.normcase(entry.name))
                # .albuminfo is a file written alongside a finished MG
                # album. No dot directory (even one with that name) is entered.
                hidden = is_hidden(entry.name)
                if ((hidden and entry.name != ".albuminfo") or entry.is_symlink()
                        or _norm(str(path)) != expected):
                    clear = False
                    continue
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode) and not hidden:
                    if visit(path):
                        child_removed = True
                    else:
                        clear = False
                elif (stamp and stat.S_ISREG(info.st_mode) and info.st_mtime <= stamp
                      and (path.suffix.lower() in _PACKAGING
                           or entry.name in (CONTEXT_FILE, ".albuminfo"))):
                    # Windows DirEntry.stat() may report zero for st_ino.
                    files[str(path)] = _signature(os.lstat(path))
                else:
                    # Audio, partial downloads, new files and unknown formats
                    # also protect the packaging beside them.
                    clear = False
        current = folder.stat()
        if stamp and (not clear or current.st_mtime > stamp):
            # A multi-disc import is one unit. Do not archive one disc
            # when another is still active, or the folder has been reused.
            del plan[start:]
            return False
        if not clear or not (stamp or child_removed):
            return False
        anchor = folder in anchors or (keep_root and (folder == root or folder.parent == root))
        remove = not anchor
        if files or remove:
            plan.append(_Action(folder, (current.st_dev, current.st_ino), files, remove))
        return remove

    visit(root)
    return plan


def cmd_cleanup(root: str, dry_run: bool = False,
                trash_base: str | None = None,
                keep_root: bool = False) -> int:
    root = os.path.abspath(root)
    moved = removed = 0
    try:
        bounds = source_boundaries(root, trash_base)
        plan = _plan(Path(root), keep_root)
        if plan:
            # One check covers the entire tree, including DB paths whose
            # files have disappeared. Do not scan the full library per file.
            code, hits = guard.check_path(root, limit=1)
            if code:
                raise ValueError(f"guard veto for {root}: {hits}")
            if (source_boundaries(root, trash_base) != bounds
                    or _plan(Path(root), keep_root) != plan):
                raise ValueError("source or destination changed during check")
        for action in plan:
            names = list(action.files)
            if dry_run:
                for name in names:
                    print(f"  would archive: {name}")
                if action.remove:
                    print(f"  would delete empty folder: {action.folder}")
            else:
                action.verify()
                if names:
                    archived = trash.trash_files(names, "source-cleanup",
                                                 detail=f"leftover packaging from {root}",
                                                 base_dir=trash_base)
                    if len(archived) != len(names):
                        raise ValueError(f"incomplete archive: {action.folder}")
                if action.remove:
                    os.rmdir(action.folder)
            moved += len(names)
            removed += int(action.remove)
    except (OSError, ValueError) as exc:
        print(f"cleanup: refusing - {exc}")
        return 1

    verb = "would archive" if dry_run else "archived"
    print(f"cleanup: {moved} file(s) {verb}, {removed} folder(s) "
          f"{'would be ' if dry_run else ''}removed")
    return 0
