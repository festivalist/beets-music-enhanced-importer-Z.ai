#!/bin/bash
# Smoke test for install.d/lib/musik-ingest-timer + the musik-ingest.service
# ExecStart wiring (Story 5.10) — netzfrei, no root:
# ein flock-Shim emuliert die dokumentierten flock-Semantiken (Git Bash hat
# kein flock — gleiche Masche wie MUSIK_BTRFS im fs-snapshot-Smoke); wo ein
# echtes flock existiert (CI/Linux), läuft die busy-Passage zusätzlich
# gegen das echte Tool.
#
# Run:  bash manual_tests/smoke_ingest_lock_skip.sh
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="$HERE/../install.d/lib/musik-ingest-timer"
MOD="$HERE/../install.d/60-musik.sh"

fail() { echo "FAIL: $*" >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Shim: spiegelt die dokumentierten Semantiken von
#   flock -n -E <code> <lock> <cmd...>
# (busy → Exit <code>, sonst Kommando ausführen und dessen Exit-Code
# durchreichen). „Belegt" wird über <lock>.busy markiert.
{
  echo '#!/bin/bash'
  echo 'conflict=1'
  echo 'while [ "$#" -gt 0 ]; do case "$1" in'
  echo '  -n) shift;;'
  echo '  -E) conflict="$2"; shift 2;;'
  echo '  *) break;;'
  echo 'esac; done'
  echo 'lock="$1"; shift'
  echo 'if [ -e "$lock.busy" ]; then exit "$conflict"; fi'
  echo '"$@"'
  echo 'exit $?'
} > "$TMP/flock-shim"
chmod +x "$TMP/flock-shim"
export MUSIK_FLOCK="$TMP/flock-shim"

# 1) Usage-Fehler: keine Lock/Command-Argumente → Exit 2
rc=0
bash "$SCRIPT" >/dev/null 2>"$TMP/err" || rc=$?
[ "$rc" = "2" ] || fail "expected usage exit 2, got $rc"
grep -q "usage: musik-ingest-timer" "$TMP/err" || fail "no usage line on stderr"
echo "1) usage error -> exit 2 OK"

# 2) Lock frei, Kommando ok → Exit 0, KEINE Skip-Zeile
out=$(bash "$SCRIPT" "$TMP/l1" sh -c 'exit 0') || fail "free lock + ok cmd failed"
grep -q "Lock belegt" <<<"$out" && fail "skip line on a run that executed"
echo "2) free lock, ok cmd -> exit 0 without skip line OK"

# 3) Lock frei, Kommando scheitert (Exit 3) → 3 bleibt erhalten
rc=0
out=$(bash "$SCRIPT" "$TMP/l2" sh -c 'echo out; exit 3') || rc=$?
[ "$rc" = "3" ] || fail "expected pass-through exit 3, got $rc"
grep -q "out" <<<"$out" || fail "command output lost"
grep -q "Lock belegt" <<<"$out" && fail "skip line on a real failure"
echo "3) real failure -> exit 3 preserved OK"

# 4) Lock belegt (Shim-Markierung) → Journal-Zeile + Exit 0
touch "$TMP/l3.busy"
rc=0
out=$(bash "$SCRIPT" "$TMP/l3" sh -c 'echo SHOULD-NOT-RUN; exit 0') || rc=$?
[ "$rc" = "0" ] || fail "busy lock must exit 0, got $rc"
grep -q "Lock belegt" <<<"$out" || fail "no skip journal line on busy lock"
grep -q "SHOULD-NOT-RUN" <<<"$out" && fail "command ran despite busy lock"
echo "4) busy lock (shim) -> journal line + exit 0 OK"

# 5) Echtes flock, wenn vorhanden (CI/Linux): busy → skip, frei → läuft,
#    echter Fehler bleibt failed
if command -v flock >/dev/null 2>&1 && [ "$(uname -s)" = "Linux" ]; then
    export MUSIK_FLOCK="$(command -v flock)"
    flock -n "$TMP/real.lock" -c 'sleep 2' &
    holder=$!
    sleep 0.2
    rc=0
    out=$(bash "$SCRIPT" "$TMP/real.lock" sh -c 'echo RAN; exit 0') || rc=$?
    [ "$rc" = "0" ] || fail "real flock busy: expected exit 0, got $rc"
    grep -q "Lock belegt" <<<"$out" || fail "real flock busy: no skip line"
    grep -q "RAN" <<<"$out" && fail "real flock busy: command ran"
    wait "$holder"
    out=$(bash "$SCRIPT" "$TMP/real.lock" sh -c 'exit 0') || fail "real flock free: run failed"
    grep -q "Lock belegt" <<<"$out" && fail "real flock free: skip line"
    rc=0
    out=$(bash "$SCRIPT" "$TMP/real2.lock" sh -c 'exit 7') || rc=$?
    [ "$rc" = "7" ] || fail "real flock: exit 7 not preserved, got $rc"
    echo "5) real flock (Linux/CI): busy skip + free run + exit preserved OK"
else
    echo "5) real flock not available here — covered by shim cases + CI"
fi

# 6) Verdrahtung: 60-musik.sh installiert den Wrapper und ruft ihn in der
#    Unit auf (Installer und Skript dürfen nicht auseinanderlaufen)
grep -q "install.d/lib/musik-ingest-timer" "$MOD" || fail "installer does not reference the wrapper"
grep -q "ExecStart=/usr/local/bin/musik-ingest-timer --configured " "$MOD" || fail "unit bypasses configured lock"
out=$(bash "$SCRIPT" --configured sh -c 'exit 75') || fail "configured busy"
grep -q "Lock belegt" <<<"$out" || fail "no configured skip"
rc=0
bash "$SCRIPT" --configured sh -c 'exit 3' || rc=$?
[ "$rc" = 3 ] || fail "configured failure swallowed"
grep -q "musik-ingest-timer" "$SCRIPT" >/dev/null || fail "wrapper lost its identity line"
echo "6) installer wiring (install + ExecStart) OK"

echo "smoke_ingest_lock_skip: alle Assertionen grün"
