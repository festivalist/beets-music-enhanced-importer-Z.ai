#MODULE musicgrabber|MusicGrabber (Docker-Compose, Beschaffungs-Engine)|docker detect|0
# Beschaffungs-Engine Nr. 2 aus dem Repo-Compose-File (PI-SETUP Phase 9).
# Nordstern/SCOPE: MG beschafft ausschließlich bis ins Staging
# <library>/_incoming/musicgrabber — beets/musik bleibt einzige schreibende
# Instanz der echten Bibliothek; das compose-File mountet deshalb nur das
# Staging (plus read-only die Overlay-UI-Dateien, ADR-0001) und fasst die
# Bibliothek nie an.
#
# Live-Lehren eingebaut (Phase 9.8/10): Layout-Anker (Singles/Albums/
# Playlists) HOST-seitig als Run-User anlegen — NIEMALS im Container
# (root-owned → PermissionError-Crash-Loop); Staging-Root nie löschen;
# KEIN API_KEY in der .env (sperrt die UI dauerhaft aus); PUID/PGID müssen
# dem Run-User entsprechen, sonst kann die Pipeline die Dateien nicht lesen.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/common.sh
source "$HERE/lib/common.sh"

RUN_USER="${SUDO_USER:-$(id -un)}"
RUN_UID=$(id -u "$RUN_USER"); RUN_GID=$(id -g "$RUN_USER")
MGDIR="$INSTALLER_PROJECT_DIR/musicgrabber"
MGPORT="${INSTALLER_MG_PORT:-38274}"

step "MusicGrabber (Docker)"

# 1) Musik-Root muss stehen (disks-Modul setzt ANSWER_library)
LIB=$(state_get ANSWER_library "")
PY="$INSTALLER_PROJECT_DIR/.venv/bin/python"
[[ -x "$PY" ]] || PY=python3
CHECK="$HERE/lib/mg_mount.py"
if [[ -f "$INSTALLER_PROJECT_DIR/config.yaml" ]]; then
    configured=$(MUSIK_CONFIG_FILE="$INSTALLER_PROJECT_DIR/config.yaml" "$PY" "$CHECK" library) \
        || finish fail "Ingest-Konfiguration prüfen"
    [[ -z "$LIB" || "$configured" -ef "$LIB" ]] || finish fail "Bibliothek weicht von config.yaml ab"
    LIB="$configured"
fi
[[ -z "$LIB" && -d "${INSTALLER_MUSIC_MOUNT:-/mnt/music}" ]] && LIB="${INSTALLER_MUSIC_MOUNT:-/mnt/music}"
if [[ -z "$LIB" ]]; then
    [[ -z $(state_get MG_VOLUME_UUID "") ]] || finish fail "Bisheriges Musik-Volume fehlt"
    info "Kein Musik-Root vorhanden — MusicGrabber braucht das Staging darunter."
    info "Nach dem Platten-Modul:  bash install.sh --only musicgrabber"
    finish skip "kein Musik-Root"
fi
[[ "$LIB" == /* && -d "$LIB" ]] || finish fail "Musik-Root fehlt: $LIB"
LIB=$(readlink -f -- "$LIB") || finish fail "Musik-Root nicht auflösbar"
STAGING="$LIB/_incoming/musicgrabber"
[[ "$STAGING" != *"'"* && "$STAGING" != *$'\n'* ]] || finish fail "Pfad nicht als .env-Wert darstellbar"

# Ein leeres Mount-Verzeichnis auf der Systemplatte ist kein Musik-Volume.
volume=$(findmnt -rn -o UUID -T "$LIB") || finish fail "Musik-Volume fehlt"
target=$(findmnt -rn -o TARGET -T "$LIB") || finish fail "Mountpunkt fehlt"
[[ -n "$volume" && -n "$target" && "$target" != / ]] || finish fail "Kein eingehängtes Musik-Volume mit UUID"
expected=$(state_get MG_VOLUME_UUID "")
[[ -z "$expected" || "$expected" == "$volume" ]] || finish fail "Musik-Volume hat eine andere UUID"
layout=("$LIB/_incoming" "$STAGING" "$STAGING"/{Singles,Albums,Playlists})
for path in "${layout[@]}"; do
    [[ ! -L "$path" ]] || finish fail "Staging darf nicht umgeleitet werden: $path"
    if [[ -e "$path" ]]; then
        [[ -d "$path" && $(findmnt -rn -o UUID -T "$path") == "$volume" ]] \
            || finish fail "Staging liegt nicht auf dem Musik-Volume: $path"
    fi
done

# 2) Staging + Layout-Anker host-seitig als Run-User (Crash-Loop-Lehre 9.8)
for path in "${layout[@]}"; do
    if [[ ! -d "$path" ]]; then
        run sudocmd install -d -o "$RUN_UID" -g "$RUN_GID" -- "$path" || finish fail "Anlage fehlgeschlagen: $path"
    fi
    if [[ ${INSTALLER_DRY_RUN:-0} != 1 ]]; then
        as_user "$RUN_USER" bash -c '[[ -r "$1" && -w "$1" && -x "$1" ]]' bash "$path" \
            || finish fail "Rechte für $RUN_USER fehlen: $path"
    fi
done
ok "Staging + Anker (Singles/Albums/Playlists) als $RUN_USER: $STAGING"

# 2b) Overlay-Static muss da sein (ADR-0001: Bind-Mount über /opt/musicgrabber/static
# — fehlt er, mountet Docker ein leeres Verzeichnis und die UI 500-t)
if [[ ! -s "$MGDIR/overlay/static/index.html" ]]; then
    finish fail "musicgrabber/overlay/static/index.html fehlt — Checkout unvollständig (git pull)? Overlay-Deploy, ADR-0001"
fi
ok "Overlay-Static vorhanden (gepinntes Image 4.5.4, ADR-0001)"

# 3) .env aus dem Example (PUID/PGID vom Run-User; KEIN API_KEY — s. compose)
if [[ ! -f "$MGDIR/.env" ]]; then
    if [[ ${INSTALLER_DRY_RUN:-0} == 1 ]]; then
        printf '    [dry-run] musicgrabber/.env: PUID=%s PGID=%s TZ=Europe/Berlin\n' "$RUN_UID" "$RUN_GID"
    else
        sed -e "s/^PUID=.*/PUID=$RUN_UID/" -e "s/^PGID=.*/PGID=$RUN_GID/" \
            "$MGDIR/.env.example" > "$MGDIR/.env" 2>/dev/null \
            || printf 'PUID=%s\nPGID=%s\nTZ=Europe/Berlin\n' "$RUN_UID" "$RUN_GID" > "$MGDIR/.env"
        ok ".env erzeugt (PUID=$RUN_UID/PGID=$RUN_GID; ohne API-Key — UI bleibt ohne Login nutzbar)"
    fi
else
    ok ".env bereits vorhanden."
fi

# 4) Container starten (Up-To-Date-Pull nur wenn Container fehlt — 2,6-GB-Image)
cd "$MGDIR"
if [[ ${INSTALLER_DRY_RUN:-0} == 1 ]]; then
    finish ok "dry-run: MG_STAGING=$STAGING, Compose- und Container-Prüfung beim echten Lauf"
fi
if ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?MG_STAGING[[:space:]]*=' .env; then
    printf "\nMG_STAGING='%s'\n" "$STAGING" >> .env || finish fail "MG_STAGING nicht speicherbar"
fi
unset MG_STAGING
source_path=$(sudocmd docker compose config --format json | "$PY" "$CHECK" compose "$RUN_UID" "$RUN_GID") \
    || finish fail "Compose-Konfiguration prüfen"
[[ "$source_path" -ef "$STAGING" ]] || finish fail "Compose bindet falsches Staging ein: $source_path (.env prüfen)"
if [[ $(sudocmd docker inspect -f '{{.State.Running}}' musicgrabber 2>/dev/null) == true ]]; then
    ok "Container läuft bereits."
else
    step "docker compose up -d (erster Start pulled das Image — 2,6 GB, kann dauern)"
    run sudocmd docker compose up -d \
        || finish fail "compose up fehlgeschlagen — 'docker compose logs' prüfen, dann --resume"
fi

actual=$(sudocmd docker inspect musicgrabber | "$PY" "$CHECK" inspect "$RUN_UID" "$RUN_GID") \
    || finish fail "Laufenden Container und /music prüfen"
[[ "$actual" -ef "$STAGING" ]] || finish fail "Container bindet falsches Staging ein: $actual. Nach Jobende mit docker compose up -d --force-recreate neu erstellen."

# 5) HTTP-Probe mit Geduld (erster Start initialisiert)
step "Warte auf Web-UI (http://127.0.0.1:$MGPORT)…"
waited=0; maxwait="${INSTALLER_MG_WAIT:-600}"
until curl -fsS -o /dev/null "http://127.0.0.1:$MGPORT" 2>/dev/null; do
    if [[ $waited -ge $maxwait ]]; then
        warn "Web-UI antwortet nach ${waited}s nicht — Logs: docker compose logs -f"
        warn "Danach erneut:  bash install.sh --only musicgrabber"
        finish fail "MG-Web-UI nicht erreichbar (Port $MGPORT)"
    fi
    sleep 10; waited=$((waited+10))
    printf '    … %ss\n' "$waited"
done
ok "Web-UI antwortet (HTTP 200 auf :$MGPORT)"
if ! curl -fsS -o /dev/null "http://127.0.0.1:$MGPORT/static/js/core.js"; then
    finish fail "Web-UI antwortet, aber /static/js/core.js nicht — Overlay-Mount prüfen (docker compose config; ADR-0001; seit MG 4.4.1 heißt app.js js/core.js+11 Geschwister)"
fi
# monitor.js gibt es NUR in unserem Overlay (Upstream liefert es nicht) —
# 200 hier beweist den Mount; /static/js/core.js allein bliebe bei einem
# falschen Mount-Pfad stumm grün, weil Upstream die Datei selbst mitbringt
# (Lehre Story 10.1: 4.4 zog die App nach /opt/musicgrabber, Monitor-Tab
# verschwand still).
if ! curl -fsS -o /dev/null "http://127.0.0.1:$MGPORT/static/monitor.js"; then
    finish fail "Overlay-Mount WIRKT NICHT: /static/monitor.js 404 (nur ours) — Mount-Pfad in docker-compose.yml gegen /opt/musicgrabber/static prüfen; ADR-0001"
fi
ok "Overlay-Static wird ausgeliefert (/static/js/core.js + /static/monitor.js = unser Overlay)"

# Nach einem Remount kann Docker denselben Quellnamen, aber noch die
# alte Verzeichnisinstanz sehen. Geräte-ID und Inode im Container prüfen.
host_id=$(stat -Lc '%d:%i' -- "$STAGING") || finish fail "Staging fehlt"
live_id=$(sudocmd docker exec --user "$RUN_UID:$RUN_GID" musicgrabber sh -c '
    for path in /music /music/Singles /music/Albums /music/Playlists; do
        test -r "$path" && test -w "$path" && test -x "$path" || exit 1
    done
    stat -Lc "%d:%i" /music
') \
    || finish fail "/music für den Container-Nutzer nicht erreichbar"
[[ -n "$host_id" && "$live_id" == "$host_id" && $(findmnt -rn -o UUID -T "$STAGING") == "$volume" ]] \
    || finish fail "Container sieht ein anderes Musik-Volume"
state_set MG_VOLUME_UUID "$volume"

info "Quellen/Qualität (Monochrome-FLAC lossless-first, Bitrate-Schwelle) im Settings-Tab"
info "der UI pflegen — Story 1.2. Telegram-Notify: NICHT den musik-bot-Token eintragen!"
info "Update:  docker compose pull && up -d — vorher Overlay-Bump-Prozedur (overlay/README.md)"
finish ok "MusicGrabber läuft auf :$MGPORT (Staging: $STAGING)"
