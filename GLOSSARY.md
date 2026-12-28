# musik — Domänen-Glossar

Automatisierte Beschaffung, Organisation und Bereitstellung von Musik:
Beschaffungs-Engines laden in einen Staging-Bereich, der Ingest bewertet
und importiert, beets-DB ist die alleinige Wahrheit der Bibliothek.
Nordstern: qualitativ hochwertige Musik mit möglichst wenig
Nutzerinteraktion.

## Sprache

### Wahrheit & Bestand

**Bibliothek**:
Die echte, konsolidierte Musiksammlung, organisiert nach config.yaml.
_Avoid_: Medienordner, Plex-Ordner

**beets-DB**:
Die alleinige Wahrheit über Inhalt und Organisation der Bibliothek.
_Avoid_: Datenbank (zu allgemein)

**Quarantäne**:
Der Bereich (`_trash`), in den musik Dateien verschiebt, die aus der
Bibliothek oder dem Staging verdrängt wurden, mit einer Zeile je Datei im
Manifest. Kein Löschordner: Leeren geht nur über `musik trash --empty`
(mit Ingest-Lock, DB-Prüfung und Snapshot-Angabe).
_Avoid_: Papierkorb (allein, klingt nach beliebigem Leeren), Mülleimer,
Löschordner

### Beschaffung

**Beschaffungs-Engine**:
Ein externer Dienst, der Musik bis in den Staging-Bereich beschafft
(aktuell MusicGrabber, spotDL/SomeDL). Schreibt niemals die Bibliothek.
_Avoid_: Downloader

**Staging**:
Der Vorbereich (`_incoming`), in den Beschaffungs-Engines ausschließlich
schreiben; der einzige Weg hinein in die Bibliothek führt über den Ingest.
_Avoid_: Download-Ordner, Incoming (allein)

**Fetch**:
Ein durch einen Bot-Job ausgelöster Beschaffungslauf; erzeugt eine
Fetch-Unit-Menge im Staging.
_Avoid_: Download (als Substantiv für den Lauf)

### Ingest

**Ingest**:
Der Lauf, der Staging-Units bewertet, importiert (auto oder asis) oder in
die Review-Queue stellt; timer-getrieben und einzige Instanz, die die
Bibliothek schreibt.

**Timer-Lauf**:
Ein durch den periodischen Timer ausgelöster Ingest (im Unterschied zu
Bot- und manuell ausgelösten Läufen).

**Unit**:
Eine zusammenhängende Menge heruntergeladener Audiodateien, die der
Ingest als eine Einheit bewertet und importiert (typisch ein Album-Rip
als Ordner).
_Avoid_: Album (der musikalische Begriff), Ordner (der technische Behälter)

**Unit-Status**:
Einer von acht Zuständen einer Unit: `pending`, `auto`, `review`,
`unmatched`, `network`, `duplicate`, `ignored`, `error`.

**asis**:
Import einer Unit auf ihre eigenen vorhandenen Tags, ohne externen
Kandidatenvergleich.

**Auto-Annahme**:
Die Policy, Unit-Importe ohne Nutzerinteraktion zu akzeptieren, solange
kein Widerspruchssignal vorliegt.

**Contradiction-Signal**:
Ein Hinweis, dass die Top-Kandidaten der Identität der Unit widersprechen
(z. B. falscher Künstler); widersprüchliche Units werden policy-gemäß
as-is übernommen statt falsch auto-importiert.

**Review-Queue**:
Die Menge der Units, deren Import eine menschliche Entscheidung abwartet
(Unit-Status `review`).
_Avoid_: Review-Liste

### Bot & Playlists

**Bot-Job**:
Ein Eintrag in der Telegram-Bot-Warteschlange (state/bot-jobs.json):
Queued → Running → Done/Partial/Error/Unverified. Bei Album-Jobs
bezeichnet `done` die vollständig belegte Edition, `partial` einen
bestätigten Teilbestand und `error` null bestätigte Aufnahmen oder
einen Ausführungsfehler. `unverified` beendet den Job, wenn Referenz,
eindeutige Edition oder Ingest-Lock fehlen. Fetch-Jobs merken sich ihren
Staging-Ordner (`staging_dir`); nach einem Neustart werden sie
gebounct (resume) statt mit „Link erneut schicken" liegen gelassen.

**Job-Bounce**:
Die Boot-Reparatur, die einen vom Neustart getöteten Fetch-Job mit
erhaltener Staging-Mappe automatisch fortsetzt (ohne Re-Download) oder
nur den fehlenden Playlist-Upload nachholt.

**Playlist-State**:
Der Zustands-JSON eines Spotify/YouTube-Playlist-Downloads
(state/playlists/): Name, Query, Track-Zuordnungen (dest) und der
m3u-Pfad. Der m3u-Pfad bleibt über Umbenennungen stabil — Plex ersetzt
die Playlist beim Re-Upload per Dateipfad.

**Watchlist**:
Eine in MusicGrabber beobachtete Playlist; jeder Ingest-Lauf plant ihre
Plex-Playlist aus der MG-API (volle Track-Reihenfolge, unabhängig vom
Landeort der Dateien) und heilt fehlende Zuordnungen nach.
_Avoid_: Watchlist-Playlist (als eigener Begriff), Abo

**DB-Token**:
Der Zustandsfingerabdruck der beets-DB-Datei (mtime+size, ein String im
Playlist-State). Ob sich die beets-DB geändert hat, wird daran erkannt,
ohne sie zu laden; geladen wird nur der Snapshot (Item-Ids, Zeilen).
_Avoid_: Hash, Snapshot (das ist der geladene Ist-Zustand)

### Bereitstellung

**Plex-Section**:
Eine Bibliothek im Plex Media Server mit eigenem Wurzelordner. Keine
Section darf die Bibliothek umschließen (nicht-Musik-Section auf oder
über dem Bibliotheks-Root, Musik-Section oberhalb davon) — sonst walkt
ihr Scanner den ganzen Musikbaum; `musik doctor` meldet so eine Section.
_Avoid_: Plex-Bibliothek, Plex-Ordner

**Plan-Scan**:
Der zeitgesteuerte Scan je Plex-Section durch den PMS — in einem festen
Intervall (`ScheduledLibraryUpdateInterval`), unabhängig von Änderungen;
nicht zu verwechseln mit dem inotify-ausgelösten Scan nach einem
Schreibzugriff unterhalb des Section-Ordners. Kosten je Runde = Summe
der Section-Läufe.
_Avoid_: Hintergrund-Scan, Dauer-Scan (das war das Symptom, nicht der
Begriff)

**Ausstehender Plex-Scan**:
Ein fälliger Scan der Musik-Bibliothek, den ein musik-Lauf nicht
angefordert hat (Wiedergabe lief länger als `scan_defer_max` oder das
Warten wurde abgebrochen, Anfrage scheiterte, ein Befehl endete nach
einer DB-Änderung mit Fehler oder Abbruch, oder `.plexignore` wurde
ergänzt, ohne dass sich die DB ändert). Vermerkt in
`<state_dir>/plex-refresh-pending`; der nächste ändernde Befehl, Bot-Job
oder Ingest-Lauf holt ihn nach, ohne auf eine Wiedergabe-Lücke zu warten.
_Avoid_: Retry-Flag, Scan-Cache, Plex-Warteschlange

### Überwachung

**Import-Monitor**:
Die Weboberfläche (Tab in der MusicGrabber-UI), die Laufstatus,
Unit-Status, Review-Queue und Stau zeigt und Import-Aktionen auslöst.
_Avoid_: Statusseite, MG-Status
