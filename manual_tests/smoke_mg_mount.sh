#!/usr/bin/env bash
# Stories 8.5/8.10: real driver and module, disposable Compose project.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
trap 'echo "failed at line $LINENO"; tail -20 output 2>/dev/null || true' ERR
cd "$root"
mg=$root/musicgrabber
mkdir -p bin state install.d/lib musicgrabber/overlay/static .venv/bin musik
cp "$repo/install.sh" .
cp "$repo/install.d/70-musicgrabber.sh" install.d/
cp "$repo/install.d/lib/"{common.sh,mg_mount.py} install.d/lib/
cp "$repo/musicgrabber/"{docker-compose.yml,.env.example} musicgrabber/
cp "$repo/musik/paths.py" musik/
echo overlay > musicgrabber/overlay/static/index.html
export MUSIK_INSTALLER_STATE=$root/state MUSIK_INSTALLER_TEST=1 INSTALLER_MG_WAIT=0
export INSTALLER_MUSIC_MOUNT="$root/default" SUDO_USER="$(id -un)"
export PATH="$root/bin:$PATH" FIXTURE=$root
export TEST_PY="${TEST_PY:-$repo/.venv/bin/python}"
if [[ ! -x "$TEST_PY" ]]; then export TEST_PY="$repo/.venv/Scripts/python.exe"; fi
printf '#!/usr/bin/env bash\nexec "$TEST_PY" "$@"\n' > .venv/bin/python
cat > bin/sudo <<'SH'
#!/usr/bin/env bash
if [[ $1 == -u ]]; then
    [[ ${DENY:-0} == 0 ]] || exit 1
    shift 2
fi
exec "$@"
SH
cat > bin/id <<'SH'
#!/usr/bin/env bash
if [[ ${2:-} == mockuser ]]; then exec /usr/bin/id "$1"; fi
exec /usr/bin/id "$@"
SH
cat > bin/findmnt <<'SH'
#!/usr/bin/env bash
case "$3" in
    UUID) echo "${DISK:-uuid1}" ;;
    TARGET) echo "${MOUNTPOINT:-/srv}" ;;
    *) exit 1 ;;
esac
SH
cat > bin/install <<'SH'
#!/usr/bin/env bash
mkdir -p -- "${@: -1}"
SH
cat > bin/readlink <<'SH'
#!/usr/bin/env bash
# Git Bash cannot create symlinks without privileges.
if [[ "${@: -1}" == "$FIXTURE/alias" ]]; then echo "$FIXTURE/other music"
else /usr/bin/readlink "$@"; fi
SH
printf '#!/usr/bin/env bash\necho http >> "$FIXTURE/events"\n' > bin/curl
cat > bin/docker <<'SH'
#!/usr/bin/env bash
set -eu
echo "$*" >> "$FIXTURE/events"
source .env
case "$1 ${2:-}" in
    "compose config")
        if [[ -n ${TEST_COMPOSE:-} ]]; then
            exec "$TEST_COMPOSE" config --format json --no-path-resolution
        fi
        grep -Fq '${MG_STAGING:-/mnt/music/_incoming/musicgrabber}' docker-compose.yml
        printf '{"services":{"musicgrabber":{"environment":{"PUID":"%s","PGID":"%s","MUSIC_DIR":"/music"},"volumes":[{"type":"bind","source":"%s","target":"/music","bind":{"create_host_path":false}}]}}}\n' "$PUID" "$PGID" "$MG_STAGING" ;;
    "compose up") touch "$FIXTURE/running" ;;
    "inspect -f") [[ -e "$FIXTURE/running" ]] && echo true ;;
    "inspect musicgrabber")
        printf '[{"State":{"Running":true},"Mounts":[{"Source":"%s","Destination":"/music","Type":"bind","RW":%s}],"Config":{"Env":["PUID=%s","PGID=%s","MUSIC_DIR=/music"]}}]\n' "${LIVE:-$MG_STAGING}" "${RW:-true}" "$PUID" "$PGID" ;;
    "exec --user") stat -Lc '%d:%i' -- "${BOUND:-$MG_STAGING}" ;;
    *) exit 2 ;;
esac
SH
chmod +x bin/* .venv/bin/python
reset_state() {
    printf 'MOD_detect=ok\nMOD_docker=ok\n' > state/state.env
    rm -f musicgrabber/.env running config.yaml
}
run() {
    local rc=0 want=$1
    shift
    : > events
    bash install.sh --resume --non-interactive "$@" > output 2>&1 || rc=$?
    if [[ $rc != "$want" ]]; then cat output events; exit 1; fi
}
reset_state
run 0
grep -q 'kein Musik-Root' output
mkdir "$INSTALLER_MUSIC_MOUNT"
mv musicgrabber/overlay/static/index.html saved
run 1
grep -q 'overlay/static/index.html fehlt' output
[[ ! -e "$mg/.env" ]]
mv saved musicgrabber/overlay/static/index.html
run 0
grep -q 'compose up' events
grep -Fx "MG_STAGING='$INSTALLER_MUSIC_MOUNT/_incoming/musicgrabber'" "$mg/.env"
for dir in Albums Singles Playlists; do [[ -d "$INSTALLER_MUSIC_MOUNT/_incoming/musicgrabber/$dir" ]]; done
grep -Fx "PUID=$(id -u)" "$mg/.env"
if grep -q '^MUSICGRABBER_API_KEY=' "$mg/.env"; then exit 1; fi
cp "$mg/.env" before
run 0
cmp before "$mg/.env"
grep -q 'Container läuft bereits' output
grep -q '^MG_VOLUME_UUID=uuid1$' state/state.env
LIVE="$root" run 1
grep -q 'Container bindet falsches Staging' output
if grep -Eq 'compose up|http' events; then exit 1; fi
BOUND="$root" run 1
grep -q 'anderes Musik-Volume' output
RW=false run 1
grep -q 'kein beschreibbarer Bind-Mount' output
DISK=uuid2 run 1
grep -q 'andere UUID' output
[[ ! -s events ]]
reset_state
mkdir "$root/other music" "$root/alias"
MOUNTPOINT=/ run 1 --library "$root/other music"
[[ ! -e "$root/other music/_incoming" && ! -s events ]]
run 0
grep -Fx "MG_STAGING='$root/other music/_incoming/musicgrabber'" "$mg/.env"
run 0 --library "$root/alias"
[[ ! -e "$root/alias/_incoming" ]]
SUDO_USER=mockuser DENY=1 run 1
grep -q 'Rechte für' output
printf 'directory: "%s"\n' "$root/other music" > config.yaml
run 0 --library "$root/other music"
printf 'musik:\n  ingest:\n    roots: ["/wrong"]\n' >> config.yaml
run 1
grep -q 'Ingest-Konfiguration prüfen' output
printf 'directory: "%s"\n' "$root/other music" > config.yaml
sed -i '/^MG_STAGING=/d' "$mg/.env"
printf "MG_STAGING='%s'\n" "$root" >> "$mg/.env"
run 1
grep -q 'Compose bindet falsches Staging' output
printf 'directory: "%s"\n' "$INSTALLER_MUSIC_MOUNT" > config.yaml
run 1
grep -q 'weicht von config.yaml ab' output
