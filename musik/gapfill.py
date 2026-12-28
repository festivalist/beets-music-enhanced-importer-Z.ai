"""Read-only checks before attaching staged files to an existing album."""

from collections import defaultdict
from dataclasses import dataclass
import json
import os
import re

from beets.library import Album, Item, ReadError

from . import paths, scan, state
from .similar import UUID_RE, VA_MBID, VA_RE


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


@dataclass
class Plan:
    album: Album
    known: list[str]
    gaps: list[str]


def _key(artist, album):
    return tuple(tokens(artist)), tuple(tokens(album))


def _conflict(rows, field):
    return len({value for row in rows if (value := row.get(field))}) > 1


def _slot(item):
    return item.disc or 1, item.track


def _sidecar_agrees(folder, album):
    """MG's .albuminfo can veto a match, never authorize one by itself."""
    try:
        with open(scan.openable(os.path.join(folder, ".albuminfo")),
                  encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False
    return bool(isinstance(data, dict) and album.mb_albumid
                and data.get("release_mbid") == album.mb_albumid)


def _consistent(album, tracks, key):
    """All credits and edition evidence must agree, even with an exact
    release ID. A compilation or guest credit needs the regular importer."""
    rows = [album, *tracks]
    if any(_conflict(rows, field) for field in (
            "mb_albumid", "mb_releasegroupid", "year", "original_year",
            "barcode", "catalognum", "disctotal")):
        return False
    artist_ids = {row.mb_albumartistid for row in rows} | {it.mb_artistid for it in tracks}
    if VA_MBID in artist_ids or len(artist_ids - {""}) > 1:
        return False

    discs = max(row.disctotal for row in rows)
    multidisc = discs > 1 or any(it.disc > 1 for it in tracks)
    by_disc = defaultdict(list)
    for it in tracks:
        if (it.comp or not scan.artist_present(it.artist)
                or _key(it.artist, it.album) != key
                or (it.albumartist and tuple(tokens(it.albumartist)) != key[0])):
            return False
        # A missing disc is implicit 1 only for single-disc material.
        if (not tokens(it.title) or it.track <= 0 or it.disc < 0
                or (multidisc and not it.disc) or (discs and it.disc > discs)):
            return False
        by_disc[it.disc or 1].append(it)
    for medium in by_disc.values():
        total = max(it.tracktotal for it in medium)
        if (_conflict(medium, "tracktotal")
                or (total and max(it.track for it in medium) > total)):
            return False
    return True


def _same_track(old, new):
    if tokens(old.title) != tokens(new.title):
        return False
    if old.length and new.length and abs(old.length - new.length) > 15:
        return False
    return not any(_conflict((old, new), field) for field in
                   ("mb_trackid", "mb_releasetrackid", "isrc"))


def _could_be_renumbered(item, held):
    """A continuous number vs a per-disc one can hide a duplicate."""
    for other in held:
        if item.mb_trackid and item.mb_trackid == other.mb_trackid:
            return True
        if item.mb_releasetrackid and item.mb_releasetrackid == other.mb_releasetrackid:
            return True
        if _slot(item)[0] == _slot(other)[0] and tokens(item.title) == tokens(other.title):
            return True
    return False


class AlbumIndex:
    """Resolve the entire unit before either discarding or inserting a file.
    Cache only the album rows. A previous unit may have filled a slot."""

    def __init__(self, lib):
        self.files = LibraryFiles(lib)
        self.by_name = defaultdict(list)
        self.by_release = defaultdict(list)
        for album in lib.albums():
            self.by_name[_key(album.albumartist, album.album)].append(album)
            if album.mb_albumid:
                self.by_release[album.mb_albumid].append(album)

    def _target(self, first: Item) -> Album | None:
        key = _key(first.albumartist or first.artist, first.album)
        if not all(key):
            return None
        release = first.mb_albumid
        if release:
            if not UUID_RE.fullmatch(release):
                return None
            matches = self.by_release.get(release, [])
        else:
            matches = self.by_name.get(key, [])
        if len(matches) != 1:
            return None
        album = matches[0]
        if (album.comp or not scan.artist_present(album.albumartist)
                or VA_RE.fullmatch(album.albumartist) or key[0] in (("va",), ("v", "a"))
                or _key(album.albumartist, album.album) != key):
            return None
        return album

    def plan(self, folder: str, files: list[str]) -> Plan | None:
        root = state.norm_key(os.path.abspath(folder))
        if not files or any(not state.path_under(state.norm_key(os.path.realpath(f)), root)
                            for f in files):
            return None
        try:
            first = Item.from_path(os.fsencode(files[0]))
            album = self._target(first)
            if album is None or not _sidecar_agrees(folder, album):
                return None
            staged = [first] + [Item.from_path(os.fsencode(f)) for f in files[1:]]
        except (ReadError, OSError, ValueError):
            return None
        if any(it.mb_albumid != first.mb_albumid for it in staged):
            return None
        held = list(album.items())
        key = _key(album.albumartist, album.album)
        if not held or not _consistent(album, held + staged, key):
            return None
        existing = {_slot(it): it for it in held}
        if len(existing) != len(held) or len({_slot(it) for it in staged}) != len(staged):
            return None

        known, gaps = [], []
        for path, item in zip(files, staged):
            old = existing.get(_slot(item))
            if old is None:
                if _could_be_renumbered(item, held):
                    return None
                gaps.append(path)
            elif _same_track(old, item):
                known.append(path)
            else:
                return None  # occupied by something else, never a gap
        # A name alone cannot identify the pressing of a disjoint download.
        if not first.mb_albumid and not known:
            return None
        identities = {self.files.identity(it) for it in held}
        if None in identities or len(identities) != len(held):
            return None
        return Plan(album, known, gaps)
