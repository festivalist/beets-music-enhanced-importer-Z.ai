"""New-release monitoring (`musik releases`).

Browses MusicBrainz for release groups (albums/EPs) of the library's
artists that appeared since the last run — a lightweight "what's new"
report without any download ambitions: reports/new-releases.md.

State holds the timestamp of the last successful run (default lookback:
90 days on first run). MusicBrainz is browsed at 1 request/second.
"""

import os
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

from . import state as state_mod
from .paths import reports_dir

BROWSE_URL = "https://musicbrainz.org/ws/2/release-group"
SEARCH_URL = "https://musicbrainz.org/ws/2/recording"
HEADERS = {"User-Agent": "musik/2.0 ( https://github.com/festivalist )"}
# release groups of these primary types are interesting for a collection
# (the browse API wants lowercase primary types)
WANTED_TYPES = {"album", "ep"}
STATE_KEY = "releases_last_check"
PAGE_SIZE = 100
REQUEST_GAP = 1.05
MAX_RETRY_WAIT = 60


def _artist_mbids(lib) -> dict[str, str]:
    """mbid -> name for single, valid-MBID artists (see similar.py)."""
    from . import engine
    from .similar import VA_RE

    by_mbid: dict[str, str] = {}
    for it in lib.items():
        aid = engine.first_mbid(it.mb_artistid)
        name = (it.artist or "").strip()
        if re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            aid, re.I,
        ) and name and not VA_RE.match(name):
            by_mbid.setdefault(aid, name)
    return by_mbid


def _parse_since(since: str | None, state: dict) -> datetime:
    if since:
        return datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    last = (state.get("meta") or {}).get(STATE_KEY)
    if last:
        return datetime.fromtimestamp(last, tz=timezone.utc)
    return datetime.now(tz=timezone.utc) - timedelta(days=90)


def _retry_after(value: str | None) -> float:
    """Retry-After may contain seconds or an HTTP date."""
    if not value:
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError, OSError):
            return 0


def _browse_page(params: dict) -> dict:
    for attempt in range(3):
        response = requests.get(BROWSE_URL, params=params, headers=HEADERS, timeout=30)
        code = response.status_code
        if code == 200:
            return response.json()
        if code == 400 and "type" in params and "type" in response.text:
            # Preserve the existing fallback, including rate limiting.
            time.sleep(REQUEST_GAP)
            return _browse_page({k: v for k, v in params.items() if k != "type"})
        if code != 429 and not 500 <= code < 600:
            raise ValueError(f"HTTP {code}")
        headers = getattr(response, "headers", {})
        wait = max(5 * (attempt + 1), _retry_after(headers.get("Retry-After")))
        # Don't hammer the same service with requests for the next artist.
        if attempt == 2 or wait > MAX_RETRY_WAIT:
            raise requests.HTTPError(f"HTTP {code} — retry later")
        time.sleep(wait)


def _release_groups(mbid: str):
    """Yield partial results, but only finish after the last browse page."""
    offset = 0
    total = None
    seen = set()
    while True:
        data = _browse_page({"artist": mbid, "type": "|".join(sorted(WANTED_TYPES)),
                             "status": "Official", "fmt": "json",
                             "limit": PAGE_SIZE, "offset": offset})
        if not isinstance(data, dict) or not isinstance(data.get("release-groups"), list):
            raise ValueError("invalid release-group response")
        groups = data["release-groups"]
        count = data.get("release-group-count")
        if (data.get("release-group-offset", offset) != offset
                or (count is not None and (type(count) is not int or count < offset + len(groups)))
                or (offset and total != count)):
            raise ValueError("inconsistent release-group page")
        total = count
        for group in groups:
            if not isinstance(group, dict):
                raise ValueError("invalid release group")
            date = group.get("first-release-date")
            if date is not None and not isinstance(date, str):
                raise ValueError("invalid first release date")
            key = group.get("id")
            if key is not None and not isinstance(key, str):
                raise ValueError("invalid release-group ID")
            if key and key in seen:
                raise ValueError("repeated release group")
            if key:
                seen.add(key)
            # The bare 400 fallback may also return singles.
            kind = group.get("primary-type")
            if not kind or str(kind).lower() in WANTED_TYPES:
                yield group
        offset += len(groups)
        if offset == total or (total is None and len(groups) < PAGE_SIZE):
            return
        if not groups or len(seen) != offset:
            raise ValueError("incomplete release-group page")
        time.sleep(REQUEST_GAP)


def cmd_releases(since: str | None = None) -> int:
    from .engine import open_library, setup_beets

    started = time.time()
    setup_beets()
    lib = open_library()
    artists = _artist_mbids(lib)
    if not artists:
        print("no artists with MusicBrainz IDs in the library — nothing to do")
        return 0

    st = state_mod.load()
    regular_start = _parse_since(None, st)
    start = _parse_since(since, st) if since else regular_start
    start_str = start.strftime("%Y-%m-%d")
    print(f"checking {len(artists)} artists for releases since {start_str} "
          "(~1 request/second)")

    new_groups: list[dict] = []
    checked = 0
    failures = []
    for index, (mbid, name) in enumerate(sorted(artists.items())):
        if index:
            time.sleep(REQUEST_GAP)
        try:
            for rg in _release_groups(mbid):
                first = rg.get("first-release-date") or ""
                if not first or first < start_str:
                    continue
                new_groups.append({
                    "artist": name,
                    "title": rg.get("title", "?"),
                    "date": first,
                    "type": rg.get("primary-type", "?"),
                    "mbid": rg.get("id", ""),
                })
        except (requests.RequestException, ValueError) as exc:
            reason = str(exc) or type(exc).__name__
            failures.append(f"{name} — {reason}")
            print(f"  {failures[-1]}")
            if isinstance(exc, requests.RequestException):
                break
            continue
        checked += 1
        if checked % 25 == 0:
            print(f"  ... {checked}/{len(artists)} artists checked, "
                  f"{len(new_groups)} new release groups")

    new_groups.sort(key=lambda g: (g["date"], g["artist"]), reverse=True)

    lines = ["# New releases of your library artists", ""]
    if failures:
        note = (f"Partial results — {checked}/{len(artists)} artists fully checked. "
                f"Timestamp unchanged. Retry with `musik releases --since {start_str}`.")
        print(note)
        lines.extend([note, "", *(f"- {failure}" for failure in failures), ""])
    lines.extend([
        f"Window: {start_str} → today. {len(new_groups)} release group(s) found.",
        "",
        "| date | artist | release | type | link |",
        "|---|---|---|---|---|",
    ])
    for g in new_groups:
        link = (f"[MB](https://musicbrainz.org/release-group/{g['mbid']})"
                if g["mbid"] else "-")
        lines.append(f"| {g['date']} | {g['artist']} | {g['title']} "
                     f"| {g['type']} | {link} |")
    if not new_groups:
        empty = "no results so far" if failures else "nothing new"
        lines.append(f"| - | ({empty}) | | | |")

    path = os.path.join(reports_dir(), "new-releases.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print(f"\n{len(new_groups)} new release group(s) found")
    for g in new_groups[:10]:
        print(f"  {g['date']}  {g['artist']} — {g['title']}")
    print("releases report:", path)
    if failures:
        return 1

    # A narrower manual query must not close a gap in the regular window.
    if start.date() > regular_start.date():
        print("Custom window only — timestamp unchanged")
        return 0

    # A long browse can span other imports and midnight. Merge into fresh
    # state after writing the report and resume from the start of this run.
    from .paths import ingest_lock

    with ingest_lock(wait=5) as locked:
        if not locked:
            print("Ingest busy — timestamp unchanged, re-run the check")
            return 1
        current = state_mod.load()
        meta = current.setdefault("meta", {})
        meta[STATE_KEY] = max(meta.get(STATE_KEY) or 0, started)
        state_mod.save(current)
    return 0


def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", (text or "").lower()) if t}


# dropped from the "whole album instead?" offer: VA compilations, live
# albums and soundtracks are never the canonical home of a studio track
# (live case 2026-10-09: Bowie "Heroes" offered a 2009 movie soundtrack
# ABOVE the 1977 album — user: "nicht wirklich brauchbar")
_UNWANTED_SECONDARY = {"compilation", "live", "soundtrack"}


def _recording_release_groups(recordings: list[dict], want: set[str],
                              limit: int) -> list[dict]:
    """Pure ranking: MB recording-search results → album/EP release-group
    candidates. Artist-token guard (covers name the original artist in the
    TITLE, never in their own credit), official releases only, dedup by
    release-group, earliest date per group, `weight` counts qualifying
    release entries (reissues accumulate under one RG — a weak but free
    canonical-ness signal). Top `limit` by (score, weight) with YEAR
    ASCENDING on ties (the original album outranks later one-offs — MB
    search scores are all ~100 ties for big-catalog tracks) and the NEWEST
    group always included (user rule 2026-10-09: with more candidates than
    buttons, the newest release must still be offered)."""
    best: dict[str, dict] = {}
    for rec in recordings:
        credit = rec.get("artist-credit") or []
        artist = credit[0].get("name", "") if credit and isinstance(credit[0], dict) else ""
        if want and not want <= _tokens(artist):
            continue
        score = rec.get("score") or 0
        for rel in rec.get("releases") or []:
            if rel.get("status") not in (None, "Official"):
                continue
            rg = rel.get("release-group") or {}
            if (rg.get("primary-type") or "").lower() not in WANTED_TYPES:
                continue
            secondary = {s.lower() for s in rg.get("secondary-types") or []}
            if secondary & _UNWANTED_SECONDARY:
                continue
            mbid = rg.get("id") or ""
            if not mbid:
                continue
            date = rg.get("first-release-date") or rel.get("date") or ""
            year = date[:4] if date[:4].isdigit() else ""
            cand = best.get(mbid)
            if cand is None:
                best[mbid] = {
                    "rg_mbid": mbid,
                    "artist": artist,
                    "title": rg.get("title") or rel.get("title") or "?",
                    "type": (rg.get("primary-type") or "?").lower(),
                    "year": year,
                    "score": score,
                    "weight": 1,
                }
            else:
                cand["score"] = max(cand["score"], score)
                cand["weight"] += 1
                if year and (not cand["year"] or year < cand["year"]):
                    cand["year"] = year
    def _order(c: dict):
        # missing years sort last (unknown, not "oldest")
        return (-c["score"], -c["weight"], c["year"] or "9999")
    ranked = sorted(best.values(), key=_order)[:limit]
    if len(best) > limit:
        newest = max(best.values(), key=lambda c: c["year"] or "0000")
        if not any(c["rg_mbid"] == newest["rg_mbid"] for c in ranked):
            ranked[-1] = newest
    return ranked


def _backfill_years(cands: list[dict]) -> list[dict]:
    """One batched release-group lookup (rgid:a OR rgid:b …) replaces the
    sparse search-result dates with authoritative first-release-date/type
    data — the recording search barely returns first-release-date (live
    2026-10-09: Bowie's “Heroes” RG came back dateless). Also re-filters
    with the better data. Best-effort: on error the candidates pass
    through unchanged."""
    if not cands:
        return cands
    query = " OR ".join(f"rgid:{c['rg_mbid']}" for c in cands)
    try:
        r = requests.get(BROWSE_URL, params={"query": query, "limit": 25,
                                             "fmt": "json"},
                         headers=HEADERS, timeout=30)
        if r.status_code != 200:
            return cands
        groups = {g.get("id"): g
                  for g in r.json().get("release-groups") or []}
    except requests.RequestException:
        return cands
    out = []
    for c in cands:
        g = groups.get(c["rg_mbid"])
        if not g:
            out.append(c)  # lookup miss: keep the search-result version
            continue
        secondary = {s.lower() for s in g.get("secondary-types") or []}
        if secondary & _UNWANTED_SECONDARY \
                or (g.get("primary-type") or "").lower() not in WANTED_TYPES:
            continue  # authoritative data vetoes the candidate
        date = g.get("first-release-date") or ""
        if date[:4].isdigit():
            c["year"] = date[:4]
        c["type"] = (g.get("primary-type") or c.get("type") or "?").lower()
        out.append(c)
    return out


def track_album_candidates(artist: str, title: str, library=None,
                           limit: int = 5,
                           artist_mbid: str | None = None) -> list[dict]:
    """Album/EP release groups containing the requested track — the bot's
    "whole album instead?" offer after a free-text track request. Returns
    [{rg_mbid, artist, title, type, year, score, in_library?}] or [] (MB
    unreachable/unmatched — the offer is optional and must never break the
    track job). artist_mbid (from the imported track) narrows the search
    hard via arid:; in_library marks groups already in beets via
    mb_releasegroupid — those buttons mean gap-fill, not a fresh copy."""
    recordings = _mb_recording_search(artist, title, artist_mbid=artist_mbid)
    cands = _recording_release_groups(recordings, _tokens(artist), limit)
    cands = _backfill_years(cands)
    cands.sort(key=lambda c: (-(c["score"]), -(c.get("weight", 0)),
                              c["year"] or "9999"))
    if library is not None:
        for c in cands:
            try:
                # beets Results is iterable but NOT an iterator — next()
                # needs iter() (live 2026-10-10: every ✓ silently False)
                c["in_library"] = next(
                    iter(library.albums(f"mb_releasegroupid:{c['rg_mbid']}")),
                    None) is not None
            except Exception:
                c["in_library"] = False
    return cands


def _detransliterate(text: str) -> str:
    """ASCII → German umlauts/ß. MusicBrainz's Lucene search does not fold
    transliterations (live 2026-10-09: artist:"Grauzone" AND recording:
    "Eisbaer" → 0 hits, "Eisbär" → exact match), so the bot retries with the
    de-transliterated spelling when the strict query found nothing."""
    return (text.replace("ae", "ä").replace("oe", "ö")
                .replace("ue", "ü").replace("ss", "ß"))


def _mb_recording_search(artist: str, title: str,
                         artist_mbid: str | None = None) -> list[dict]:
    """Recording search with transient-503 retry and (only on zero results)
    a de-transliterated second pass. `AND status:official` is load-bearing:
    MB's search clusters return IP-dependent top-N compositions, and for
    big-catalog tracks the top hits can be ALL live-bootleg variants (live
    2026-10-09: Bowie "Heroes" from the Pi — 25/25 bootleg releases, zero
    candidates; the canonical studio recording never made the cut).
    `artist_mbid` (from the just-imported track's tags) switches the
    artist clause to `arid:` — a HARD filter, immune to common-title
    flooding: MB's search only BOOSTS by artist name, so "Deafheaven –
    Hunter" could drown in other artists' "Hunter" recordings while the
    brand-new EP wasn't indexed yet (live 2026-10-10: no offer, next
    morning the same query finds the EP). Returns raw recordings or []."""
    variants: list[tuple[str | None, str]] = [(artist, title)]
    detrans = (_detransliterate(artist), _detransliterate(title))
    if detrans != (artist, title):
        variants.append(detrans)
    for v_artist, v_title in variants:
        parts = []
        if artist_mbid:
            parts.append(f"arid:{artist_mbid}")
        elif v_artist.strip():
            parts.append(f'artist:"{v_artist.strip()}"')
        parts.append(f'recording:"{v_title.strip()}"')
        parts.append("status:official")
        for attempt in range(3):  # MB 503 hiccups are transient
            try:
                r = requests.get(SEARCH_URL,
                                 params={"query": " AND ".join(parts),
                                         "limit": 50, "fmt": "json"},
                         headers=HEADERS, timeout=30)
            except requests.RequestException as e:
                print(f"releases: recording search failed "
                      f"({e.__class__.__name__}) — no album offer")
                return []
            if r.status_code == 200:
                recordings = r.json().get("recordings") or []
                if recordings:
                    return recordings
                break  # zero results → try the next spelling variant
            if r.status_code < 500:
                print(f"releases: recording search HTTP {r.status_code} — "
                      "no album offer")
                return []
            time.sleep(3 * (attempt + 1))
        time.sleep(1.05)  # musicbrainz ratelimit: 1/s
    return []
