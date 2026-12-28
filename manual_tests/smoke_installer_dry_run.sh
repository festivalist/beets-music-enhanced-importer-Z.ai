#!/usr/bin/env bash
# Story 8.9: real driver, disposable state, no host services.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
export MUSIK_INSTALLER_MODULES="$root/mods" MUSIK_INSTALLER_TEST=1
export MUSIK_INSTALLER_STATE="$root/saved" TMPDIR="$root/tmp"
mods=$MUSIK_INSTALLER_MODULES
state=$MUSIK_INSTALLER_STATE
music="$root/music library"
mkdir -p "$mods/lib" "$state" "$music" "$TMPDIR" "$root/bin"
cp "$repo/install.d/lib/common.sh" "$mods/lib/"
printf 'MOD_check=ok\nANSWER_library=before\n' > "$state/state.env"
echo original > "$state/installer.log"
cp -r "$state" "$root/expected"
printf 'ANSWER_library=from answers\nANSWER_extra=example\n' > "$root/answers"
cat > "$mods/01-check.sh" <<'MODULE'
#MODULE check|Fixture||1
set -euo pipefail
source "$(dirname "$0")/lib/common.sh"
printf 'plan=%s|%s|%s\n' "$(state_get ANSWER_library)" "$(state_get ANSWER_extra)" "$(state_get MOD_check)"
state_set ANSWER_module written
if [[ ${CRASH:-0} == 1 ]]; then exit 42; fi
finish ok
MODULE

plan() {
    local expected=$1
    shift
    bash "$repo/install.sh" --non-interactive --dry-run "$@" > "$root/out"
    diff -ru "$root/expected" "$state"
    grep -Fx "plan=$expected" "$root/out"
    [[ -z $(ls -A "$TMPDIR") ]]
}
plan 'after|example|' --fresh --answers "$root/answers" --library after
plan 'before||ok' --resume
plan 'from answers|example|ok' --answers "$root/answers"
MUSIK_INSTALLER_STATE="$root/absent" plan '||'
[[ ! -e "$root/absent" ]]
if bash "$repo/install.sh" --fresh --dry-run --answers "$root/missing" 2>/dev/null; then exit 1; fi
if CRASH=1 bash "$repo/install.sh" --dry-run > "$root/out" 2>&1; then exit 1; fi
grep -F 'check rc=42' "$root/out"
diff -ru "$root/expected" "$state"
[[ -z $(ls -A "$TMPDIR") ]]

# Real resume skips the completed module. Real fresh must still persist.
bash "$repo/install.sh" --resume > "$root/out"
if grep -q '^plan=' "$root/out"; then exit 1; fi
cmp "$root/expected/state.env" "$state/state.env"
bash "$repo/install.sh" --fresh --library "$music" > "$root/out"
grep -Fx 'ANSWER_module=written' "$state/state.env"
grep -Fx 'MOD_check=ok' "$state/state.env"

# Run the real verification module against stubbed service discovery.
cp "$repo/install.d/90-verify.sh" "$mods/"
for cmd in sudo systemctl docker dpkg-query findmnt curl smbd; do
    printf '#!/usr/bin/env bash\nexit 1\n' > "$root/bin/$cmd"
done
REAL_MKTEMP=$(command -v mktemp)
export REAL_MKTEMP PROBES="$root/probes"
cat > "$root/bin/mktemp" <<'SH'
#!/usr/bin/env bash
echo "$*" >> "$PROBES"
[[ ${FAIL_PROBE:-0} != 1 ]] || exit 1
exec "$REAL_MKTEMP" "$@"
SH
chmod +x "$root/bin/"*
export PATH="$root/bin:$PATH" INSTALLER_PROJECT_DIR="$root" SUDO_USER="$(id -un)"
echo user > "$music/.verify-probe"
echo user > "$music/.musik-installer-probe"
cp -r "$music" "$root/original"
INSTALLER_DRY_RUN=1 bash "$mods/90-verify.sh" > "$root/out"
[[ ! -e "$PROBES" ]]
diff -ru "$root/original" "$music"
INSTALLER_DRY_RUN=0 bash "$mods/90-verify.sh" > "$root/out"
grep -F -- "$music/" "$PROBES"
diff -ru "$root/original" "$music"
FAIL_PROBE=1 INSTALLER_DRY_RUN=0 bash "$mods/90-verify.sh" > "$root/out"
grep -F 'Schreibrechte fehlen' "$root/out"
diff -ru "$root/original" "$music"
