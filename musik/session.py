"""The import engine's decision layer.

MusikSession subclasses beets' ImportSession so that every decision is
made programmatically instead of interactively:

- strong recommendations (name/track agreement, duration within the
  configured grace) are applied automatically;
- everything weaker lands in the review queue (files stay untouched);
- *no* candidate is ever applied "as-is": silent acceptance is banned;
- a lookup that failed (rate limit, network) is recorded as `network`,
  never as "no match found";
- unsafe replacements stay in review until a durable switch is available.
"""

import logging
import os
import re
import threading
import unicodedata

import mutagen

from beets.autotag import Recommendation, tag_item
from beets.importer.actions import Action, DuplicateAction
from beets.importer.session import ImportSession

from . import quality
from .beetscompat import tag_album_compat
from .scan import (
    artist_present,
    from_fetch,
    norm_name,
    openable,
    parse_track_filename,
    tag_of,
    tags_complete,
    token_seq,
)

_PLUGIN_ERROR_RE = re.compile(r"Error in '([^']+)'")
# beatport4 catches its own API errors inside candidates()/item_candidates()
# and only logs a WARNING ("API Error: ..."), which beets never re-logs as
# "Error in '...'". Without matching those, a rate-limited Beatport would
# look like "no candidates found".
_BEATPORT_ERROR_RE = re.compile(r"API Error|Error connecting to Beatport", re.I)


class NetworkErrorRecorder(logging.Handler):
    """Capture beets' swallowed plugin errors during candidate lookup.

    beets catches exceptions raised by metadata plugins and only logs
    them ("Error in '<source>.<method>': ..."). Without this recorder a
    rate-limited MusicBrainz would look identical to "no match found".
    """

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self._lock = threading.Lock()
        self.errors: list[tuple[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = record.getMessage()
        except Exception:
            msg = str(record.msg)
        m = _PLUGIN_ERROR_RE.search(msg)
        if m:
            with self._lock:
                self.errors.append((m.group(1), msg))
            return
        if _BEATPORT_ERROR_RE.search(msg):
            with self._lock:
                self.errors.append(("Beatport", msg))

    def install(self) -> None:
        logging.getLogger("beets").addHandler(self)

    def clear(self) -> None:
        with self._lock:
            self.errors.clear()

    def snapshot(self) -> list[tuple[str, str]]:
        with self._lock:
            return list(self.errors)


def candidate_preview(match, max_len: int = 80) -> dict:
    info = match.info
    return {
        "source": getattr(info, "data_source", ""),
        "artist": (getattr(info, "artist", "") or "")[:max_len],
        "album": (getattr(info, "album", "") or "")[:max_len],
        "id": getattr(info, "album_id", "") or getattr(info, "track_id", ""),
        "year": getattr(info, "year", None),
        "n_tracks": len(getattr(info, "tracks", []) or []),
        "distance": round(float(match.distance), 4),
    }


def chosen_info(match) -> dict:
    info = match.info
    out = candidate_preview(match)
    out["track_title"] = (getattr(info, "title", "") or "")[:120]
    out["albumtype"] = getattr(info, "albumtype", None)
    return out


class Decider:
    """Pure decision logic shared by the real pipeline and dry runs."""

    def __init__(self, netrec: NetworkErrorRecorder, auto_accept_distance: float,
                 review_candidates: int = 3,
                 forced_album_id: str | None = None,
                 forced_track_id: str | None = None,
                 override_artist: str | None = None,
                 override_album: str | None = None,
                 unit: dict | None = None,
                 lib=None) -> None:
        self.netrec = netrec
        self.auto_accept_distance = auto_accept_distance
        self.review_candidates = review_candidates
        self.forced_album_id = forced_album_id
        self.forced_track_id = forced_track_id
        self.override_artist = override_artist
        self.override_album = override_album
        self.unit = unit or {}
        # Live library handle for the VA redundancy guard (Story 10.5).
        # None in dry runs — the guard never fires without it.
        self.lib = lib
        self._pair_cache: set[tuple[str, str]] | None = None
        self._album_cache: set[tuple[str, str]] | None = None
        self._va_cache: tuple[dict | None,
                              tuple[bool, int, int] | None] | None = None

    # -- classification of an empty candidate list -------------------------

    def _classify_empty(self) -> tuple[str, str]:
        errors = self.netrec.snapshot()
        if not errors:
            return "unmatched", "no candidates from any source"
        failures = {}
        for method, msg in errors:
            source = method.split(".", 1)[0]
            if source.lower() == "musicbrainz":
                source = "MusicBrainz"
            failures.setdefault(source, msg[:300])
        return "network", "; ".join(
            f"{source} lookup failed: {msg}" for source, msg in failures.items()
        )

    def _defer_failed_lookup(self, guessed: dict) -> dict | None:
        """Only a verified match may bypass an unresolved source error."""
        status, reason = self._classify_empty()
        if status == "network":
            return {"status": status, "reason": reason, "candidates": [], "guessed": guessed}
        return None

    @staticmethod
    def _guessed(task) -> dict:
        # Use the same tag consensus beets scored. Source.name is the
        # album title for releases and the track title for singletons.
        source = getattr(task, "source", None)
        if source is not None:
            return {"artist": source.artist or "", "album": source.name or ""}
        # Older beets tasks expose the result directly after lookup.
        artist = getattr(task, "cur_artist", None)
        album = getattr(task, "cur_album", None)
        if not artist and getattr(task, "item", None) is not None:
            artist = task.item.artist
            album = task.item.title
        return {"artist": artist or "", "album": album or ""}

    def _guessed_with_folder(self, task) -> dict:
        g = self._guessed(task)
        if not g.get("artist") and not g.get("album"):
            folder = self.unit.get("guessed") or {}
            g = {"artist": folder.get("artist", ""), "album": folder.get("album", "")}
        return g

    # Identity is checked component-wise, not via beets' aggregated
    # penalty (which punishes multi-artist credit formatting like
    # '5MIINUST' vs '5MIINUST, nublu' as a partial mismatch):
    # - album title must essentially match (strict),
    # - artist must match, with token overlap counting as a match
    #   (multi-artist credits, featured artists),
    # - track-title/credit penalties are informational (formatting noise),
    # - the distance cap absorbs all remaining structural noise
    #   (durations, media, label, vinyl side numbering, ...).
    ALBUM_TOLERANCE = 0.05
    ARTIST_TOLERANCE = 0.2
    TRACK_TITLE_TOLERANCE = 0.3
    # Missing/extra tracks up to ~this normalized penalty (≈1-3 tracks on
    # a typical album) are minor: the album imports, leftover local files
    # go to _trash\unmapped-track\. Bigger deviations mean a different
    # tracklist and stay in review. Roughly 0.019 per track.
    TRACK_COUNT_TOLERANCE = 0.06
    FOLDER_NAME_TOLERANCE = 0.2
    YEAR_TOLERANCE = 3
    CANDIDATE_SCAN = 6  # how deep to look for a fully-passing candidate
    # Tier-3 own-metadata fallback: only when the sources clearly don't
    # know the release (no candidates at all, or best candidate is
    # unrelated beyond this distance). The 0.25..0.35 middle band stays
    # in review — MB might know the release and the match just missed.
    TIER3_REJECT_FLOOR = 0.35

    # On a big year gap, candidate titles introducing these tokens
    # (absent from the folder name) are *different recordings*, not
    # reissues: reject. Reissue years, subtitles ("...: The Adventurers"),
    # remaster labels etc. are minor things and auto-accept.
    DIFFERENT_RECORDING_TOKENS = {
        "live", "concert", "unplugged", "session", "sessions", "bbc",
        "broadcast", "radio", "remix", "remixes", "remixed", "demo",
        "demos", "outtakes", "rarities", "alternate", "alternates",
    }

    @staticmethod
    def _tokens(text: str) -> set[str]:
        import re

        return {
            t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if t
        }

    @staticmethod
    def _token_seq(text: str) -> list[str]:
        """Ordered token variant of _tokens (contiguous-subsequence
        checks need the order a set throws away). Gemeinsame Quelle mit
        asis.repair_from_folder (Story 10.9): scan.token_seq."""
        return token_seq(text)

    _UUID_RE = re.compile(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I
    )

    @classmethod
    def _normalize_id(cls, value) -> str:
        """Accept a bare MBID or a full release/recording URL. Non-string
        ids (Discogs candidates carry int ids) arrive via the review-apply
        forced path — coerce before the regex (Story 9.8)."""
        m = cls._UUID_RE.search(str(value or ""))
        return m.group(0).lower() if m else str(value or "").strip()

    def _year_ok(self, info) -> bool:
        """True unless the candidate looks like a *different recording*
        that inherited the album title: big year gap plus live/broadcast/
        demo-style extra tokens (or a completely different title)."""
        guess = self.unit.get("year_guess")
        if not guess:
            return True
        year = getattr(info, "year", None) or getattr(info, "original_year", None)
        if not year or abs(int(year) - int(guess)) <= self.YEAR_TOLERANCE:
            return True
        # Big gap: tolerate reissues/subtitles, reject different recordings.
        g = self.unit.get("guessed") or {}
        if not (g.get("artist") and g.get("album")):
            return True  # no reliable folder guess; other checks decide
        g_tokens = self._tokens(g["album"])
        c_tokens = self._tokens(getattr(info, "album", "") or "")
        if g_tokens and not (g_tokens <= c_tokens):
            return False  # candidate title lost part of the album name
        extra = c_tokens - g_tokens
        if extra & self.DIFFERENT_RECORDING_TOKENS:
            return False
        return True

    def _artist_ok(self, cur: str, info) -> tuple[bool, str]:
        """Artist agreement: direct string distance against any credited
        variant, or token overlap (handles '5MIINUST' vs
        '5MIINUST, nublu', featured credits, etc.)."""
        from beets.autotag import string_dist

        variants = [v for v in [getattr(info, "artist", None)] + list(
            getattr(info, "artists", None) or []) if v]
        cur = (cur or "").strip()
        cur_tokens = self._tokens(cur)
        for v in variants:
            if string_dist(cur, v) <= self.ARTIST_TOLERANCE:
                return True, ""
            if cur_tokens and cur_tokens <= self._tokens(v):
                return True, ""
        return False, f"artist mismatch ('{cur}' vs '{getattr(info, 'artist', '')}')"

    def _va_like(self) -> bool:
        """True for album units whose file tags carry no meaningful
        release credit (VA compilations, DJ-mixed albums, series/junk
        credits). Single source of truth: va_like_unit (Story 11.5 —
        plan_artist_fill needs the same verdict)."""
        return va_like_unit(self.unit or {})

    # Album-title looseness for va_like units: the tags often carry the
    # full retail title ("…Volume 1 Compiled By X (catalog#)") while the
    # release is titled terser. A near-complete track mapping (enforced
    # via TRACK_COUNT_TOLERANCE in _passes_all) plus this bound keeps the
    # identity safe.
    VA_ALBUM_TOLERANCE = 0.15

    def _names_ok(self, task, match) -> tuple[bool, str]:
        """Verify album identity: title strict, artist via variants."""
        info = match.info
        pen = dict(match.distance)
        album_pen = pen.get("album", 0)
        va = self._va_like()
        limit = self.VA_ALBUM_TOLERANCE if va else self.ALBUM_TOLERANCE
        if album_pen > limit:
            return False, f"album title mismatch ({album_pen:.3f})"

        if va:
            # Track-artist tags belong to individual tracks, not to the
            # release credit; identity rests on album title + the
            # near-complete track mapping enforced by _passes_all.
            return True, ""

        cur = self._guessed(task)["artist"].strip()
        if cur:
            return self._artist_ok(cur, info)

        # Untagged files: compare against the folder-name guess.
        g = self.unit.get("guessed") or {}
        if g.get("artist") and g.get("album"):
            from beets.autotag import string_dist

            da = string_dist(g["artist"], info.artist or "")
            db = string_dist(g["album"], info.album or "")
            if da > self.FOLDER_NAME_TOLERANCE or db > self.FOLDER_NAME_TOLERANCE:
                ok_artist, _ = self._artist_ok(g["artist"], info)
                if not ok_artist:
                    # Story 10.7: the parse may have picked the wrong
                    # segment of a series-style folder ("2015 - Essential
                    # Albums - James Taylor, The Essential James Taylor"
                    # parses artist "Essential Albums"). The folder still
                    # corroborates the candidate when BOTH the artist and
                    # the album appear in it as contiguous token runs —
                    # the distance/track/year checks already passed.
                    if self._folder_names_candidate(info):
                        return True, ""
                    return False, (
                        f"folder name '{g['artist']} - {g['album']}' does not match"
                        f" candidate '{info.artist} - {info.album}'"
                        f" (dist {da:.2f}/{db:.2f})"
                    )
            return True, ""
        # No name source at all: only a strong beets recommendation
        # (which needs agreement across all files) may pass.
        if getattr(task, "rec", None) != Recommendation.strong:
            return False, "no names to verify against"
        return True, ""

    def _item_names_ok(self, task, cand) -> tuple[bool, str]:
        """Singleton identity: track title lenient, artist via variants."""
        info = cand.info
        pen = dict(cand.distance)
        title_pen = pen.get("track_title", 0)
        if title_pen > self.TRACK_TITLE_TOLERANCE:
            return False, f"track title mismatch ({title_pen:.3f})"
        item = getattr(task, "item", None)
        cur = (item.artist if item is not None else "") or ""
        if cur.strip():
            return self._artist_ok(cur, info)
        if getattr(task, "rec", None) != Recommendation.strong:
            return False, "no names to verify against"
        return True, ""

    def _passes_all(self, task, cand) -> bool:
        rec = getattr(task, "rec", None)
        penalties = dict(cand.distance)
        track_count_pen = (
            penalties.get("missing_tracks", 0)
            + penalties.get("unmatched_tracks", 0)
        )
        if track_count_pen > self.TRACK_COUNT_TOLERANCE:
            return False
        if rec is not None and rec < Recommendation.low:
            return False
        if float(cand.distance) > self.auto_accept_distance:
            return False
        if not self._year_ok(cand.info):
            return False
        ok, _why = self._names_ok(task, cand)
        return ok

    # -- tier 3: own-metadata fallback ---------------------------------------

    # A recorded candidate "contradicts" the files when identity fails on
    # artist or title level (not on structural noise like track counts or
    # bare distance). When ALL of the top candidates contradict and the
    # own tags are complete, the sources demonstrably don't know this
    # release — import on own tags instead of parking it in review.
    CONTRADICTION_REASONS = ("artist mismatch", "album title mismatch",
                             "folder name", "track title mismatch")

    def _contradicts(self, task, cand) -> bool:
        ok, why = self._names_ok(task, cand)
        if ok:
            # Names agree but the release is a different recording (year
            # veto) — that is a contradiction too, not a review case.
            return not self._year_ok(cand.info)
        return why.startswith(self.CONTRADICTION_REASONS)

    def _all_candidates_contradict(self, task, candidates) -> bool:
        top = candidates[:3]
        return bool(top) and all(self._contradicts(task, c) for c in top)

    def _tier3_check(self) -> dict | None:
        """An 'asis' decision record when the files' own metadata is the
        best available source: lookup genuinely found nothing usable, the
        tags are complete and consistent, and (for album units) the
        folder-name parse agrees with the tags. Never fires after a
        network failure — "MB answered: nothing" must be real."""
        if self.netrec.snapshot():
            return None
        ok, _why = tags_complete(self.unit)
        if not ok:
            return None

        g = self.unit.get("guessed") or {}
        if not self.unit.get("singleton"):
            from .scan import openable, tag_of
            from beets.autotag import string_dist

            if from_fetch(self.unit):
                # Downloader staging (fetch-…): the folder name carries job
                # metadata, not release identity, and a playlist's tracks
                # span many releases by design — the streaming-catalog tags
                # are authoritative per file (scan.from_fetch). The
                # folder-agreement corroboration does not apply here.
                reason = (
                    "own metadata: downloader tags authoritative (fetch staging); "
                    "sources don't know these tracks"
                )
                return {
                    "status": "asis",
                    "reason": reason,
                    "candidates": [],
                    "guessed": g,
                }
            first = next(
                (f for f in self.unit.get("files", []) if os.path.isfile(openable(f))),
                None,
            )
            if first is None:
                return None
            tag_artist = tag_of(first, "albumartist") or tag_of(first, "artist")
            tag_album = tag_of(first, "album")
            da = string_dist((g.get("artist") or "").lower(), (tag_artist or "").lower())
            db = string_dist((g.get("album") or "").lower(), (tag_album or "").lower())
            if da > self.FOLDER_NAME_TOLERANCE or db > self.FOLDER_NAME_TOLERANCE:
                return None
            reason = (
                "own metadata: sources don't know this release; folder and tags "
                f"agree ({tag_artist} - {tag_album})"
            )
        else:
            reason = "own metadata: no suitable MusicBrainz/Discogs match; tags complete"
        return {
            "status": "asis",
            "reason": reason,
            "candidates": [],
            "guessed": g,
            # Story 11.5: jiosaavn-class AA-valid/artist-junk files would
            # import artist=Unknown; the plan repairs that on apply.
            "fill_artist": plan_artist_fill(self.unit),
        }

    # -- VA redundancy guard (Story 10.5) -----------------------------------

    def _folder_names_candidate(self, info) -> bool:
        """True when the raw folder name contains BOTH the candidate
        artist and the candidate album as contiguous token runs
        (Story 10.7 series-folder corroboration)."""
        folder = self.unit.get("import_path") or self.unit.get("path") or ""
        hay = self._token_seq(os.path.basename(folder))
        if not hay:
            return False

        def seq_in(needle: str) -> bool:
            n = self._token_seq(needle)
            if not n or len(n) > len(hay):
                return False
            return any(
                hay[i:i + len(n)] == n
                for i in range(len(hay) - len(n) + 1)
            )

        return (
            seq_in(getattr(info, "artist", "") or "")
            and seq_in(getattr(info, "album", "") or "")
        )

    def _library_albums(self) -> set[tuple[str, str]] | None:
        """Normalized (albumartist, album) pairs of the live library,
        cached. None without a library handle."""
        if self.lib is None:
            return None
        if getattr(self, "_album_cache", None) is None:
            self._album_cache = {
                (norm_name(getattr(a, "albumartist", "")),
                 norm_name(getattr(a, "album", "")))
                for a in self.lib.albums()
            }
        return self._album_cache

    def _release_redundancy(self, cand) -> tuple[bool, int, int] | None:
        """Story 10.7: how much of the candidate's OWN tracklist the
        library already holds (works for untagged units too — the match
        supplies artist/title). Returns (redundant, hits, total), or
        None when the guard cannot decide (no library, too few mapped
        tracks, or the release itself is already in the library — then
        beets' duplicate machinery quality-compares instead)."""
        from .scan import norm_name

        pairs = self._library_pairs()
        albums = self._library_albums()
        if pairs is None or albums is None:
            return None
        info = cand.info
        if (norm_name(getattr(info, "artist", "")),
                norm_name(getattr(info, "album", ""))) in albums:
            return None
        total = hits = 0
        for _item, ti in (getattr(cand, "mapping", None) or {}).items():
            artist = getattr(ti, "artist", None) or ""
            title = getattr(ti, "title", None) or ""
            if not artist or not title:
                continue
            total += 1
            if (norm_name(artist), norm_name(title)) in pairs:
                hits += 1
        from .paths import musik_config

        min_tracks = int(
            musik_config().get("va_redundant_min_tracks", 5)
        )
        if total < min_tracks:
            return None
        threshold = float(
            musik_config().get("va_redundant_threshold", 0.6)
        )
        return hits / total >= threshold, hits, total

    def _redundant_release_record(self, verdict: tuple[bool, int, int],
                                  guessed: dict | None) -> dict:
        from .paths import musik_config

        threshold = float(
            musik_config().get("va_redundant_threshold", 0.6)
        )
        _, hits, total = verdict
        return {
            "status": "ignored",
            "reason": (
                f"Release redundant: {hits}/{total} tracks already in "
                f"the library (threshold {threshold:.0%}) — files "
                "archived to _trash (Story 10.7)"
            ),
            "candidates": [],
            "guessed": guessed or {},
        }

    def _library_pairs(self) -> set[tuple[str, str]] | None:
        """Normalized (artist, title) pairs of the live library, cached
        per decision run. None without a library handle (dry runs) —
        the guard abstains instead of guessing."""
        if self.lib is None:
            return None
        if self._pair_cache is None:
            from .scan import norm_name

            pairs = set()
            for item in self.lib.items():
                pairs.add((
                    norm_name(getattr(item, "artist", "")),
                    norm_name(getattr(item, "title", "")),
                ))
            self._pair_cache = pairs
        return self._pair_cache

    def _va_redundancy(self, plan: dict | None = None) -> tuple[bool, int, int] | None:
        """How much of a va_like unit's track identity the library already
        holds. Identity is resolved per file first (Story 10.6): tags are
        authoritative, the filename plan fills the gaps — thin-tag units
        with parseable filenames get a real overlap measurement instead
        of abstaining. Returns (redundant, hits, total), or None when the
        guard cannot decide: no library handle, or fewer than
        va_redundant_min_tracks resolvable files."""
        from .paths import musik_config

        pairs = self._library_pairs()
        if pairs is None:
            return None
        fills = (plan or {}).get("fill") or {}
        total = hits = 0
        for f in self.unit.get("files", []):
            if not os.path.isfile(openable(f)):
                continue
            artist = tag_of(f, "artist")
            title = tag_of(f, "title")
            fa, ft = fills.get(os.fsdecode(f), ("", ""))
            artist = artist or fa
            title = title or ft
            if not artist or not title:
                continue
            total += 1
            if (norm_name(artist), norm_name(title)) in pairs:
                hits += 1
        min_tracks = int(
            musik_config().get("va_redundant_min_tracks", 5)
        )
        if total < min_tracks:
            return None
        threshold = float(
            musik_config().get("va_redundant_threshold", 0.6)
        )
        return hits / total >= threshold, hits, total

    def _va_assess(self) -> tuple[dict | None, tuple[bool, int, int] | None]:
        """Resolution plan + redundancy verdict for a va_like unit,
        computed once per decision (the plan feeds both the ignored and
        the survivor outcome)."""
        if self._va_cache is None:
            plan = plan_va_normalize(
                list(self.unit.get("files") or []),
                seen=list(self.unit.get("artists_seen") or []),
            )
            self._va_cache = (plan, self._va_redundancy(plan))
        return self._va_cache

    def _va_ignored_record(self, verdict: tuple[bool, int, int],
                           guessed: dict | None) -> dict:
        from .paths import musik_config

        threshold = float(
            musik_config().get("va_redundant_threshold", 0.6)
        )
        _, hits, total = verdict
        return {
            "status": "ignored",
            "reason": (
                f"VA compilation redundant: {hits}/{total} tracks already "
                f"in the library (threshold {threshold:.0%}) — files "
                "archived to _trash (Story 10.5)"
            ),
            "candidates": [],
            "guessed": guessed or {},
        }

    def _va_survivor_record(self, verdict: tuple[bool, int, int] | None,
                            guessed: dict | None, plan: dict) -> dict:
        """Story 10.6: a compilation that is NOT redundant carries mostly
        new music — import it as a clean Various-Artists album on its own
        metadata instead of parking it in review. The caller guarantees
        a resolvable plan; the verdict may be None when too few tracks
        exist for an overlap measurement (tiny units import too)."""
        _, hits, total = (verdict or (False, 0, 0))
        return {
            "status": "asis",
            "reason": (
                f"VA compilation, own metadata authoritative "
                f"({hits}/{total} tracks already in library) — imported "
                "as Various Artists (Story 10.6)"
            ),
            "candidates": [],
            "guessed": guessed or {},
            "normalize_va": plan,
        }

    # -- album decisions ----------------------------------------------------

    def decide_album(self, task) -> tuple[str, dict]:
        """Return ('apply', match) or ('skip', decision_record)."""
        rec = getattr(task, "rec", None)
        candidates = list(getattr(task, "candidates", None) or [])
        guessed = self._guessed_with_folder(task)

        if self.forced_album_id:
            forced_id = self._normalize_id(self.forced_album_id)
            # Typ-tolerant vergleichen: Discogs-Kandidaten tragen int-Ids
            # (Story 9.8), MB-Kandidaten UUID-Strings.
            match = next(
                (c for c in candidates
                 if str(c.info.album_id) == str(forced_id)),
                None,
            )
            if match is None:
                # The ID didn't come back from the text search: look it
                # up directly by ID (covers obscure/renamed releases).
                prop = tag_album_compat(
                    task.items, search_ids=[forced_id]
                )
                if prop.candidates:
                    task.candidates = list(prop.candidates) + list(candidates)
                    candidates = task.candidates
                    match = next((c for c in prop.candidates
                                  if str(c.info.album_id) == str(forced_id)), None)
            if match is not None:
                return "apply", self._apply_record(
                    match, "review-apply", f"forced album id {forced_id}", guessed
                )
            if failure := self._defer_failed_lookup(guessed):
                return "skip", failure
            return "skip", {
                "status": "review",
                "reason": f"forced id {forced_id} not among candidates",
                "candidates": [candidate_preview(c) for c in candidates[: self.review_candidates]],
                "guessed": guessed,
            }

        if self.override_artist or self.override_album:
            prop = tag_album_compat(
                task.items,
                search_artist=self.override_artist or None,
                search_name=self.override_album or None,
            )
            if prop.candidates:
                # Attach the override result so _match_for() can resolve the
                # record's chosen id — without this, the fallback silently
                # applied the original (rejected) top candidate instead.
                task.candidates = list(prop.candidates) + list(candidates)
                return "apply", self._apply_record(
                    prop.candidates[0], "review-apply",
                    f"override search '{self.override_artist}' - '{self.override_album}'",
                    guessed,
                )
            if failure := self._defer_failed_lookup(guessed):
                return "skip", failure
            return "skip", {
                "status": "unmatched",
                "reason": "override search found nothing",
                "candidates": [],
                "guessed": guessed,
            }

        if not candidates:
            status, reason = self._classify_empty()
            if status == "unmatched":
                if self._va_like():
                    plan, verdict = self._va_assess()
                    if verdict is not None and verdict[0]:
                        return "skip", self._va_ignored_record(verdict, guessed)
                    if plan is not None and verdict is not None:
                        return "apply-asis", self._va_survivor_record(
                            verdict, guessed, plan
                        )
                tier3 = self._tier3_check()
                if tier3 is not None:
                    return "apply-asis", tier3
            return "skip", {"status": status, "reason": reason, "candidates": [], "guessed": guessed}

        # Prefer the highest-ranked candidate that passes *every* check
        # (names, no missing/unmatched tracks, year, distance cap). The
        # top-ranked candidate often differs only by release year/remaster.
        for cand in candidates[: self.CANDIDATE_SCAN]:
            if self._passes_all(task, cand):
                # Story 10.7: a perfect match for a release whose tracks
                # are largely already in the library under OTHER albums
                # (e.g. a Greatest Hits of an owned artist) is archived;
                # a release already IN the library skips the guard so
                # beets' duplicate machinery can quality-compare.
                verdict = self._release_redundancy(cand)
                if verdict is not None and verdict[0]:
                    return "skip", self._redundant_release_record(
                        verdict, guessed
                    )
                return "apply", self._apply_record(cand, "auto", "", guessed)

        if failure := self._defer_failed_lookup(guessed):
            return "skip", failure

        # VA guard + survivor (Stories 10.5/10.6): no candidate passed —
        # a compilation largely already in the library is archived, a
        # mostly-unique one imports as a clean Various-Artists album on
        # its own metadata. This runs BEFORE the tier-3 attempts: a junk
        # release credit ("Essential Albums") corroborated by the junk
        # folder name must not win the plain tier-3 asis path. User
        # decisions (forced ids, overrides) never get here.
        if self._va_like():
            plan, verdict = self._va_assess()
            if verdict is not None and verdict[0]:
                return "skip", self._va_ignored_record(verdict, guessed)
            if plan is not None and verdict is not None:
                return "apply-asis", self._va_survivor_record(
                    verdict, guessed, plan
                )

        best = candidates[0]
        dist = float(best.distance)
        penalties = dict(best.distance)

        # Tier 3: every candidate is unrelated garbage — the sources
        # don't know this release. Trust complete, folder-verified tags.
        if dist > self.TIER3_REJECT_FLOOR:
            tier3 = self._tier3_check()
            if tier3 is not None:
                return "apply-asis", tier3

        reasons = [f"distance {dist:.3f}"]
        blocking = [
            key
            for key in ("missing_tracks", "unmatched_tracks")
            if penalties.get(key, 0) > 0
        ]
        if blocking:
            reasons.append(f"penalties: {', '.join(blocking)}")
        ok, why = self._names_ok(task, best)
        if not ok:
            reasons.append(why)
        if not self._year_ok(best.info):
            reasons.append(
                f"possible different recording (folder year {self.unit.get('year_guess')},"
                f" candidate {getattr(best.info, 'year', None)}:"
                f" '{getattr(best.info, 'album', '')}')"
            )
        # User rule: when the top candidates all contradict the files'
        # identity (artist/title level), the sources demonstrably don't
        # know this release — own tags beat a pointless review slot.
        if self._all_candidates_contradict(task, candidates):
            tier3 = self._tier3_check()
            if tier3 is not None:
                tier3["reason"] = (
                    "own metadata: all top candidates contradict the tags "
                    "(artist/title level) — imported as-is by user rule"
                )
                return "apply-asis", tier3
        return "skip", {
            "status": "review",
            "reason": "below auto-accept confidence: " + "; ".join(reasons),
            "candidates": [
                candidate_preview(c) for c in candidates[: self.review_candidates]
            ],
            "guessed": guessed,
        }

    # -- singleton decisions --------------------------------------------------

    def decide_item(self, task) -> tuple[str, dict]:
        rec = getattr(task, "rec", None)
        candidates = list(getattr(task, "candidates", None) or [])
        guessed = self._guessed_with_folder(task)

        if self.forced_track_id:
            match = next(
                (c for c in candidates
                 if str(c.info.track_id) == str(self.forced_track_id)),
                None,
            )
            if match is not None:
                return "apply", self._apply_record(
                    match, "review-apply", f"forced track id {self.forced_track_id}", guessed
                )
            if failure := self._defer_failed_lookup(guessed):
                return "skip", failure
            return "skip", {
                "status": "review",
                "reason": f"forced id {self.forced_track_id} not among candidates",
                "candidates": [candidate_preview(c) for c in candidates[: self.review_candidates]],
                "guessed": guessed,
            }

        if not candidates:
            status, reason = self._classify_empty()
            if status == "unmatched":
                tier3 = self._tier3_check()
                if tier3 is not None:
                    return "apply-asis", tier3
            return "skip", {"status": status, "reason": reason, "candidates": [], "guessed": guessed}

        for cand in candidates[: self.CANDIDATE_SCAN]:
            pen = dict(cand.distance)
            title_pen = pen.get("track_title", 0)
            if (
                title_pen <= self.TRACK_TITLE_TOLERANCE
                and float(cand.distance) <= self.auto_accept_distance
                and (getattr(task, "rec", None) or Recommendation.none) >= Recommendation.low
            ):
                ok, _why = self._item_names_ok(task, cand)
                if ok:
                    return "apply", self._apply_record(cand, "auto", "", guessed)

        if failure := self._defer_failed_lookup(guessed):
            return "skip", failure
        best = candidates[0]
        dist = float(best.distance)
        if dist > self.TIER3_REJECT_FLOOR:
            tier3 = self._tier3_check()
            if tier3 is not None:
                return "apply-asis", tier3
        reasons = [f"distance {dist:.3f}"]
        ok, why = self._item_names_ok(task, best)
        if not ok:
            reasons.append(why)
        if self._all_candidates_contradict(task, candidates):
            tier3 = self._tier3_check()
            if tier3 is not None:
                tier3["reason"] = (
                    "own metadata: all top candidates contradict the tags "
                    "(artist/title level) — imported as-is by user rule"
                )
                return "apply-asis", tier3
        return "skip", {
            "status": "review",
            "reason": "below auto-accept confidence: " + "; ".join(reasons),
            "candidates": [candidate_preview(c) for c in candidates[: self.review_candidates]],
            "guessed": guessed,
        }

    def _apply_record(self, match, status: str, reason: str, guessed: dict | None = None) -> dict:
        return {
            "status": status,
            "reason": reason,
            "chosen": chosen_info(match),
            "candidates": [],
            "guessed": guessed or {},
        }


def _singleton_name(value):
    """Keep punctuation, versions and script intact for duplicate decisions."""
    return unicodedata.normalize("NFC", " ".join((value or "").split()).lower())


def _singleton_candidates(lib, pair):
    """Share only normalized names and IDs across import units on this library."""
    from itertools import chain
    from beets.dbcore.query import InQuery
    from beets.library import Item, Library

    # Computed fields may override the stored names. Keep the original
    # comparison for these and for library adapters without SQLite access.
    if not isinstance(lib, Library) or {"artist", "title"} & Item._getters().keys():
        return lib.items()

    with lib.transaction():
        conn = lib._connection()
        if conn.in_transaction:
            # Uncommitted names may disappear on rollback without changing
            # total_changes again. Never publish an index from that snapshot.
            return lib.items()

        def version():
            return (conn, conn.total_changes,
                    conn.execute("PRAGMA data_version").fetchone()[0])

        stamp = version()
        cached = getattr(lib, "_musik_singletons", None)
        if cached is None or cached[0] != stamp:
            index = {}
            for ident, artist, title in conn.execute("SELECT id, artist, title FROM items"):
                key = (_singleton_name(artist), _singleton_name(title))
                index.setdefault(key, []).append(ident)
            lib._musik_singletons = stamp, index
        else:
            index = cached[1]

        # Load fresh models only for these names. An external commit during
        # the lookup invalidates both the IDs and the loaded candidates.
        # Batch below SQLite's traditional 999-variable limit. Results
        # materialize models lazily, so ambiguity can stop at two matches.
        ids = index.get(tuple(pair), ())
        batches = [lib.items(InQuery("id", ids[i:i + 900]))
                   for i in range(0, len(ids), 900)]
        if version() != stamp:
            lib._musik_singletons = None
            return lib.items()
        return chain.from_iterable(batches)


class MusikSession(ImportSession):
    """Non-interactive ImportSession driven by a Decider."""

    def __init__(self, lib, decider: Decider, import_paths: list[str],
                 singletons: bool) -> None:
        super().__init__(
            lib, None, [os.fsencode(p) for p in import_paths], None
        )
        self.decider = decider
        self.singletons_flag = singletons
        self.results: list[dict] = []
        self.duplicate_losers: list[str] = []   # new files that lost -> trash
        self.deferred_duplicate = ""
        self.extra_files: list[str] = []        # unmapped tracks -> trash

    def set_config(self, config) -> None:
        super().set_config(config)
        self.config["singletons"] = self.singletons_flag

    # -- session contract ---------------------------------------------------

    def should_resume(self, path) -> bool:
        return False

    # -- per-file protocol --------------------------------------------------

    @staticmethod
    def _file_basename(item) -> str:
        return os.path.basename(os.fsdecode(item.path))

    @classmethod
    def _pair_kind(cls, track_dist) -> str:
        """'direct' when title, artist and duration agree exactly;
        'enhanced' when the acceptance logic absorbed some noise."""
        d = dict(track_dist) if track_dist is not None else {}
        noisy = (
            d.get("track_title", 0) > 0
            or d.get("track_artist", 0) > 0
            or d.get("track_length", 0) > 0
            or d.get("track_index", 0) > 0
        )
        return "enhanced" if noisy else "direct"

    @classmethod
    def _album_file_map(cls, match) -> list[dict]:
        out = []
        tracks_dist = getattr(match.distance, "tracks", {}) or {}
        for item, ti in match.mapping.items():
            out.append({
                "file": cls._file_basename(item),
                "title": getattr(ti, "title", "") or "",
                # beets keys Distance.tracks by TrackInfo, not by Item
                "kind": cls._pair_kind(tracks_dist.get(ti)),
            })
        for item in getattr(match, "extra_items", []) or []:
            out.append({
                "file": cls._file_basename(item),
                "title": "",
                "kind": "unmapped",
            })
        return out

    def choose_match(self, task):
        action, record = self.decider.decide_album(task)
        record["paths"] = [os.fsdecode(p) for p in task.paths]
        self.results.append(record)
        if action == "apply-asis":
            # Tier-3 own-metadata decision: import with current tags.
            # Story 10.6: VA survivors get their in-memory items
            # normalized first (albumartist=Various Artists, gaps filled
            # from filenames); beets writes the tags onto the copies.
            if record.get("normalize_va"):
                n = apply_va_plan(task, record["normalize_va"])
                if n:
                    record["reason"] += (
                        f"; normalized {n} tag field(s) "
                        "(albumartist/filename fills)"
                    )
            # Story 11.5: AA-valid/artist-junk files get artist := AA so
            # the junk never reaches the DB (non-VA units only).
            if record.get("fill_artist"):
                n = apply_artist_fill(task, record["fill_artist"])
                if n:
                    record["reason"] += (
                        f"; artist filled from albumartist on {n} item(s)"
                    )
            return Action.ASIS
        if action == "apply":
            match = self._match_for(task, record)
            # Tracks the release has that the rip doesn't map to (scene
            # bonus files, miscounted rips): the album still imports;
            # the leftovers are archived by the engine.
            extras = [
                os.fsdecode(i.path)
                for i in getattr(match, "extra_items", []) or []
            ]
            if extras:
                record["extra_files"] = extras
                self.extra_files.extend(extras)
            record["file_map"] = self._album_file_map(match)
            return match
        return Action.SKIP

    def choose_item(self, task):
        from . import yt_playlist as yt

        source = yt.staged(task.item.path)
        if source:
            return self._choose_youtube(task, source)
        action, record = self.decider.decide_item(task)
        record["paths"] = [os.fsdecode(p) for p in task.paths]
        self.results.append(record)
        if action == "apply-asis":
            # Story 11.5: singletons take the same AA-valid/artist-junk
            # repair as album units — the live case was a singleton.
            if record.get("fill_artist"):
                n = apply_artist_fill(task, record["fill_artist"])
                if n:
                    record["reason"] += (
                        f"; artist filled from albumartist on {n} item(s)"
                    )
            # Story 2.8: quality upgrades through the asis path must hit
            # the same cross-engine dedup as MB-matched singletons —
            # without this, an upgraded copy silently paired with the held
            # one (KK case 16.11.: 17 pairs, resolved manually). The dupe
            # check falls back to the item's own tags (no MB match here);
            # replacement of held items requires a separate secured switch.
            if self._singleton_dupe(task, None):
                record["status"] = "review" if self.deferred_duplicate else "duplicate"
                record["reason"] = self.deferred_duplicate or (
                    "singleton duplicate of a held track "
                    "(quality loser archived, Story 2.3/2.8)"
                )
                return Action.SKIP
            return Action.ASIS
        if action == "apply":
            match = self._match_for(task, record)
            # Story 2.3: cross-engine singleton dedup (beets' duplicate
            # detection misses same-song items whose album tags differ).
            if self._singleton_dupe(task, match):
                record["status"] = "review" if self.deferred_duplicate else "duplicate"
                record["reason"] = self.deferred_duplicate or (
                    "singleton duplicate of a held track "
                    "(quality loser archived, Story 2.3)"
                )
                return Action.SKIP
            record["file_map"] = [{
                "file": self._file_basename(task.item),
                "title": getattr(match.info, "title", "") or "",
                "kind": self._pair_kind(match.distance),
            }]
            return match
        return Action.SKIP

    def _choose_youtube(self, task, source):
        """Do not let a catalogue result silently change the recording."""
        from beets.dbcore.query import MatchQuery
        from . import yt_playlist as yt

        path = os.fsdecode(task.item.path)
        if yt.evidence(source, path) != 2 or not yt.credits(
                source, task.item.artist, task.item.title, task.item.album):
            raise ValueError("YouTube-Aufnahme stimmt nicht mit der Quelle überein")
        # A different version is never a loser, regardless of bitrate.
        for it in self.lib.items(MatchQuery("title", source["title"])):
            held = os.fsdecode(it.path)
            if (yt.credits(source, it.artist, it.title, it.album)
                    and yt.evidence(source, held) == 2
                    and not quality.better([path], [held])):
                self.duplicate_losers.append(path)
                self.results.append({"status": "duplicate", "paths": [path],
                                     "reason": "YouTube-Aufnahme schon vorhanden"})
                return Action.SKIP
        action, record = self.decider.decide_item(task)
        if action == "apply":
            match = self._match_for(task, record)
            info = getattr(match, "info", None)
            if (info and yt.credits(source, info.artist, info.title, getattr(info, "album", ""))
                    and yt.close_length(source, getattr(info, "length", None))):
                self.results.append(dict(record, paths=[path]))
                return match
        self.results.append({"status": "asis", "paths": [path],
                             "reason": "Geprüfte YouTube-Quellaufnahme"})
        return Action.ASIS

    def _singleton_dupe(self, task, match) -> bool:
        """Skip a confirmed duplicate or defer an unsafe choice to review."""
        if self.lib is None:
            return False
        info = getattr(match, "info", None)
        source = task.item
        # A proposed tag must not silently erase a source version qualifier.
        pair = []
        for field in ("artist", "title"):
            raw = _singleton_name(getattr(source, field, ""))
            proposed = _singleton_name(getattr(info, field, ""))
            if raw and proposed and raw != proposed:
                return False
            key = proposed or raw
            if not any(c.isalnum() for c in key):
                return False
            pair.append(key)
        recordings = {r for r in (getattr(source, "mb_trackid", ""),
                                   getattr(info, "track_id", "")) if r}
        length = float(getattr(source, "length", 0) or 0)
        if len(recordings) > 1 or not length > 0:
            return False
        held = None
        for item in _singleton_candidates(self.lib, pair):
            if (_singleton_name(item.artist) != pair[0]
                    or _singleton_name(item.title) != pair[1]):
                continue
            duration = float(getattr(item, "length", 0) or 0)
            if not (duration > 0 and abs(duration - length) <= 15):
                continue
            recording = getattr(item, "mb_trackid", "")
            if recordings and recording and recording not in recordings:
                continue
            if held is not None:
                self.deferred_duplicate = "Mehrere passende Einzeltracks im Bestand"
                return True
            held = item
        if held is None:
            return False
        if getattr(held, "album_id", None) or getattr(source, "album_id", None):
            self.deferred_duplicate = "Einzeltrack mit Albumzuordnung"
            return True
        for field in ("mb_albumid", "album", "albumartist"):
            a = _singleton_name(getattr(source, field, ""))
            b = _singleton_name(getattr(held, field, ""))
            if a and b and a != b:
                self.deferred_duplicate = "Abweichende Albumzuordnung"
                return True
        new_file = os.fsdecode(source.path)
        better = quality.better([new_file], [os.fsdecode(held.path)])
        if better is not False:
            self.deferred_duplicate = ("Dateien nicht eindeutig lesbar" if better is None
                                       else "Einzeltrack ohne gesicherten Ersatz")
            return True
        self.duplicate_losers.extend(
            p for p in [new_file] if os.path.isfile(p)
        )
        return True

    def archive_duplicates(self, unit, detail):
        """Only staged, unreferenced losers may leave the import directory."""
        from . import trash

        def key(path):
            return os.path.normcase(os.path.realpath(os.fsdecode(path)))

        pending = {key(p) for p in self.duplicate_losers}
        if (len(pending) != len(self.duplicate_losers)
                or any(key(item.path) in pending for item in self.lib.items())):
            self.deferred_duplicate = "Dublette bereits in beets referenziert"
            return
        moved = trash.trash_files(self.duplicate_losers, "duplicate", detail)
        if len(moved) != len(pending):
            self.deferred_duplicate = "Quarantäne der Dublette nicht bestätigt"
            return
        trash.prune_empty_dirs(self.duplicate_losers, unit["import_path"])

    def _match_for(self, task, record):
        chosen = record.get("chosen") or {}
        candidates = list(task.candidates or [])
        for c in candidates:
            cid = getattr(c.info, "album_id", "") or getattr(c.info, "track_id", "")
            if cid and cid == chosen.get("id"):
                return c
        # Fall back to the best candidate; recording already happened.
        return candidates[0] if candidates else Action.SKIP

    # -- duplicates -----------------------------------------------------------

    def get_duplicate_action(self, task, found_duplicates):
        from . import yt_playlist as yt

        album_task = getattr(task, "is_album", False)
        source = None if album_task else yt.staged(task.item.path)
        if source:
            # Only the verified same recording may be replaced. Album
            # tracks and other versions remain in their original context.
            found_duplicates = [
                it for it in found_duplicates if not getattr(it, "album_id", None)
                and yt.credits(source, it.artist, it.title, it.album)
                and yt.evidence(source, os.fsdecode(it.path)) == 2]
            if not found_duplicates:
                return DuplicateAction.KEEP
        from beets.library import Album
        from .dedupe import covers_album

        found = list(found_duplicates)
        if album_task:
            new = list(task.imported_items())
            if not found or not all(isinstance(d, Album) and covers_album(new, d.items())
                                    for d in found):
                self.deferred_duplicate = "Albumabdeckung oder Edition nicht belegt"
                return DuplicateAction.SKIP
        # KEEP would import another copy. Never remove the held rows here:
        # beets has not even added the new item at this stage.
        self.deferred_duplicate = "Dublette ohne gesicherten Ersatz (6.11)"
        return DuplicateAction.SKIP


# --- VA-Kompilations-Logik (Stories 10.5/10.6/11.5; Story 6.4 hierher aus
# asis — die Entscheidungs- und Apply-Ebene gehört zum Decider-Modul, damit
# session nicht nach unten in den asis-Befehl greift) ------------------------

def va_like_unit(unit: dict) -> bool:
    """True for album units whose file tags carry no meaningful release
    credit: no/blank albumartist with several distinct track artists, or
    an albumartist that already says "various" (VA compilations, DJ-mixed
    albums), or a series/junk credit matching none of the >=3 real track
    artists ("Essential Albums" stamped onto a 20-artist compilation).
    On these the artist-vs-credit comparison is meaningless — the track
    artists belong to individual tracks, not to the release."""
    u = unit or {}
    hints = u.get("hints") or []
    if "multi-artist-dir" in hints or "va-album" in hints:
        return True
    first = next(
        (f for f in u.get("files", []) if os.path.isfile(openable(f))), None
    )
    aa = tag_of(first, "albumartist") if first else ""
    if aa and aa.strip().lower() in (
        "various artists", "various", "va", "v.a.",
    ):
        return True
    seen = u.get("artists_seen") or []
    if len(seen) < 3:
        return False
    if not aa:
        return True
    return aa.strip().lower() not in seen


def plan_artist_fill(unit: dict) -> dict | None:
    """Story 11.5: streaming-catalog sources (live case 2026-11-13:
    jiosaavn) can write a valid ALBUMARTIST while the per-track ARTIST
    tag is junk ("Unknown"). tags_complete's identity check takes
    `albumartist OR artist`, so the unit passes — and the junk artist
    used to land in the DB. For NON-VA units the albumartist IS the
    identity: return {"fill": {path: aa}} for every file whose artist
    tag is junk while the albumartist is valid. VA-like units return
    None — their per-track artists are legitimately messy and Story
    10.6 owns that path."""
    if va_like_unit(unit):
        return None
    fills: dict[str, str] = {}
    for f in unit.get("files") or []:
        if artist_present(tag_of(f, "artist")):
            continue
        aa = tag_of(f, "albumartist")
        if artist_present(aa):
            fills[f] = aa.strip()
    return {"fill": fills} if fills else None


def apply_artist_fill(task, plan: dict) -> int:
    """Mutate the task's in-memory items per plan_artist_fill; beets
    writes the tags onto the imported copies (write: yes). Mirrors
    apply_va_plan. Returns the number of fields touched."""
    touched = 0
    fills = plan.get("fill") or {}
    for item in task.imported_items():
        aa = fills.get(os.fsdecode(item.path))
        if aa and not artist_present(item.artist or ""):
            item.artist = aa
            touched += 1
    return touched


def plan_va_normalize(files: list, seen: list[str] | None = None) -> dict | None:
    """Decide whether a va_like album unit can import as a clean
    Various-Artists album on its own metadata (Story 10.6), and how.

    The files' own tags are authoritative — the live windows drop even
    carries CORRECT tags where the filename has the typo. A filename
    ('NN. Part A - Part B.ext') only FILLS missing artist/title tags;
    its orientation (artist first vs. title first) is majority-voted
    per unit against the fully tagged files. A junk release credit
    (albumartist matching none of `seen`, the >=3 real track artists)
    is REPLACED by Various Artists; an empty one is filled.

    Returns None (stay in review) when a file has neither complete tags
    nor a filename that can fill its gaps. Otherwise:
    {"fill": {path: (artist, title)}, "aa": bool, "aa_overwrite": bool}
    — "aa" says some file lacks albumartist, "aa_overwrite" says some
    file carries a junk credit that must be replaced."""
    seen = {s.strip().lower() for s in (seen or [])}
    entries = []
    votes_artist = votes_title = 0
    for f in files:
        if not os.path.isfile(openable(f)):
            return None
        artist = tag_of(f, "artist")
        if not artist_present(artist):
            artist = ""
        title = tag_of(f, "title")
        parsed = parse_track_filename(os.fsdecode(f))
        if artist and title and parsed:
            pa, pt = parsed
            if (norm_name(pa) == norm_name(artist)
                    and norm_name(pt) == norm_name(title)):
                votes_artist += 1
            elif (norm_name(pa) == norm_name(title)
                    and norm_name(pt) == norm_name(artist)):
                votes_title += 1
        entries.append((f, artist, title, parsed))

    orientation = None
    if votes_artist or votes_title:
        orientation = (
            "artist_first" if votes_artist >= votes_title else "title_first"
        )

    fill: dict[str, tuple[str, str]] = {}
    aa = aa_overwrite = 0
    for f, artist, title, parsed in entries:
        credit = tag_of(f, "albumartist")
        if not artist_present(credit) \
                or credit.strip().lower() in ("various artists", "various",
                                              "va", "v.a."):
            aa += 1
        elif seen and len(seen) >= 3 and credit.strip().lower() not in seen:
            aa_overwrite += 1
        if artist and title:
            continue
        if parsed is None or orientation is None:
            return None
        pa, pt = parsed
        fa, ft = (
            (pa, pt) if orientation == "artist_first" else (pt, pa)
        )
        fill[os.fsdecode(f)] = (
            fa if not artist else "", ft if not title else ""
        )
    return {"fill": fill, "aa": aa > 0, "aa_overwrite": aa_overwrite > 0}


def apply_va_plan(task, plan: dict) -> int:
    """Mutate the task's in-memory items per plan_va_normalize; beets
    writes the tags onto the imported copies (write: yes). Returns the
    number of fields touched."""
    touched = 0
    fills = plan.get("fill") or {}
    for item in task.imported_items():
        path = os.fsdecode(item.path)
        artist, title = fills.get(path, ("", ""))
        if artist and not (item.artist or "").strip():
            item.artist = artist
            touched += 1
        if title and not (item.title or "").strip():
            item.title = title
            touched += 1
        if plan.get("aa") and not (item.albumartist or "").strip():
            item.albumartist = "Various Artists"
            touched += 1
        elif plan.get("aa_overwrite") and (item.albumartist or "").strip() \
                and item.albumartist.strip().lower() != "various artists":
            item.albumartist = "Various Artists"
            touched += 1
    return touched


def apply_va_normalize_files(unit: dict, plan: dict) -> bool:
    """Write the Story-10.6 normalization onto the FILES (asis path,
    where beets re-reads tags from disk): fill artist/title gaps per the
    plan, set albumartist=Various Artists where empty. Returns False
    when a write failed (the unit then falls back to plain asis)."""
    for f in unit.get("files") or []:
        artist, title = plan.get("fill", {}).get(os.fsdecode(f), ("", ""))
        if not artist and not title and not plan.get("aa"):
            continue
        try:
            m = mutagen.File(openable(f), easy=True)
        except Exception:
            m = None
        if m is None:
            continue
        changed = False
        if artist and not (m.get("artist") or [""])[0].strip():
            m["artist"] = artist
            changed = True
        if title and not (m.get("title") or [""])[0].strip():
            m["title"] = title
            changed = True
        credit = (m.get("albumartist") or [""])[0].strip()
        if plan.get("aa") and not credit:
            m["albumartist"] = "Various Artists"
            changed = True
        elif plan.get("aa_overwrite") and credit \
                and credit.lower() != "various artists":
            m["albumartist"] = "Various Artists"
            changed = True
        if changed:
            try:
                m.save()
            except Exception:
                return False
    return True


def va_gate_unit(unit: dict, lib, dry_run: bool = False) -> tuple[str, str]:
    """Asis-fallback gate for va_like album units (Stories 10.5/10.6).

    Returns ('ignored', reason) — the compilation is largely already in
    the library: archive it, don't import; ('normalize', reason) —
    mostly unique: normalize to a clean Various-Artists album (files
    written unless dry_run) and import; ('pass', '') — the gate does
    not apply (not va_like, no library, too few tagged files, or
    identity not resolvable)."""
    from .paths import musik_config

    # auto_accept_distance aus der Config (6.5-Drift-Fix): der Wert wird
    # im Gate-Pfad selbst nicht für Auto-Entscheidungen genutzt, aber
    # ein hartkodierter Abweichler erzeugt Phantom-Drift zur Doku.
    decider = Decider(
        NetworkErrorRecorder(),
        auto_accept_distance=float(
            musik_config().get('auto_accept_distance', 0.25)),
        unit=unit, lib=lib,
    )
    if not decider._va_like():
        return "pass", ""
    plan, verdict = decider._va_assess()
    if verdict is not None and verdict[0]:
        reason = decider._va_ignored_record(
            verdict, unit.get("guessed")
        )["reason"]
        return "ignored", reason
    if plan is None or verdict is None:
        return "pass", ""
    note = (
        f"VA compilation, own metadata authoritative "
        f"({verdict[1]}/{verdict[2]} tracks already in library)"
    )
    if not dry_run and not apply_va_normalize_files(unit, plan):
        return "pass", ""
    return "normalize", note


def aggregate_unit_status(unit: dict, results: list[dict]) -> tuple[str, str]:
    """Fold per-task decisions into the unit's overall status."""
    if unit.get("singleton") or unit.get("split_into_singletons"):
        statuses = [r.get("status", "unmatched") for r in results] or ["unmatched"]
        reasons = [r.get("reason") for r in results if r.get("reason")]
        if "network" in statuses:
            agg = "network"
        elif "error" in statuses:
            agg = "error"
        elif "review" in statuses:
            agg = "review"
        elif all(s in ("auto", "review-apply", "asis", "duplicate")
                 for s in statuses):
            if "asis" in statuses:
                agg = "asis"
            elif "duplicate" in statuses:
                agg = "duplicate"
            else:
                agg = "auto"
        else:
            agg = "unmatched"
        return agg, "; ".join(dict.fromkeys(reasons))[:500]

    r = results[0] if results else {"status": "error", "reason": "no decision recorded"}
    return r.get("status", "error"), r.get("reason", "no decision recorded")
