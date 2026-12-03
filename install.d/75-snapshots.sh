#MODULE snapshots|Rotierende Read-Only-btrfs-Snapshots (daily+weekly)|detect disks musik|0
# Installiert install.d/lib/musik-fs-snapshot nach
# /usr/local/bin/musik-fs-snapshot samt systemd-Timer (taeglich 03:30 +
# woechentlich So 04:00). Auf Nicht-btrfs-Setups (z. B. ext4) ueberspringt
# das Modul sauber mit Exit 77.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/common.sh
source "$HERE/lib/common.sh"

[[ ${INSTALLER_NO_SYSTEMD:-0} == 1 ]] && finish skip "systemd deaktiviert (--no-systemd)"
have btrfs || finish skip "btrfs-progs nicht installiert — nur relevant auf btrfs-Pools"

# Musik-Root aus Installer-State (wie 70-musicgrabber.sh / 90-verify.sh)
LIB=$(state_get ANSWER_library "")
[[ -z "$LIB" && -d "${INSTALLER_MUSIC_MOUNT:-/mnt/music}" ]] && LIB="${INSTALLER_MUSIC_MOUNT:-/mnt/music}"
[[ -n "$LIB" && -d "$LIB" ]] || finish skip "kein Musik-Root vorhanden"

MUSIC_REAL="$(readlink -f "$LIB" 2>/dev/null || echo "$LIB")"
FSTYPE="$(stat -f -c %T "$MUSIC_REAL" 2>/dev/null || true)"
[[ "$FSTYPE" == "btrfs" ]] || finish skip "$LIB liegt nicht auf btrfs ($FSTYPE)"

# Snapshot-Verzeichnis außerhalb des SMB-Shares: Geschwister .snapshots
# neben dem Subvolume. Achtung: st_dev unterscheidet sich je btrfs-
# Subvolume — "gleiches Dateisystem" deshalb über findmnt SOURCE ohne
# [subvol]-Suffix; liegt der Parent auf anderem FS, fallback nach innen.
PARENT="$(dirname "$MUSIC_REAL")"
fs_of() { findmnt -n -o SOURCE -T "$1" 2>/dev/null | sed 's/\[.*//'; }
if [[ -n "$PARENT" && -n "$(fs_of "$PARENT")" && "$(fs_of "$PARENT")" == "$(fs_of "$MUSIC_REAL")" ]]; then
    SNAPDIR="$PARENT/.snapshots"
else
    SNAPDIR="$MUSIC_REAL/.snapshots"
fi

SCRIPT_SRC="$INSTALLER_PROJECT_DIR/install.d/lib/musik-fs-snapshot"
[[ -f "$SCRIPT_SRC" ]] || finish fail "install.d/lib/musik-fs-snapshot fehlt im Repo"

write_timer() {
    local name=$1 desc=$2 cal=$3
    sudocmd tee "/etc/systemd/system/musik-fs-snapshot-${name}.timer" >/dev/null <<EOF
[Unit]
Description=$desc

[Timer]
OnCalendar=$cal
Persistent=true
Unit=musik-fs-snapshot@${name}.service

[Install]
WantedBy=timers.target
EOF
}

step "Installiere /usr/local/bin/musik-fs-snapshot"
run sudocmd install -m 0755 "$SCRIPT_SRC" /usr/local/bin/musik-fs-snapshot

step "Schreibe systemd-Units (musik-fs-snapshot@{daily,weekly})"
if [[ ${INSTALLER_DRY_RUN:-0} == 1 ]]; then
    ok "Dry-Run: Units und Timer werden nicht geschrieben ($MUSIC_REAL -> $SNAPDIR)"
    finish ok "snapshots (dry-run)"
fi

sudocmd tee /etc/systemd/system/musik-fs-snapshot@.service >/dev/null <<EOF
[Unit]
Description=musik read-only btrfs snapshot (%i)
After=local-fs.target

[Service]
Type=oneshot
Environment=MUSIK_MUSIC_SUBVOL=$MUSIC_REAL
Environment=MUSIK_SNAPDIR=$SNAPDIR
ExecStart=/usr/local/bin/musik-fs-snapshot %i
EOF

write_timer daily "Daily read-only btrfs snapshot of the music library" "*-*-* 03:30:00"
write_timer weekly "Weekly read-only btrfs snapshot of the music library" "Sun *-*-* 04:00:00"

sudocmd systemctl daemon-reload
sudocmd systemctl enable --now musik-fs-snapshot-daily.timer musik-fs-snapshot-weekly.timer
ok "btrfs-Snapshot-Timer aktiv (daily 03:30, weekly So 04:00 -> $SNAPDIR)"
finish ok "snapshots aktiv"
