"""Library-level duplicate cleanup (`musik dedupe`).

Reports album coverage. Fingerprint cleanup protects album members.
"""

import os
from collections import defaultdict
from pathlib import Path

from . import quality
from . import trash as trash_mod
from . import trash_journal as journal


def covers_album(winner, held):
    """Prove one distinct readable file per slot of the same pressing."""
    from .gapfill import tokens
    from .scan import readable_file

    seen = set()

    def positions(rows):
        result = {}
        for item in rows:
            slot = (item.disc or 1, item.track)
            path = os.fsdecode(item.path)
            if (not item.mb_albumid or not item.mb_trackid or item.track <= 0
                    or item.disc < 0
                    or slot in result or not readable_file(path)):
                return None
            stat = os.stat(path)
            identity = stat.st_dev, stat.st_ino
            if identity in seen or stat.st_nlink != 1:
                return None
            seen.add(identity)
            result[slot] = item
        if result:
            discs = {d for d, _ in result}
            if sorted(discs) != list(range(1, len(discs) + 1)):
                return None
            for disc in discs:
                numbers = sorted(n for d, n in result if d == disc)
                if numbers != list(range(1, len(numbers) + 1)):
                    return None
                if any((row.tracktotal and row.tracktotal != len(numbers))
                       or (row.disctotal and row.disctotal != len(discs))
                       for (d, _), row in result.items() if d == disc):
                    return None
        return result

    try:
        new, old = positions(winner), positions(held)
    except OSError:
        return False
    if not new or not old or new.keys() != old.keys():
        return False
    if len({i.mb_albumid for i in [*new.values(), *old.values()]}) != 1:
        return False
    for slot, item in old.items():
        other = new[slot]
        if (item.mb_trackid != other.mb_trackid or item.albumtype != other.albumtype
                or item.mb_releasetrackid != other.mb_releasetrackid
                or not item.length or not other.length or abs(item.length - other.length) > 5
                or any(not tokens(item[k]) or tokens(item[k]) != tokens(other[k])
                       for k in ("artist", "title", "album"))
                or quality.better([os.fsdecode(item.path)], [os.fsdecode(other.path)]) is not False):
            return False
    return True


def cmd_dedupe(dry_run: bool = False,
               fingerprint: bool = False, apply: bool = False) -> int:
    if dry_run and apply:
        raise ValueError("--dry-run and --apply are mutually exclusive")
    from contextlib import nullcontext
    from .engine import library_snapshot, open_library

    library = library_snapshot() if dry_run else nullcontext(open_library())
    with library as lib:
        if fingerprint:
            return _dedupe_fingerprint(lib, apply=apply)
        return _report_albums(lib)


def _report_albums(lib):
    groups: dict[tuple, list] = defaultdict(list)
    for album in lib.albums():
        key = (
            (album.albumartist or "").lower(),
            (album.album or "").lower(),
            album.albumtype or "",
        )
        groups[key].append(album)

    # A track switch does not establish how to merge two album IDs.
    for key, albums in sorted(groups.items()):
        if len(albums) < 2:
            continue
        tracks = [list(album.items()) for album in albums]
        covered = any(all(i == j or covers_album(new, old)
                          for j, old in enumerate(tracks))
                      for i, new in enumerate(tracks))
        why = "album replacement deferred" if covered else "coverage not proven"
        print(f"duplicate group {key}: retained ({why})")
    return 0


def _finish_fingerprint(lib, op, owners):
    from . import playlists
    from .gapfill import LibraryFiles

    if op["kind"] != "fingerprint":
        raise ValueError(f"Zuerst Upgrade-Batch {op.get('batch')} fortsetzen")
    winner = lib.get_item(op["item_id"])
    loser = lib.get_item(op["loser_id"])
    new, old = Path(op["new"]), Path(op["old"])
    if (not winner or new == old or old.resolve() != old or new.resolve() != new
            or owners[new] != [winner.id] or owners[old] != ([loser.id] if loser else [])
            or not LibraryFiles(lib).identity(winner)
            or Path(os.fsdecode(winner.path)) != new
            or journal.digest(new) != op["new_hash"]
            or (loser and (loser.album_id or Path(os.fsdecode(loser.path)) != old))
            or (not loser and journal.regular(old))):
        raise ValueError("Fingerprint-Wechsel nicht mehr eindeutig")
    playlists.redirect_item(winner.id, str(old), str(new), previous_id=op["loser_id"])
    trash_mod.archive_switch(op, old, op["old_hash"])
    if loser:
        loser.remove(with_album=False)
        if lib.get_item(loser.id) is not None:
            raise OSError("Fingerprint-Dublette weiterhin in beets")
    journal.end_switch(op)


def _dedupe_fingerprint(lib, apply: bool = False) -> int:
    """Track-level dupe hunt via AcoustID (report by default, --apply to trash).

    Same recording under different metadata is invisible to the album-level
    dedupe; chroma stores acoustid_id / acoustid_fingerprint on items, so we
    can group by those. Groups spanning one album folder only are skipped
    (that is the album dedupe's job).

    Grouping safety (live false-positive 2026-10-11: a 24-char fp prefix
    lumped Lebanon Hanover together with Ray Charles/Cat Stevens/Supremes
    — different songs!): fingerprints are grouped by their FULL value
    (fpcalc is deterministic per decoded audio), acoustid_id groups get a
    duration guard, and every group whose members differ >4 s in length is
    reported as suspicious and never auto-trashed.
    """
    import hashlib
    from .gapfill import LibraryFiles

    owners = defaultdict(list)
    if apply:
        files = LibraryFiles(lib)
        for item in lib.items():
            owners[Path(os.fsdecode(item.path)).resolve()].append(item.id)
        if op := journal.pending(journal.switch_path()):
            _finish_fingerprint(lib, op, owners)

    groups: dict[str, list] = defaultdict(list)
    no_fp = 0
    for item in lib.items():
        fp = item.get("acoustid_fingerprint")
        if fp:
            # full fingerprint: identical decoded audio -> identical fp
            # (MP3/FLAC of the same master decode to the same PCM). The
            # acoustid_id alone must NOT be the primary key — items with
            # the id and twin items with only a fingerprint would never
            # meet in one group.
            key = "fp:" + hashlib.md5(fp.encode()).hexdigest()
        else:
            key = item.get("acoustid_id")
            if not key:
                no_fp += 1
                continue
            key = "aid:%s|%s" % (key, round((item.length or 0) / 4))
        groups[key].append(item)

    trashed = 0
    reported = 0
    suspicious = 0
    for key, members in sorted(groups.items()):
        if len(members) < 2:
            continue
        folders = {os.path.dirname(os.fsdecode(i.path)) for i in members}
        if len(folders) < 2:
            continue  # same-album copies are the album dedupe's territory
        durs = [i.length or 0 for i in members]
        if max(durs) - min(durs) > 4:
            # defense in depth: same fp/acoustid_id but wildly different
            # lengths means the grouping key lied (short fp prefixes did
            # exactly that) — report, never auto-trash
            suspicious += 1
            print(f"SUSPICIOUS group {key[:16]}… (length spread "
                  f"{min(durs):.0f}-{max(durs):.0f}s) — skipped:")
            for i in members:
                print(f"  [{i.albumartist} / {i.album}] "
                      f"{i.artist} - {i.title} {os.fsdecode(i.path)}")
            continue
        reported += 1

        def meta_rank(i) -> int:
            # among equal audio quality prefer the copy with real tags:
            # an "Unknown artist" junk copy must never win over the
            # properly attributed one (live case: Bowie "Heroes")
            return (bool(i.artist and i.artist.lower() != "unknown"),
                    bool(i.albumartist),
                    bool(i.album))

        scores = quality.verified_scores([os.fsdecode(i.path) for i in members], decode=False)
        if not scores:
            print(f"fingerprint group {key[:16]}…: unreadable or aliased, retained")
            continue
        ranks = {i.id: score for i, score in zip(members, scores)}
        members.sort(key=lambda i: (ranks[i.id], meta_rank(i)), reverse=True)
        winner, losers = members[0], members[1:]
        print(f"fingerprint group {key[:16]}…: "
              f"keep {winner.artist} - {winner.title} "
              f"({quality.describe(ranks[winner.id])})")
        for i in members:
            mark = "  keep " if i is winner or i.album_id else "  LOSE "
            print(f"{mark} [{i.albumartist} / {i.album}] "
                  f"{i.artist} - {i.title} "
                  f"({quality.describe(ranks[i.id])}) "
                  f"{os.fsdecode(i.path)}")
        if not apply:
            continue
        for loser in losers:
            if loser.album_id:
                print(f"  retained album member #{loser.id}")
                continue
            old, new = os.fsdecode(loser.path), os.fsdecode(winner.path)
            if (not files.identity(loser) or not files.identity(winner)
                    or owners[Path(old)] != [loser.id] or owners[Path(new)] != [winner.id]
                    or quality.better([old], [new]) is not False):
                print(f"  retained unverified pair #{loser.id}/#{winner.id}")
                continue
            op = journal.begin_switch(
                "fingerprint", item_id=winner.id, loser_id=loser.id,
                old=old, new=new, old_hash=journal.digest(old), new_hash=journal.digest(new))
            _finish_fingerprint(lib, op, owners)
            trashed += 1

    print(
        f"fingerprint dedupe: {reported} cross-album group(s), "
        f"{suspicious} suspicious group(s) skipped, {no_fp} item(s) "
        "without fingerprint skipped"
        + ("" if apply else " — report only, re-run with --apply to trash losers")
        + (f", {trashed} file(s) moved to _trash" if apply else "")
    )
    return 0
