---
name: musik-beets-fallstricke
description: "beets-2.13/2.14-Fallstricke des musik-Projekts (MusicBrainz-automated). Nutze dieses Skill beim Schreiben oder Ändern von Code, der die beets-API, die Library-DB, Queries, Import-/Dedupe-/Upgrade-Pfade oder Tagging berührt — und beim Debuggen von Import- oder DB-Anomalien. Kern: Library nur über musik.paths-Bootstrap öffnen, autotag nur über tag_album_compat, Fingerprints nie per Präfix gruppieren."
---

# musik — beets-Fallstricke (2.13/2.14)

Verifizierte Fakten gegen beets 2.13.1 (Windows) und 2.14.1 (Pi/CI) — nach
einem beets-Upgrade gezielt re-prüfen. autotag-Aufrufe laufen AUSSCHLIESSLICH
über `musik/beetscompat.py: tag_album_compat` (beets 2.14 bricht `tag_album`
zweifach: Item-Liste → `Source.from_items(items)`, Rückgabe 3-Tupel →
nacktes Proposal).

## Bibliothekszugriff

- Jeder DB-/beets-Zugriff über `import musik.paths` (setzt BEETSDIR) +
  `engine.open_library()`. Der User-`beet` auf dem Pi zielt auf
  `~/.config/beets` = ANDERE (nahezu leere) DB — `beet ls` → 0 Zeilen
  ist die Symptomfolge, kein Datenverlust.
- Bare `Library(db_path)` joined relative Item-Pfade mit beets'-DEFAULT
  `~/Music`, nicht mit config `directory:` — immer mit directory-Arg
  bauen. Item-Pfade stehen RELATIV in der DB und sind BYTES
  (`x.path.decode()` vor jeder Extension-/String-Auswertung).
- `lib.items()`/`lib.albums()` geben `Results` zurück: iterierbar, aber
  KEIN Iterator (`next(results)` → TypeError); `next(iter(r), dflt)`
  verwenden. Ein stilles except drumherum versteckt den Bug komplett.
- `lib.remove()` existiert nicht (2.14) — `item.remove(with_album=False)`
  / `album.remove(with_items=False)`. Ghost-Album-Rows (0 Items) nach
  Dedupe-Removes brauchen einen expliziten `album.remove()`-Sweep.
- `Item.bitrate` = BITS/s (`//1000` = kbps); `Item.added` = epoch-float
  (Batch-Abrechnung über `added >= <batch-start>`).
- confuse: `del config["a"]["b"]` wirft AttributeError (nested View hat
  kein `__delitem__`) — „Key abwesend" stattdessen mit leerer Liste
  setzen (identischer Produktionspfad; `del <python-var>` löscht nur den
  Namen, nie den Config-Eintrag).

## Fingerprints & Dedupe

- Fingerprints NIE per Präfix gruppieren (`fp[:24]` ergibt falsche
  Gruppen — fast 8 gute Tracks zerstört) — voller FP, Key = MD5 des
  fp-Strings. fpcalc ist deterministisch pro DEKODEM Audio: MP3 und
  FLAC desselben Masters → identischer FP; identischer voller FP =
  Beweis für identisches Audio.
- `duration+bitrate`-Gleichheit ist KEINE Identität (3 falsche Zwillinge
  @320 kbps trafen andere Songs); `acoustid_id` nur als Fallback mit
  Dauer-Bucket (oft hat nur ein Zwilling die id). FP-identische Paare
  mit 2–8 s Dauer-Spread = Trim-Differenz desselben Transfers.
- FP-Dedupe braucht BEIDE Paar-Mitglieder mit FP — frische Imports
  tragen keinen bis zum Backfill (`beetsplug.chroma.fingerprint_item`
  nutzt exakt den Import-Pfad, ~1 File/s auf dem Pi). Cross-Album-
  Dubletten erkennt beets selbst NICHT (Album-Vergleich nur bei gleichem
  albumartist+album) — nach Massen-Imports den fp-Census fahren.
- Album-`dedupe` im Default-Modus APPLYT direkt (nur `--fingerprint` ist
  report-only). Winner = Qualitätstier; Meta-Tie-Break gegen
  `[unknown]`-Junk-Kopien einbauen, sonst schlägt Junk das saubere
  Original. Gruppierung case-insensitive (`.lower()`); Fuller-Editionen
  vor Kollision schützen durch eigenes Album-Tag („(Expanded Edition)").
- Removes nie über Lazy-Iteratoren (`for x in lib.items(): x.remove()`)
  und nie mehrfach aus veralteten Pool-Snapshots — paarweise gruppieren,
  je Entfernung `lib.get_item(id)` frisch holen (None = schon weg →
  skip). Sonst sterben die besten Kopien (live: 121 statt 28 Removes).

## Import / asis

- asis-Duplikatvergleich schützt den BESTEHENDEN Satz: ein Neu-Import in
  besserer Qualität kann komplett im `_trash/duplicate` landen; gegen
  gleichnamiges Album wird nur die Überlappung verworfen. Die Outcome-
  Zeile sagt weiterhin `asis=1` — Wahrheit steht in _trash + Item-
  Zählern je Album, nie im Outcome-Count.
- Der „apply-asis"-Zweig von `MusikSession.choose_item` läuft OHNE
  `_singleton_dupe` (Qualitätsvergleich) — ein asis-Upgrade erzeugt eine
  stille Zweit-Row (17 Paare live bei KK 128k→256k).
- `tags_complete` failt an: WAV/Nicht-Audio im Unit-Ordner (WAV nach
  _trash, dann importiert asis die Rest-Files sauber) und an je-CD-
  Album-Tag-Varianten bei Multi-Disc (Fix: Album vereinheitlichen +
  discnumber 1/2 + Jahr aus Ordner — danach asis als EIN Multi-Disc-
  Album). asis-Imports haben kein MB-Jahr → `$original_year` rendert
  `0000 -` (Template-Swap auf `$year` + Backfill nötig).
- Single-Artist-Ordner aus vielen Ein-Track-Releases importieren als EIN
  Album mit einer Row pro Single (`should_split` braucht ≥3 distinct
  artists) — vor Migration in Singletons splatten, nicht hinterher
  reparieren.
- MB/Discogs kennen 0-day-Scene-WEB-Releases nicht; die Kandidaten dazu
  sind falsche Artist-Alben mit gleichem Titel — nie per Titel-Match
  auto-akzeptieren. Die Contradiction-Regel greift nicht, wenn die
  Distanz-Schwelle zuerst zuschlägt (Review gewinnt).

## Tags / Mutagen / Queries

- mutagen parst nach ENDUNG, nicht Inhalt (WAV-Bytes als .flac →
  FLACNoHeaderError; musiks `readable_file()`-Gate nutzt das → korrupte
  Files nach `_trash/corrupt`, sonst erstickt die Task daran). EasyID3-Key heißt
  `discnumber` (nicht `disc`); minimal-MP3-Fixtures brauchen erst
  `ID3().save(path)`, bevor EasyID3 schreiben kann.
- beets-CLI-Query-Werte sind UNQUOTED argv-Elemente
  (`albumartist:The Weeknd`); Quotes werden Teil des Werts und treffen
  nichts. `beet ls` OHNE `-a` listet Items, nicht Alben (30 Zeilen ≠
  30 Alben; Dup-Checks mit `-a` oder Item-Zählern je Album).
- MB-Lucene: die Artist-Name-Clause ist nur BOOST, kein Filter —
  `arid:<mbid>` ist der harte Filter (MBIDs aus `mb_artistid` können
  ';'-joined oder Beatport-Ziffern sein: validieren/splitten).
  `AND status:official` in den Query (Bootlegs raus);
  Transliterationen nicht gefoldet (bei 0 Treffern ae→ä
  De-Transliteration retryen). Scores bei Big-Catalog-Artists sind
  ~100-Gleichstände → eigenes Ranking (Reissue-Gewicht, Jahr ASC =
  Original zuerst). Release-Jahre via EINEM gebatchten
  `ws/2/release-group?query=rgid:a OR rgid:b`-Lookup nachziehen.
- Neue argparse-Flags gegen bestehende `add_argument`-Aufrufe desselben
  Subcommands prüfen (Konflikt knallt erst, wenn der Subcommand läuft).

## Plugins

- beets verschluckt Plugin-Exceptions (nur Log „Error in '…'" —
  rate-limitiertes MB sieht aus wie „kein Match"); musiks
  `NetworkErrorRecorder` hängt einen Log-Handler rein. beatport4 fängt
  eigene API-Fehler als WARNING (→ `network`, retryable — nicht
  `unmatched`); bei Auth-Fehler fällt es auf den INTERAKTIVEN
  Token-Prompt zurück (EOFError-Crash unattended) → preflight +
  Token-Refresh über `musik/beatport.py`. Expired-Token-Signatur:
  „HTTP 403 …/auth/login/" mit Platzhalter-Credentials.
- `beet lastgenre -f` WIPES Genres, wenn last.fm die Release-Seite nicht
  hat — Backfill nur ohne `-f` (Query `genre:` füllt nur leere).
  2.13/2.14: Spalte `genres` (NUL-separierte Liste); `Item.genre`/
  `Album.genre` existieren NICHT. lastgenre braucht pylast — fehlt es,
  lädt das Plugin still nie (beets loggt und macht weiter).
- replaygain-ffmpeg-Backend hardcodet `ffmpeg` (PATH) — bootstrap()
  prepended `bin\`; beets subprocesses ohne bootstrap laufen ohne RG
  und verschweigen es.

## Pfade

- Pfad-Templates brauchen den PLATTFORM-Separator: `\` im Template wird
  auf Linux als Zeichen ersetzt → flache Dateien im Bibliotheks-Root.
  Re-Home nach Template-Wechsel: `item.move(with_album=False)` je Item
  (rechnet das Ziel aus dem AKTUELLEN Template; `Item.destination()`
  nimmt kein `fragment`-kwarg) + `album.move_art()`, m3us neu
  generieren + re-uploaden.
- Sources >260 Zeichen bewegt beets STUMM NICHT; Long Paths laufen über
  beets' `util.syspath` (`\\?\`-Prefix) — plain open()/mutagen failt,
  musiks `scan.openable()` an jeder neuen Direkt-Zugriffstelle
  nachziehen.
- beets wandert folder cover.jpg beim Import mit ins Ziel.

## Tests & Skripte

- Standalone-Smokes brauchen `sys.stdout.reconfigure(encoding="utf-8",
  errors="replace")` und laufen OHNE `python -I` (isolated mode ignoriert
  PYTHONUTF8/PYTHONIOENCODING → Emoji vs. cp1252 crasht). run_smokes.py
  setzt das Env; direkte Ausführung → selbst reconfiguren.
- Monkeypatch: funktionslokale Imports binden an die
  QUELLmodul-Namespace (`musik.musicgrabber.x` patchen, nicht
  `musik.ingest.x`); `from .x import y` bindet bei Importzeit → das
  konsumierende Modul zusätzlich patchen.
- `time.monotonic()` = Uptime — Rate-Limiter müssen „last sent" als
  EXPIRED initialisieren (z. B. -60.0), sonst schweigt die erste
  Emission auf frisch gebooteten Maschinen. JSON-Roundtrips brechen
  Objekt-Identität — Entscheidungen nach save/load per id aus der
  Kandidaten-Liste re-auflösen. Batch-/Plan-IDs aus int()-gekürzten
  Timestamps kollidieren innerhalb derselben Sekunde (fortlaufende
  Nummer über ALLE kept batches).
- Smoke grün auf Box A, rot auf Box B → prüfen, ob die echte config.yaml
  Daten liefert, die der Test als abwesend annahm (Pi/Windows/CI haben
  unterschiedliche configs) — vor der Regressionssuche.
