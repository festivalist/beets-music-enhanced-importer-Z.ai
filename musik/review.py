"""Review queue: review.csv (user decisions) and unidentified.csv.

review.csv is generated from every unit with status `review`. The user
fills in the `decision` column (accept / accept2 / override / unmatched /
ignore) and optional override columns, then `musik apply` processes the
edited file in batch.
"""

import csv
import os

from . import state as state_mod
from .results import Result

REVIEW_COLUMNS = [
    "unit",               # "Artist - Album (N Tracks)" — identity up front
    "status",
    "blocker",            # why it didn't auto-accept (short form of reason)
    "guessed_artist",
    "guessed_album",
    "n_files",
    "cand1_source", "cand1_artist", "cand1_album", "cand1_year", "cand1_distance", "cand1_id",
    "cand2_artist", "cand2_album", "cand2_distance", "cand2_id",
    "cand3_artist", "cand3_album", "cand3_distance", "cand3_id",
    "unit_path",          # exact key for apply — fill decisions, don't edit
    "decision",           # accept | accept2 | override | unmatched | ignore
    "override_artist",
    "override_album",
    "override_mbid",
    "notes",
]

UNMATCHED_COLUMNS = [
    "unit_path", "status", "reason", "n_files", "guessed_artist", "guessed_album",
]


def _unit_label(unit: dict) -> str:
    """"Artist - Album (N Tracks)" — the identity a review reader looks
    for, without having to parse a path first."""
    guessed = unit.get("guessed") or {}
    name = " - ".join(x for x in (guessed.get("artist"), guessed.get("album")) if x)
    n = unit.get("n_files", "?")
    return f"{name or os.path.basename(unit.get('path') or '?')} ({n} Track{'s' if n != 1 else ''})"


def _blocker(reason: str) -> str:
    """Short form of the decision reason — drop the boilerplate prefix so
    the actual blocker (artist mismatch, distance, penalties) leads."""
    reason = (reason or "").strip()
    prefix = "below auto-accept confidence: "
    if reason.lower().startswith(prefix):
        reason = reason[len(prefix):]
    return reason[:160]


def _review_row(unit: dict) -> dict:
    cands = unit.get("candidates") or []
    guessed = unit.get("guessed") or {}
    row = {
        "unit": _unit_label(unit),
        "status": unit.get("status", ""),
        "blocker": _blocker(unit.get("reason", "")),
        "guessed_artist": guessed.get("artist", ""),
        "guessed_album": guessed.get("album", ""),
        "n_files": unit.get("n_files", ""),
        "unit_path": unit["path"],
        "decision": "",
        "override_artist": "",
        "override_album": "",
        "override_mbid": "",
        "notes": "",
    }
    for idx, c in enumerate(cands[:3], 1):
        row[f"cand{idx}_source"] = c.get("source", "")
        row[f"cand{idx}_artist"] = c.get("artist", "")
        row[f"cand{idx}_album"] = c.get("album", "")
        row[f"cand{idx}_year"] = c.get("year", "")
        row[f"cand{idx}_distance"] = c.get("distance", "")
        row[f"cand{idx}_id"] = c.get("id", "")
    return row


def write_review_csv(state: dict) -> str:
    from .paths import reports_dir

    path = os.path.join(reports_dir(), "review.csv")
    units_with_review = [
        u for u in state_mod.units(state).values() if u.get("status") == "review"
    ]
    units_with_review.sort(key=lambda u: u["path"])
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=REVIEW_COLUMNS)
        w.writeheader()
        for u in units_with_review:
            w.writerow({k: _review_row(u).get(k, "") for k in REVIEW_COLUMNS})
    return path


def write_unidentified_csv(state: dict) -> str:
    from .paths import reports_dir

    path = os.path.join(reports_dir(), "unidentified.csv")
    rows = [
        u for u in state_mod.units(state).values()
        if u.get("status") in ("unmatched", "network", "error")
    ]
    rows.sort(key=lambda u: (u.get("status"), u["path"]))
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(UNMATCHED_COLUMNS)
        for u in rows:
            w.writerow([
                u["path"], u.get("status", ""), (u.get("reason") or "")[:300],
                u.get("n_files", ""), (u.get("guessed") or {}).get("artist", ""),
                (u.get("guessed") or {}).get("album", ""),
            ])
    return path


def read_decisions(csv_path: str) -> list[dict]:
    out = []
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            decision = (row.get("decision") or "").strip().lower()
            if not decision:
                continue
            out.append({
                "unit_path": row.get("unit_path", ""),
                "decision": decision,
                "override_artist": (row.get("override_artist") or "").strip(),
                "override_album": (row.get("override_album") or "").strip(),
                "override_mbid": (row.get("override_mbid") or "").strip(),
                "notes": (row.get("notes") or "").strip(),
            })
    return out


def apply_decisions(csv_path: str | None = None) -> int:
    """Process an edited review.csv: re-import accepted/overridden units."""
    from .paths import reports_dir

    csv_path = csv_path or os.path.join(reports_dir(), "review.csv")
    if not os.path.isfile(csv_path):
        print(f"no review csv at {csv_path}")
        return 1
    return int(bool(apply_decisions_rows(read_decisions(csv_path)).failed))


def apply_decisions_rows(rows: list[dict]) -> Result:
    """Entscheidungen direkt ausführen (Shape wie read_decisions-Zeilen:
    unit_path/decision/override_*/notes). Der CSV-freie Einstieg für den
    Import-Monitor (Story 9.5) — Aufrufer koordiniert den ingest.lock.
    Liefert die Bilanz und Meldungen je Entscheidung.
    Story 5.11: „zurückgestellt" = der Apply lief, aber die Unit fiel in
    einen offenen Status zurück (z. B. forced id not among candidates →
    review) — kein Erfolg, der Queue-Eintrag besteht zu Recht weiter."""
    from . import engine

    st = state_mod.load()
    result = Result()
    messages = result.messages
    for d in rows:
        unit = state_mod.get_unit(st, d["unit_path"])
        if unit is None:
            result.deferred += 1
            result.retry.append(d)
            msg = f"unbekannte Unit (übersprungen): {d['unit_path']}"
            print(f"  unknown unit (skipped): {d['unit_path']}")
            messages.append(msg)
            continue
        if unit.get("status") not in ("review", "unmatched", "network"):
            if unit.get("status") == "pending":
                result.deferred += 1
                result.retry.append(d)
            elif unit.get("status") == "error":
                result.failed += 1
            else:
                result.unchanged += 1
            msg = (f"nicht reviewbar (Status {unit.get('status')}): "
                   f"{os.path.basename(d['unit_path'])}")
            print(f"  not reviewable, current status {unit.get('status')}: {d['unit_path']}")
            messages.append(msg)
            continue

        if d["decision"] == "ignore":
            state_mod.set_status(unit, "ignored",
                                 d.get("notes") or "ignored via review")
            state_mod.record_action(unit, "ignore", "ignoriert")
            state_mod.save(st)
            result.applied += 1
            messages.append(f"🔇 ignoriert: "
                            f"{os.path.basename(unit.get('import_path') or d['unit_path'])}")
            continue
        if d["decision"] == "unmatched" and unit["status"] == "unmatched":
            result.unchanged += 1
            messages.append(f"bereits unmatched: {d['unit_path']}")
            continue
        if d["decision"] == "unmatched":
            state_mod.set_status(unit, "unmatched",
                                 "confirmed unmatched via review")
            state_mod.record_action(unit, "unmatched",
                                    "auf unmatched gesetzt")
            state_mod.save(st)
            result.applied += 1
            messages.append(f"❓ auf unmatched gesetzt: "
                            f"{os.path.basename(unit.get('import_path') or d['unit_path'])}")
            continue

        forced = {}
        if d["decision"] == "accept":
            forced["album_id"] = cand_id(unit, 1)
            forced["track_id"] = cand_id(unit, 1)
        elif d["decision"] == "accept2":
            forced["album_id"] = cand_id(unit, 2)
            forced["track_id"] = cand_id(unit, 2)
        elif d["decision"] == "override":
            if d.get("override_mbid"):
                forced["album_id"] = d["override_mbid"]
                forced["track_id"] = d["override_mbid"]
            if d.get("override_artist"):
                forced["artist"] = d["override_artist"]
            if d.get("override_album"):
                forced["album"] = d["override_album"]
            if not forced:
                result.unchanged += 1
                msg = (f"override ohne Felder (übersprungen): "
                       f"{os.path.basename(d['unit_path'])}")
                print(f"  override without fields (skipped): {d['unit_path']}")
                messages.append(msg)
                continue
        else:
            result.unchanged += 1
            msg = f"unbekannte Entscheidung {d['decision']!r} (übersprungen)"
            print(f"  unknown decision '{d['decision']}' (skipped): {d['unit_path']}")
            messages.append(msg)
            continue

        # Singleton units have no album-level search: an artist/album-only
        # override would silently re-run the normal (failing) path while
        # reporting "applied".
        if (unit.get("singleton") or unit.get("split_into_singletons")) \
                and not (forced.get("album_id") or forced.get("track_id")):
            result.unchanged += 1
            msg = (f"override am Singleton braucht eine MBID: "
                   f"{os.path.basename(d['unit_path'])}")
            print(f"  override on a singleton needs an MBID "
                  f"(artist/album search is album-only): {d['unit_path']}")
            messages.append(msg)
            continue

        try:
            engine.setup_beets()
            lib = engine.open_library()
            decider = engine.build_decider(unit, forced=forced, lib=lib)
            engine.netrec.clear()
            outcome = engine.run_unit_real(lib, unit, decider)
            engine.merge_result(unit, outcome)
            status = outcome["status"]
            state_mod.set_status(unit, status, outcome.get("reason", ""))
            if status == "error":
                result.failed += 1
                state_mod.record_action(unit, d["decision"], "fehlgeschlagen", unit.get("reason", ""))
                msg = f"FEHLER bei {d['unit_path']}: {unit.get('reason', '')}"
            elif status in state_mod.OPEN_STATUSES:
                state_mod.record_action(unit, d["decision"],
                                        "zurückgestellt",
                                        outcome.get("reason", ""))
                # Story 5.11: Zurückfallen in einen offenen Status ist
                # KEIN Erfolg — die Review-Queue bleibt zu Recht bestehen.
                result.deferred += 1
                msg = (f"⤴️ zurückgestellt [{status}] "
                       f"{os.path.basename(unit['import_path'])}: "
                       f"{(outcome.get('reason') or '')[:120]}")
                print(f"  deferred [{status}] "
                      f"{os.path.basename(unit['import_path'])}")
            elif status not in ("auto", "asis", "review-apply"):
                result.unchanged += 1
                state_mod.record_action(unit, d["decision"], "unverändert", status)
                msg = f"unverändert [{status}] {d['unit_path']}"
            else:
                result.applied += 1
                state_mod.record_action(unit, d["decision"],
                                        f"angewandt [{status}]")
                msg = (f"angewandt [{unit['status']}] "
                       f"{os.path.basename(unit['import_path'])}")
                print(f"  applied [{unit['status']}] "
                      f"{os.path.basename(unit['import_path'])}")
            messages.append(msg)
        except Exception as exc:
            state_mod.set_status(unit, "error", f"{type(exc).__name__}: {exc}")
            msg = f"FEHLER bei {os.path.basename(d['unit_path'])}: {exc}"
            print(f"  ERROR applying {d['unit_path']}: {exc}")
            messages.append(msg)
            result.failed += 1
            state_mod.record_action(unit, d["decision"], "fehlgeschlagen", str(exc))
        state_mod.save(st)

    # Refresh the CSVs and report afterwards.
    write_review_csv(st)
    write_unidentified_csv(st)
    from . import report as report_mod

    report_mod.write_import_report(st)
    print(result.fields("Review")["summary"].splitlines()[0])
    return result


def cand_id(unit: dict, n: int) -> str:
    cands = unit.get("candidates") or []
    if len(cands) >= n:
        # Discogs-Kandidaten tragen int-Ids (Story 9.8) — der Forced-Pfad
        # und die Kandidatenvergleiche erwarten Strings.
        val = cands[n - 1].get("id")
        return str(val) if val is not None else ""
    return ""
