#!/bin/bash
# Smoke test for install.d/lib/musik-fs-snapshot + install.d/75-snapshots.sh
# (Story 12.2) — netzfrei, no root:
# a fake `btrfs` shim records snapshot/delete calls, temp dirs stand in for
# the real subvolume and .snapshots dir, and bash/unit syntax is verified.
#
# Run:  bash manual_tests/smoke_fs_snapshot.sh
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="$HERE/../install.d/lib/musik-fs-snapshot"
MOD="$HERE/../install.d/75-snapshots.sh"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/Musik"
CALLS="$TMP/calls.log"

# shim: records "snapshot -r <src> <dest>" / "delete <path>", creates a dir
# for snapshots so rotation can count them
{
  echo '#!/bin/bash'
  printf 'echo "$*" >> %q\n' "$CALLS"
  printf 'if [ "$1" = "subvolume" ] && [ "$2" = "snapshot" ]; then mkdir "$5"; fi\n'
  printf 'if [ "$1" = "subvolume" ] && [ "$2" = "delete" ]; then rmdir "$3"; fi\n'
} > "$TMP/bin-btrfs"
chmod +x "$TMP/bin-btrfs"

export MUSIK_MUSIC_SUBVOL="$TMP/Musik"
export MUSIK_SNAPDIR="$TMP/snapshots"
export MUSIK_BTRFS="$TMP/bin-btrfs"

fail() { echo "FAIL: $*" >&2; exit 1; }

# 1) pre-import: one snapshot, never rotated
bash "$SCRIPT" pre-import >/dev/null || fail "pre-import exited nonzero"
n=$(ls -1 "$TMP/snapshots" | grep -c "^Musik-pre-import-")
[ "$n" = "1" ] || fail "expected 1 pre-import snapshot, got $n"
grep -q "snapshot -r .*/Musik .*/Musik-pre-import-" "$CALLS" || fail "no snapshot call recorded"
grep -q "delete" "$CALLS" && fail "pre-import must never rotate"

# 2) daily rotation: 9 existing + 1 new -> keeps 7, deletes 3 oldest
for i in 1 2 3 4 5 6 7 8 9; do
  mkdir "$TMP/snapshots/Musik-daily-2026110$i-120000"
done
bash "$SCRIPT" daily >/dev/null || fail "daily exited nonzero"
left=$(ls -1 "$TMP/snapshots" | grep -c "^Musik-daily-")
[ "$left" = "7" ] || fail "expected 7 daily snapshots after rotate, got $left"
grep -q "delete .*/Musik-daily-20261101-120000" "$CALLS" || fail "oldest daily not deleted"
grep -q "delete .*/Musik-daily-20261103-120000" "$CALLS" || fail "third-oldest daily not deleted"
grep -q "delete .*/Musik-daily-20261104-120000" "$CALLS" && fail "deleted too many daily snapshots"
echo "1)+2) pre-import + daily rotation OK"

# 3) weekly keeps 4: 6 existing + 1 new -> keeps 4
rm -rf "$TMP/snapshots/Musik-daily-"* 2>/dev/null
for i in 1 2 3 4 5 6; do
  mkdir "$TMP/snapshots/Musik-weekly-202610$i-120000"
done
bash "$SCRIPT" weekly >/dev/null || fail "weekly exited nonzero"
left=$(ls -1 "$TMP/snapshots" | grep -c "^Musik-weekly-")
[ "$left" = "4" ] || fail "expected 4 weekly snapshots, got $left"
echo "3) weekly rotation OK"

# 4) missing subvolume -> skip exit 77, no snapshot created
export MUSIK_MUSIC_SUBVOL="$TMP/does-not-exist"
bash "$SCRIPT" daily >/dev/null 2>&1; rc=$?
[ "$rc" = "77" ] || fail "missing subvolume should exit 77, got $rc"
echo "4) missing-subvolume skip (exit 77) OK"

# 5) bad mode -> usage exit 2
bash "$SCRIPT" nonsense >/dev/null 2>&1; rc=$?
[ "$rc" = "2" ] || fail "bad mode should exit 2, got $rc"
echo "5) usage guard OK"

# 6) bash syntax + systemd unit templates in install.d/75-snapshots.sh
bash -n "$SCRIPT" || fail "bash -n failed on musik-fs-snapshot"
bash -n "$MOD" || fail "bash -n failed on 75-snapshots.sh"
grep -q "^\[Unit\]" "$MOD" || fail "missing [Unit] section in 75-snapshots.sh"
grep -q "^\[Service\]" "$MOD" || fail "missing [Service] section in 75-snapshots.sh"
grep -q "^\[Timer\]" "$MOD" || fail "missing [Timer] section in 75-snapshots.sh"
grep -q "^\[Install\]" "$MOD" || fail "missing [Install] section in 75-snapshots.sh"
grep -q "ExecStart=/usr/local/bin/musik-fs-snapshot %i" "$MOD" || fail "missing ExecStart in service template"
grep -q "OnCalendar=" "$MOD" || fail "missing OnCalendar in timer template"
grep -q "WantedBy=timers.target" "$MOD" || fail "missing WantedBy in timer template"
grep -q "d5442fef" "$SCRIPT" "$MOD" && fail "hardcoded host disk UUID found in snapshot scripts"
echo "6) bash + systemd unit template + no-hardcoded-UUID checks OK"

echo ""
echo "smoke_fs_snapshot: all checks passed"
