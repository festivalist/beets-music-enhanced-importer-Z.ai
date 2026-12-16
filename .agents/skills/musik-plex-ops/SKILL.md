---
name: musik-plex-ops
description: "Plex-/PMS-Fallstricke des musik-Projekts (MusicBrainz-automated). Nutze dieses Skill bei jeder Plex-Arbeit in diesem Repo: Section-Änderungen per API, Scan-/Plan-Scan-Verhalten, .plexignore, Playlist-/m3u-Upload, Plex-Token/Server-Preferences — und bei Story-Arbeit an EPIC 5 und 14 (ToDo.md). Kern: Section-Liste wird per PUT komplett ersetzt und nur im Idle geändert; Playlists werden rein per Dateipfad gematcht."
---

# musik — Plex-Operationen (PMS)

Verifizierte Fakten gegen PMS 1.43.6 auf dem Pi (192.168.50.43, Stand
15.12.2026). Install-/Claim-Ablauf: PI-SETUP.md Phase 5. Offene Stories:
ToDo.md EPIC 5 (5.2–5.4) und EPIC 14.

## Section-Änderungen per API

- Ein Section-Update läuft über
  `PUT /library/sections/<id>?name=…&type=…&agent=…&scanner=…&language=…&location[]=<pfad>`
  — ALLE Parameter im QUERY-String (Form-Body → 400 „Missing required
  query parameter agent"). Quelle: `getSaveParams` im ausgelieferten
  Web-Client-JS (`WebClient.bundle/…/js/main-*.js`), nicht python-plexapi.
- Ordnerliste im jQuery-Array-Format `location[]`. `location[0]` wird
  stumm ignoriert (200, Ordner unverändert — das war der alte
  „PUT macht nichts"-Befund). `POST /library/sections/<id>/locations`
  → 404 (die addLocation-Pfade von python-plexapi sind auf 1.43 tot).
- Die Liste wird KOMPLETT ersetzt: Items unter dem neuen Ordner behalten
  ihre IDs (per DB-Backup-Diff verifiziert), alles außerhalb wird
  gelöscht. Derselbe Aufruf registriert alle inotify-Watches neu und
  startet einen Scan dieser Section.
- **Nur im Idle senden** (`GET /activities` leer, `refreshing=0` auf
  allen Sections). API-DELETE einer Section WÄHREND ihres Scans crasht
  den Server (systemd startet in 5 s neu, laufende Streams sterben).
- Der `plex:`-Token in config.yaml ist der Owner-Account („Signed-in
  Token") = Admin-Rechte.
- Directory-Einträge in `GET /library/sections` tragen auf neueren
  Builds KEIN `id`-Attribut — die numerische ID steckt in `key`
  („/library/sections/3" oder bare „3"); `musik/plex.py` parst beides
  mit Fallbacks und dumpt bei Unbekanntem die Roh-Attribute. Refresh-
  Aufrufe brauchen `X-Plex-Client-Identifier` (neuere PMS lehnen
  Schreibzugriffe ohne ihn ab).

## Scan-Verhalten

- Plan-Scans sind ZEITBASIERT je Section, nicht change-getrieben:
  Logzeile „It's been N seconds, so we're starting scheduled library
  update for section M" (`ScheduledLibraryUpdateInterval=900` →
  effektiv ~18 min). Pi-Messung 15.12.: Musik 70 s, Serien 66 s,
  Filme ~1 min pro Runde.
- Echtzeit-Probe 15.12.: neue sichtbare Datei in Filme/Serien/Serien2
  → Scan in derselben Sekunde; die Musik-Section (Location = Symlink
  `/mnt/music`) reagiert nie (Story 5.5 wontfix — musik stößt den Scan
  selbst an, 5.6). Versteckte Dateien (Dot-Prefix) lösen nirgends aus.
- Seit Story 5.6 (15.12.) läuft alles, was die Bibliothek ändern kann,
  durch `plex.run_with_sync` und endet in `plex.sync_library(before)`:
  der CLI-Dispatch (`cli.main`, Menge `_MUTATING`) UND jeder Bot-Job
  (`bot._run_job` — der Review-Apply des Import-Monitors importiert im
  Bot-Prozess, ohne CLI; ein Bot-Job ist ein Befehl). EIN Scan, wenn
  sich die beets-DB während des Befehls geändert hat (Import UND
  Entfernung) oder einer offen ist, sonst keiner; nie zweimal pro
  Befehl und DB-Zustand. Ein Scan, der nicht angefordert werden konnte
  (Wiedergabe lief länger als `scan_defer_max`, Warten per Ctrl+C
  beendet, HTTP-Fehler, Server weg) oder ein nach der DB-Änderung
  gestorbener Befehl (auch `cmd_ingest`, egal wer ihn ruft) wird in
  `<state_dir>/plex-refresh-pending` vermerkt („Ausstehender
  Plex-Scan") und ohne Warteschleife vom nächsten Befehl nachgeholt.
  Nach Ctrl+C (Exit 130) wartet der Haken nicht mehr. Der Bot ruft für
  Nutzermeldungen weiter `refresh_library()` direkt. Obergrenze bleibt
  der Plan-Scan nur für Änderungen außerhalb von `musik` (fremde
  Prozesse) — etwa dafür, wie lange Plexamp gelöschte/ersetzte Tracks
  zeigt.
- Scan-Dauer messen (Rezept: PI-SETUP „Mess-Rezepte"): pro Activity-UUID
  des Logs die erste Progress-Zeile bis 100 % — nur im Leerlauf
  vergleichbar (15./16.12., Musik: 34 s im Leerlauf, 75 s bis 897 s
  während eines Upgrade-Batchs). Dass `.plexignore` den Musik-Scan
  verkürzt, ist damit noch nicht belegt.
- `[Notify] Failed to add watch … (28: No space left on device)` im
  Plex-Log = `fs.inotify.max_user_watches` erschöpft. Zählen:
  `sudo cat /proc/<PMS-PID>/fdinfo/* | grep -c '^inotify wd:'`.
  Eine Section über dem Musikbaum verdoppelt den Watch-Bedarf; PMS
  watcht im Musikbaum nur recently-changed Dirs (15.12.: 721 von
  12.470), in Filme/Serien alles.

## Staging-Ordner & .plexignore

- Die Musik-Section steht auf `/mnt/music`; ohne `.plexignore` indiziert
  sie `_trash/`, `_incoming/` und `_backups/` mit (Befund 15.12.: ~22,4k
  Plex-Teile außerhalb der beets-DB; jeder Musik-Scan walkte sie mit).
  Seit Story 5.4 (15.12., Owner-Freigabe) schreibt
  `plex.ensure_plexignore()` die Datei: als Layout-Schritt in jedem
  Ingest und in `doctor --fix`, nur bei konfiguriertem `musik: plex:`.
  Muster `<ordner>/*` je konfiguriertem Systemordner im Root (abgeleitet
  aus `paths.trash_path()`/`incoming_path()` und `backup.backup_path()` —
  reine Abfragen ohne `makedirs`), nie für einen Ordner außerhalb des
  Roots und nie für den Root selbst. Idempotent, eigene Zeilen bleiben
  (byteweise, auch Encoding und Zeilenende); `musik doctor` meldet
  fehlende Muster. Jede Erweiterung vermerkt einen Ausstehenden
  Plex-Scan (die DB ändert sich nicht, der 5.6-Haken sähe es sonst
  nicht): der Lauf fragt ohne Warteschleife an, spätere Läufe holen es
  nach. Plex wendet die Datei erst beim nächsten Scan der Section an.
- Syntax: Datei liegt im Section-Root. Muster ohne `/` matchen den
  Namen überall, Muster mit `/` sind relativ zu diesem Ordner
  (`_trash/*` = der Inhalt, nicht der Ordner selbst); `#` Kommentar,
  `*` einziger Wildcard.

## Playlists / m3u

- `POST /playlists/upload` mit HTTP 500 heißt fast immer: eine
  m3u-Zeile matcht kein Library-Item — das Plex-Log nennt die Zeile
  („Could not find path: …"). Erst Log prüfen, dann blind retryen.
  Re-Upload desselben Pfads ERSETZT die Playlist (idempotent).
- PMS matcht m3u-Einträge NUR über den Dateipfad (EXTINF ist
  Kosmetik) — falsche Pfade warnen nicht; Upload-Erfolg gegen die
  Part-Datei-Pfade diffen. Die m3u-Datei selbst und ihre Zeilen dürfen
  Symlink- und Realpath-Schreibweise nicht mischen (sonst 500).
- m3u-Ziele veralten bei jeder Umbenennung/Verschiebung nach der
  Generierung — aus den gespeicherten item_ids gegen die aktuelle DB
  regenerieren; Einträge mit toten Pfaden (Staging-Rest-Rows!) vorher
  per `os.path.isfile` filtern.

## Server-Preferences

- Prefs leben in `Preferences.xml` (nicht in library.db). API:
  `GET /:/prefs`, `GET /:/prefs/get?id=…`, `PUT /:/prefs?<id>=<value>`
  (Query-String, wie der Web-Client) — antworten 404, wenn der Request
  nicht Web-Client-Header trägt (`Accept: application/xml`,
  `X-Plex-Product`); `musik._headers` allein genügt nicht.
  `/api/v2/server/preferences` existiert auf 1.43.6 nicht.
