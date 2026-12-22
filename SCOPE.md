# SCOPE — MusicBrainz-automated

*Version 0.1 — 2026-09-02 — draft for review*

## 1. Purpose

*Scope change 2026-12-21 (15.9). Replace the mixed tips playlist with
separate electronic and rock/metal selections. Keep at most one supported
listening pick per album or EP and avoid overlap. Continue acquiring full
releases. The handoff can include an explicit song recommendation from
the original issue without changing the order or identity of tips.*

*Scope change 2026-12-21 (15.3). The Pi ingest maintains one cumulative
Plexamp playlist for completed daily issues. Include confirmed recordings
from the existing library and later imports, newest issue first. Verify
Plex file paths and order, retry missing matches on later ingests and keep
the acquisition queue independent of playlist delivery.*

*Scope change 2026-12-21 (15.7). At 01:00 Monday in Europe/Berlin,
recheck only missing recordings from the previous calendar week through
the existing Pi worker. Keep one persistent attempt per recording per
week and protect confirmed, running and ambiguous orders. Update the
daily Telegram message only when a new delivery is confirmed.*

*Scope change 2026-12-21 (15.4). Resolve unknown-format recommendations
from confirmed Bandcamp album pages. Verify label credits, numbered tracks
and individual mixes before dispatch through the existing Pi worker.
Keep the submitted issue immutable and leave ambiguous releases pending.
Allow abbreviated original-mix tags only for existing library editions
with matching track position, count and duration.*

*Scope change 2026-12-20 (15.2). An opt-in Pi bot worker consumes confirmed
daily music tips through the existing queue, checks a beets snapshot,
requests verified missing recordings from MusicGrabber in staging and
sends a private Telegram summary. The regular ingest service owns imports.
The daily Plexamp playlist remains a separate story.*

*Scope change 2026-12-20 (15.1). Test automatic handoff of the music
section of the daily overview to a separate SQLite store on the Pi.
Keep undelivered issues on Windows and check repeated delivery. Only
recommendation metadata enters the dry run. Acquisition, Telegram and
Plexamp depend on successful verification and remain disabled here.*

Build a tool that automatically tags and reorganizes a large personal music library
(~1000+ albums) against **MusicBrainz**, with **Discogs** as fallback, and brings every
file into the folder layout, naming, and metadata format defined in `config.yaml` —
a clean, consistent base for a later Plexamp setup.

**The project ends at a correctly tagged, correctly laid-out library.**

## 2. Out of scope

- **Everything else Plexamp**: install, configuration, sonic analysis, uploads. Not this project. (The library folder remains a clean Plex source; see §4.9. In scope since 2026-09-21: uploading fetched-playlist m3u files as server-side playlists; see the scope changes below.)
- Acquiring music: ripping, downloading, converting.
- Audio transcoding/re-encoding, splitting cue sheets or one-file recordings into individual tracks.
- Contributing corrections back to MusicBrainz/Discogs.
- A GUI — this is a CLI tool.
- Deezer integration (stays commented out in config unless enabled later).
- General file management of non-audio files (.nfo, logs, images ≠ cover) beyond ignoring them.

*Scope change 2026-09-17: ReplayGain/loudness tagging moved into scope (§4.9) — it is
metadata, not audio processing, and both VLC and Plexamp consume the tags.*

*Scope change 2026-09-19 (remote-download pipeline): music acquisition is now in
scope in one specific form — `musik fetch` / `musik bot` turn Spotify/YouTube
links into downloaded `.m4a` files (pinned spotDL/SomeDL, no re-encoding of the
library) which then run through the normal tagging chain. Also in scope: one
narrow Plex integration — the bot triggers a library-section refresh via the
Plex HTTP API after each import (config `musik: plex:`). Still out of scope:
ripping, transcoding the existing library, and everything else Plexamp-side.*

*Scope change 2026-09-21 (Plex playlists): downloaded **playlist** links
(Spotify `…/playlist/…`, YouTube `…list=…`) additionally become a real
server-side Plex playlist — m3u from the download sidecar + final library
paths, uploaded via `POST /playlists/upload` (same endpoint python-plexapi
uses), so the playlist shows up in Plexamp with original name/order. Still
out of scope: creating or managing playlists inside Plex/Plexamp itself,
smart playlists, playlist export.*

*Scope change 2026-10-08 (acquisition diversification / MusicGrabber): the
acquisition stage gets a **second engine** alongside the pinned
spotDL/SomeDL chain — self-hosted MusicGrabber (GitLab, Unlicense; Docker on
the Pi; multi-arch image incl. arm64). Division of labor: MusicGrabber is the
acquisition engine (multi-source search incl. lossless sources, watched
playlists, MusicBrainz artist follow, track upgrades); musik/beets remains
the organization truth. **MusicGrabber writes exclusively into the staging
area `<library>/_incoming/musicgrabber`; beets/musik stays the only writer of
the real library** (DB-first unchanged; duplicate/quality authority stays
with beets). Also in scope: watch-based auto-acquisition (watched Spotify/
YouTube playlists in Append/Mirror mode, MB artist follow with from-date =
setup day, no retro downloads) and **lossless-first acquisition for new
downloads** (existing library untouched). Still out of scope: ripping,
transcoding the existing library, Soulseek/slskd (later, see §8), active
back-catalogue hoovering, lossless upgrades of existing stock beyond
report-only.*

*Scope change 2026-10-10 (Plex-Konsolidierung / eine Instanz): the music
pipeline moves from the dedicated Pi 5 to the household's central media
Pi (ArgonEON, OpenMediaVault, two 16-TB btrfs HDDs) that already serves
TV/film via Plex — ONE Plex instance for everything, music archive on
the OMV `Musik` share. Library paths stay `/mnt/music/…` via a symlink
to the share (beets DB, config, playlists and the MusicGrabber staging
mounts remain valid unchanged — no re-home needed). The pre-existing
legacy collection on that share (581 artist folders, 108 GB) will be
imported through musik/beets (user decision 2026-10-10 "Importieren"),
keeping DB-first intact; overlaps resolve via the quality tiers. The
Pi 5 instance is decommissioned (bot/timer stopped and disabled, MG
container removed; the box gets repurposed).*

*Scope change 2026-10-12 (deployment portability / one-shot installer):
the project gains a portable one-shot installer (modular `install.sh`
driver + `install.d/` modules) that provisions a complete musik host on
the Debian family: OS/arch detection (Debian, Raspberry Pi OS, Ubuntu),
data disks (btrfs/ext4, fstab by UUID, add-disk later), OpenMediaVault
OPTIONAL and Debian-only — on Ubuntu the installer builds the equivalent
no-OMV path (fstab mounts + Samba share with force user) instead of
forcing OMV (user decision 2026-10-12), Docker engine + Compose v2
(arch-aware), native Plex (apt repo, automatic trixie SHA1/sqv fallback
to the direct plex.tv .deb), the musik tool itself, and MusicGrabber via
the existing compose file (`/mnt/music` symlink convention keeps all
paths stable). Robustness is the core requirement: every module
idempotent, per-module failure isolation (mandatory modules stop the
run with a resume hint, optional ones are skipped), resume state in
/var/lib/musik-installer, destructive disk steps behind an identity
display + typed confirmation, `--dry-run`/`--answers`/`--non-interactive`
for rehearsal and VM testing. Explicitly out of scope: forcing OMV onto
Ubuntu, Plex as a container, deploying companion apps (Tandoor/Immich —
the module registry stays open for later stories), and data migration
between hosts (separate procedure, later story).*

*Scope change 2026-10-19 (Import-Monitor / EPIC 9): a narrow, read-mostly
web status surface is now in scope, reversing the §8 "any web UI"
exclusion for exactly this one case. The Import-Monitor is a tab inside
the existing MusicGrabber UI (overlay files on a pinned upstream image,
ADR-0001) showing ingest run state, unit statuses, the review queue, and
`_incoming` backlog; actions (review decisions, retry, asis, ingest
trigger) execute exclusively through the existing bot executor
(ADR-0002). The tool itself remains CLI-driven — the UI is an observation
and trigger surface and never writes the library itself. LAN-only, no
login, same operating posture as MusicGrabber. Motivation: review units
sat unnoticed for days (ToDo 4.5); visibility serves the North Star's
"as little user interaction as possible". Still out of scope: any general
web UI for configuration or library browsing, and remote (non-LAN)
access.*

*Scope change 2026-10-21 (asis tag repair from folder identity): units
that fail the asis completeness gate because of DEFECTIVE tags — empty
tag blocks on vinyl rips, per-LP/CD album-tag variants („…(LP1)/(LP2)“,
„…CD1/CD2“), junk artist tags (the ripper wrote the wrong band into
every file, proven cases: The Coral ← Coldplay, Willie Nelson ← Tom
Waits) — are repaired automatically from the folder name's identity and
imported as-is through the normal asis paths (ingest fallback, monitor
tap, bot `/asis`), with no user decision needed. Identity rules:
album/artist from the folder name (ripper conventions: bullet marker,
numeric prefixes, bracket suffixes); ≥2 distinct genuine per-file
artists that do NOT corroborate the folder artist → Various Artists with
the per-file artists kept (tribute/sampler case); missing titles/track
numbers derived from file names; year from tags else folder; discs from
CD/LP suffixes. Singletons and fetch-staging stay excluded (per-track
authority). Config gate `musik: asis_folder_repair` (default on);
dry-runs write nothing. Rationale: unmatchable rip material (GREATEST-HITS
vinyl, tributes) sat in review forever and the monitor tap fell back to
review every time — a dead-end interaction with no information gain; the
folder name is the ripper's authoritative metadata. Trade-off accepted by
the owner 2026-10-21: a wrongly named folder now imports wrongly instead
of parking in review.*

## 3. Binding decisions from config.yaml

- Per-machine paths (library root, trash dir, token file) are generated by the
  `musik setup` wizard into a local `config.yaml` — no machine-specific config
  is committed to the repository.
- Import **moves** files (no copy) and **writes tags** into the files.
- Layout templates:
  - Albums: `$albumartist\$original_year - $album%aunique{}\%if{$multidisc,$disc-}$track $title`
  - Singles: `Singles\$artist\$year - $title%aunique{}`
  - Compilations: `Compilations\$original_year - $album%aunique{}\%if{$multidisc,$disc-}$track $title`
- Genres: lastgenre (album-level, 3 genres, canonical, specific preferred) with Discogs style appended.
- Art: `cover.*`, sources filesystem → coverart → itunes → amazon → albumart.
- Discogs credentials are sourced from a local `discogs_token.json` — never hardcoded or committed.
- `musik.trash_dir`: displaced files go to `<library>\_trash\<reason>\` with a `manifest.csv` for audit and restore. Nothing is ever deleted outright.

## 4. In scope

### 4.1 Deliverable & environment

- A Python CLI tool (working name **`musik`**, per the config's `musik:` section) living in this project dir. It orchestrates beets non-interactively: pre-scan, import, review-queue handling, retries, reports. Sketch of commands: `scan`, `import [--dry-run]`, `apply` (review decisions), `retry` (unmatched), `asis` (explicit as-is filing of tag-complete units), `report`, `dedupe`.
- Environment setup is automated by the Windows installer (`install.bat`):
  Python 3.10+, a venv, beets 2.13+ and its plugins (musicbrainz, discogs,
  lastgenre, chroma, fromfilename, duplicates, fetchart, inline), the
  chromaprint `fpcalc` binary, and the per-machine `config.yaml` via the
  setup wizard.
- A first-run safety gate: the first pass over the real library is preceded by a dry-run report (classification + match preview, no files touched) and a backup/snapshot recommendation. Implemented as **`musik snapshot`** (2026-09-17): rotating ZIPs of the beets DB (consistent copy via sqlite3 backup API), config, run state and tokens into `<library>\_backups\` (config `musik: backup_dir:` / `backup_keep:`).

### 4.2 Input material the tool must handle

| Material | Handling |
|---|---|
| Albums, EPs, singles, best-ofs | Normal grouped import |
| Multi-disc albums | Per-config `disc-` prefix layout |
| Various-artist compilations | `Compilations\` template, `va` detection |
| "Top N" containers: one folder holding ~100 different artists' albums | Pre-scan splits it into per-album import units — never imported as one giant release |
| Vinyl rips (track-per-side, A/B in titles, long tracks) | Tolerant matching; MB/Discogs side-based releases |
| One-file live recordings (single long file) | Tagged as best-guess singleton; no cue splitting |
| Playlists (m3u/m3u8, assorted-track folders) | Read entries; each referenced audio file imported as a singleton under `Singles\`; the playlist file itself is untouched |
| Non-audio files | Ignored, left in place, noted in the report |

### 4.3 Identification & auto-accept policy (forgiving, not blind)

- Primary source: MusicBrainz via beets, metadata plus **chroma acoustic fingerprinting**.
- Fallback: Discogs (token from `discogs_token.json`).
- **Priority chain**, first tier that accepts wins:
  1. *MB strict* — names and durations agree directly;
  2. *MB enhanced* — the same release behind minor noise: small spelling deviations, credit-formatting differences (`5MIINUST` vs `5MIINUST, nublu`), reissue/remaster years, subtitle variants, 1–3 track-count deviations (unmapped local files archived to `_trash\unmapped-track\` with a manifest), duration drift up to 10 s, vinyl side numbering;
  3. *own metadata* — only when the sources genuinely don't know the release (no candidates, or best candidate unrelated beyond distance 0.35; never after a network failure), the tags are complete and consistent, and the folder-name parse agrees with the tags. Units import on their own tags, status `asis`, re-taggable when MusicBrainz catches up;
  4. *review* — contradictory tags/folder, middle-band candidates (0.25–0.35), untagged files.
- A folder-name year only vetoes a candidate that looks like a *different recording* (live/broadcast/demo-style tokens) or drops part of the album title.
- **Not blind**: rate-limited or failed lookups never count as "no match"; wrong-artist/wrong-album candidates in the ambiguous band go to review.

### 4.4 Rate limiting & reliability rules

- Respect MusicBrainz (1 req/s), Discogs authenticated limits, AcoustID, and last.fm quotas: throttle, back off, retry on 429/timeouts.
- Distinguish **"no match found"** from **"request failed"**.
- A rate-limited or failed lookup **never** results in an as-is import. Affected items are queued for retry within the same run.
- Long runs are resumable (progress state + beets import log); a crash does not restart from zero. Batching is sized to survive network errors.

### 4.5 Review flow (CSV + apply, interactive review, own-tags fallback)

- Everything below auto-accept confidence lands in a generated `review.csv` (best-guess candidates, scores, reasons) — no interactive popups during the run.
- The user edits the CSV at their leisure; a follow-up command applies the decisions in batch (accept candidate / apply override / leave unmatched). Since the Import-Monitor (2026-10-20) the same decisions apply per row over the LAN HTTP API.
- **`musik review` (interactive, on demand)**: after a run, walk the queue per unit with beets-style choices — accept candidate 1/2/3, override search, apply a MusicBrainz/Discogs ID directly, import as-is, skip, ignore forever, abort the rest.
- **`musik asis` (own-tags import)**: for review/unmatched units whose files already carry complete, consistent artist/album/title tags (typical for scene rips), this command files them using their own tags. Originally explicit opt-in only; since the Import-Monitor (2026-10-20, Story 9.6) the ingest runs it as the AUTOMATIC fallback after the autotag pass — gated on tags_complete + folder corroboration + the VA redundancy/survivor guards (Stories 10.5/10.6), with folder-identity repair (Story 9.9) in front. Duplicates still resolve by quality, art and genres are still fetched, units are marked `asis` in the state. (Absatz 2026-11-16 an die gelebte Realität angeglichen — der Audit-Drift aus ToDo 6.5.)
- **Drag & drop entry** (`import-here.bat`): scan → import → interactive review → report for any folder dropped onto it.

### 4.6 Unmatched files

- *Scope change 2026-12-18 (4.7).* Automatic retries only revisit network
  failures from the initial selection. An explicit `retry` starts a fresh
  selection. For as-is imports, derive a missing original year on the
  incoming items before insertion. No library-wide year repair or move follows.
- Audio files that cannot be confidently identified after all attempts **stay in place, untouched**, and are recorded in `unidentified.csv` with reasons — ready for a later `retry` pass (e.g. after metadata improves or files are renamed).

### 4.7 Duplicates & displaced files

- Detect duplicates; keep the better-quality copy; move the loser to `_trash\<reason>\` (e.g. `better-bitrate`) with a `manifest.csv` entry, per the `musik:` config section.

### 4.8 Reporting & source-folder lifecycle

- Import report with counts and per-item logs: identified/auto-accepted / review-queued / unmatched / non-audio. Every imported unit carries a **track-by-track protocol** (`direct` MusicBrainz match vs `enhanced`-acceptance vs `unmapped` archived) and an album summary line.
- **`musik cleanup`**: after import, packaging junk (.nfo/.sfv/.m3u/…) of albums whose audio has moved is archived to `_trash\source-cleanup\`; emptied folders are removed; a dropped source root is deleted only once nothing at all remains inside it. Folders whose units still wait in review keep their audio and are never touched.
- **Session summary**: a drag & drop action marks its start; at the end `musik summary` totals everything that action decided, broken down by release kind (album/EP/single/compilation/mix) and decision type (direct / enhanced / own-tags / undecided / deferred / duplicate / failed), written to `reports/session-report.md`.
- Final verification pass: tree matches the config.yaml templates, cover art and genres present, every item from `unsorted` accounted for.

### 4.9 Library care & growth (added 2026-09-17)

All commands are report-only by default; anything that writes is gated behind
`--fix` / `--apply` / an explicit command.

- **`musik snapshot`** — rotating backups (see §4.1).
- **`musik doctor`** — library health check: dead DB rows, orphan audio files vs
  still-unimported files in `unsorted\`, FLAC bitrot via decode test (`bin\flac.exe`;
  non-FLAC via `fpcalc`, fingerprint-holding items trusted between changes),
  missing art/genre counts, paths >240 chars. `--fix` removes dead rows and
  backfills art/genre; `--quick` uses an mtime/size pass-cache; `--limit N` spot-checks.
- **`musik stats`** — collection totals, formats, decades, top artists, monthly
  additions, genre spread → `reports/library-stats.md`.
- **`musik similar`** — artists you don't have yet, derived from the ListenBrainz
  similarity dataset over the library's MusicBrainz artist IDs (per-artist cache in
  state.json; `--refresh` re-queries) → `reports/similar-artists.md`.
- **`musik releases`** — new official album/EP release groups of library artists
  since the last run (MusicBrainz browse, 1 req/s) → `reports/new-releases.md`.
- **`musik retag`** — re-checks as-is albums against the sources; v1 is
  report-only (`reports/retag-report.md`). The apply step stays in §8.
- **Track-level duplicates** — `musik dedupe --fingerprint` groups items by
  AcoustID/fingerprint prefix (same recording under different metadata);
  report-only until `--apply`. `dedupe --dry-run` still covers album-level.
- **Loudness** — `replaygain` plugin (ffmpeg backend, bundled `bin\ffmpeg.exe`)
  tags RG track/album gain at import and via one-off backfill; VLC and Plexamp
  consume the tags.
- **Embedded art** — `embedart` writes the fetched `cover.*` into the files
  (phones/car/players that ignore folder art); one-off backfill done 2026-09-17.

## 5. Acceptance criteria

1. After a run, every audio file is in exactly one state — tagged+moved, review-queued, or unmatched-listed. No silent skips.
2. Confident matches (e.g. a 1 s duration drift on one track) import with **zero interaction**.
3. Deliberately wrong album/track names are caught and queued for review, not accepted.
4. Rate limiting never causes untagged files to be accepted as-is; interrupted runs resume without redoing finished work.
5. The resulting tree matches the config.yaml path templates; cover art and ≤3 canonical genres present.
6. Duplicate losers sit in `_trash` with a manifest; nothing is deleted.

## 6. Target material

The owner's library mixes a large "1001 Albums You Must Hear Before You Die"
multi-artist container, 0-day scene WEB releases (brand-new, often absent from
MusicBrainz/Discogs), radio DJ mixes, and assorted album rips — the stress
test for §4.2. The tool must work for any mix of material, not just these.

## 7. Setup & environment

- `musik setup` generates `config.yaml` per machine (library root, Discogs
  token, tuned match/import settings) — personal config and tokens stay local.
- The Windows installer (`install.bat` → `install.ps1`) provisions Python, a
  venv, dependencies, and the chromaprint `fpcalc` binary.
- fetchart min/max-width constraints require ImageMagick and are therefore
  omitted from the generated config.

## 8. Future (explicitly not now)

Plexamp project · Deezer plugin · scheduled re-scans · `retag --apply` (re-file as-is albums that gained a strong MusicBrainz match — needs a careful move-out/re-import/row-swap flow) · `musik similar` via a user-provided last.fm key as alternative data source · any web UI (→ Scope-Change 2026-10-19: der schlanke Import-Monitor ist
jetzt in Scope, siehe §2) · Soulseek via slskd as further MusicGrabber source · active (applying, not report-only) lossless upgrades of existing stock
(→ Scope-Change 2026-11-18: Upgrade-Batches mit expliziter Nutzer-
Entscheidung im Import-Monitor sind jetzt in Scope, Story 3.3 — der
§8-Ausschluss gilt nur noch für VOLLautomatische Bestands-Upgrades
ohne Nutzerentscheid).

*Scope change 2026-11-18 (Track-Upgrades lossy → besser, Story 3.3):
der §8-Ausschluss „active lossless upgrades of existing stock" wird
eingeschränkt: Upgrade-Batches sind in Scope, wenn JEDE Beschaffung
durch eine explizite Nutzer-Entscheidung getriggert wird (Batch-Button
im Import-Monitor, Stapel à ≤ `batch_size` Tracks, Default 109; je
Track „behalten" möglich). Der Scan selbst bleibt report-first
(`musik upgrades`, `reports/upgrade-report.md`, state/upgrades.json) und
schreibt nie die Bibliothek. Die Ersetzung läuft vollständig über die
bewährte Maschinerie ohne neue Schreib-Pfade: MusicGrabber-Suche
(lossless-first, Cover-Guard) → Download ins Staging → EIN Ingest-Lauf
unter dem ingest.lock → 2.3/2.8-Dupe-Qualitätsvergleich (bessere Kopie
gewinnt, Verlierer automatisch nach `_trash`, schlechtere Neukopien
können die Bibliothek also nicht verschlechtern) → Plex-Refresh. Keine
Quelle / nicht besser / fehlgeschlagen = dokumentiertes Ergebnis
(no-source-Status im Batch, kein Stillstand). VOLLautomatische
Bestands-Upgrades ohne je Batch-Entscheidung bleiben §8. Konfig:
`musik: upgrades: {threshold_kbps: 200, batch_size: 109,
ingest_patience: 7200}`.*

*Scope-Change-Nachtrag 2026-11-20 (Batch-Executor-Härtung nach dem
ersten Echtlauf, Befund b001 18.11.): der Batch läuft GESAMT unter dem
ingest.lock (der 15-min-Timer darf Staging-Downloads nicht zwischendurch
als Ein-Track-Alben über die MB-Albensuche importieren — dabei rutschten
Karaoke-/Tribute-Treffer als „besser" durch). Je Download gilt ein
Identitäts-Gate (Dauer ±5 s + fpcalc/pyacoustid-Fingerprint gegen die
alte Datei; Verwerfen als `upgrade-namesake`), Tags werden aus dem
Bestands-Row gestempelt, Import erfolgt pro Datei als Singleton über
asis (dort zieht das 2.3/2.8-Dupe-Gate). Reststände im Staging =
Batch-Status `partial` statt verfälschtem „behalten". Der erste
Echtlauf b001 (109 Tracks, vor der Härtung) endete mit 0 echten
Ersetzungen: 19 korrekt als schlechter verworfen, 62 im Staging
geparkt (MG schrieb `Unknown`-Artist), 22 Namensvetter-Kopien neben den
Originalen importiert (nach ID-Tabelle zurückgerollt), 6 echt behalten.*

*Scope change 2026-10-21 (VA-Kompilations-Guard + Survivor-Import,
Stories 10.5/10.6): Album-Units mit VA-Identität (kein Albumartist,
mehrere Track-Artists), die keinen MusicBrainz-Kandidaten passieren,
werden gegen die live-Bibliothek geprüft (normalisiertes
Artist+Title-Set): ≥ `va_redundant_threshold` (60 %, mind. 5 getaggte
Dateien) → Unit `ignored`, Audio geht mit Manifest ins `_trash` (Kind
`va-redundant`) — automatische Ablehnung echter Redundanz statt
Review-Interaktion (Beschluss des Owners 2026-10-21 nach dem
windows-„Essential Albums"-Stau; Einmal-Durchläufe bewusst abgelehnt,
weil weitere Kompilations-Drops erwartet werden). Überlebende
Kompilationen (Datenbefund: 26/27 windows-Units haben 0 %
Bibliotheks-Überlappung — sie sind neue Musik, kein Müll) importieren
ohne Review als sauberes Various-Artists-Album: Track-Tags bleiben
autoritativ (nachgewiesen korrekt, wo der Dateiname den Fehler hat),
fehlende Artist/Title-Tags werden aus dem Dateinamen gefüllt
(`NN. Teil A - Teil B`, Orientierung per Mehrheitsvote gegen die Tags),
albumartist=Various Artists. Nur wenn eine Datei weder Tags noch
parsebaren Dateinamen hat, bleibt das Unit im Review. Guard feuert nie
in Dry-Runs oder nach Netzwerkfehlern; erzwungene Review-Entscheidungen
gewinnen immer. Akzeptiertes Restrisiko: Cross-Album-Dubletten unterhalb
der Schwelle werden nicht erkannt (bekannte beets-Grenze,
Fingerprint-Dedupe bleibt Werkzeug der Wahl).*

*Scope change 2026-12-15 (EPIC 14.7 — Plex-Section-Audit): `musik
doctor` prüft report-only, ob eine Plex-Bibliotheks-Section die
Musikbibliothek umschließt (nicht-Musik-Section auf oder über dem
Bibliotheks-Root; Musik-Section oberhalb davon). Eine solche Section
lässt den Plex-Scanner den ganzen Musikbaum walken — Befund 15.12.:
~80 % eines CPU-Kerns Dauerlast und 10 MB Log/min. Das Tool liest nur
`/library/sections`; die Korrektur bleibt manuell beim Owner (Plex
Web), das Tool schreibt nie in die Plex-Konfiguration.*

*Scope change 2026-12-15 (EPIC 14.8 — Plex-Section „Filme" begrenzt):
mit ausdrücklicher Owner-Freigabe hat der Agent die Plex-Bibliothek
„Filme" per API vom Datenträger-Root auf `…/Filme` umgestellt — ein
Eingriff außerhalb der Musikbibliothek (Film-Bestand des Nutzers),
genehmigt, weil die fehlverortete Section den Musikbaum bei jedem
musik-Schreibzugriff scannen ließ (~80 % eines CPU-Kerns). Bei der
Umstellung kam zutage, dass sie zudem das inotify-Watch-Budget des
Servers erschöpfte. Ergebnis: Filmbestand mit unveränderten IDs, 241
Junk-Einträge aus der Plex-Bibliothek entfernt (Dateien unberührt)
— Zahlen s. ToDo 14.8. Einzelfall mit Freigabe, keine Regel: `musik`
schreibt weiterhin nie in die Plex-Konfiguration (14.7).*

## 2026-12-22 – YouTube-Playlists aus dem Bestand

Der Bot darf fehlende Downloads über exakte Künstler- und Titeltreffer
in beets ergänzen. Auch bei null Downloads kann so eine Playlist entstehen.
Der Downloadstatus bleibt vom Erfolg der Playlist getrennt.

## 2026-12-22 – Quellaufnahme bei YouTube-Playlists (2.19)

Neue YouTube-Playlist-Aufträge laden die verlinkte Aufnahme direkt über
yt-dlp in den Eingang. Die Quell-ID bleibt in der M4A-Datei erhalten.
Katalogtreffer dürfen die Version nicht ändern. Bei fehlendem Download
bleibt die Bestandsergänzung möglich, wenn Künstler und Titel einschließlich
Versionszusatz stimmen, die Dauer höchstens drei Sekunden abweicht und
keine widersprechende Quell-ID vorliegt. beets verwaltet die Bibliothek.
