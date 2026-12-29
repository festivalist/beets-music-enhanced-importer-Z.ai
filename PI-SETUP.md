# PI-SETUP — Raspberry-Pi-Aufbau: Link → Download → beets → Plexamp

> **Zielgerät:** Raspberry Pi 5 (ArgonEON), `192.168.50.43` (SSH-Port 22; Stand 2026-11-13, früher .47)
> **Annahme:** Raspberry Pi OS (64-bit, Bookworm oder trixie) mit SSH-Zugang.
>
> **Dieses Dokument pflegen:** Es muss *immer* den aktuellen Stand von
> `install.sh`, den `config.yaml`-Schlüsseln (`musik: fetch:/plex:/bot_allowlist`),
> dem Bot-Ablauf und der Cookie-Handhabung widerspiegeln. Wer etwas an diesen
> Teilen ändert, aktualisiert diese Anleitung im selben Zug.

Die Kette, die hier aufgebaut wird:

```
Handy (unterwegs) ──Link──> Telegram-Bot (auf dem Pi)
   ├─ spotDL (Spotify) / yt-dlp (YouTube-Playlists) / SomeDL (übrige YouTube-Links, Suchtext)
   │    └─ Download als .m4a (mit Premium-Cookies: 256 kbps) → _incoming/
   └─ MusicGrabber (Phase 9 — zweite Beschaffungs-Engine: Suche, Watched
        Playlists/Artists, auch lossless) → _incoming/musicgrabber/
             └─ musik-Pipeline: scan → import (MusicBrainz) → Genre/Cover
                  └─ Plex-Scan (lokaler PMS) → Album erscheint in Plexamp
```

---

## Phase 0 — Voraussetzungen

- [ ] Pi ist per SSH erreichbar: `ssh <user>@192.168.50.43`
- [ ] Internet auf dem Pi (Downloads + MusicBrainz + Telegram)
- [ ] Optional: USB-Festplatte für die Musik (empfohlen bei größeren Libraries)
- [ ] Diese Dinge bereithalten: Telegram-Bot-Token, YouTube-Cookies (Phase 3),
      Plex-Account

## Phase 1 — Installation: ein Befehl (one-shot)

> **Gilt seit EPIC 8 (2026-10-12) auf der ganzen Debian-Familie:**
> Raspberry Pi OS / Debian 12+ (arm64 & amd64) und Ubuntu 22.04/24.04.
> OMV ist optional und nur auf Debian/RasPiOS — Ubuntu bekommt den
> gleichwertigen ohne-OMV-Pfad (fstab + Samba-Freigabe mit force user).

**Noch frisch geflasht?** Raspberry Pi Imager: *Raspberry Pi OS (64-bit, Lite
reicht)* wählen, im Zahnrad-Settings Hostname (z. B. `musikpi`), **SSH
aktivieren**, User/Passwort setzen → flashen, booten. Dann
`ssh <user>@<host-ip>` und:

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git
git clone https://github.com/festivalist/beets-music-enhanced-importer-Z.ai.git ~/musik
cd ~/musik
bash install.sh
```

`bash install.sh` erkennt OS/Architektur und arbeitet eine Modulliste ab
(`bash install.sh --list` zeigt sie) — jede Frage nur einmal, Abbrüche
werden beim nächsten Lauf automatisch fortgesetzt:

| Modul | Was passiert | Frage/Entscheidung |
|---|---|---|
| detect | OS/Arch-Matrix, OMV ja/nein auf diesem System | — |
| base | git, Python 3.10+, ffmpeg, fpcalc, flac | — |
| disks | Musik-Datenplatte: btrfs/ext4 formatieren, `/mnt/music` mounten, fstab per UUID+nofail mit Probe+Rollback | Platte(n) aus Kandidatenliste (nur freie, nicht eingehängte); Identität + Eintippen von **JA** vor jedem Formatieren; „später“ möglich |
| omv | optional, nur Debian-Familie: offizielles InstallScript + Integrations-Checkliste | OMV installieren? (SSH-Härtung-Warnung!) |
| samba | ohne-OMV-Pfad: SMB-Freigabe „Musik“ mit force user (drop-here.bat-fähig) | — |
| docker | docker.io + docker-cli + Compose-v2-Binary (arch-bewusst) | Docker installieren? |
| plex | nativ per apt-Repo; trixie-SHA1 automatisch erkannt → Plan B (.deb von plex.tv); danach Claim/Token/config.yaml-Assistenz | Plex installieren? |
| musik | venv, beets/spotDL/SomeDL, Deno, Setup-Wizard, Self-Test, systemd bot+timer | Wizard (unten) |
| musicgrabber | Compose-Deploy aus dem Repo, Staging-Anker host-seitig, HTTP-Probe | — |
| snapshots | rotierende Read-Only-btrfs-Snapshots (daily 03:30 / 7 Stück, weekly So 04:00 / 4 Stück) nach `<Musik-Dev>/.snapshots/` (root-only 700); auf Nicht-btrfs sauber übersprungen | — |
| verify | Report-Karte: jede Komponente real angeprobt + Liste manuell offener Schritte | — |

**Robustheit:** Pflichtmodul-Fail stoppt mit Resume-Hinweis, Optionalmodul-
Fail läuft weiter; `--dry-run` probt alles durch (auch destruktive Schritte
werden nur angezeigt), `--answers <file>` + `--non-interactive` für
Automatisierung, `--core-only` = altes Nur-Repo-Verhalten,
`--add-disk` = später ausgebaute Platte nachtragen (eigener Mount oder
`btrfs device add` in den Musik-Pool). State: `/var/lib/musik-installer/`.

Bei `--dry-run` arbeiten alle Module mit einer temporären Kopie des
Resume-Stands. Mit `--fresh --dry-run` beginnt die Vorschau leer.
`--answers` und danach `--library` gelten nur für diesen Probelauf.
State und Log auf dem System bleiben unverändert. Die Vorschau prüft
keine Schreibrechte auf der Musikplatte. Beim echten Lauf verwenden
`disks` und `verify` dafür je eine exklusiv angelegte temporäre Datei
unter dem Benutzerkonto, das die Musik verwaltet.

### Manuelle Variante: USB-Platte ohne Installer mounten

(ext4 empfohlen; NTFS funktioniert, ist aber langsamer und mäßiger bei
Berechtigungen — der Installer-Platten-Dialog macht all das ab Story 8.2
automatisch, dieser Block ist die Handvariante für Sonderfälle:)

```bash
lsblk -f                                   # UUID der Platte finden
sudo mkfs.ext4 /dev/sda1                   # NUR wenn Platte leer/neu ist!
sudo mkdir -p /mnt/music
sudo nano /etc/fstab                       # Zeile ergänzen:
#   ext4:  UUID=<die-uuid>      /mnt/music  ext4    defaults,nofail            0 2
#   NTFS:  /dev/sda1            /mnt/music  ntfs-3g defaults,nofail,uid=1000,gid=1000 0 0
sudo mount -a
sudo chown -R $USER:$USER /mnt/music
```

**Alternativ NAS-Share (SMB):**

```bash
sudo apt install -y cifs-utils && sudo mkdir -p /mnt/music
# /etc/fstab:  //192.168.50.10/music  /mnt/music  cifs  credentials=/root/.smbcred,uid=1000,nofail  0 0
sudo mount -a
```

> **Wichtig:** Imports *verschieben* Dateien — der Quelldownload-Ordner muss
> beschreibbar sein. Ein nur-lesendes Share taugt als Bibliotheks-Ziel, aber
> nicht als Import-Quelle.

Ohne USB-Platte: einfach `~/Music` nutzen (Standard) — der Wizard fragt den
Bibliotheksordner ab bzw. nimmt `--library` entgegen.

> Die alte Phase 2 (Repo holen + install.sh) ist 2026-10-12 in Phase 1
> aufgegangen; die Nummerierung der Folgephasen bleibt unverändert.

**Wizard-Fragen:**

| Frage | Antwort |
|---|---|
| Music library root | Enter (= `/mnt/music`, per `--library` gesetzt) |
| Beets database file | Enter (Standard: `/mnt/music/beets-library.db`) |
| Discogs personal access token | einfügen oder Enter (= später nachholen) |
| Telegram bot token (BotFather) | **einfügen** (wird in `telegram_token.json` gespeichert) |

Am Ende muss der **Self-Test grün** sein:

```bash
.venv/bin/python musik.py fetch --self-test
# spotdl / somedl / ffmpeg müssen Versionen zeigen
```

## Phase 3 — YouTube-Premium-Cookies (256 kbps)

Cookies gehören auf den **Pi** (dort laufen die Downloads), Dateiname `cookies.txt`
im Repo-Ordner (`~/musik/cookies.txt`). Config ist bereits vorbereitet
(`musik: fetch: cookies_file: cookies.txt`).

**Export am PC/Mac (einmalig, ~5 Minuten):**

1. **Empfohlen: eigenes Browser-Profil anlegen** (Chrome/Firefox: Profil
   „musik-bot" o. ä.). Das isoliert die Session: Sollte YouTube sie je
   invalidieren, bleibt dein Alltags-Browser unberührt. *Kein zweiter
   Account nötig — gleicher Premium-Account, anderes Profil.*
2. Im neuen Profil bei **youtube.com / music.youtube.com** mit dem
   Premium-Account einloggen und `https://music.youtube.com` öffnen.
3. Browser-Erweiterung **„Get cookies.txt LOCALLY"** installieren
   (Chrome/Firefox Store — der Name enthält „LOCALLY", nicht die
   Cloud-Varianten!).
4. Auf der geöffneten music.youtube.com-Seite: Erweiterung → **Export** →
   Format **Netscape**. Es entsteht eine `music.youtube.com_cookies.txt`.
5. Datei nach `cookies.txt` umbenennen.

**Auf den Pi übertragen (vom PC aus, in PowerShell/cmd):**

```powershell
scp cookies.txt <user>@192.168.50.43:~/musik/cookies.txt
```

**Auf dem Pi absichern und prüfen:**

```bash
cd ~/musik
chmod 600 cookies.txt                      # enthält Session-Tokens!
grep -c "youtube" cookies.txt              # sollte > 0 Zeilen liefern
```

**Verhalten:** Cookies aktiv → 256 kbps, weniger Bot-Prüfungen,
altersbeschränkte Videos. Datei fehlt/abgelaufen → Warnung im Log und
anonymer Download mit 128 kbps (nichts bricht). **Neu exportieren** musst
du nach Logout oder Passwortwechsel — ansonsten halten Cookies lange.

**Cookie refreshen (Story 1.2 tooling, 2026-11-14):** YouTube-Sessions
sterben serverseitig — die Datei sieht dann noch gut aus, während
Downloads still auf 128 kbps fallen. Der Bot **prüft deshalb alle 6 h
aktiv** (GET youtube.com/account mit dem Jar). Der Bot folgt keiner
Umleitung. HTTP 200 bestätigt die Anmeldung, eine Umleitung zu
`accounts.google.com` zeigt den Ablauf an. Der Import-Monitor
(`:8283/monitor`) zeigt das aktuelle Prüfergebnis. Bei einem Timeout oder
einer anderen Umleitung steht dort „Cookie unklar“.

Seit Story 5.18 erhält jeder freigegebene Chat genau eine **Telegram-Warnung**
beim Wechsel von gültig zu abgelaufen. Unklare Antworten ändern den letzten
bestätigten Zustand für die Warnung nicht. Zeigt die erste Prüfung nach
einem Bot-Neustart bereits eine abgelaufene Sitzung, erscheint der Hinweis
nur im Monitor. Nach erneuter erfolgreicher Anmeldung ist die Warnung
wieder aktiv.

**Refresh-Prozedur (die 5 Schritte oben erneut — ~5 Minuten):**
1. Im „musik-bot"-Profil (oder Premium-Account-Profil) auf
   music.youtube.com: Erweiterung **„Get cookies.txt LOCALLY"** →
   Export **Netscape** → in `cookies.txt` umbenennen.
2. `scp cookies.txt pi@192.168.50.43:~/musik/cookies.txt`
3. `ssh pi@192.168.50.43 "chmod 600 ~/musik/cookies.txt"` — fertig;
   der nächste Download läuft wieder mit 256 kbps (Monitor zeigt
   „🍪 Cookie frisch").

**Risiko-Hinweis (Kurzfassung, Details im README-Runbook):** Die Pipeline ist
mit Cookies extra zahm (max. 2 Threads, Request-Pacing, lange Retry-Pausen,
Bot-Check-Erkennung mit 5-fach verlängerter Pause). Bei persönlichem Volumen
ist der realistische Worst Case eine invalidierte Session. Automatisiertes
Downloaden verstößt gegen YouTube-ToS — Restrisiko liegt beim Account-Inhaber.

## Phase 4 — Telegram-Bot auf dem Pi scharf schalten

**Wichtig zuerst:** Ein Bot-Token darf nur von **einem** Poller genutzt werden.
Läuft noch der Windows-Test-Bot, stoppe ihn vorher (Windows: die Python-Prozesse
mit `musik.py bot` beenden bzw. das Fenster schließen) — sonst gibt es
409-Konflikte.

```bash
# Token ist schon da (Phase 2, Wizard) — sonst:
#   nano ~/musik/telegram_token.json   →  {"token": "123:ABC..."}
sudo systemctl start musik-bot
sudo systemctl enable musik-bot           # startet beim Boot (Installer hat das schon)
journalctl -u musik-bot -f                # Log live mitverfolgen
```

**Chat-ID freischalten (einmalig):**

1. Dem Bot vom Handy aus eine Nachricht schicken (welcher Bot es ist, steht im Log: `journalctl -u musik-bot | grep listening`).
2. Antwort: „🚫 Nicht autorisiert. Deine Chat-ID ist **123456789** …"
   *(Die gleiche ID steht im Log: `journalctl -u musik-bot | grep unauthorized`)*
3. Auf dem Pi: `nano ~/musik/config.yaml` →
   `musik: bot_allowlist: [123456789]` → speichern.
4. `sudo systemctl restart musik-bot`

Danach: `/start` → Begrüßung, `/status` → „gerade läuft nichts", `/asis` →
wartende Import-Einheiten als Knöpfe. Fertig.

**Import-Monitor-Endpoint (ab Story 9.1):** Der Bot öffnet im selben
Prozess einen LAN-HTTP-Endpoint — **Port 8283**, nur LAN, keine Auth
(dieselbe Betriebsart wie die MusicGrabber-UI; kein Port-Forwarding!).
`GET http://<pi>:8283/api/status` liefert den Import-Snapshot
(Job-Queue, Ingest-Stand, Review-Queue, `_incoming`-Stau), `POST
/api/action` nimmt Aufträge an (asis/retry/ingest) — die Grundlage für
den Web-Tab aus EPIC 9. Abschalten oder Port ändern in `config.yaml`:

```yaml
musik:
    bot_http: {enabled: false}     # oder {port: 8xxx, host: 127.0.0.1}
```

## Phase 5 — Plex Media Server (auf dem Pi) + Plexamp-Anbindung

**5.1 Installation (ARM64):**

> **Installer (EPIC 8, Plex-Modul)** richtet Repo+Key ein, erkennt das
> SHA1-Problem automatisch und weicht dann auf Plan B (direktes .deb von
> der plex.tv-API) aus — plus Claim/Token/config.yaml-Assistenz über
> `bash install.sh --only plex`. Die folgende Handschrift bleibt als
> Referenz und für manuelle Reparaturen:

> **Bekanntes Problem (Stand 2026-09-21), betrifft trixie:** Der
> Plex-Repo-Signatur-Key hat nur SHA1-Selbstsignaturen. Aktuelles Raspberry Pi
> OS (Debian trixie) prüft apt-Signaturen mit `sqv` (Sequoia), und seit dem
> 2026-02-01-Cutoff lehnt der SHA1 ab — `apt update` bricht ab mit „Signing
> key … is not bound … SHA1 is not considered secure since 2026-02-01". Der
> Key selbst ist echt. **Wichtig:** sqv akzeptiert als Key-Bindung nur
> **Selbstsignaturen** — der Key lässt sich nicht lokal neu signieren (auch
> nicht zurückdatiert; getestet, scheitert am selben Fehler). Nur Plex kann
> den Key heilen. Workaround bis dahin: die SHA1-Policy von sqv über eine
> Umgebungsvariable lockern (apt-secure bleibt an, es werden nur Alt-Keys
> wieder akzeptiert). Sobald Plex einen neuen Key veröffentlicht:
> Übersteuerung entfernen (`sudo sed -i '/SEQUOIA_CRYPTO_POLICY/d'
> /etc/environment` + Datei löschen) und Original-Key frisch importieren.

```bash
sudo apt install -y curl gnupg
echo deb https://downloads.plex.tv/repo/deb public main | sudo tee /etc/apt/sources.list.d/plexmediaserver.list
curl -fsSL https://downloads.plex.tv/plex-keys/PlexSign.key | sudo gpg --dearmor -o /etc/apt/trusted.gpg.d/plex.gpg

# 1) Policy-Übersteuerung anlegen: vorhandene Standard-Policy kopieren und
#    darin den SHA1-Cutoff hochsetzen; fehlt sie, eine Minimal-Policy schreiben:
sudo cp /etc/crypto-policies/back-ends/apt-sequoia.config /etc/sequoia-plex-allow-sha1.config 2>/dev/null \
  && sudo sed -i '/sha1/Is/2026-02-01/2066-01-01/g' /etc/sequoia-plex-allow-sha1.config \
  || printf '[hash_algorithms]\nsha1.collision_resistance = "always"\nsha1.second_preimage_resistance = "always"\n' \
      | sudo tee /etc/sequoia-plex-allow-sha1.config
#    (Keys exakt so — sqv erwartet: second_preimage_resistance, collision_resistance,
#     default_disposition. Bei Parse-Fehlern schlägt sqv für ALLE Repos fehl!)

# 2) Testen — welche der beiden Variablen sqv liest, variiert je nach Stand:
sudo SEQUOIA_CRYPTO_POLICY=/etc/sequoia-plex-allow-sha1.config apt update \
  || sudo APT_SEQUOIA_CRYPTO_POLICY=/etc/sequoia-plex-allow-sha1.config apt update
#    Läuft der Plex-Eintrag jetzt ohne Err durch? → weiter zu 3).
#    Immer noch SHA1-Fehler? Diagnose:  sudo SEQUOIA_CRYPTO_POLICY="" apt update
#    (leere Policy = völlig ohne Limit, NUR als Einmal-Test!)
#      - das geht, die Policy-Datei oben aber nicht → Datei-Format anpassen
#      - das geht auch nicht → env erreicht sqv nicht → Plan B unten

# 3) Dauerhaft machen (gilt nach Neu-Anmeldung) + installieren:
echo 'SEQUOIA_CRYPTO_POLICY=/etc/sequoia-plex-allow-sha1.config' | sudo tee -a /etc/environment
sudo apt install -y plexmediaserver
```

**Plan B — ganz ohne Repo** (falls die Policy-Übersteuerung auf deinem System
nicht greift; Updates dann manuell über denselben Block):

```bash
sudo mv /etc/apt/sources.list.d/plexmediaserver.list{,.disabled}
URL=$(curl -fsSL https://plex.tv/api/downloads/5.json | python3 -c \
  "import json,sys;d=json.load(sys.stdin)['computer']['Program'];print(next(r['url'] for r in d['releases'] if r['distro']=='debian' and 'arm64' in r.get('build','')))")
cd /tmp && curl -fsSLO "$URL" && sudo apt install ./"${URL##*/}"
```

**5.2 Server claimen:** Am PC im Netzwerk `http://192.168.50.43:32400/web`
öffnen, mit dem Plex-Account anmelden.

**5.3 Musik-Bibliothek anlegen:** Plex Web → Settings → Libraries →
**Add Library → Music** → Ordner **`/mnt/music`** wählen (der Library-Root
aus Phase 2). Name merken (z. B. „Musik").

**5.4 X-Plex-Token besorgen** (auf dem Pi):

```bash
sudo cat "/var/lib/plexmediaserver/Library/Application Support/Plex Media Server/Preferences.xml" \
  | grep -oP 'PlexOnlineToken="[^"]+"'
```

**5.5 In musik eintragen:** `nano ~/musik/config.yaml`, im `musik:`-Block:

```yaml
    plex:
        url: http://127.0.0.1:32400      # PMS läuft auf demselben Pi
        token: DER-TOKEN-AUS-SCHRITT-5.4
        section: Musik                    # exakt der Library-Name aus 5.3
```

**5.6 Für „von unterwegs" wichtig:** In Plex Web → Settings → **Remote Access**
aktivieren (UPnP oder Portfreigabe 32400 im Router). Ohne das funktioniert
Plexamp nur im Heimnetz — Downloads gehen trotzdem (Bot läuft über Telegram).

**Berechtigungs-Falle:** Läuft der Bot als dein User und Plex als
`plex`-User, braucht Plex Leserechte auf `/mnt/music`:
`sudo chmod -R o+rX /mnt/music` (oder Gruppe `plex` ergänzen).

**5.7 Playlists in Plexamp (automatisch):** Ein **Playlist-Link** (Spotify
„…/playlist/…" oder YouTube „…list=…") erzeugt zusätzlich zur Album-Import-Kette
eine echte **Plex-Playlist** — gleiche Reihenfolge, gleicher Name wie in
Spotify/YouTube, sofort in Plexamp sichtbar. Dazu läuft nach dem Import:

1. spotDL schreibt beim Download eine `.m3u8` (Reihenfolge + Name) in den
   Job-Ordner,
2. musik vergleicht jeden Eintrag mit Neuzugängen und Bestand in beets.
   Widersprüchliche Künstler schließen einen Treffer aus. Ohne Künstler
   genügt nur ein eindeutiger exakter Titel. Gleichstände bleiben offen.
   Die `.m3u` unter **`/mnt/music/_playlists/`** enthält die zugeordneten
   Pfade in Quellreihenfolge einschließlich Wiederholungen,
3. die Datei wird an PMS hochgeladen (`POST /playlists/upload`; der Import
   prüft Anzahl und Reihenfolge der Dateipfade über
   `GET /playlists/{ratingKey}/items` gegen die exportierte M3U).

Nichts zu tun — es reicht der `plex:`-Block aus 5.5. Feintuning (optional)
in config.yaml: `playlists: false` (aus), `playlist_attempts`/`playlist_wait`
(Retry-Verhalten beim Scan), `playlist_dir` (anderer Ablageort). Tracks, die
noch im Review parken, fehlen in der Playlist zunächst — ein späterer
`/asis`-Import ergänzt sie und lädt die Playlist neu hoch. Manueller
Retry: `.venv/bin/python musik.py plex --playlist "Name"` (oder `all`).

**YouTube-Playlists** einschließlich `watch?v=…&list=…` speichern bei
neuen Aufträgen Reihenfolge und Video-IDs in `_youtube.json`. Die Daten
kommen aus YouTube Music, ersatzweise von yt-dlp. yt-dlp lädt die
Aufnahmen direkt anhand der ID und nutzt die konfigurierten Cookies.
Bei Wiederaufnahme werden falsche Dateien neu geladen. Vor Import und
Plex-Upload prüft musik Quelle, Künstler, Titel mit Versionszusatz und
Dauer (maximal drei Sekunden Abweichung). Nur bei fehlendem Download
darf auch ein passender Bestandstitel ohne Quell-ID einspringen.
Alte Aufträge ohne Manifest behalten beim Fortsetzen die SomeDL-Logik.
Nach dem Update `.venv/bin/python -m pip install -r requirements.txt`
ausführen und den Bot im Leerlauf neu starten. Downloadfehler
bleiben in der Queue als Fehler sichtbar. Bei Signaturfehlern trotz Deno
mit `.venv/bin/python -m pip install -U "yt-dlp[default]" yt-dlp-ejs`
beide Pakete aktualisieren, mit `.venv/bin/python -m pip check` prüfen
und den Bot im Leerlauf neu starten.

**5.7b Wichtig — Pfad-Trenner (Vorfall 2026-10-08):** Die `paths:`-
Templates in config.yaml müssen **Forward-Slashes** haben. Das Setup-
Wizard erzeugt sie seit dem Fix plattformkorrekt; die vor dem Fix
erzeugten Pi-Configs hatten Windows-Backslashes — beets flacht die auf
Linux zu `_` im Dateinamen ab, und die **gesamte Bibliothek lag flach im
Root** (`Grauzone_1981 - Grauzone_01 ….m4a`). Behoben durch: Templates in
config.yaml auf `/`, dann alle Items per `Item.move()` re-gehomed (DB-
Pfade wandern mit), Playlist-m3us aus den item_ids regeneriert und
`plex --playlist all` neu hochgeladen. Phase 5b (Windows-Bestand) darf
erst mit korrekten Templates laufen — vorherige Imports wären flach
gelanden.

**5.7c EPIC 13 — Plex/Ingest-Last-Entzerrung (2026-12-14):** Plex und die
musik-Kette teilen sich denselben Pi (USB-Disk + 4 ARM-Kerne); ein
gleichzeitiger Ingest + Bibliotheks-Scan hat Streams ins Stocken gebracht
(Vorfall 14.12., Simpsons-Stream). Drei Maßnahmen:

1. **Scan-Defer (13.1):** `refresh_library` prüft vor dem Scan-Anstoß
   `/status/sessions` und wartet, solange jemand gerade etwas streamt
   (`plex: scan_defer_max` max. Wartezeit, Default 600 s; `scan_defer_poll`
   20 s; bei API-Fehler fail-open). Läuft der Stream länger, wird der Scan
   übersprungen und in `<state_dir>/plex-refresh-pending` vermerkt —
   der nächste ändernde musik-Befehl, Bot-Job oder Ingest-Lauf holt ihn
   nach (seit Story 5.6, und ohne Warteschleife: ein Lookup, sonst
   bleibt der Vermerk stehen, damit der Timer-Lauf nicht bei laufender
   Wiedergabe auf dem Ingest-Lock sitzt; wird gewartet, sagt `musik` das
   vorher).
   Seit 14.12 vergleicht der Plex-Haken die Inhalte der beets-Tabellen
   für Titel, Alben und Zusatzfelder. Das Anlegen oder Leeren der WAL-Datei
   allein löst keinen Scan aus. Nach HTTP 503 bleibt der Vermerk bis zum
   ersten erfolgreichen Refresh (HTTP 200) stehen. Bei der Diagnose deshalb
   vor dem Timerlauf auch den Vermerk prüfen. Die Ursache des HTTP 503
   auf dem Server ist davon unabhängig.
2. **Ingest entdüsen (13.1 + 13.6):** systemd-Drop-ins
   `/etc/systemd/system/musik-{ingest,bot}.service.d/10-resources.conf`
   (`Nice=10`, `IOSchedulingClass=idle`, `IOSchedulingPriority=7`) —
   Import/Downloads bekommen Idle-I/O-Priorität; Stream und DB-Versorgung
   haben Vorrang. Die **CPU-Drossel ist zeitgesteuert (13.6)**:
   `/usr/local/sbin/musik-cpu-throttle on|off` setzt/entfernt
   `20-cpuquota-day.conf` (CPUQuota=50%) in denselben Drop-in-Ordnern;
   daemon-reload wirkt live auf laufende Units. Timer: **on täglich
   07:00**, **off So–Do 23:30** und **Sa/So 01:00** (Fr/Sa-Nächte werden
   länger gestreamt). Nachts volle CPU — dort läuft auch das
   Heavy-Fenster 13.2 (22:00–08:00), die Überschneidung ist gewollt.
   Fallback, falls die Timer fehlen: `10-resources.conf` statisch mit
   `CPUQuota=50%` ergänzen.
3. **Heavy-Fenster (13.2):** Upgrade-Nachladen-Batches starten nur im
   konfigurierten Fenster `musik: heavy_window` (Pi: `"22:00-08:00"`).
   Außerhalb bleibt der Batch queued (Job-Summary merkt den Aufschub) und
   ein Daemon-Thread legt ihn bei Fenster-Öffnung zurück in die Queue;
   nach einem Bot-Restart re-enqueued `recover_interrupted` ihn sowieso.
   Kleine Ingests (Timer, Watchlists) laufen weiterhin im 15-Min-Takt.

Zur Diagnose 14.12. gehört außerdem: Plex schreibt DEBUG-Zeilen immer in
das Server-Log — kein umstellbarer „Debug-Modus". Die ~10 MB/Min während
Voll-Scans sind reine Scan-Dauer-Flut; relevante Log-Zeitraume können dabei
rausrotiert werden.

**5.7d EPIC 14 — Performance-Audit (2026-12-15):** die Messrunde nach
EPIC 13 (Rezepte unten) fand drei strukturelle Ursachen statt der
vermuteten Symptome „Plex-Analyse" und „PMS zu langsam":

1. **Plex-Sections dürfen die Musikbibliothek nicht umschließen.** Live
   hatte die Section „Filme" den ganzen Datenträger als Ordner
   (`/srv/dev-disk-by-uuid-…/` statt `…/Filme`). Ihr Scanner lief bei
   jedem Plan-Scan (zeitgesteuert, je Section alle ~18 min) und bei jedem
   Schreibzugriff auf `beets-library.db` oder `_playlists/*.m3u`
   (inotify) durch den kompletten Musikbaum: ~80 % eines Kerns
   Dauerlast, 10 MB Log/min, ein Lauf kam nie fertig. **Regel:** jede
   nicht-Musik-Section bekommt genau ihren eigenen Ordner (`…/Filme`,
   `…/Serien2`); die Musik-Section genau `…/Musik`. (`_incoming` und
   `_trash` liegen darin; seit Story 5.4 blendet `.plexignore` sie aus,
   s. 5.7d Punkt 4.) `musik
   doctor` prüft das
   (Zeile „plex sections enclosing the library"). Die Korrektur ist ein
   Eingriff in eine fremde Bibliothek und braucht die Freigabe des
   Owners (Einzelfall, keine Regel — s. SCOPE 14.8): in Plex Web
   (Settings → Libraries → Bibliothek → Edit → Folders) oder per API —
   dort **nur** so (PMS 1.43.6, 15.12. verifiziert; das ist der Request,
   den der ausgelieferte Web-Client 4.162.1 selbst sendet):
   `PUT /library/sections/<id>?name=…&type=…&agent=…&scanner=…&language=…&location[]=<Ordner>`
   — Parameter im **Query-String** (Form-Body → 400), Ordnerliste als
   `location[]` (`location[0]` wird ignoriert: 200 ohne Wirkung;
   `POST …/locations` → 404). Nur senden, wenn keine Section scannt
   (`/activities` leer, `refreshing=0`), vorher die Plex-DB sichern.
   Die Ordnerliste wird komplett ersetzt: Items unter dem neuen Ordner
   behalten ihre ID, alles außerhalb wird aus der Bibliothek entfernt
   (Dateien bleiben), der Server scannt die Section danach selbst.
   **Live korrigiert 15.12.** (Zahlen: ToDo 14.8). Im selben Zug baut
   PMS alle inotify-Watches neu — steht das Log voll `Failed to add
   watch … (28: No space left on device)`, ist
   `fs.inotify.max_user_watches` erschöpft (hier 30580; die Section auf
   dem Datenträger-Root hielt zusätzlich rund 12.000 Watches im
   Musikbaum).
   **Echtzeit-Erkennung (15.12. per Probe gemessen):** eine neue
   sichtbare Datei in `Filme/`, `Serien/` oder `Serien2/` löst den Scan
   derselben Section in derselben Sekunde aus; versteckte Dateien
   (Punkt-Präfix) lösen nirgends etwas aus; die Musik-Section reagiert
   nicht auf Dateiänderungen (ToDo 5.5) — ihre Updates kommen von
   `musik` und vom Plan-Scan. **Seit Story 5.6 endet alles, was die
   Bibliothek ändern kann, in `plex.sync_library`** — jeder ändernde
   `musik`-Befehl und jeder Bot-Job, auch der Review-Apply des
   Import-Monitors, der im Bot-Prozess importiert: angefragt wird nur,
   wenn die beets-DB sich während des Befehls geändert hat (Importe UND
   Löschungen) oder ein Scan offen ist; ein Scan, der nicht angefragt
   werden konnte (Wiedergabe, HTTP-Fehler, abgestürzter Befehl), steht in
   `<state_dir>/plex-refresh-pending`, der nächste Lauf holt ihn nach.
   Am Plan-Scan hängt die Musik-Bibliothek damit nur noch, wenn etwas
   außerhalb von `musik` sie ändert.
   **Plan-Scan-Intervall** (`ScheduledLibraryUpdateInterval`, 900 =
   15 min, gilt für alle Sections): Plex Web → Settings → Library →
   „Scan my library automatically" (Intervall-Liste); „Update my library
   automatically" muss an bleiben (Echtzeit-Erkennung für Filme und
   Serien). Per API wie der
   Web-Client: `PUT /:/prefs?ScheduledLibraryUpdateInterval=<Sekunden>`
   (Query-String; `GET /:/prefs/get?id=…` liest, braucht die
   Web-Client-Header `Accept: application/xml` und `X-Plex-Product`,
   sonst 404).
2. **Ingest: die Playlist-/Watchlist-Kette läuft einmal pro Lauf**, nicht
   pro Staging-Root (musicgrabber + windows = vorher 2×), der
   Plex-Refresh ebenfalls. Ingest vergleicht die geordneten Quelltracks
   einschließlich Wiederholungen (2.14). Bei unveränderter Liste mit
   Lücken entscheidet das DB-Datei-Token (13.5/14.5) über den Neuabgleich.
   Vollständig zugeordnete Listen benötigen dafür keinen DB-Zugriff. Gemessen 15.12.: ein Timer-Lauf im Steady
   State dauert **55 s / 27 s CPU** (vorher 66–85 min / 32–43 CPU-min,
   back-to-back); nach einem Import oder anderen DB-Schreibzugriff baut
   der nächste Lauf die Watchlists neu (rund 2 min).
   Mit Mapping-Version 4 erfolgt einmalig ein Neuabgleich. Für sonst
   trefferlose Positionen zählt auch eine eindeutige MusicBrainz-Aufnahme-ID
   aus dem Import derselben Playlist und Quelldatei, wenn Titel und mindestens
   zwei Künstler mit dem Bestand übereinstimmen. Append behält
   frühere Titel und weist sie separat aus, Mirror lässt sie weg. Im
   Playlist-JSON steht bei offenen Positionen unter `unmatched_reason`
   entweder `no_match` (kein passender Treffer), `ambiguous` (mehrdeutig)
   oder `collision` (konkurrierende Quell-IDs). Nur bei gleicher Aufnahme-ID
   oder identischem vollständigem Fingerabdruck entscheidet die Qualität.
   Solange der Plex-Scan aussteht, bleibt die bisherige Plex-Liste erhalten.
   Der Timer versucht den Upload nach der Scan-Anforderung erneut, ohne
   während der Wartezeit das Wiederholungslimit zu belasten.
   **Nach jedem Pull, der `musik/*.py` ändert, `musik-bot` neu starten**
   — nicht aufschieben, auch nicht weil „ein Job queued ist": der Bot
   importiert viele Module erst bei Gebrauch, ein Prozess, der vor dem
   Pull lief, lädt beim nächsten Job also die **neuen** Module in den
   **alten** Stand. 16.12., Batch b012: der seit dem Vortag laufende Bot
   lud die neue `ingest.py` und starb an `ImportError: cannot import
   name 'ensure_plexignore' from 'musik.plex'` — Batch auf „error",
   nach dem Neustart erneut anstoßen. Sicher ist der Neustart, sobald
   **kein Job läuft** (Monitor bzw. `/api/status`: `running: 0`);
   queued Jobs überleben ihn (der Bot reiht sie beim Start wieder ein),
   ein laufender wird abgebrochen. Ein Pull, der nur Doku ändert,
   betrifft den laufenden Prozess nicht.
   **Seit 2026-12-16 (Story 5.9) erkennt der Bot geänderten Code
   selbst:** beim Start merkt er sich den Fingerprint (`mtime_ns` +
   Größe je `musik/*.py`) und vergleicht ihn vor jedem Job — auch vor
   Monitor-Jobs (sie laufen im selben Worker). Bei Abweichung führt er
   den Job nicht aus (er bleibt „queued“ in der Persistenz), schickt
   dem wartenden Chat eine Notice und startet sich geordnet neu
   (Exit 75 → systemd `Restart=on-failure`, nach 15 s ist der frische
   Prozess da und `recover_interrupted` reiht die wartenden Jobs wieder
   ein). Der manuelle Neustart nach einem Pull bleibt die erste Wahl
   (er greift sofort statt erst beim nächsten Job) — der Wächter ist
   die Absicherung für Batch-Nächte, in denen die Queue nie leer wird.
   **Wiederanlauf (3.7).** Nach einem Neustart prüft der Bot jeden
   unterbrochenen Batch in `state/upgrades.json`. Nur belegte Zwischenstände
   lassen sich im Monitor fortsetzen. Ungeklärte und alte unterbrochene
   Batches ohne Belege erscheinen mit Klärungsbedarf (`parked`). Die
   Unit bekommt dazu `TimeoutStopSec=300` (Default 90 s tötete den
   Bot mitten im Batch) — bestehende Instanz:
   `sudo systemctl edit musik-bot` → `[Service]` +
   `TimeoutStopSec=300`, oder die Zeile per Hand in
   `/etc/systemd/system/musik-bot.service` + `daemon-reload`.
3. **Playlist-Matching ist indiziert** (Titel-Anfang + exakter Artist,
   Ergebnis identisch zum Vollscan), die Bibliothek wird pro DB-Zustand
   einmal geladen, Item-Ids kommen per `SELECT id`. Ein Rebuild aller
   Watchlists kostet Sekunden statt ~26 min.
4. **`.plexignore`: Systemordner unter dem Bibliotheks-Root sind keine
   Bibliothek** (Story 5.4, 15.12.). Die Musik-Section steht auf dem
   Bibliotheks-Root, und darin liegen `_incoming` (Staging), `_trash`
   (Quarantäne) und `_backups` (Tool-Backups) — ohne Ausnahme listete
   Plex sie mit (15.12.: 22.219 Teile unter `_trash`, 226 unter
   `_incoming`, davon 0 in der beets-DB; jeder Musik-Scan walkte sie
   ab). `musik` schreibt dafür `<Bibliothek>/.plexignore` mit einem
   Muster je konfiguriertem Systemordner (`_trash/*`, `_incoming/*`,
   `_backups/*`): der erste `musik ingest` nach einem Pull und
   `musik doctor --fix`; idempotent, eigene Zeilen in der Datei bleiben.
   `musik doctor` meldet fehlende Muster (Zeile „plex ignore file
   (.plexignore)"). Ein Muster mit Schrägstrich gilt relativ zum Ordner
   der Datei (`_trash/*` = der Inhalt von `_trash`, nie ein Artist
   dieses Namens tiefer im Baum); `#` ist Kommentar, `*` der einzige
   Wildcard. Plex wendet die Datei erst beim nächsten Scan der Section
   an — erst dann verschwinden die Trash-/Staging-Einträge aus Plexamp
   (15.12.: Teile unter `_trash` 22.219 → 0, unter `_incoming` 226 → 0,
   Playlists unverändert).
   Weil das die DB nicht ändert, vermerkt `musik` jede Erweiterung der
   Datei als Ausstehenden Plex-Scan: der laufende Befehl fragt den Scan
   ohne Warteschleife an (läuft eine Wiedergabe, bleibt der Vermerk
   stehen), jeder weitere Lauf holt ihn nach. Ohne konfiguriertes
   `musik: plex:` schreibt `musik` nichts.

*Das CPU-Drosseln von 13.6 bleibt wie es ist* — es greift nur noch bei
echten Importen. Ein `Nice` auf die Plex-Unit wurde bewusst NICHT
gesetzt: PMS transcodiert Video (HEVC/PGS), ein Nice bremste genau die
Streams (ToDo 14.2).

**Mess-Rezepte (der Pi hat kein atop/sysstat):**

- Timer-Läufe: `journalctl -u musik-ingest.service -o short-iso |
  grep -E "Starting|Finished|Consumed"` — „Consumed" ist die CPU-Zeit
  des Laufs; folgt „Starting" sofort auf „Finished", läuft der Timer
  back-to-back und das 15-min-Intervall ist wirkungslos.
- PMS im Mittel: `systemctl show plexmediaserver -p CPUUsageNSec
  -p ActiveEnterTimestamp` (CPU-s seit Start des Service).
- PMS-Threads: 10-s-Delta von `utime+stime` aus
  `/proc/<PMS-PID>/task/*/stat`; dominiert `PMS LibUpdater`, läuft
  gerade ein Scan.
- Scan-Auslöser: `sudo grep "will be updated because of a change"
  "/var/lib/plexmediaserver/Library/Application Support/Plex Media
  Server/Logs/Plex Media Server.log"` (Pfad dahinter = was inotify
  gesehen hat). Die Logs rotieren bei 10 MB — während eines
  Scan-Sturms bleiben nur Minuten History.
- Sections + Locations: `musik doctor` oder (mit Token)
  `curl -s -H "X-Plex-Token: …"
  http://127.0.0.1:32400/library/sections`.
- inotify-Watches des PMS: Limit `cat
  /proc/sys/fs/inotify/max_user_watches`, belegt `sudo cat
  /proc/<PMS-PID>/fdinfo/* | grep -c '^inotify wd:'` — belegt = Limit
  heißt: Änderungen in unüberwachten Ordnern fallen erst im Plan-Scan auf.
- Kosten des Plan-Scans (je Section, zeitgesteuert alle ~18 min):
  Startzeiten mit `sudo grep -a "Scanning .* using"
  …/Logs/"Plex Media Server"*.log` (eine Zeile je Section), das Ende
  der Runde markiert die danach folgende Zeile `Refreshing section <N>
  of type`; CPU-Kosten aus dem Delta der cgroup (`cpu.stat`) über den
  Abschnitt.
- Dauer eines einzelnen Scans: jede Scan-Aktivität trägt eine UUID
  (`Activity: updated activity <uuid> - completed 97.3% - Scanning
  <Section>`); erste Progress-Zeile bis `completed 100.0%`, über alle
  rotierten Logs hinweg: `sudo grep -a -h -i -E "scanning
  (the |section|library|musik)|refreshing section" …/Logs/"Plex Media
  Server"*.log > /tmp/scanlines.txt`, dann die Datei ohne sudo parsen.
  Nur im Leerlauf vergleichbar (15./16.12., Musik: 34 s im Leerlauf,
  75 s bis 897 s während eines Upgrade-Batchs). `sudo -n` aus einem
  Skript heraus erbt den einmal eingegebenen sudo-Zeitstempel nicht
  (stille Leer-Ausgabe) — sudo-Greps in der Shell ausführen.
- Kosten einzelner Schritte nie an der Live-DB messen (Lock-Risiko,
  Befund b002): `beets-library.db` nach `/dev/shm` kopieren und den
  Bench auf der Kopie laufen lassen (so entstanden die EPIC-14-Zahlen).

## Phase 5b — Bestand vom Windows-PC übernehmen (Migration)

Bei der Prüfung unter Windows kann die Quelle ein Laufwerk oder eine
UNC-Freigabe wie `\\server\Musik` sein. Das Langpfadpräfix ergänzt
musik bei Bedarf selbst. Auf dem Pi weiterhin den Linux-Mountpfad verwenden.

> **AUSGEFÜHRT 2026-10-09 (per Agent/SSH, Protokoll im ToDo):** SMB+rsync
> wurde durch **tar-over-ssh** ersetzt (SMB-Freigabe ist ohne Admin-Rechte
> nicht skriptbar; tar-Streams laufen über plink, pro Ordner chunked und
> damit abbruchfest). Ablauf: Windows verify+snapshot → tar-Transfer
> (269 Ordner / 4.137 Dateien / 39 GB, 0 Fehler) → Vollständigkeits-Diff
> → Trockenlauf (780 Units, 751 would-as-is) → Echtlauf asis →
> **Nachkorrektur Singles**: Windows-Singletons kamen als Ein-Track-
> Alben herein (Singles-Ordner = eine Unit, beets gruppiert per Album-
> Tag) — 438 zu Singletons konvertiert und ins Singles/-Layout verschoben,
> 34 echte Ein-Track-Alben per Windows-DB-Abgleich geschützt. Endstand:
> 322 Alben / 4.005 Items / 720 Künstler / 38,8 GB, 0 tote Pfade. Die 29
> verbliebenen Units (77 Dateien unter `Singles/<Artist>/`, je Datei ihr
> wahres Ursprungsalbum im Tag) wurden am Abend per neuer Singles-Tree-
> Regel als Singletons importiert (Scan splittet unter dem konfigurierten
> Singleton-Root, siehe README) — Staging `win-lib` damit vollständig
> aufgelöst, Endstand 323 Alben / 4.087 Items.
> Beim manuellen Nachvollziehen bleibt die folgende rsync-Variante gültig:

Wer schon eine getaggte musik-Bibliothek auf dem Windows-PC hat
(`C:\Users\olive\Music` samt Alben/Singles/Compilations-Baum), trägt sie
einmalig rüber — danach ist das **Pi die alleinige Wahrheit** und der
Windows-Ordner bleibt als Sicherungskopie eingefroren (keine Imports
mehr auf Windows; unverarbeitete Quellordner wie `D:\Musik` bleiben
zunächst dort und kommen später normal durch die Pipeline).

**Warum Neu-Import statt DB-Kopieren:** Die Windows-`beets-library.db`
speichert Pfade als Windows-Bytes — auf dem Pi nutzlos. Alles
Wichtige (Genre, ReplayGain, Cover, Jahre) steckt in den **Tags** der
Dateien, und der asis-Import rechnet die Pfade auf `/mnt/music` nach
dem identischen Template um (Duplikate gegen bisherige Pi-Downloads
klärt der eingebaute Qualitätsvergleich automatisch).

**1. Auf Windows — Vorbereitung:**

```bat
cd /d C:\Users\olive\Documents\MusicBrainz-automated
python musik.py report --verify        & rem 0 tote Pfade erwartet
python musik.py snapshot               & rem DB-Archiv als Fallback
ipconfig                               & rem IPv4-Adresse des PCs notieren
```

Dann `C:\Users\olive\Music` freigeben: Rechtsklick → Eigenschaften →
Freigabe → „Freigeben …" → eigenen User mit **Lesen**. (Windows fragt
beim ersten Freigeben nach der Freigabe-Firewall-Regel → zulassen.)

**2. Auf dem Pi — Bot anhalten und Bibliothek ziehen:**

```bash
sudo systemctl stop musik-bot          # kein paralleler Import in dieselbe DB!
sudo apt install -y cifs-utils rsync
sudo mkdir -p /mnt/winmusic /mnt/music/_incoming/win-lib
sudo mount -t cifs //<PC-IP>/Music /mnt/winmusic \
    -o username=olive,uid=$(id -u),gid=$(id -g),ro
rsync -a --info=progress2 \
    --exclude '_trash/' --exclude '_backups/' --exclude '_incoming/' \
    --exclude 'unsorted/' --exclude 'beets-library.db' --exclude '*.log' \
    /mnt/winmusic/ /mnt/music/_incoming/win-lib/
sudo umount /mnt/winmusic
```

(~20–40 GB; rsync ist fortsetzbar — einfach erneut ausführen.)

**3. Trockenlauf:** Klassifizieren und auflisten, nichts wird bewegt:

```bash
cd ~/musik
.venv/bin/python musik.py scan --root /mnt/music/_incoming/win-lib
.venv/bin/python musik.py asis --pending --unit /mnt/music/_incoming/win-lib --dry-run
```

Erwartung: eine Einheit je Album (Windows-Library hat konsistente
Album-Tags), Singles als Einzeldateien, fast alles „would-as-is".

**4. Echtlauf:** verschiebt alles per Rename (gleiches Dateisystem,
schnell) in die finale Struktur unter `/mnt/music`:

```bash
.venv/bin/python musik.py asis --pending --unit /mnt/music/_incoming/win-lib
```

Automatische Wiederholungen von `musik import` bleiben auf die Erstauswahl
begrenzt. `musik retry` startet eine eigene Auswahl über alle zulässigen
Netzwerkfehler. Bei As-is ergänzt musik ein fehlendes Originaljahr aus
dem Jahr des eingehenden Tracks vor der Pfadberechnung. Ältere Alben
werden dabei nicht nachträglich verschoben.

Bei Quellenfehlern (HTTP 401, 429 oder Timeout) kann ein geprüfter Treffer
einer anderen Quelle gewinnen. Ohne solchen Treffer bleibt der Status nach
`retry_rounds` auf `network`. Ingest und Fetch überspringen dann auch bei
vollständigen Tags den automatischen As-is-Import und die VA-Auswertung.
Nach Behebung mit `musik retry` erneut suchen oder mit `musik asis --unit PFAD`
bewusst die eigenen Tags übernehmen. Bei MusicGrabber-Upgrades den Batch
mit Status `error` prüfen und vor dem Neustart klären, ob der Auftrag noch läuft.

**5. Aufräumen, Gesundcheck, verifizieren:**

```bash
.venv/bin/python musik.py cleanup --root /mnt/music/_incoming/win-lib --dry-run
.venv/bin/python musik.py cleanup --root /mnt/music/_incoming/win-lib
.venv/bin/python musik.py doctor --fix          # Art/Genre-Backfill
.venv/bin/python musik.py stats                 # ~300+ Alben / ~3800 Items erwartet
.venv/bin/python musik.py report --verify       # 0 tote Pfade
.venv/bin/python musik.py plex                  # Plex-Scan: alles in Plexamp
.venv/bin/python musik.py snapshot
sudo systemctl start musik-bot
```

**Grenzen/Hinweise:**
- Externe Cover-Dateien (cover.jpg in Albenordnern) kann cleanup ins
  `_trash`-Archiv verschieben — `doctor --fix` holt sie via fetchart
  zurück (eingebettete Cover sind ohnehin in den Dateien).
- `%aunique{}`-Namenszusätze, die auf Windows durch damalige Duplikate
  entstanden, können beim Import entfallen (Datei wird leicht
  umbenannt — Layout bleibt äquivalent).
- Plexamp startet danach die Sonic Analysis über den kompletten
  Bestand (Hintergrund, dauert).
- Download-Playlists (m3u), die auf Pi-Tracks zeigen, die hierbei als
  Duplikat ersetzt wurden: einmal `.venv/bin/python musik.py plex
  --playlist all` neu hochladen.
- `requirements.txt` legt beets 2.14.1 und MediaFile 0.17.0 fest. Mit
  MediaFile 0.18.0 bleiben kompakte Datumswerte in Opus-Dateien erhalten.
- Vor dem ersten Import kann die Datenbank noch fehlen. Der Doctor legt
  sie beim Prüfen bewusst nicht an. Nur auf frischen CI-Runnern erzeugt
  `manual_tests/ci_empty_library.py` eine leere Testbibliothek. Fehlt eine
  bestehende Datenbank, zuerst Mount und Konfiguration prüfen.
- `doctor --quick` prüft nach dem Update einmal alle Dateien neu. Das
  kann Stunden dauern. Für eine erste Stichprobe genügt `--limit 200`.
  Der Bericht trennt vollständige FLAC-Tests (`flac -t`) von
  Fingerprint-Stichproben (`fpcalc`) für andere Formate. Beide Programme
  müssen im PATH liegen. Fehlt ein Programm oder dauert der Aufruf länger
  als 120 Sekunden, erscheint die Datei unter „Untested audio files“.
  Beim nächsten Lauf prüft Doctor sie erneut. Nur bestandene Prüfungen
  derselben Dateiversion und desselben Verfahrens zählen als Cache-Treffer.

## Phase 6 — Erst-Test (Checkliste)

**Tipp für SSH-Alltag** — einmalig den Alias setzen:

```bash
echo "alias musik='$HOME/musik/.venv/bin/python $HOME/musik/musik.py'" >> ~/.bashrc && source ~/.bashrc
```

```bash
cd ~/musik
# 1) Werkzeuge
.venv/bin/python musik.py fetch --self-test

# 2) CLI-Kompletttest mit einem Track-Link (ohne Bot):
.venv/bin/python musik.py fetch --import "https://open.spotify.com/track/<id>"
#    → Datei muss unter /mnt/music/Singles/<Artist>/<Jahr> - <Title>.m4a liegen

# 3) Bitrate prüfen (Cookie-Effekt): muss ~256000 statt ~128000 zeigen
ffprobe -v quiet -show_entries format=bit_rate -of csv "/mnt/music/Singles/<Artist>/<file>.m4a"

# 4) Optional — Playlist-Kette (ohne Bot; der Bot macht 4b/4c automatisch):
.venv/bin/python musik.py fetch --import "https://open.spotify.com/playlist/<id>"
#    → /mnt/music/_playlists/<Name>.m3u entsteht (N/N Tracks zugeordnet)
.venv/bin/python musik.py plex && .venv/bin/python musik.py plex --playlist "<Name>"
#    → Playlist liegt in Plex und taucht in Plexamp auf
```

Dann der Bot-Live-Test vom Handy: Album-Link an @<dein-bot-name>
schicken und die Meldungen verfolgen (`⬇️ → 📦 → importiert → 🎧 Plex-Scan`).
Nach kurzer Zeit muss das Album in **Plexamp** auftauchen.

## Musiktipps

### Optionaler Cloud-Eingang (15.11)

Ein separates **privates** GitHub-Repository enthält nur
`days/YYYY-MM-DD.json` im Format von `musik.tip_inbox put`. Eine
Cloud-Aufgabe muss den Musikabschnitt des bestätigten Themenüberblicks
mit der echten Lauf-ID dort ablegen. Keine weiteren Chat-Inhalte,
keine Zugangsdaten. Die GitHub-App benötigt dafür Schreibzugriff auf
dieses Repository. Vor Aktivierung die private Sichtbarkeit verifizieren.

Der Pi benötigt einen separaten, auf dieses Repository beschränkten
Token mit Contents Read. Als pi mit Modus 0600 unter
`~/.local/state/musik/listening-cloud.json` lokal ein JSON-Objekt
mit `repo` (owner/name), `start` (YYYY-MM-DD) und `token` hinterlegen.
Keine Secrets in Shell-History, Chat oder Git schreiben.
`install.d/musik-tip-cloud.cron` als root mit Modus 0644 nach
`/etc/cron.d/musik-tip-cloud` installieren. Ohne Konfiguration bleibt der
Abruf inaktiv. Ab Startdatum prüft er halbstündlich die letzten 21 Tage.
Fehler und veraltete Abrufbestätigungen meldet musik-tip-watch.
Bei ausgeschaltetem Windows-PC mit `.venv/bin/python -m musik.tip_inbox report`
den Eingang einer neuen Tagesausgabe bestätigen, bevor der lokale
Codex-Zeitplan pausiert wird. Die Quelle dient nur dem Metadateneingang.

### Bestehender lokaler Eingang

Seit 29.12.2026 nutzt der lokale Codex-Zeitplan für die Playlists
`~/.local/state/musik/listening/`. Im Projekt zeigt
`.venv/bin/python -m musik.tip_inbox report` Datum, Anzahl und Fehler.
Die JSON-Dateien enthalten ausschließlich Empfehlungen. Kein Eintrag
in die Bestell-Queue. Ingest kombiniert beide Eingänge, prüft Tracks,
explizite Hörtipps und eindeutige Einzeltitel einer Veröffentlichung
gegen den beets-Snapshot und bestätigt beide Listen in Plex.
Der PC bleibt für den Zugriff auf den privaten Chat erforderlich.

Die Datei `install.d/musik-tip-watch.cron` als root mit Modus 0644 nach
`/etc/cron.d/musik-tip-watch` installieren (Nutzer pi, Projekt ~/musik).
Ab 11 Uhr Ortszeit zählt der heutige Eingang. Die Prüfung umfasst sieben
Tage, vier erwartete Tipps, 90 Minuten Ingest-Toleranz und beide
Plex-Listen. Für den fälligen Tag werden auch Genres ohne neuen
Bibliothekstreffer gemeldet. Nur ein privater Bot-Empfänger ist zulässig. Änderungen
und Entwarnung werden quittiert, fehlgeschlagene Meldungen wiederholt.
Ohne `--notify` prüft `.venv/bin/python -m musik.tip_watch` lokal.
Bei komplettem Pi-Ausfall kann der Pi selbst keine Meldung schicken.

Für den simulierten 15.2-Empfänger auf dem Pi
`sudo install -m 0644 install.d/musik-tip-dry-run.cron /etc/cron.d/musik-tip-dry-run`
im Projektverzeichnis ausführen. Alle fünf Minuten liest der Empfänger die
vorhandenen Tagesdateien und schreibt seine Quittungen ausschließlich nach
`~/.local/state/musik/listening-dry-run.db`. Datum, normalisierter Interpret
und Titel identifizieren eine Empfehlung. Eine spätere Hörtippergänzung
aktualisiert dieselbe Quittung. Leere Ausgaben erzeugen keine Quittung.
Für Nachholung und Kontrolle `.venv/bin/python -m musik.tip_dry_receiver`
im Projektverzeichnis starten. `added` zählt neue Quittungen, `total` alle.
Bei einer fehlerhaften Tagesdatei enthält `failed` ihren Namen. Nach der
Korrektur holt der nächste Lauf sie nach. Der Telegram-Wächter läuft separat.

### Separater bisheriger Beschaffungseingang

Story 15.1 läuft unabhängig von beets und den Musikdiensten. Das
[Windows-Setup](README.md#daily-music-tips) benötigt PuTTY,
den in `musik-tips.ps1` hinterlegten geprüften Hostkey und den SSH-Zugang
des Pi-Nutzers. Es überträgt nur den Python-Empfänger nach
`~/musik-tips-dryrun.py`. Nach Änderungen daran das Setup wiederholen.
Der Pi braucht dafür Python 3.9 oder neuer, keinen zusätzlichen Dienst.

Der Empfänger liest pro Aufruf eine Ausgabe von stdin und schreibt nur in
`~/.local/state/musik/musiktipps.db`. Windows sendet jede offene Ausgabe
zweimal und erwartet dasselbe Datum, dieselbe Lauf-ID und Anzahl sowie null
neue Tipps beim zweiten Mal. Bei Verbindungsfehlern bleibt die Ausgabe
lokal offen. Zur Kontrolle auf dem Pi ausführen

```sh
python3 -I musik-tips-dryrun.py receive-status
```

### Beschaffung und Telegram (15.2)

Der Bot prüft minütlich auf bestätigte Tagesausgaben. Die Beschaffung ist
standardmäßig aus. Nach erfolgreicher Übergabe den aktuellen Bot-Code
installieren, bei leerer laufender Queue den Dienst neu starten und als
Pi-Nutzer das gewünschte erste Ausgabedatum setzen.

```sh
date +%F > ~/.local/state/musik/tips-enabled
```

Zum Pausieren die Datei in `tips-disabled` umbenennen. Laufende Aufträge
enden regulär. Der Bot braucht Zugriff auf den lokalen Docker-Container
`musicgrabber` mit Standardport und dem Mount `_incoming/musicgrabber`
auf `/music`. Der Bestandscheck nutzt eine beets-Kopie in `/dev/shm`.
Der normale Ingest-Timer übernimmt die bereitgestellten Dateien.

Für Bandcamp dienen Veröffentlichungsdaten und Laufzeiten zur Zuordnung.
Seit 15.4 darf auch ein Tipp ohne Typ über eine bestätigte Albumseite mit
fortlaufender Trackliste aufgelöst werden. Bei Labelseiten müssen Interpret
und Veröffentlichung nach Abzug der Katalognummer übereinstimmen.
Eine Remix-EP mit abgekürzten Titeln braucht genau ein passendes Original
und durchgehend bestätigte Remix-Credits. Jeder Mix wird einzeln mit
seinem Namen und maximal drei Sekunden Laufzeitabweichung gesucht.
Die Übergabe aus Windows und die Schlüssel der Tagesausgabe bleiben gleich.
Nur beim Bestandscheck dürfen „EP“ beim Album und „(Original Mix)“ beim
Titel fehlen. Interpret, Titel, Album, Position und Titelzahl müssen
übereinstimmen, die Laufzeit darf höchstens eine Sekunde abweichen.
Bei anderen Alben und EPs ist eine eindeutige offizielle MusicBrainz-Ausgabe
erforderlich. Unsichere Treffer bleiben vorgemerkt. Die Tabellen
`tip_downloads` und `tip_days` der separaten Datenbank halten Aufträge,
Tagesergebnis und Telegram-Bestätigung fest. Ein unbestätigter Auftrag
nach einem Verbindungsabbruch wird nicht blind erneut ausgelöst.
Bei einem ausdrücklich von MusicGrabber gemeldeten Neustartabbruch
ohne Zielpfad prüft der Bot Bestand und Identität neu und bestellt
höchstens einmal nach. Bei einer ausdrücklichen Qualitätsablehnung ohne
Zieldatei ist ein Versuch über eine andere passende Quelle möglich.
`tip_interruptions` bewahrt die alte Job-ID.
Suche und Download laufen pro Aufnahme nacheinander. Bei einem
Quellenausfall oder fehlendem Treffer prüft der Bot den Tag einmal nach
(`tip_rechecks`). Ein geändertes Ergebnis aktualisiert die Tagesmeldung.
Bereits bestätigte Aufnahmen bleiben dabei gesperrt. Die
Tagesmeldung geht nur bei genau einem privaten Eintrag in `bot_allowlist`
an diesen Chat. Ausstehende Meldungen werden unabhängig vom Download
erneut versucht. „Geladen“ bestätigt eine lesbare Datei im Staging.

Für Musiktipps liest der Bot pro Lauf `min_audio_bitrate` aus den
MusicGrabber-Einstellungen (bei Ausfall 192 kbit/s). MediaFile prüft
die konkrete Zieldatei aus `final_path` und schätzt bei Opus die Bitrate
bei Bedarf aus Dateigröße und Spielzeit. Liegt eine messbare verlustbehaftete
Datei unter dem Minimum oder unter 80 % der beworbenen Bitrate, erscheint
sie im Tagesbericht mit Titel, Format und Vergleichswert. Bis zu acht
Details stehen direkt in der Meldung. Alle Vormerkungen bleiben unter
`tip_upgrades` in der Musiktipp-Datenbank über die MG-Auftrags-ID abrufbar.
Die Datei bleibt erhalten und zählt als geladen. Nach dem Import prüft
der reguläre Upgrade-Scan die beets-Einträge mit seiner eigenen Schwelle
(`musik.upgrades.threshold_kbps`, Standard 200). Es gibt keinen automatischen
Ersatzdownload.

Bei einem Telegram-Timeout nach dem Boot starten Warteschlange, HTTP-Monitor
und Musiktipps trotzdem. Der Bot versucht die Verbindung weiter, ohne dass
systemd ihn neu starten muss. Sobald Telegram erreichbar ist, versendet er
offene Tagesmeldungen aus der SQLite-Datenbank beim nächsten Prüflauf.
Ein gültiger Bot-Token ist weiterhin erforderlich.

Der Bot prüft die Musiktipps einmal pro Minute. Fehlen keine Einträge
für die Nachprüfung, entfällt der Schreibzugriff dafür. Bei einer
SQLite-Sperre wartet der Abruf bis zu zehn Sekunden im Hintergrund.
Bleibt die Sperre bestehen (`SQLITE_BUSY`), versucht der Bot den Abruf
nach fünf Sekunden erneut. Andere Bot-Anfragen laufen währenddessen weiter.

### Wochenprüfung offener Musiktipps (15.7)

Mit aktivem `tips-enabled` startet der Bot montags um 01:00 Uhr
(`Europe/Berlin`, erster Minutenabruf ab 01:00) die Prüfung der gerade
abgelaufenen Kalenderwoche. Dafür genügt der laufende Pi-Bot mit den
System-Zeitzonendaten. Bei einem Neustart im Zeitfenster bis 01:59 Uhr
holt er den Start nach. Ein begonnener Lauf kann im weiteren Verlauf
der Woche fortgesetzt werden. Ohne Start in dieser Stunde entfällt
die Prüfung. Die tägliche Übergabe läuft unabhängig davon weiter.

Der Bot merkt sich die bestätigten Titellisten in `tip_tracklists`.
`tip_weeks` und `tip_week_days` halten Stichtag und die dazugehörigen
Tage in der Musiktipp-Datenbank fest. Das Startdatum in `tips-enabled`
gilt auch für die Wochenprüfung. Pro Tag läuft ein Auftrag in der
bestehenden Warteschlange mit Import-Sperre und eigener beets-Kopie.
Der Bot überspringt vorhandene Titel, bestätigte Lieferungen und offene
oder unklare Bestellungen. Vor der Suche reserviert er die Aufnahme in
`tip_week_attempts`. Nach einem Abbruch bleibt die Reservierung für
diese Woche bestehen. Nur eindeutig fehlgeschlagene Bestellungen ohne
Zielpfad kommen erneut infrage. Nach einer Qualitätsablehnung prüft er
eine andere Quelle. Eine neue Lieferung aktualisiert die bisherige
Telegram-Tagesmeldung. Sonst bleibt der Wochenlauf stumm.

### Kuratierte Musiktipp-Playlists in Plexamp (15.3 und 15.9)

Der reguläre Ingest auf dem Pi prüft nach dem Bibliotheksabgleich die
abgeschlossenen Tagesausgaben. Voraussetzungen sind `tips-enabled`, die
Plex-Konfiguration mit aktivierten Playlists und der laufende Ingest-Timer.
„Musiktipps – Elektronik“ und „Musiktipps – Rock & Metal“ führen die
neuesten Ausgaben zuerst. Bei unklarer oder gemischter Genreangabe
bleibt der Tipp draußen. Jede Aufnahme erscheint höchstens einmal.
Die bisherige gemischte Playlist wird als Rock/Metal-Liste weitergeführt.

Einzelstücke werden direkt berücksichtigt. Bei Album oder EP gilt
höchstens ein Titel. Vorrang hat ein ausdrücklich empfohlener Song
im Themenüberblick (`pick`). Sonst zählt eine eindeutige Single aus
beets oder der von Bandcamp als `featured_track_id` ausgewiesene Titel.
Bei letzterem entfallen Intro, Outro, Interlude, Skit, Vorschau und
Stücke unter einer Minute. Fehlt der gewählte Titel, wartet die Liste
auf ihn. Beschaffung und Wochenprüfung berücksichtigen das ganze Album.
Beim Update auch den separaten Empfänger `~/musik-tips-dryrun.py` aus
`musik/tips.py` aktualisieren. Die optionale Ergänzung `tip_picks`
verändert keine bestehende Bestellung.

Die Zuordnung nutzt eine beets-Kopie und die bestätigten Titellisten.
Erst eine lesbare Bibliotheksdatei mit dem gleichen Dateipfad in Plex
kommt in die M3U. Der nächste Ingest prüft ausstehende Pfade nach dem
Plex-Scan erneut. Ohne passende Titel bleibt die letzte Playlist erhalten.
Der Abgleich startet keine Downloads und keine zusätzlichen Scans.

Im konfigurierten Playlist-Ordner (Standard `/mnt/music/_playlists`)
behält Rock/Metal den bisherigen Pfad `Meine täglichen Musiktipps.m3u`.
Die zweite Liste nutzt `Musiktipps – Elektronik.m3u`. Nach
einem Upload prüft der Pi die Reihenfolge und die einzelnen Plex-Pfade.
Eine gleichnamige fremde Liste oder M3U wird nicht überschrieben.
`~/.local/state/musik/tips-plex.json` speichert die Zuordnungen und
die verwalteten M3U-Pfade. Meldungen stehen im Journal von `musik-ingest`.

## Phase 7 — Betrieb & Wartung

Die Playlist-Suche nutzt bei unveränderter beets-Datenbank einen gemeinsamen
Index pro Ingest-Lauf. Vor dem Upload und bei Wiederholungen prüft musik
die Dateipfade erneut. Fehlt ein Ziel, bleibt die Zustellung offen. Nach
einem Neustart liest die erste Job-Abfrage einmal alle Playlist-States,
um auch ältere Sidecars zu finden. Weitere Abfragen laden nur die passenden
Dateien. Es ist keine zusätzliche Einrichtung erforderlich.

Beim Einzeltrack-Import hält musik Künstler, Titel und beets-IDs im
Arbeitsspeicher. Nach eigenen oder externen DB-Änderungen baut die nächste
Suche den Index neu auf. Dateien und Qualität prüft musik bei der Entscheidung
erneut. Der Index benötigt keine Einrichtung und endet mit der Bibliothek.

Die Tests im Projektordner mit `.venv/bin/python manual_tests/run_smokes.py`
starten. Der optionale Filter `smoke_runner.py` prüft den Schutz lokaler
Daten. Jeder Test erhält eine temporäre Quellkopie mit eigenem Home,
`BEETSDIR`, State und Berichtsordner. Die Tests brauchen keine Live-Dienste.
Python erlaubt nur Loopback. Shell-Tests und native Programme verwenden
lokale Testdoubles. Einzelne Testdateien direkt zu starten umgeht den
Schutz des Runners.

| Aufgabe | Befehl |
|---|---|
| Bot-Status | `systemctl status musik-bot` |
| Neue Alben und EPs prüfen | `musik releases` schreibt `reports/new-releases.md`. Bei „Partial results“ bleibt der letzte vollständige Prüfzeitpunkt erhalten. Mit dem im Bericht angegebenen `--since` erneut starten. |
| Bot-Log live | `journalctl -u musik-bot -f` (install.sh startet Python mit `-u`; ältere Units ohne `-u` zeigen Fortschritt erst nach Puffer-Flush — Live-Einblick dann über den Fetch-Log: `tail -f ~/musik/reports/fetch/$(ls -t ~/musik/reports/fetch | head -1)`) |
| Bot neu starten | `sudo systemctl restart musik-bot` |
| Toolchain aktualisieren (bei YouTube-Ausfällen) | `cd ~/musik && git pull && .venv/bin/python -m pip install -U spotdl somedl && sudo systemctl restart musik-bot` |
| Komplett-Reinstall nach Repo-Update | `bash install.sh --library /mnt/music` (idempotent, hält config.yaml) |
| Cookies neu (nach Logout/Passwortwechsel) | Phase 3 wiederholen (nur Schritt 4-5 + scp) |
| Review-Einheiten auf eigene Tags importieren | Handy: Bot-`/asis` (Knöpfe antippen) · Terminal: `musik.py asis --pending` |
| Upgrade-Batches lossy→besser nachladen | Monitor `http://192.168.50.43:8283/monitor` → „⬆️ Upgrades": 🔍 Scan, je Batch ⬇️ Nachladen (≤109 Tracks), je Track 🔇 Behalten; Report: `reports/upgrade-report.md` (Story 3.3) |
| Laufenden Upgrade-Batch unterbrechen oder fortsetzen | Im Monitor ⏸️ **Pause** anfordern, auf den gesicherten Stand warten und bei Bedarf ▶️ **Fortsetzen** wählen. Der Bot bleibt online. |
| Defekte Tags (Vinyl-Rips, Tribute, Junk-Artists) | automatisch: Reparatur aus Ordner-Identität vor jedem As-is (Story 9.9, Default an; aus: `musik: asis_folder_repair: no`) — kein Handeingreifen nötig |
| Windows-Bestand nachträglich übernehmen | Phase 5b (SMB + scan + `asis --pending --unit …`) |
| Plex-Scan manuell anstoßen | `.venv/bin/python musik.py plex` (meldet die konkrete Ursache, falls es hakt) |
| Plex-Playlist neu hochladen | `.venv/bin/python musik.py plex --playlist "Name"` (oder `all`) |
| apt update: Plex-Key-Fehler („not bound", SHA1) | Workaround-Block in Phase 5.1 erneut ausführen (solange Plex den Key nicht neu signiert hat) |
| YouTube schlägt komplett fehl („n challenge solving failed" → „Requested format is not available") | Fehlende JS-Runtime auf dem PATH (die yt-dlp-Warnung „No supported JavaScript runtime" ist das sichere Zeichen): `.venv/bin/python -m pip install -U "yt-dlp[default]"` + Deno installieren (`curl -fsSL https://deno.land/install.sh \| sh -s -- -y` — spotDLs eigener Deno-Download scheitert auf arm64!) + `sudo cp ~/.deno/bin/deno /usr/local/bin/deno`; Probe: `.venv/bin/python -m yt_dlp -F "<video-url>"` darf die Runtime-Warnung NICHT mehr zeigen |
| Backup (DB + Config + Tokens) | `.venv/bin/python musik.py snapshot` |
| Snapshot vor Massen-Eingriff (manuell) | `sudo musik-fs-snapshot pre-import` — Read-Only-btrfs-Snapshot in Sekunden, kein Platzverbrauch (CoW); VOR Batch-Imports/Dedupe-Apply/großen Moves Pflicht (Vorfall 7.7) |
| Snapshot-Liste | `sudo btrfs subvolume list "$(dirname "$(readlink -f /mnt/music)")"` bzw. `sudo ls -la "$(dirname "$(readlink -f /mnt/music)")/.snapshots/"` |
| Lösch-Veto vor Aufräumarbeiten | `.venv/bin/python musik.py guard <pfad>` — Nur Exit 0 bestätigt einen Pfad ohne DB-Verweis. Bei jedem anderen Ergebnis nichts löschen oder verschieben (12.1, 12.4). |
| Monats-Check | `.venv/bin/python musik.py doctor --quick` |
| Download-Logs | `~/musik/reports/fetch/<job>.log` / `.errors` |

**Künstlerprüfung beim Albumimport (4.6).** musik übernimmt Künstler
und Albumtitel aus der beets-Quelle der eingelesenen Dateien. Bei einem
widersprüchlichen Künstler reichen ein passender Ordnername und eine
Distanz unter 0,25 nicht für automatisches Umtaggen. Fehlt der Künstler,
kann der Ordner als Hinweis dienen. Die VA-Regeln gelten weiterhin.

**Playlist-Links importieren auf eigene Tags (asis):** Eine Playlist ist
kein Album für MusicBrainz — die Kette entscheidet Fetch-Einheiten deshalb
direkt auf den Download-Tags (Streaming-Katalog-Tags sind pro Track
autoritativ, der Job-Ordner ist kein Release-Ordner). Ein Playlist-Link
läuft damit **ohne Interaktion** durch: Download → asis-Import →
Plex-Playlist (5.7). Nur Tracks mit unvollständigen Tags (grobe
YouTube-Metadaten) parken im Review — die holst du so nach:

- **Vom Handy:** dem Bot **`/asis`** schicken → wartende Einheiten erscheinen
  als Knöpfe („Lebanon Hanover · 30 Tracks (review)") → **antippen** → Import
  läuft, Ergebnis + Plex-Scan kommen als Nachricht zurück.
- **Am Terminal:** `.venv/bin/python musik.py asis --pending` (alle
  tag-vollständigen Einheiten auf eigene Tags; `--dry-run` zeigt vorher nur
  die Liste) oder interaktiv `musik.py review` → `W`.

Die Tracks wandern dabei Track-für-Track in ihre echten Spotify-Alben;
eine zugehörige Plex-Playlist (5.7) wird automatisch ergänzt und neu
hochgeladen.
Bei fehlendem Genre/Cover danach: `.venv/bin/python musik.py doctor --fix`.

**Fehlersuche bei einzelnen Track-Fehlern (Story 2.12).** Ein erneuter
Albumabruf kann freie Positionen ergänzen. Fetch und Ingest prüfen dafür
die gesamte Lieferung gegen genau eine lesbare Edition. Ohne Release-ID
in den Tags muss bei eindeutigem Künstler und Album mindestens ein Titel
auf derselben Disc und Position übereinstimmen. Eine widersprüchliche
oder unlesbare `.albuminfo` verhindert die direkte Ergänzung. Bei
Mehrdeutigkeit, VA, Playlists oder defektem Bestand entscheidet der
normale Import. `duplicate` bestätigt nur die gelieferten Tracks.

Scheitert das Speichern nach dem Verschieben, steht in
`_trash/manifest.csv` unter `album-gap` der Zielpfad der Quarantäne.
`detail` enthält den ursprünglichen Staging-Pfad und die Album-ID.
Vor einem erneuten Versuch die Zuordnung prüfen. Bei einem
Massenausfall die Tools aktualisieren (Zeile oben). Antwortet der Bot
nicht, hilft `journalctl -u musik-bot -n 50`.

### Datenverlust-Wiederherstellung & Batch-Sicherheitsregeln (Story 12.1–12.3)

Lehre aus Vorfall 7.7 (2026-12-03: 5.690 DB-Rows ohne Datei durch `rmtree` auf
Alt-Ordner, deren Name exakt dem kanonischen Artist entsprach):

**Vorbeugung (Pflicht bei Massen-Operationen):**
1. Vor jedem Batch-Import, Dedupe-Apply oder großflächigem Move:
   `sudo musik-fs-snapshot pre-import` ziehen (Read-Only-btrfs-Snapshot, `< 1 s`,
   root-only unter `<Musik-Dev>/.snapshots/`, für unprivilegierte Prozesse unlöschbar).
2. Niemals direkt unter `/mnt/music` löschen. Vor dem Aufräumen auch in
   `_incoming/` und `_trash/` zuerst `.venv/bin/python musik.py guard <pfad>`
   ausführen. Nur bei Exit 0 per `musik cleanup` oder Quarantäne-Move weiterarbeiten.
   Bei einem Veto zuerst Mount, `directory` und `library` in `config.yaml` prüfen.
   Für `/mnt/music` muss das aufgelöste Ziel auf einem eingehängten Volume liegen.
   Guard liest die vorhandene beets-DB samt WAL schreibgeschützt. Mindestens eine
   referenzierte Datei muss im Bibliotheksbaum vorhanden sein. Eine leere DB
   oder eine Änderung während der Prüfung sperrt die Freigabe.
3. **Batch-Integritäts-Gate:** nach **jedem einzelnen** Batch `musik.py doctor --quick`
   oder `musik.py report --verify` fahren. Fehlende Tracks und ungeklärter
   Zugriff liefern Exit 1, auch nach erfolgreichem Fix. Batch stoppen und erst
   nach erneutem Prüflauf ohne `--fix` mit Exit 0 fortsetzen.
   Beide Fix-Befehle prüfen unter `ingest.lock` Mount, DB, ID und Dateipfad
   erneut. Bei belegtem Lock, Zugriffsfehlern, geänderten Kandidaten oder
   fehlendem Referenztrack bleibt die DB unverändert. Ab 10 fehlenden Rows
   oder ab 10 % bei mindestens zwei fehlenden Rows ist die Reparatur gesperrt.
   Zuerst Mount und Bestand prüfen. Doctor hält den Lock auch beim Backfill.

**Quellen aufräumen (12.5).** Mit `musik cleanup --root <quelle> --dry-run`
den Plan prüfen. Innerhalb der Bibliothek ist nur der konfigurierte
Eingangsbereich zulässig. Externe Importquellen bleiben möglich. Der
Quellbaum darf sich mit Papierkorb, Sicherungen und Statusordner nicht
überschneiden. Ein beets-Verweis im Quellbaum sperrt die gesamte Bereinigung.
Cleanup und Ingest archivieren bekannte Begleitdateien nur bei datiertem
Abschluss der Import-Unit (`auto`, `asis`, `review-apply` oder `duplicate`).
Offene, neu befüllte oder teilweise geladene Alben bleiben liegen, ebenso
versteckte Arbeitsordner wie `.mg_staging`. Der Ingest hat keinen separaten
Aufräumlauf mehr. Bei einem Veto zuerst die Ursache prüfen und anschließend
den Dry-run wiederholen.

**Lesefehler im Staging (6.14).** Bei EIO, fehlenden Rechten oder einem
unklaren Parserfehler bleibt die ganze Import-Unit mit Status `error`
und dem betroffenen Pfad im Scan-Stand. Mount und Leserechte prüfen.
Der nächste Ingest scannt erneut. Manuell geht das mit
`musik scan --root <Quellordner>`. Vor der Quarantäne prüfen Import und
As-is den Formatfehler, die Dateiversion und SHA-256 erneut. Geänderte
oder wieder lesbare Dateien bleiben für den nächsten Scan liegen.
Ältere Scan-Stände ohne Nachweis erfordern ebenfalls einen neuen Scan.

**Unterbrochene Quarantäne (12.8).** Vor jedem Move hält
`_trash/.pending.json` Vorgangs-ID, Quelle, Ziel und SHA-256 fest.
`manifest.csv` behält seine fünf Spalten. Neue Zeilen enthalten die ID
und bei Moves die Prüfsumme im Detailfeld. Journal, Manifest und
`.trash.lock` zusammen erhalten. Beim nächsten Schreibzugriff ergänzt
musik eine fehlende oder angebrochene Bestätigung genau einmal, wenn
nur die passende Zieldatei vorliegt. Liegt nur die unveränderte Quelle
vor, kann der ursprüngliche Auftrag erneut laufen. Bei beiden oder
keiner Kopie sowie abweichender Prüfsumme anhalten und mit dem Snapshot
abgleichen. `musik trash` und Dry-Run bleiben reine Anzeigen.

**Unterbrochener Trackwechsel (6.11).** Zusätzlich sichert
`_trash/.switch.json` vor dem DB-Wechsel die beets-ID, Pfade und Prüfsummen.
Den gleichen Upgrade-Batch erneut starten. Bei `kind=fingerprint` den
unterbrochenen Lauf mit `musik dedupe --fingerprint --apply` fortsetzen.
Snapshot-Pflicht vor dem Batch und `musik doctor --quick` danach gelten
weiter. Musik prüft die gespeicherte Row, aktualisiert Playlistpfade und
bestätigt bereits ausgeführte Moves anhand von Manifest und SHA-256.
Bei Widersprüchen stoppen und mit dem Snapshot abgleichen. Journal erhalten,
Quarantäne erst nach Abschluss leeren.

Nach einer unterbrochenen Leerung denselben Befehl mit demselben
Snapshot-Namen wiederholen. Die noch vorhandenen Dateien müssen zum
protokollierten Plan passen. Unbekannte Dateien, mehrdeutige Einträge
und beets-Verweise auf fehlende Originale sperren die Leerung.
Alte Manifestzeilen ohne Prüfsumme gelten bei eindeutiger Zuordnung.

**Papierkorb leeren (Story 5.7) — nur über den Befehl, nie per Hand mit
`rm -rf`:** `musik trash` listet die Ordner der Quarantäne (Dateien,
Größe, jüngste Änderung). `musik trash --empty --snapshot <Name>` löscht
sie und ist der einzige Ort in musik, der Bibliotheksdateien endgültig
entfernt — deshalb mit Geländern: nur unter dem Ingest-Lock (kein Import
schiebt gleichzeitig hinein), nur wenn kein beets-Item unter `_trash`
liegt (dieselbe Bestandsprüfung wie bei `musik guard`), nur mit Snapshot-Angabe, nur
echte Ordner der obersten Ebene; `manifest.csv` bleibt und erhält eine
`purged`-Zeile je Ordner. Ablauf: (1) `sudo musik-fs-snapshot
pre-import`, Namen aus der Ausgabe merken; (2) `musik trash` ansehen,
dann `musik trash --empty --dry-run`; (3) `musik trash --empty --snapshot
<Name>`; (4) `musik doctor --quick` (Batch-Integritäts-Gate). Der Platz
wird erst frei, wenn **kein** Snapshot die gelöschten Daten mehr teilt:
der angegebene `pre-import`-Snapshot (rotiert nie) und jeder ältere
Tages-/Wochen-Snapshot, der die Ordner noch enthält (rotieren von selbst:
7 Tage / 4 Wochen) — einzeln löschen bringt nichts. Was ein Snapshot
allein hält, zeigt die Spalte „Exclusive" von `sudo btrfs filesystem du
-s /srv/dev-disk-by-uuid-*/.snapshots/<Name>` (16.12. für
`Musik-pre-import-20261215-210139`: 120 KiB bei 636 GiB). Zurückholen aus dem Snapshot: Ordner per `cp -a
--reflink=auto` aus `/srv/dev-disk-by-uuid-*/.snapshots/<Name>/_trash/…`
(das Snapshot-Verzeichnis ist der Bibliotheks-Root).

**Wiederherstellungs-Reihenfolge bei fehlenden Dateien:**
1. **Sofort Schreibvorgänge bremsen / prüfen:** `sudo systemctl stop musik-ingest.timer`
   (verhindert parallele Lock-Konflikte und weitere DB-/Dateisystem-Änderungen).
2. **Read-Only-btrfs-Snapshot prüfen (schnellster Weg, verlustfrei):**
   `sudo ls -la /srv/dev-disk-by-uuid-*/.snapshots/` — fehlende Artist-/Album-Ordner
   direkt per `cp -a --reflink=auto` aus dem jüngsten intakten Snapshot nach
   `/mnt/music/` zurückholen (bei btrfs innerhalb desselben Filesystems instantan
   und ohne Extra-Platz!). Danach `musik.py report --verify` → `0 missing`.
3. **`_trash`-Manifest prüfen:** falls kein Snapshot greift, enthält
   `/mnt/music/_trash/manifest.csv` alle regulären Moves (`duplicate`, `upgrade-*`,
   `va-redundant` …) — überlebende Kopien zurück ins Staging kopieren.
4. **Offline-Backup (z. B. Windows-PC):** fehlende Artists/Alben gezielt (nicht
   den gesamten Bestand blind, sonst drohen Album-Dubletten!) chargenweise über
   `drop-here.bat` nach `_incoming/windows` einspielen; PC-Quellen erst nach
   Verifizierung anrühren.
5. **DB bereinigen & Rest nachbeschaffen:** verbliebene tote Rows erst NACH
   Ausschöpfung von Schritt 2–4 mit `.venv/bin/python musik.py doctor --fix`
   entfernen; echte Restlücken (v. a. reguläre Studioalben) über MusicGrabber
   lossless-first nachholen. Timer danach wieder starten:
   `sudo systemctl start musik-ingest.timer`.

## Phase 8 — Abnahme (der komplette Durchlauf)

- [ ] Handy im **Mobilfunk** (WLAN aus): Link an den Bot geschickt
- [ ] Bot meldet Download → Import → „in Plexamp verfügbar"
- [ ] Album erscheint in Plexamp, Cover + Genre sichtbar, ReplayGain aktiv
- [ ] Playlist-Link: Bot meldet „🎵 Plex-Playlist „<Name>“: N Track(s)" —
      Playlist in Plexamp mit Original-Name/Reihenfolge sichtbar
- [ ] Zweiter Link: Album existiert schon → Meldung „bereits vorhanden /
      fehlende Tracks ergänzt"
- [ ] `ffprobe` zeigt 256 kbps (Cookies wirksam)
- [ ] Windows-Test-Bot ist aus; einziges aktives System ist der Pi

## Phase 9 — MusicGrabber (Beschaffungs-Engine Nr. 2, Docker)

> **Rolle (Nordstern, SCOPE-Change 2026-10-08):** MusicGrabber (Code: GitLab
> `zarguell/musicgrabber`; Image: Docker Hub `g33kphr33k/musicgrabber`;
> Unlicense) ist die zweite Beschaffungs-Engine
> neben spotDL/SomeDL: Multi-Source-Suche (u. a. Monochrome-FLAC = lossless),
> Watched Playlists (Spotify/YouTube/…), MusicBrainz-Artist-Follow,
> Track-Upgrades. Sie schreibt **ausschließlich** nach
> `/mnt/music/_incoming/musicgrabber` (Staging) — beets/musik bleibt die
> einzige Instanz, die die echte Bibliothek schreibt. Der MG-eigene
> Library-Index zeigt deshalb **nicht** auf `/mnt/music`; Duplikat- und
> Qualitätshoheit liegen bei der musik-Pipeline (`fetch.prepare_units`,
> Qualitäts-Tiers). Das Docker-Image ist multi-arch (amd64+arm64, Docker-Hub
> geprüft 2026-10-08) und läuft unverändert auf dem Pi 5.

**9.1 Docker installieren (einmalig, aus den Debian-Quellen — kein fremdes apt-Repo):**

> **Installer (EPIC 8):** Docker-Modul (`bash install.sh --only docker`)
> macht 9.1–9.3 inkl. MG-Deploy automatisch (arch-bewusstes Compose-Binary,
> docker-cli-Recommends-Falle, .env, Staging-Anker, HTTP-Probe). Die
> Handschrift bleibt als Referenz:

> **trixie-Realität (Stand 2026-10-08, so deployed):** `docker-compose-v2` liegt
> nicht in den Debian-Quellen; das dortige `docker-compose` ist das EOL-v1-
> Python-Paket. Daher `docker.io` aus Debian + das Compose-v2-Plugin als
> Standalone-Binary von GitHub (offizielles Release-Artefakt, kein Zusatz-Repo,
> kein apt-Key-Thema). Nebenbeobachtung: `sudo` strippt
> `SEQUOIA_CRYPTO_POLICY` — `apt update` zeigt in Nicht-Login-Shells die
> Plex-SHA1-Warnung; für alle anderen Repos ist das harmlos (Warnung, kein
> Abbruch; dePLOYt wurde trotzdem problemlos).

```bash
sudo apt update && sudo apt install -y docker.io
sudo usermod -aG docker $USER     # danach neu anmelden oder `newgrp docker`
sudo mkdir -p /usr/local/lib/docker/cli-plugins
sudo curl -fsSL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-aarch64 \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
sudo docker compose version       # muss eine v2-Version zeigen
```

**9.2 Compose und Staging**

`bash install.sh --only musicgrabber` gleicht die gewählte Bibliothek mit
`directory` und den Ingest-Pfaden in `config.yaml` ab. Auch ein Symlink
auf die Bibliothek ist möglich. Der Installer erwartet ein eingehängtes
Musik-Dateisystem mit UUID außerhalb des Systemlaufwerks. Er speichert die
UUID nach erfolgreicher Prüfung und ergänzt den aufgelösten Pfad als
`MG_STAGING` in `musicgrabber/.env`. Ein vorhandener Eintrag bleibt erhalten.

Beim Fortsetzen prüft der Installer erneut die UUID, die Rechte für
PUID/PGID, die aufgelöste Compose-Konfiguration und den Mount des laufenden
Containers. Bei einem Konflikt zuerst den Datenträger und `MG_STAGING`
prüfen. Zeigt der Container noch auf den alten Ordner, nach Ende laufender
Downloads in `musicgrabber/` mit `docker compose up -d --force-recreate`
neu erstellen und den Installer erneut ausführen.

Für die manuelle Einrichtung zuerst den Mount prüfen. In `.env` die Werte
von `id -u` und `id -g` für PUID und PGID eintragen. Ohne `MG_STAGING` gilt
`/mnt/music/_incoming/musicgrabber`. Bei einem anderen Root den absoluten
Staging-Pfad setzen. Den Ordner mit Singles, Albums und Playlists als
Musiknutzer anlegen. Compose legt fehlende Quellordner nicht mehr an.
Keinen API-Key in `.env` setzen (siehe Kommentar in der Compose-Datei).

```bash
cd ~/musik/musicgrabber
test -f .env || cp .env.example .env
nano .env
docker compose config --format json
```

**9.3 Starten:**

> **Deployed 2026-10-08 per SSH** (Image 2,6 GB arm64, Health-Check Up,
> Mounts verifiziert: nur `./data` + Staging; Web-UI antwortet mit 200).

```bash
docker compose up -d              # als pi nach newgrp/Neuanmeldung, sonst sudo
docker compose logs -f           # Start beobachten (erste Init kann dauern)
```

Web-UI: `http://192.168.50.43:38274` — nur LAN, kein Port-Forwarding (von
unterwegs läuft alles über Telegram-Bot und Plexamp, nicht über MG).

**9.3b Overlay-UI (Story 9.3–9.5, ADR-0001; Flip 4.4.0 = Story 10.1):**

Nach dem Update den Monitor neu laden. Bei K1–K3 prüft der Bot die
Kandidaten-ID und die Version der Unit beim Einreihen und vor dem
Import. Bei einer veralteten Auswahl zeigt der Monitor „bitte neu
auswählen“. Das gilt auch für alte Spool-Aufträge ohne ID und Version.
Für ältere `review.csv` die Auswahl im aktuellen Export erneut treffen.
Das Image ist **gepinnt
(`g33kphr33k/musicgrabber:4.5.3`; seit 4.4 wohnt die App in
`/opt/musicgrabber`)**; Updates sind bewusste Tag-Bumps mit
Overlay-Check (seit 4.4.1 ist `app.js` in `js/` gesplittet + CSP —
unsere Monitor-Stellen liegen in `index.html` + `js/core.js`; Revendor
aus dem Image, weil das GitLab-Repo 4.5.1–4.5.3 nicht publiziert). Die
statischen UI-Dateien werden per Bind-Mount
(`./overlay/static:/opt/musicgrabber/static:ro`) aus dem Repo-Checkout überlagert —
dort lebt der **Import-Monitor-Eintrag** (Nav „Monitor"): seit Story 11.7
(2026-11-13) öffnet er den Monitor, den der **musik-Bot selbst
ausliefert: `http://192.168.50.43:8283/monitor`** — Laufstatus,
filterbare Unit-Liste, Review-Queue, `_incoming`-Stau, Bot-Jobs (Poll
alle 5 s, same-origin) **plus Aktionen**: Review-Units
direkt entscheiden (K1/K2/K3-Kandidat — mit Track-Anzahl zum
Abgleich mit den eigenen Dateien (Story 9.10) —, As-is, Override,
Ignorieren),
Ingest-Lauf anstoßen, Netzwerk-Units zurücksetzen — alles mit
Bestätigungsdialog, ausgeführt vom Bot unter dem ingest.lock, Fortschritt
im Bot-Jobs-Block. **Aktionen laufen nie ins Leere (Story 9.6):** Ist der
ingest.lock durch den Dauerbetrieb des Ingest-Timers belegt, landet die
Aktion im Feld `spool` des Auftrags in `state/bot-jobs.json`. Nur der
Ingest führt sie beim nächsten Zyklusbeginn aus. Auch nach einem
Bot-Neustart bleibt dieser Auftrag beim Ingest. Ergebnis und Quittung
werden zusammen gespeichert. Nach einem Abbruch prüft der nächste
Zyklus die Versuch-ID im Unit-State. Bei unklarem Ausgang meldet der
Job einen Fehler. Vor erneutem Auslösen erst den Bestand prüfen.

**Umstieg auf 9.13** Bei ruhendem Ingest und Bot aktualisieren, damit
kein alter Prozess parallel in die bisherigen Dateien schreibt. Der
erste Zugriff übernimmt `action-spool.json` und gegebenenfalls
`action-spool.json.draining` anhand der Job-ID und benennt die Dateien
nach erfolgreicher Speicherung mit dem Zusatz `.migrated` um.
Diese Dateien nicht wieder als aktive Warteschlange einspielen.
Einträge ohne Jobnachweis bleiben als Fehler mit dem ursprünglichen
Auftrag erhalten. Vor erneutem Auslösen den Bestand prüfen.

Bot und Timer sperren `bot-jobs.json` gemeinsam. Alle offenen Aufträge
bleiben erhalten, dazu die 100 zuletzt abgeschlossenen. Bei Lesefehlern
meldet die laufende Status-API HTTP 503. Der Monitor kennzeichnet den
letzten Stand als veraltet. Bei Startfehlern das Bot-Journal prüfen.
Vor einer Reparatur Bot und Timer anhalten, laufenden Ingest abwarten
und die Datei sichern. Keine leere Liste einsetzen, sonst gehen offene
Aufträge verloren.

**Entscheidungen verfallen nicht mehr lautlos (Story 10.10, 2026-11-16):**
Scheitert die Ausführung nur an einer noch nicht erfüllten Voraussetzung
(Unit noch unbekannt/pending, oder As-is-Unit noch nicht tag-complete),
kehrt die Aktion **begrenzt in den Spool zurück** (5 Zyklen ≈ 75 min,
dann Verfall mit Hinweis im Job) — die Kopfzeile zeigt solange
„⏳ offene Nutzer-Entscheidungen: N". Importierte/erledigte Units
verbrauchen die Entscheidung; ein Review-Apply, das deterministisch
wieder in Review landet, wird nicht erneut versucht.
**Jobabschluss (5.16, 19.12.2026)**
Telegram (`/status`) und Monitor zeigen dieselbe Bilanz. Fetch und Ingest
zählen neue beets-IDs, Review und As-is die Entscheidungen je Unit.
Bei `unverified` zuerst den Bestand prüfen, etwa bei reinen Dubletten.
Bei `partial` sind Schritte offen oder nur teilweise gelungen. Bei `error`
den gemeldeten Fehler beheben und den Auftrag bei Bedarf erneut auslösen.
Der Spool wiederholt nur vorübergehend blockierte Entscheidungen und behält
das Ergebnis der übrigen Units. Ein Timeout ohne Download oder ein
fehlgeschlagener Review-Schreibzugriff gilt als Fehler.

**Ehrliche Apply-Buchhaltung + sichtbare Ablehnungen (Stories
5.11/5.12/5.13, 2026-12-16):** Ein Review-Apply, dessen Ergebnis wieder
in einen offenen Status zurückfällt (z. B. „forced id not among
candidates" → review — Untouchables-Befund vom 15.12., der fälschlich
als „1 angewandt" meldete), zählt jetzt als **zurückgestellt** (eigene
Kategorie in Job-Summary und Meldungen; `state.OPEN_STATUSES` ist die
gemeinsame Vokabular-Quelle). Jede Entscheidung hängt mit ihrem
Ergebnis an der Unit (`last_action`) und erscheint in der Review-Queue
— z. B. „🖱️ Entscheidung (asis) vor 2 h: abgelehnt — incomplete tags
in …" — **kein stiller Klick mehr** (Befund 16.12.: 3 vergebliche
Asis-Jobs für dieselben Units, weil das tags_complete-Gate sie
abweist). Die Kopfzeile trennt **offen** (pending/review/unmatched/
network) vom Pool-Gesamtstand: „N Unit(s)" ist der Lifetime-Pool inkl.
erledigter Units (asis/auto/duplicate bleiben im State) und schrumpft
nie — nur die offene Zahl zeigt echten Fortschritt; „letzte
Unit-Änderung" meint den Unit-Stand, den Lauf-Phasen-Hinweis zeigt der
Ingest-Status daneben.
**„⬆️ Upgrades"-Sektion (Story 3.3, 2026-11-18):** lossy-Tracks unter
der Qualitätsschwelle (`musik: upgrades: threshold_kbps`, Default 200
kbps) werden zu Batches à ≤ `batch_size` (Default 109) geplant
(`musik upgrades` oder der „🔍 Scan jetzt"-Button schreibt
`state/upgrades.json` + `reports/upgrade-report.md`). „⬇️ Nachladen"
läuft GESAMT unter dem ingest.lock (inkl. Downloads — der 15-min-Timer
kann das Staging nicht zwischendurch leeren) und schaltet pro Datei ein
**Identitäts-Gate** vor den Import. Seit 3.5 müssen Künstler und Titel
der Suche passen. Nur der neue Dateipfad eines abgeschlossenen MG-Auftrags
unter `/music/Singles` kommt nach `_incoming/.upgrade-*`. musik prüft
Batch, Track, Auftrag, Pfad und SHA-256 bei Wiederaufnahme und importiert
einzeln. Auch bei Quarantänefehlern bleibt die Datei isoliert.
Bei ungeklärter Lieferung (etwa Timeout) sperrt `state/upgrade-delivery.json`
weitere Upgrade-Downloads sowie Ingest-Roots, die MG-Singles einschließen
oder darin liegen. Vor manueller Freigabe des Markers den Auftragsabschluss
prüfen und ungeprüfte Lieferungen isolieren. Die Freigabe des Markers allein
entsperrt keinen geparkten Batch. Seit 3.4 müssen DB-Dauer und beide
Dateilängen innerhalb von fünf Sekunden liegen. Suche, Dateiname und
ursprüngliche Titel-Tags dürfen der Fassung im Bestand nicht widersprechen
(z. B. Remix, Edit, Live). pyacoustid vergleicht die Fingerprints beider
Aufnahmen vor dem Taggen. Mindestwert 0,70. Dazu muss die native
Chromaprint-Bibliothek verfügbar sein (Basispaket `libchromaprint-tools`
inklusive Abhängigkeiten). Nach dem Schreiben prüft musik Künstler,
Albumkünstler, Titel und Album durch erneutes Einlesen. Bei fehlenden
Nachweisen oder Fehlern geht die Datei mit Begründung nach
`_trash/upgrade-namesake`. Scheitert die Quarantäne, bricht der Batch ab.
Seit 3.6 prüft musik vor dem Wechsel die beets-ID, Albumzugehörigkeit,
Position, Aufnahme-IDs und bisherige Datei. Bei Qualitätsgewinn schreibt
beets zuerst eine geprüfte Kopie und aktualisiert dann dieselbe Zeile.
Playlist-Einträge behalten ID und Reihenfolge. Erst nach der Umstellung
der Pfade folgt die Quarantäne der bisherigen Datei. Alte Pläne ohne
Zielbindung benötigen einen neuen Scan.

Seit 5.17 bleibt der Wechselbeleg nach dem Abschluss in
`state/upgrades.json` beim Track erhalten. Die Auswertung prüft beets-ID,
Aufnahme und Albumposition, Batch, MG-Auftrag, Dateiversion, Prüfsumme
und den gemessenen Qualitätsgewinn. Bei fehlender Zeile oder ungeklärtem
Wechsel zeigt der Monitor die betroffenen IDs im geparkten Batch.
Vor weiteren Eingriffen Bestand und Belege abgleichen. Auch bei einer
Wiederaufnahme gilt ein alter Wechsel ohne Qualitätsbeleg als ungeklärt.
Bei `partial`, `paused` oder `ingest-pending` meldet der Bot einen
unvollständigen Auftrag. Den Batch im Monitor fortsetzen, bei belegter
Importsperre erst nach Ende des laufenden Schreibvorgangs.

Beim Einzeltrack-Import bleiben Unicode-Zeichen und Versionszusätze wie
`(Live)` beim Vergleich erhalten. Mehrere Treffer, Albumtracks, widersprüchliche
Albumtags und ungesicherte Ersetzungen bleiben im Review.
`musik dedupe` meldet die Abdeckung je Edition
und Trackposition. Der allgemeine Albumersatz bleibt gesperrt.
Vor einer Qualitätsauswahl müssen beide Dateien unabhängig lesbar sein.
Aliase oder ein fehlgeschlagener Dekodiertest mit `flac` oder `ffmpeg`
verhindern das Aussondern.
Auch `dedupe --fingerprint --apply` erhält Albumtracks.

Für eine Vorschau `musik dedupe --dry-run` (Alben) oder
`musik dedupe --fingerprint --dry-run` (Tracks) verwenden. Im temporären
Verzeichnis muss Platz für eine SQLite-Kopie der beets-DB sein. Der
Probelauf berücksichtigt bestätigte WAL-Einträge, lässt offene Wechsel
unberührt und stößt keinen Plex-Scan an. Zusammen mit `--apply` endet
`--dry-run` vor dem Öffnen der Bibliothek mit Exit 2.

Ohne Quelle / nicht besser =
dokumentiertes Ergebnis; Reststände im Staging → Status `partial`,
erneutes Anstoßen prüft verbliebene Dateien vor dem Import erneut. **⏸️ Pause /
▶️ Fortsetzen (3.7).** Der Monitor meldet zunächst die Pausenanforderung.
Der Bot beendet den laufenden Arbeitsschritt und speichert den Fortschritt
pro Track. Erst dann erscheint `paused` mit der Option **Fortsetzen**.
Nach Abbruch prüft musik Auftrag, Dateipfad, Besitzer und SHA-256 erneut.
Bei `parked` den Grund im Monitor und die Angaben zum Track in
`state/upgrades.json` mit dem MusicGrabber-Auftrag abgleichen. Auch ein
Rescan plant diese IDs nicht erneut ein. Offene Batches stehen **immer oben**, nur `done` landet
in „Frühere Batches (N abgeschlossen)" — deren Aufklapp-Zustand
überlebt den 5-s-Poll (Nutzerrückmeldung 16.12.: vorher rutschten
wartende Batches nach unten und die Sektion schloss sich beim
Re-Render selbst).
Je Track „🔇 Behalten" nimmt ihn aus allen Batches (Entscheidungen
überleben Rescans); Mehrfach-Treffer werden als `dup_risk` gemeldet.
Grundlage: datierter Scope-Change 2026-11-18 in SCOPE.md. Das
Upstream-Backend bleibt unangetastet; unsere
UI-Stellen sind mit `musik-monitor`-Markern geflaggt. Bump-Prozedur mit
Overlay-Verträglichkeitscheck: `musicgrabber/overlay/README.md`. Der
Installer (70-musicgrabber) prüft Overlay-Datei und
`/static/app.js`-Auslieferung.

**9.4 Grundeinstellungen (Settings-Tab):**

- Quellen: Monochrome, YouTube, SoundCloud, FreeMp3Cloud aktiv; JioSaavn
  optional. **slskd/Soulseek: aus** (SCOPE §8, später).
- Qualität lossless-first: Provider-Format behalten (kein Re-Encoding),
  untere Bitrate-Schwelle z. B. 192 kbps.
- YouTube-Cookies: dieselbe Export-Datei wie Phase 3 (liegt unter
  `~/musik/cookies.txt`), sofern MG sie verlangt.
- **Telegram-Notifications: NICHT den Token des musik-bots eintragen** —
  Telegram erlaubt pro Token nur einen Betriebstyp (Polling XOR Webhook), der
  musik-bot pollt bereits. Entweder eigenen BotFather-Bot für MG anlegen oder
  verzichten (der Import-Bericht kommt über den musik-bot).
- **Watched Playlists: „Create M3U" aktivieren** (Story 2.2). Der Ingest
  erkennt `Playlists/<Name>/`-Staging-Ordner, importiert die Tracks als
  Singletons (nicht als VA-Album) und legt automatisch die Plex-Playlist an —
  die echte Reihenfolge liefert aber nur MGs eigene M3U; ohne sie gilt
  alphabetische Sortierung als bester Kompromiss.
  Für lokale Listen genügt als Ingest-Root entweder `_incoming/musicgrabber`
  oder `_incoming`. Beide finden dieselben Listen unter
  `musicgrabber/Playlists/<Name>/` auch ohne Watchlist-API. Ein benachbarter
  `windows/Playlists/`-Ordner bleibt bei der MG-Planung außen vor.
- **Watched Playlists/Artists anlegen (Story 3.1/3.2):** im Watched-Tab
  bzw. Artists-Tab der MG-UI. Pflichtwerte je Playlist: **„Playlists-
  Ordner benutzen"** (use_playlists_dir — sonst landen die Tracks in
  `Singles/` und die 2.2-Playlist-Kette greift nicht) + **„Create M3U"**;
  Sync-Modus *Append* für wachsende, *Mirror* für kuratierte Listen.
  Seit Story 2.9 (2026-11-18) baut der Ingest die Plex-Playlist für
  JEDE Watchlist direkt aus MGs Watched-API (volle Track-Ordnung,
  unabhängig vom Dateiort) und ersetzt damit MGs eigene M3U als
  Spec-Quelle — der lokale M3U-Verlust im Cleanup-Junk-Sweep und
  use_playlists_dir-Fehlstellungen schaden also nicht mehr; die
  Playlists-Ordner-Empfehlung bleibt (MGs Dateiordnung bleibt sauber).
  Seit 2.14 bleibt im Playlist-JSON die letzte Bestätigung (`plex.export`)
  bei Fehlern erhalten. `plex_pending` kennzeichnet die offene Zustellung.
  Bei aktivem Upload versucht der nächste Ingest mit erreichbarer Watchlist
  nach der Scan-Entscheidung denselben M3U-Pfad erneut (standardmäßig
  bis zu fünf Versuche pro Lauf, zehn Sekunden Abstand). Alte Zustände
  durchlaufen bei fehlendem Exportnachweis einmal die Prüfung. Bei
  unbestätigten Pfaden oder HTTP 500 und aktivem Scan der Musik-Section
  wartet der Client bis zu 60 Sekunden auf dessen Ende. Dann folgt genau
  ein weiterer Versuch mit unveränderter M3U und erneuter Pfadprüfung.
  Bei Teilübernahme
  oder abweichender Reihenfolge die Plex-Part-Pfade mit der M3U vergleichen.
  Seit 2.17 zählt auch der MG-`track_hash` als Quellkennung. Bei mehreren
  Kennungen für dieselbe Datei gewinnt nur ein eindeutiger exakter Treffer
  für Künstler und Titel. Wiederholungen derselben Quelle bleiben erhalten.
  Nach drei Läufen mit angenommenem, aber unbestätigtem Export pausiert
  der automatische Upload bis zur Änderung des Exports oder erfolgreicher
  manueller Wiederholung über `musik plex --playlist "Name"`. Die Liste
  bleibt als offen markiert. Verbindungsfehler zählen nicht mit.
  Fehlende Quelltreffer stehen separat in der Zuordnungsbilanz. Eine
  leere M3U wird nicht hochgeladen, eine vorhandene Plex-Liste bleibt bestehen.
  **Re-Download fehlender Dateien ist per compose-ENV global AUS**
  (`REDOWNLOAD_MISSING_FILES=false`) — unser Ingest verschiebt jede
  geladene Datei in die Bibliothek; mit MGs Default (an) würde jede
  Playlist bei JEDEM Refresh komplett neu laden. MG zählt die Tracks
  dann als „unresolved/not on disk" — das ist bei uns der Normalzustand,
  kein Fehler. Watched Artists: `from_date` = Einrichtungsdatum,
  „bestehende Alben automatisch hinzufügen" AUS (kein Retro-Download).

**9.5 Erster Test (Akzeptanz Story 1.1):**

- [ ] Im UI einen Track suchen und laden → Dateien erscheinen unter
      `/mnt/music/_incoming/musicgrabber/Singles/…`
- [ ] Container schreibt nirgendwo sonst: `docker inspect musicgrabber`
      zeigt nur `./data` und das Staging als Mounts
- [ ] `ffprobe` zeigt FLAC (Monochrome-Quelle) bzw. ≥256 kbps

**9.6 Automatischer Import (musik ingest):** Der Staging-Ordner ist
transient — `musik-ingest.timer` (mit `install.sh` installiert, alle 15 min,
`flock`-gesichert) läuft die Kette scan → import (MusicBrainz) → asis →
cleanup → Genre/Cover → Plex-Scan über `_incoming/musicgrabber`. Manuell:
`.venv/bin/python musik.py ingest`. Damit landet MusicGrabber-Ausgabe
getaggt und nach `config.yaml` einsortiert in der Bibliothek.
Ist die Schreibsperre belegt,
überspringt der Timer den Lauf und versucht es zum nächsten Termin erneut.

**Separater Genre- und Cover-Backfill (5.15).** Für neue Läufe im
Projektverzeichnis `bash manual_tests/backfill_retry.sh` verwenden. Einen
laufenden Backfill erst auslaufen lassen. Jeder Versuch nutzt dieselbe
`<state_dir>/ingest.lock` wie Bot und Timer. Die Sperre ist während der
Wartezeit frei. Kein zusätzliches `flock` um das Skript legen.

`lastgenre` und `fetchart` laufen ohne erzwungenes Überschreiben. Bei
belegtem Lock oder vorübergehenden Fehlern gelten je Schritt höchstens
20 Versuche mit 240 Sekunden Abstand (`MUSIK_BACKFILL_ATTEMPTS` und
`MUSIK_BACKFILL_DELAY`). Dauerhafte Fehler beenden den betroffenen Schritt.
Das Protokoll liegt in `/tmp/backfill.log` (`MUSIK_BACKFILL_LOG`).
Für die bisherige optionale Leseprobe ein geprüftes Skript explizit mit
`MUSIK_BACKFILL_PROBE=/tmp/genre_probe.py bash manual_tests/backfill_retry.sh`
angeben. Die erste Ausgabezeile und der Exitcode der Probe erscheinen
im Laufprotokoll auf der Konsole. Nur wenn alle ausgeführten Schritte
erfolgreich waren, endet der Lauf mit Exit 0. Bei durchgehend belegter
Sperre lautet der Exitcode 75.

**Seit 2026-10-20 (Enrich-Gate):** Der art/genre-Backfill fasst nur noch
Alben des jeweiligen Laufs an — Zyklen ohne Importe dauern Sekunden statt
>1 h (Dauerbetrieb behoben, der Lock ist wieder frei für Bot/Monitor-
Aktionen). Der Monitor-Tab zeigt die aktuelle Ingest-Phase live
(Herzschlag `state/ingest-current.json`).
**Vorkommnis 2026-11-18 (Deploy-Falle):** Der Timer wurde während eines
Toolchain-Deploys manuell gestoppt (flock-Konflikt vermeiden) und nicht
wieder gestartet — MG-Watchlist-Downloads stapelten sich unbemerkt, bis
der nächste manuelle Ingest lief. **Regel:** Nach jedem manuellen
`systemctl stop musik-ingest.timer` (und nach jedem Deploy/Handgriff am
Pi) `systemctl is-active musik-ingest.timer` prüfen — bei `inactive`:
`sudo systemctl start musik-ingest.timer`. Diagnose-Hinweis
(systemd 257): Solange der Ingest-Service läuft, zeigt
`list-timers`/`NextElapseUSecRealtime` transient `-`/leer — erst nach
Service-Ende prüfen; gesund = `NextElapseUSecRealtime` auf die nächste
15-min-Marke gesetzt und `LastTriggerUSec` wandert mit.
**Schreibsperre für Timer, CLI und Bot (5.10/5.14, 17.12.2026).**
Die Python-CLI nimmt selbst `<state_dir>/ingest.lock` per `flock`, auch
bei einem abweichenden `musik.state_dir`. Bei Konkurrenz meldet sie
Exit 75. Der Timer-Wrapper protokolliert dafür „Lock belegt“ und beendet
den Tick mit Exit 0. Andere Fehler bleiben sichtbar. Kein zusätzliches
`flock` vor `musik.py` setzen, sonst blockiert der Aufruf sich selbst.
Bot-Fetch und Resume warten bis zu 120 Sekunden, bevor sie den Auftrag
als fehlgeschlagen melden. Die Sperre gilt vom ersten Zugriff auf das
Staging bis zum Abschluss der Verarbeitung. Veraltete Schreibversuche
auf `state.json` scheitern mit `StateConflict`. Vor dem Wiederholen
den aktuellen Stand laden.

**Rollout auf einem bestehenden Pi.** Wrapper und Unit zusammen mit dem
Python-Code aktualisieren. Die bisherige äußere Sperre würde sonst jeden
Ingest blockieren. Bei freiem Bot (`running: 0`) und inaktivem Ingest-Service
im Projektverzeichnis ausführen. Die folgenden Befehle setzen den
Standardpfad `~/musik` voraus. Bei Neuinstallation erledigt das `install.sh`.

```bash
sudo install -m 0755 ~/musik/install.d/lib/musik-ingest-timer /usr/local/bin/musik-ingest-timer
sudo sed -i "s|^ExecStart=.*|ExecStart=/usr/local/bin/musik-ingest-timer --configured $HOME/musik/.venv/bin/python -u musik.py ingest|" /etc/systemd/system/musik-ingest.service
sudo systemctl daemon-reload
sudo systemctl restart musik-bot.service
systemctl is-active musik-ingest.timer
```

**beets-DB im WAL-Modus (seit 16.12.):** die Library-DB
(`/mnt/music/beets-library.db`) läuft auf `journal_mode=wal` und
`config.yaml` hat top-level `timeout: 30`. Vorher (rollback journal
`delete`) blockierte jeder gleichzeitige DB-Zugriff — auch rein lesende
(Audit, Monitor, Backfill) — jeden Schreiber: Upgrade-Batches und
Ingest-Läufe ließen `beet lastgenre/fetchart`-Commits mit „database is
locked" sterben (Backfill lief 50 min ins Leere). Unter WAL können
Leser und ein Schreiber parallel arbeiten; Schreiber untereinander
warten bis zu 30 s statt sofort zu scheitern. Umschalten nur, wenn
kein musik-Prozess läuft (Bot + ingest stoppen):
`python3 -c "import sqlite3; c=sqlite3.connect('/mnt/music/beets-library.db'); print(c.execute('pragma journal_mode=wal').fetchone())"`.
Der Modus persistiert in der DB-Datei; ein Rollback wäre
`pragma journal_mode=delete` im selben Fenster. Snapshots/Backup
beachten: neben der DB entstehen `beets-library.db-wal`/`-shm`, die
im Betrieb existieren und beim sauberen Schließen geleert werden.

**9.7 Betrieb:**

| Aufgabe | Befehl |
|---|---|
| Status / Logs | `docker compose ps` / `docker compose logs -f` |
| Update | `cd ~/musik/musicgrabber && docker compose pull && docker compose up -d` — vorher Overlay-Bump-Prozedur (`overlay/README.md`) |
| Stop / Start | `docker compose down` / `docker compose up -d` |
| Backup | `musicgrabber/data/` mitsichern (sqlite-Index + Einstellungen) |
| Staging manuell importieren | `.venv/bin/python musik.py ingest` (macht der Timer sonst alle 15 min) |
| Ingest-Timer | `systemctl list-timers musik-ingest*` · Log: `journalctl -u musik-ingest.service -n 50` |

**9.8 Bot-Integration (Freitext → MusicGrabber):** Der Telegram-Bot
routet **Freitext-Suchen** („artist - title") zuerst an MusicGrabber —
mehrere Quellen inkl. Lossless, Qualitäts-Tiers, MusicBrainz-Dauerprüfung.
Die Auswahl-Regel im Bot bevorzugt Ergebnisse, deren Artist/Channel die
Artist-Tokens der Anfrage tragen (Rang 1 ist nicht immer das echte Lied —
beobachtet: ein „Party Mix" über dem offiziellen Video). **Links**
(Spotify/YouTube) verwenden die oben beschriebenen Downloadwege mit
Plex-Playlists. Liefert MG nichts (keine Ergebnisse, Dauer-Mismatch,
Container down), fällt der Bot automatisch auf die YouTube-Kette zurück
und meldet den Grund. Nach MG-Erfolg importiert der Bot sofort selbst
(`musik ingest` — kein Warten auf den 15-Min-Timer); Plex wird von ingest
aktualisiert. Config (Defaults reichen auf dem Pi): `musik: musicgrabber:
{url: http://127.0.0.1:38274, enabled: true, job_timeout: 600}`.

**Troubleshooting:** Container down → Bot meldet „nicht erreichbar" und
nutzt den Fallback (Downloads laufen weiter, nur mit YouTube-Qualität).
Crash-Loop mit `PermissionError: /music/Singles` → Staging-Root wurde
gelöscht und von Docker als root neu angelegt:
`sudo chown -R 1000:1000 /mnt/music/_incoming/musicgrabber && sudo docker
restart musicgrabber` (seit keep_root-Fix 4bc89fb dauerhaft verhindert).
MG-Job fehlschlägt mit `No such file or directory: '/music/Singles'` →
die Layout-Anker (`Singles/`, `Albums/`, `Playlists/`) fehlen im Staging;
MG legt sie NICHT selbst an. Ursache 2026-10-09: cleanup hatte das
geleerte Staging bis auf die Wurzel geräumt (keep_root schützte nur die
Wurzel). Doppelt gefixt: cleanup verschont seither leere Top-Level-
Ordner unter dem Staging-Root, und Bot/ingest rufen vor jedem MG-Download
bzw. nach jedem Cleanup `ensure_staging_layout()` auf (legt fehlende
Anker host-seitig als User pi neu an — NIEMALS im Container, sonst
root-owned → Crash-Loop). Manuelle Behebung:
`mkdir -p /mnt/music/_incoming/musicgrabber/{Singles,Albums,Playlists}`.
**Verdächtiger Sonderfall desselben Symptoms (Live-Befund 2026-10-10):**
Anker existieren auf dem Host, der Container sieht `/music` trotzdem
LEER und jedes Anlegen bleibt wirkungslos → der Bind-Mount hängt an einer
gelöschten Inode (das Staging-Verzeichnis wurde nach Container-Start
einmal entfernt und neu angelegt; Mounts folgen der alten Inode nach).
Diagnose: `docker exec musicgrabber stat -c %i /music` vs.
`stat -c %i /mnt/music/_incoming/musicgrabber` — unterschiedliche Inodes
= toter Mount. Behebung: Anker host-seitig sicherstellen, dann
`sudo docker restart musicgrabber` (frischer Mount auf die aktuelle
Inode). Vorbeugend gilt: das Staging-Root NIE löschen (keep_root).

**9.9 Bot-Integration Track → Album (Story 2.5, 2026-10-09):** Nach jedem
erfolgreichen Freitext-Track-Import bietet der Bot das zugehörige Album /
die EP als Inline-Buttons an. Kandidaten liefert eine MusicBrainz-
Recording-Suche im musik-Tool (`musik/releases.py`): nur Album/EP-Release-
Groups, Kompilationen/Live-Alben/Soundtracks/Singles gefiltert, Cover-
Artists über Artist-Token-Guard ausgeschlossen, bis zu **5** Kandidaten —
Reihenfolge Score → Reissue-Gewicht → Jahr aufsteigend (Original-Album
zuerst; MB-Scores großer Kataloge sind reine 100-Gleichstände, daher
entscheidet das Jahr), die **neueste** Veröffentlichung ist garantiert
dabei (Nutzerregeln 2026-10-09; Bowie-„Heroes"-Befund: Soundtrack über
dem 1977er Album). Fehlende Jahre werden per EINEM gebündelten RG-Lookup
(`rgid:a OR rgid:b …`) nachgereicht — die Recording-Suche liefert
first-release-date kaum. ASCII-Schreibweisen werden automatisch zurück-
übersetzt („Eisbaer" → „Eisbär"; MBs Lucene-Suche faltet Umlaute nicht).
✓ markiert Release-Gruppen, die in der beets-DB stehen. Das Album
kann noch Lücken haben.

Der Button-Tap läuft über MGs native Album-Pipeline (Endpoints gegen
`127.0.0.1:38274`, alle live gegen 4.3.0 verifiziert):

| Schritt | Endpoint | Ergebnis |
|---|---|---|
| Release-Group → Release | `POST /api/albums/resolve-release-group` `{release_group_mbid}` | `{artist, album_title, release_mbid, year, track_count}` |
| Album queue | `POST /api/albums/download` `{artist, album_title, release_mbid}` | `{import_id, track_count, queued_count, album_dir}` |
| Fortschritt | `GET /api/bulk-import/{import_id}/status` bis `complete:true` | `{completed, failed, dupe_skipped, tracks[]}` |

MG lädt Per-Track-Bulk-Import (ISRC-first, bevorzugt Monochrome-FLAC =
16-bit/44.1-kHz-Lossless, Fallbacks m4a/mp3) ins Staging
`Albums/<Artist>/<Album>/` (`.albuminfo`-Sidecar mit release_mbid,
`.lrc`-Lyrics — cleanup räumt beides ab).

**Bestandsprüfung seit 16.12.2026 (2.10 und 2.11).** Der Bot behält den Einzeltrack.
Auch alte Album-Jobs mit `singleton_id` lösen keine Entfernung aus.
Einzel- und Albumversion können daher nebeneinander liegen. Die Zähler
in `/status` zeigen während des Downloads den MG-Fortschritt. Die
Abschlussmeldung zählt die bestätigten Positionen im Bestand.

- Bei neuen Downloads startet der Bot `musik ingest` unter dem Ingest-Lock.
  Der Ingest übernimmt die Plex-Synchronisierung. Bleibt der Lock 120 s
  belegt, prüft der nächste Timer-Lauf das Staging.
- Der Bot holt die Soll-Liste unabhängig vom MG-Job über
  `musicbrainz.org/ws/2/release/<release_mbid>` und prüft die Release-Group.
  Bei einem Deezer-Link oder Barcode der Edition gleicht er zusätzlich
  `api.deezer.com/album/…` ab. Fehlt eine passende vollständige Deezer-Liste,
  gilt die MusicBrainz-Liste. Je Disc und Position zählen Aufnahme-ID,
  Release-Track-ID oder ISRC ohne Widerspruch und eine lesbare Datei
  innerhalb der Bibliothek. Eine Datei zählt höchstens einmal.
- Die beets-DB entscheidet auch bei 0 neuen Downloads. Vollständig ergibt
  `done`, 7/14 ergibt `partial`, 0/10 ergibt `error`. Ohne belastbare
  Referenz, bei mehrdeutiger Edition oder belegtem Lock endet der Job mit
  `unverified`. Ein Job- oder Ingest-Fehler ergibt `error`. In
  `state/bot-jobs.json` enthält `album_check` die Release-ID und bei
  erfolgter Prüfung Soll, Ist, offene Positionen und Nachladeversuche.
- Bei vorhandener Release-ID entfällt der Albumdownload. Nur für freie
  Positionen eines bestätigten Teilalbums sucht der Bot einzeln über MG.
  Künstler und Titel müssen passen. Remix, Edit und Free DL scheiden aus.
  Die Dauer darf um ±8 s abweichen, bei SoundCloud bis zu 45 s länger sein.
  Belegte Positionen mit falscher Aufnahme oder defekter Datei bleiben offen.
- Der Bot prüft die gelieferte Datei im Staging. Er bevorzugt ≥192 kbit/s.
  Erst wenn für die Lücke keine passende Quelle diese Qualität liefert,
  darf er ab 64 kbit/s ergänzen. Bei MG-Ablehnung wegen der Bitrate kann
  das mitinstallierte yt-dlp dieselbe YouTube- oder SoundCloud-Quelle in
  `_incoming/.album-gap-…` laden. Die globale MG-Einstellung
  `min_audio_bitrate` bleibt unverändert. Verworfene lokale Kandidaten
  gehen mit Manifest nach `_trash/album-gap`. Der Bot prüft anschließend
  erneut die beets-DB. Der Ingest-Lock umfasst auch die Nachbeschaffung,
  für die Suche gilt ein eigenes Zeitbudget von `album_job_timeout`.

Config: `musik: musicgrabber:
{album_offer: true, album_job_timeout: 3600}` (Defaults; album_offer
schaltet die Buttons ganz ab).

**9.10 Bot-Interrupt-Recovery + echte Playlist-Namen (Story 2.7, 2026-11-18):**
Ein Bot-Neustart (11.6) killt laufende Fetch-Jobs — bisher blieb der
Playlist-Build/-Upload dabei dauerhaft verloren (Re-Importe brachten nur
Audio; Live-Fall „Klare Kante" 13.11.). Jetzt:
- **Job-Record kennt sein Staging** (`staging_dir`, geschrieben bevor der
  Download läuft) + jede Fetch-Staging-Mappe trägt `_fetch_job.json`
  (Query/Kind) — Cleanup archiviert den Marker mit der geleerten Mappe.
- **Ingest-Timer macht Playlists fertig:** importiert er `fetch-…`-Staging
  (z. B. nach einem Interrupt), sammelt er dieselben Playlist-Specs wie die
  Bot-Kette (m3u8-Sidecar, sonst oEmbed-Name + mtime-Ordnung) und lädt nach
  dem Refresh hoch — kein Wiederaufhol-Pfad mehr nötig.
- **Job-Bounce statt „Link erneut schicken":** beim Boot bounct der Bot
  gekillte Fetch-Jobs mit erhaltener Staging-Mappe (`resume=True`) — der
  Worker setzt im GLEICHEN Ordner fort (Downloader skippen vorhandene
  Dateien, kein Re-Download) oder — wenn der Ingest das Audio schon
  importiert hat — holt nur den Playlist-Upload nach. „Link erneut
  schicken" bleibt nur für Jobs ohne verwertbare Überreste.
- **Namen:** Spotify-Playlists ohne Sidecar bekommen den echten Titel per
  Spotify-oEmbed (authfrei) statt „spotify-37i9d…"; Bestands-States mit
  Slug-Namen werden beim Upload einmalig umbenannt. Umbenennung ist
  idempotent: die m3u-DATEI behält ihren Pfad, PMS ersetzt die Playlist
  beim Re-Upload (statt eine zweite anzulegen).
- **Stale-Guard:** Playlist-Matches greifen nie auf beets-Rows mit toten
  Dateipfaden (KK-GOTCHA 16.11.).
Kein Config-Bedarf; Smoke: `manual_tests/smoke_playlist_recovery.py`
(netzfrei; Live-oEmbed-Probe in der Story verifiziert).

**Noch offen (Stories 1.2–2.x, siehe ToDo.md):** Quellen-/Qualitäts-Fein-
konfiguration, Testmatrix-Abnahme (Single/Album/Spotify-Playlist/YouTube-
Playlist/0-day), MG-Playlists-M3U in die Plex-Playlist-Kette.

## Phase 10 — Umzug auf einen bestehenden Plex/OMV-Pi (EPIC 7, 2026-10-10 ausgeführt)

Ziel-Box: ArgonEON (Debian 13 trixie, aarch64, OpenMediaVault, 2×16-TB-btrfs-
HDD, Plex vorinstalliert). Musik-Root = OMV-Share `<HDD1>/Musik`.

> **Pfade stabil halten:** `sudo ln -s /srv/dev-disk-by-uuid-…/Musik
> /mnt/music` — beets-DB, config.yaml, Playlist-m3us und die docker-compose-
> Staging-Mounts bleiben dadurch ohne jeden Re-Home gültig (live bewiesen:
> `report --verify` = 0 fehlende Pfade direkt nach dem Umzug).

Vorgehen (nachvollziehbar): Ziel-Plex-DB-Backup nach kurzem PMS-Stopp als
tar aus „Plug-in **Support**/Databases" (+ Preferences.xml) — die DBs liegen
NICHT unter „Plug-in Databases" → Docker installieren (Achtung: `docker-cli`
ist auf trixie nur ein **Recommends** von docker.io; OMV setzt
Install-Recommends=false → das CLI fehlt nach docker.io-Installation und
muss separat installiert werden; Compose weiterhin als Standalone-Binary
nach 9.1) → Repo klonen; config.yaml + cookies.txt + Tokens von der alten
Box kopieren (base64-Pipe über SSH), Plex-Token der ZIEL-Box aus deren
Preferences.xml in den `musik: plex:`-Block übernehmen → `bash install.sh
--library /mnt/music` (bestehende config bleibt unangetastet, Wizard wird
übersprungen; für sudo im nohup-Betrieb kurzzeitig ein NOPASSWD-sudoers-
Schnipsel legen und danach sofort entfernen) → alte Box stilllegen
(bot stoppen+deaktivieren, Timer deaktivieren, `docker compose down`) →
`rsync -rlptD alt:  neu:` (~31 MB/s Pi-zu-Pi; exit 23 durch gescheiterte
Verzeichnis-mtimes auf fremden Alt-Ordnern ist harmlos) → `musik.py report
--verify` muss 0 fehlende Pfade zeigen → MG-Daten (`musicgrabber/data`) per
tar über Pi-zu-Pi-SSH übernehmen; danach `min_audio_bitrate` prüfen (fiel
beim Datenumzug live auf 128 zurück → per `PUT /api/settings` wieder auf
192 setzen) → `telegram_token.json` ERST kopieren, nachdem der alte Bot
gestoppt ist (ein Token darf nur von einem Prozess gepollt werden) →
Bot starten, `systemctl start musik-ingest.service` einmal anstoßen
(state/-Erst-Lücke ist seit dem install.sh-Fix vom 2026-10-10 geschlossen).

**Plex-Fallstricke auf PMS 1.43 (live erlebt):** Section-Anlage per API
schlägt fehl — `location[0]` wird als „missing or invalid" abgelehnt (in
Query UND Body); richtig wären Scanner „Plex Music" (nicht „Plex Music
Scanner"), Agent `tv.plex.agents.music`, Sprache `de-DE`. → Musik-Section
über die Web-UI anlegen (Ordner `/mnt/music`). **(15.12. geklärt, s.
5.7d:** der Array-Schlüssel heißt `location[]` und die Parameter gehören
in den Query-String — verifiziert am Speichern einer bestehenden
Section; die Anlage mit `location[]` ist selbst noch nicht erprobt, die
Web-UI bleibt dafür der sichere Weg.) **NIEMALS eine Section per
API löschen, während sie scannt** — das brachte den PMS am 2026-10-10 zum
Absturz (Neustart unauffällig, TV/Film-Sections unversehrt). Location-Edit
per PUT mit `location[0]` wird mit HTTP 200 quittiert, wirkt aber nicht
— richtig ist `location[]`.

**Playlists nach einem Umzug (2026-10-10 live durchgearbeitet):**
`state/playlists/` gehört zum Repo-Zustand, NICHT zur Bibliothek — beim
Umzug separat mitkopieren, sonst findet `plex --playlist all` keine
States. Veraltete m3u-Zeilen (Dateinamen-Renames seit der letzten
Generierung, z. B. „00-01 …" → „01 …") lässt der PMS-Importer mit
„Could not find path" + HTTP 500 sausen — dests aus den item_ids
regenerieren (beets-DB gegenlesen). **Fallstricke dabei:** die beets-DB
speichert seit der relative_path-Migration RELATIVE Pfade — ein nacktes
`Library(db_path)` ohne `directory`-Argument kombiniert sie mit beets'
Default `~/Music` und erzeugt Müll-Pfade; immer
`Library(config['library'], config['directory'])` bzw. die musik-eigenen
Helfer benutzen. Und: HTTP 500 beim Playlist-Upload heißt fast immer
„Zeile matcht nicht" — die konkreten Zeilen stehen im PMS-Log.

**Windows-Ablage (`drop-here.bat`, Story 7.8):** der Windows-PC ist nach
der Konsolidierung nur noch Quelle — `import-here.bat` würde in die tote
lokale Kopie schreiben. Auf jedem Windows-Rechner mit Repo-Checkout:
Ordner auf **`drop-here.bat`** ziehen (kopiert nach
`\\<pi>\Musik\_incoming\windows\`, Share-Override per `MUSIK_DROP`-
Umgebungsvariable, Quellen bleiben unangetastet). Vor dem Einsatz muss
Cleanup auf dem Pi Punktordner ausschließen (Story 12.5). Windows kopiert
zunächst in einen eigenen `.drop-*`-Ordner unter `windows` und benennt
ihn erst bei Robocopy-Code 0–7 im selben Verzeichnis um. Bei Abbruch
bleiben Reste verborgen. Die Quelle behalten und den betroffenen Ordner
erneut ablegen. Ein neuer Versuch verwendet einen frischen Ordner.
Der Ingest-Timer
verarbeitet die Ablage automatisch — dafür muss sie als Root in der
config.yaml stehen (ohne den Key bleibt alles beim MG-Staging-Default):

```yaml
    musik:
        ingest:
            roots:
                - /mnt/music/_incoming/musicgrabber
                - /mnt/music/_incoming/windows
```

Konfigurierte Roots legt der Ingest selbst an; `musik.py ingest --root
<folder>` nimmt zusätzlich jeden Ad-hoc-Ordner. Review-Reste bleiben in
der Ablage liegen (Cleanup schiebt sie nicht weg), bis sie entschieden
sind — Re-Import desselben Ordners ist gefahrlos (Qualitäts-Duplikats-
vergleich). Details im README-Abschnitt „Windows-PC → Pi library".

> **Voraussetzung (Live-Fall 2026-10-11 „Zugriff verweigert"):** die
> Musik-Share braucht in OMV `force user = pi` (Share-Extra-Optionen),
> sonst darf der Gast nicht in die vom Ingest (pi, 755) angelegte
> Dropzone schreiben — und ohne force user landen SMB-Dateien als
> nobody:nogroup, die der Ingest nicht lesen könnte. Per OMV-UI
> (Speicher → SMB → Share → Zusatzoptionen) oder confdb
> (`conf.service.smb.share` → extraoptions, dann `omv-salt deploy run
> samba`). Lesen prüfen: `smbstatus -S` zeigt die Tree-Connects.

Randempfehlung: Die vorgefundene Filme-Section zeigte auf den GANZEN
HDD-Root statt auf `Filme/` — jedes Musik-Write triggerte Film-Scans;
Location in der UI auf den Filme-Ordner einengen.

## Funktionstests und Monitoring

**Ziel** Eine Anforderung vom Eingang bis zur spielbaren Aufnahme verfolgen.
Vor dem Test Uhrzeit, Quelle, erwartete Titel und Versionen sowie den aktuellen
Bestand festhalten. Pro Durchlauf Job-ID, Status, gegebenenfalls MG-Auftrag,
beets-ID, Dateipfad, gemessene Qualität und Plex-ID zusammenführen. Ein
erfolgreicher Download allein belegt weder Import noch Wiedergabe.

### Alltagstest über sieben Tage

| Wann und Eingabe | Erwartetes Ergebnis | Was ich prüfen kann |
|---|---|---|
| Tag 1 · Je ein Spotify- und YouTube-Link an den musik-Bot, danach denselben Titel erneut | Passende Aufnahme, kein zweiter Bestand, keine falsche Live- oder Remix-Version | Bot-Job, MG-Status, Datei in `_incoming`, beets-ID und Audioformat, Plex-Part |
| Tag 2 · Vollständiges Album, EP, Single und Chart-Compilation über den üblichen Drop oder MG | Richtiger Künstler, Album, Tracknummern, Jahr, Cover, keine Vermischung bei VA | Ingest-Protokoll, Datei-Tags und Zielpfade gegen beets-Kopie, fehlende Pfade nach dem Batch |
| Tag 2 · 0-day ohne sicheren Katalogtreffer, darunter Opus mit kompaktem Datum | As-is bei sicheren eigenen Tags, sonst nachvollziehbare Rückfrage. Gültiges Datum als Jahr, Monat, Tag. Unverändertes Originaljahr bei abweichender Erstveröffentlichung | Entscheidung, Tags, DB und Pfad nach Import und Wiederholung. Eine Kopie mit ungültigem Datum und eine mit vierstelligem Jahr gegenprüfen |
| Tag 3 · Im Monitor einen Kandidaten übernehmen, eine andere Einheit als As-is behandeln und eine zurückstellen | Nur ausgewählte Einheiten ändern sich. Zurückgestelltes bleibt sichtbar, keine zweite Aktion nach Neuladen | `review[].last_action`, `spool.open`, Job-Ergebnis und Vorher-nachher-Vergleich der IDs |
| Tag 4 · Laufenden Upgrade-Batch beobachten, Pause und Fortsetzen im Testbestand prüfen | Nur dieselbe Aufnahme wird besser. Bei schwächerer Lieferung, falschem Mix oder Ausfall bleibt das Original spielbar | `upgrades.batches`, gemessene Bitrate und Format, Zuordnung zur Quelle, alter und neuer Pfad, Playlist nach Repath |
| Tag 5 · Spotify- und YouTube-Playlist sowie eine MG-Watchlist mit vertauschten Titeln und einer Lücke | Reihenfolge der verfügbaren Titel stimmt. Quelllücken separat zählen. Erneuter Lauf ohne zweite Liste | Quelle → gespeicherte Zuordnung → M3U → Plex-Part je Position, gleiche Plex-ID. Wiederholte Pfade gesondert untersuchen |
| Täglich nach dem Themenüberblick · Ausgabe zweimal im Testempfänger einlesen | Zweiter Empfang legt nichts an. Eine Tagesmeldung, keine Doppelbestellung. Höchstens ein belegter Hörtipp je Release, keine Überschneidung zwischen den zwei Listen | Lokale Übergabe, Empfangsbelege, `tip_days`, `tip_downloads`, `tip_upgrades`, beide M3Us und Plex. Bei fehlender Ausgabe den nächsten Abruf prüfen |
| Montag ab 01 Uhr Berliner Zeit · Vorwoche mit Teilalbum und vorhandenem Titel | Nur fehlende Aufnahmen suchen. Keine erneute Suche nach Neustart, keine Meldung bei leerem Ergebnis | Wochenmarkierung, offene Aufnahmen und MG-Aufträge vergleichen. Bei Bedarf Montag auf Kopien simulieren |
| Tag 6 · Ausfall von Telegram, Quelle oder Plex und Neustart im isolierten Test | Kein doppelter Download, offener Auftrag bleibt erkennbar, erneute Prüfung nach Rückkehr | Job- und Spool-Status, letzte Bestätigung, ausstehender Scan, HTTP-Fehler und neue Bestätigung |
| Tag 7 · Plexamp auf dem üblichen Gerät, je eine Single, ein Album und beide Tipp-Listen | Start, Sprung in die Mitte, nächster Titel und Cover stimmen. Ein Upgrade bleibt über die Playlist erreichbar | Serverabruf und Part-Pfad kann ich prüfen. Ton, Bedienung und Offline-Cache erfordern einen echten Client-Test |

Für die täglichen Tests möglichst reguläre Aufträge verwenden. Fehlerszenarien,
Wiederholungen mit Schreibzugriff und künstliche Datumswerte auf Kopien prüfen.
Vor Massenänderungen am Bestand gilt die Snapshot-Regel. Bei der ersten
fehlenden beets-Datei weitere Batches stoppen. Keine Löschungen aus einem Alarm ableiten.

### Wie ich einen Lauf überwache

1. **Vorher und währenddessen** `GET http://<pi>:8283/api/status` im LAN
   vor dem Auftrag, bei laufender Arbeit alle 60 Sekunden und zum Abschluss lesen.
   Nur die betroffenen IDs verfolgen. `jobs.running`, `jobs.queued`,
   `ingest.current`, `ingest.busy`, `backlog.by_root`, `spool.open`
   und `cookie.logged_in` vergleichen. Der Job-Speicher hält nur die letzten
   100 Aufträge. Ein offener Review-Fall ist kein Systemfehler.
2. **Nach dem Import** Auf einer konsistenten SQLite-Kopie Pfade und Tags
   prüfen. Bei Upgrades und Qualitätswarnungen die konkrete Audiodatei messen.
   Tagesminimum aus MG und Upgrade-Schwelle getrennt bewerten. Nach einem
   verschobenen Scan erst die nächste abgeschlossene Plex-Aktualisierung abwarten.
3. **Nach dem Scan und einmal täglich** Im Projektordner auf dem Pi alle
   exportierten Listen prüfen. Der folgende Aufruf liest nur. Exit 1 bedeutet
   eine fehlende oder unbestätigte Liste. Er löst keinen Upload aus.

   ```bash
   cd ~/musik || exit 1
   rc=0
   for m3u in /mnt/music/_playlists/*.m3u; do
       printf '%s\n' "$m3u"
       .venv/bin/python musik.py plex --check-playlist "$m3u" || rc=1
   done
   exit "$rc"
   ```

4. **Bei Abweichungen** Sofort melden bei fehlender Datei, falscher Aufnahme
   oder doppelter Bestellung. Wenn ein laufender Job 15 Minuten ohne erkennbaren
   Fortschritt bleibt, zuerst Dienst, Quelle, Sperre und Wiedergabe prüfen.
   Das ist eine Prüfschwelle, kein automatischer Abbruch. Bei einer Playlist
   mit positiver Titelzahl und leerer Antwort erneut lesen. Vor einem gezielten
   Upload M3U, beets-Pfade, Plex-Index und bisherige ID abgleichen. Nachher
   zweimal Anzahl, Reihenfolge und ID prüfen.
5. **Tagesabschluss** Erfolgreiche, offene und fehlgeschlagene Anforderungen
   getrennt zählen. Je Abweichung die betroffene ID, die letzte erfolgreiche
   Stufe und den nächsten Prüfschritt nennen. Die hier beschriebenen Intervalle
   sind ein Testvorschlag. Sie richten keinen zusätzlichen Dienst ein.

## Anmerkungen & Grenzen

- **Performance (Pi 5):** Fingerabdruck + Tagging ~25 s/Album zzgl. Download —
  komfortabel. Ein Pi Zero 1/2 wäre spürbar langsam.
- **Die Windows drag&drop-Bat-Dateien gelten hier nicht** — CLI und
  Telegram-Bot sind die Schnittstellen auf dem Pi.
- **Discogs-Auth (seit 2026-12-11):** der beets-discogs-Plugin-Block in
  `~/musik/config.yaml` nutzt `user_token:` (Personal Access Token aus den
  Discogs-Settings) — **kein OAuth-Flow mehr**. Hintergrund: der
  interaktive „Enter the code:"-OAuth-Prompt hatte im kopflosen Ingest
  einmal 6 h blockiert (Vorkommnis 2026-12-10). `tokenfile:` bleibt
  ungenutzt, solange `user_token` gesetzt ist.
- **Metadaten sichern.** `musik snapshot` legt unter `<library>/_backups/`
  ein ZIP mit beets-DB und `config.yaml` an. Falls vorhanden, enthält es
  auch `state.json`, `discogs_token.json` und `beatport_token.json`.
  Platz für eine DB-Kopie und das ZIP einplanen. Vor der Veröffentlichung
  prüft musik das Archiv und die wiederhergestellte DB. `musik snapshot --list`
  prüft erneut und braucht temporär Platz für eine DB-Kopie. Fehlerhafte
  Archive bleiben erhalten und zählen bei der Rotation nicht mit.
  ZIP vertraulich behandeln und zusätzlich extern sichern.
- **Separat sichern.** Bot-Jobs, Playlist-Status, M3U-Dateien,
  `telegram_token.json`, Cookies und Audiodateien gehören nicht zum ZIP.
  Vor Massenänderungen bleibt `sudo musik-fs-snapshot pre-import` Pflicht.
  Für die Wiederherstellungsprobe in einen leeren Ordner entpacken und
  `PRAGMA integrity_check` auf der entpackten DB ausführen. Erwartet wird `ok`.
- Alles Entscheidete steht in `state/state.json`, Reporte in `reports/`,
  Download-Logs in `reports/fetch/`.
