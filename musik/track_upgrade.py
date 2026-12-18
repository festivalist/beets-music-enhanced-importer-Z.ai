"""Replace only the verified beets item. Never run album duplicate resolution."""
import os
from pathlib import Path

from . import quality, state, trash, trash_journal as journal
from .gapfill import LibraryFiles


def binding(item):
    return {key: getattr(item, key, None) for key in
            ("album_id", "disc", "track", "mb_trackid", "mb_releasetrackid", "mb_albumid")}


def target(lib, candidate):
    item = lib.get_item(candidate["id"])
    if (item is None or binding(item) != candidate.get("target")
            or Path(os.fsdecode(item.path)) != Path(candidate["path"])
            or any((item[k] or "").strip() != candidate[k]
                   for k in ("artist", "title", "albumartist", "album"))
            or not LibraryFiles(lib).identity(item)
            or (item.album_id and lib.get_album(item.album_id) is None)):
        raise ValueError(f"Upgrade-Ziel geändert oder unbelegt: #{candidate['id']}")
    return item


def resume(lib, candidate, op, checkpoint, owners=None):
    """Resolve even an ambiguous store() outcome from the persisted beets row."""
    from . import paths, playlists

    delivery = candidate["delivery"]
    old, new, source = (Path(op[k]) for k in ("old", "new", "source"))
    files = LibraryFiles(lib)
    if (op["kind"] != "upgrade" or op["item_id"] != candidate["id"]
            or op["batch"] != candidate["batch"] or op["job"] != delivery["job_id"]
            or op["target"] != candidate["target"] or str(old) != candidate["path"]
            or str(source) != candidate["staged_path"] or str(source) != delivery["path"]
            or delivery["owner"] != [candidate["batch"], candidate["id"]]
            or source.parent.parent != Path(paths.incoming_path()).resolve()
            or not source.parent.name.startswith(".upgrade-")
            or any(not state.path_under(state.norm_key(str(p)), files.root)
                   or any(state.path_under(state.norm_key(str(p)), x) for x in files.excluded)
                   for p in (old, new))
            or delivery["sha256"] != op["source_hash"]
            or len({p.resolve() for p in (old, new, source)}) != 3
            or any(p.resolve() != p for p in (old, new, source))):
        raise ValueError("Wechsel gehört nicht zu diesem Auftrag")
    current = lib.get_item(op["item_id"])
    if (not current or binding(current) != op["target"]
            or not files.identity(current)):
        raise ValueError("Upgrade-Referenz nicht bestätigt")
    path = Path(os.fsdecode(current.path))
    if path not in (old, new) or journal.digest(path) != (
            op["old_hash"] if path == old else op["new_hash"]):
        raise ValueError("Upgrade-Datei seit Wechsel verändert")
    # Under ingest.lock the normal path can reuse the batch ownership index.
    # Only a restart requires a fresh scan.
    if owners is None:
        owners = {}
        for i in lib.items():
            owners.setdefault(Path(os.fsdecode(i.path)).resolve(), []).append(i.id)
    if any(owner != current.id for p in (old, new, source) for owner in owners.get(p, ())):
        raise ValueError("Weitere Referenz auf Upgrade-Datei")
    if path == old:
        trash.archive_switch(op, new, op["new_hash"], "upgrade-aborted")
        journal.end_switch(op)
        return []
    touched = playlists.redirect_item(current.id, str(old), str(new))
    trash.archive_switch(op, old, op["old_hash"])
    trash.archive_switch(op, source, op["source_hash"])
    candidate.update(status="replaced", replacement_path=str(new))
    checkpoint()
    journal.end_switch(op)
    return touched


def replace(lib, candidate, staged, old_hash, owners, checkpoint):
    """Copy first, commit the same row, then redirect playlists and archive."""
    from beets.library import Item
    from beets.util import MoveOperation

    item = target(lib, candidate)
    old = Path(candidate["path"])
    source = Path(staged)
    if (owners.get(old.resolve()) != [item.id] or old.resolve() != old
            or source.resolve() in owners or source.resolve() != source
            or journal.digest(old) != old_hash
            or journal.digest(source) != candidate["delivery"]["sha256"]):
        raise ValueError("Upgrade-Referenz nicht eindeutig oder verändert")
    incoming = Item.from_path(os.fsencode(source))
    if (not incoming.length or abs(incoming.length - item.length) > 5
            or any(incoming[k] != candidate[k] for k in ("artist", "title"))):
        raise ValueError("Upgrade-Datei passt nicht zur Zielaufnahme")
    detail = f"upgrade #{item.id}, job {candidate['delivery']['job_id']}"
    better = quality.verified_better([str(source)], [str(old)])
    if better is None:
        raise ValueError("Upgrade-Dateien nicht eindeutig lesbar")
    if not better:
        if not trash.trash_files([str(source)], "duplicate", detail):
            raise OSError("Upgrade-Quarantäne nicht bestätigt")
        candidate["status"] = "kept"
        return []

    # Preserve the album, identifiers, play history and flexible fields.
    for field in ("format", "bitrate", "bitdepth", "samplerate", "channels",
                  "length", "bitrate_mode", "encoder_info", "encoder_settings"):
        if field in incoming:
            item[field] = incoming[field]
    item.path = incoming.path
    dest = Path(os.fsdecode(item.destination()))
    files = LibraryFiles(lib)
    key = state.norm_key(str(dest.resolve()))
    if (not state.path_under(key, files.root) or dest.resolve() != dest
            or any(state.path_under(key, p) for p in files.excluded)
            or dest in owners and dest != old):
        raise ValueError("Ungültiges Upgrade-Ziel")
    item.move(operation=MoveOperation.COPY, with_album=False, store=False)
    new = Path(os.fsdecode(item.path))
    if (new == source or new in owners or not files.identity(item)
            or journal.digest(new) != candidate["delivery"]["sha256"]):
        raise OSError("Upgrade-Kopie nicht bestätigt")
    op = None
    try:
        item.write()
        copied = Item.from_path(item.path)
        if (not copied.length or any(copied[k] != item[k] for k in
                ("artist", "title", "album", "track", "disc"))):
            raise ValueError("Upgrade-Kopie nach Tagging nicht bestätigt")
        with new.open("rb+") as stream:
            os.fsync(stream.fileno())
        journal.sync_dir(new.parent)
        target(lib, candidate)
        if journal.digest(old) != old_hash:
            raise ValueError("Bestandsdatei seit Prüfung geändert")
        item.mtime = item.current_mtime()
        if quality.verified_better([str(new)], [str(old)]) is not True:
            raise ValueError("Upgrade-Qualität nach Tagging nicht bestätigt")
        op = journal.begin_switch(
            "upgrade", item_id=item.id, batch=candidate["batch"],
            job=candidate["delivery"]["job_id"], target=candidate["target"],
            source=str(source), source_hash=candidate["delivery"]["sha256"],
            old=str(old), old_hash=old_hash, new=str(new), new_hash=journal.digest(new))
        item.store()
        saved = lib.get_item(item.id)
        if (not saved or saved.path != item.path or binding(saved) != candidate["target"]
                or not files.identity(saved)):
            raise OSError("Upgrade in beets nicht bestätigt")
    except Exception:
        # store() can fail after committing. Never quarantine a referenced
        # copy, even when the caller observed an exception.
        current = lib.get_item(item.id)
        if (current and Path(os.fsdecode(current.path)) == old
                and journal.digest(old) == old_hash
                and not any(Path(os.fsdecode(i.path)).resolve() == new for i in lib.items())):
            if op:
                resume(lib, candidate, op, checkpoint)
            elif not trash.trash_files([str(new)], "upgrade-aborted", detail):
                raise OSError("Abbruch-Quarantäne nicht bestätigt")
        raise
    owners[new] = [item.id]
    return resume(lib, candidate, op, checkpoint, owners)
