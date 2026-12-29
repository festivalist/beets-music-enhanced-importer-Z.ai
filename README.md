# musik — automated MusicBrainz tagging for large music libraries

`musik` turns a large, messy music collection into a cleanly tagged, consistently
organized library: every album is identified against **MusicBrainz** (with
**Discogs** as fallback), renamed, moved into a predictable folder layout, and
enriched with cover art and genres. It runs unattended — no per-album clicking —
while staying deliberately *not blind*: anything it cannot confidently identify
is queued for a quick batch review instead of being silently mis-tagged.

Built on [beets](https://beets.io) with a custom decision layer; the result is a
clean base for any player (Plexamp/Jellyfin/foobar …).

## Why musik

Real-world music folders contain albums, EPs, compilations, vinyl rips, one-file
live recordings, playlists, and "Top 100" containers holding a hundred different
artists. And when you have 1,000+ albums, *one prompt per album is not a
workflow*. So musik:

- **auto-accepts minor things** — reissue/remaster years, subtitle variants
  ("Djam Leelii: The Adventurers"), artist-credit formatting differences
  (`5MIINUST` vs `5MIINUST, nublu`), small spelling deviations, 1-second
  duration drift, a bonus file more or less than the release tracklist;
- **never accepts wrong things** — wrong artist/album candidates and releases
  the sources don't know yet (brand-new scene/0-day rips) go to a review queue;
- **never lets rate limiting corrupt results** — a failed lookup is recorded
  and retried, never silently imported untagged;
- **deletes nothing** — duplicate losers and unmapped leftover files are
  archived to a trash folder with a manifest for audit/restore.

## Requirements

- Windows 10/11 (installer is Windows-first; the tool itself is plain Python)
- Python 3.10 or newer (the installer sets this up if missing)
- MusicBrainz is free; a Discogs **personal access token** is optional but
  recommended (get one: https://www.discogs.com/settings/developers → *Generate
  new token*, scope `database`)

Windows accepts local drive paths and UNC shares such as
`\\server\Music`. For paths longer than 240 UTF-16 code units, musik
uses the extended Windows path format provided by beets. Enter the
ordinary path in your configuration.

## Install (one click)

1. Download/clone this repo and extract it anywhere (e.g. `C:\Tools\musik`).
2. Double-click **`install.bat`**.
3. Day-to-day: drag a folder of new music onto **`import-here.bat`**.

The installer: finds or installs Python, creates a local `.venv`, installs
beets and dependencies, downloads the `fpcalc` acoustic fingerprinter
(chromaprint), starts the **setup wizard** — which asks for your music
library root and (optionally) your Discogs token, then writes `config.yaml`
for *your* machine — and finishes with a **self test** (spotdl/somedl/
ffmpeg/fpcalc). Your config and token stay local; nothing personal is
committed or sent anywhere. To skip the library-root prompt (scripted
installs), pass it through: `powershell -ExecutionPolicy Bypass -File
install.ps1 -Library "C:\path\to\music"` — same as `install.sh --library`
on Linux.

Manual alternative:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
:: download fpcalc (chromaprint) manually into bin\fpcalc.exe, then:
.venv\Scripts\python musik.py setup
```

**Linux / Raspberry Pi / Ubuntu server:** `bash install.sh` is a modular
one-shot installer (EPIC 8, 2026-10-12) — OS detection, data disks
(btrfs/ext4 with typed-confirmation guards, `--add-disk` for disks added
later), optional OpenMediaVault (Debian only; Ubuntu gets the equivalent
fstab + Samba path), Docker + Compose, native Plex, the musik tool and
MusicGrabber, with resume state and `--dry-run`. A dry run uses a temporary
copy of the saved answers and log output stays temporary. Add `--fresh` to
start the preview with no saved answers. Neither mode probes write access
on the music volume. A real installation survives interruptions:
every module is idempotent, a re-run continues where it stopped, and the
final module prints a report card of what works and which manual steps
(claim, cookies, allowlist) remain. Full walkthrough incl. YouTube-Premium
cookies, Telegram and Plexamp: [PI-SETUP.md](PI-SETUP.md). Already have a
tagged library on another machine? PI-SETUP.md **Phase 5b** migrates it.

## Remote downloads: link in, album in the library

Send a Spotify or YouTube link — from anywhere, no local network needed —
and the pipeline does the rest: download → tag via the full musik chain
(MusicBrainz etc.) → file into the library → optional Plex scan so it
shows up in Plexamp. No manual steps in between.

```
musik.bat fetch --import "https://open.spotify.com/album/4yP0..."   :: album
musik.bat fetch --import "https://open.spotify.com/playlist/37i..." :: playlist
musik.bat fetch --import "https://youtu.be/dQw4w9WgXcQ"             :: single track
musik.bat fetch --import "Rick Astley - Never Gonna Give You Up"    :: free-text search
musik.bat fetch --self-test                                        :: tool check
```

**Spotify** links use *spotDL*. YouTube playlists use *yt-dlp* directly.
Other YouTube links and free-text searches use *SomeDL* (versions in
`requirements.txt`). Downloads land as `.m4a` in `<library>\_incoming\`,
one folder per link; albums import as MusicBrainz-matched albums,
playlists split into `Singles\`, one-track links become singletons.
Failed tracks are retried automatically; whatever remains is reported.

### MusicGrabber — second acquisition engine (Pi, Docker)

Since 2026-10-08 a second acquisition engine runs alongside the pinned
spotDL/SomeDL chain: self-hosted [MusicGrabber](https://gitlab.com/zarguell/musicgrabber)
(multi-source search incl. lossless, watched playlists, MusicBrainz artist
follow). It writes **only** into the staging area
`<library>/_incoming/musicgrabber` — beets/musik stays the only writer of
the real library. The Linux installer records the resolved staging path
as `MG_STAGING` in `musicgrabber/.env`. It checks the mounted volume,
permissions and the container's actual `/music` directory on every resume.
Deployment and configuration live on the Pi:
**PI-SETUP.md Phase 9** (`musicgrabber/docker-compose.yml` in this repo).
`musik ingest` (systemd timer, every 15 min) runs the staged output through
the normal chain — per staging root: scan → MusicBrainz import → asis →
art/genre; once per run: playlist/watchlist build → Plex refresh (only
when the beets DB changed or a scan is still pending, Story 5.6) →
playlist upload. The Telegram bot routes **free-text searches** through
MusicGrabber first (config `musik: musicgrabber:`; multi-source quality
pick with an artist-token guard against cover/namesake rank-1 results) and
falls back to the download tools above when MG cannot deliver. Spotify
and YouTube links continue to support Plex playlists.

**Albums via free text (Story 2.5, 2026-10-09):** after a free-text track
import the bot offers the containing albums/EPs as buttons — MusicBrainz
candidates (album/EP release groups only; compilations, live albums,
soundtracks and singles filtered), up to **5**, canonical first (relevance,
reissue weight, year ascending — the original album before later one-offs)
with the **newest** release always included; missing years are backfilled
through one batched release-group lookup. ✓ marks release groups listed in
beets. One tap queues the release through MG's album pipeline (per-track
downloads, preferentially lossless via Monochrome, into staging
`Albums/<Artist>/<Album>/`). Offers expire on restart and stale taps get
an alert.

**Album results (Stories 2.10–2.11, 2026-12-16).** The bot keeps the
requested single. It checks the exact MusicBrainz release against beets
under the ingest lock, after ingesting any new downloads. The reference
comes from the release's track list, with Deezer data when the edition
and track positions agree. Each disc and position needs the matching
recording and a readable library file. MG's counters describe downloads
only. For example, 14 downloads can yield 7/14 in the library.

| Final status in `/status` and the Import Monitor | Meaning |
|---|---|
| ✅ `done` | All positions verified, including any previous imports. |
| ⚠️ `partial` | Some positions verified. The bot lists missing or unconfirmed tracks. |
| ⚠️ `unverified` | No reliable reference, ambiguous edition or busy lock. The timer can still ingest staged files. |
| ❌ `error` | No verified tracks for a known edition, or the job or ingest failed. |

Another request for the same edition skips the bulk download. For a
partially verified album the bot searches once per empty position and
rechecks beets. It prefers at least 192 kbit/s. A measured 64–191 kbit/s
copy is eligible only when no suitable higher-quality source delivered
that recording. This exception leaves MG's global settings and other
jobs unchanged. Occupied but conflicting or unreadable positions stay
unconfirmed for separate repair.

### The Telegram bot (`musik bot`)

1. Create a bot with [@BotFather](https://t.me/BotFather) (`/newbot`), put
   its token into `telegram_token.json` next to `config.yaml`:
   `{"token": "123456:ABC-DEF..."}` (the setup wizard can store it too).
2. Start the bot: **`musik-bot.bat`** (Windows) or `systemctl start
   musik-bot` (Pi). It uses long polling — no port forwarding, no tunnel.
3. Send it any message; the denial reply contains your chat id. Put that
   id into `config.yaml` under `musik: bot_allowlist: [123...]` and
   restart the bot.
4. Now send links: you get progress updates (`⬇️ download`, `📦 N tracks`,
   import) and a summary per album. Free-text track requests additionally
   get the **album offer** described above. `/status` shows queue and
   history, including live `N/M tracks` counters for running album jobs —
   plus the timer-ingest stand from `state.json` (unit counts, last
   change, whether an ingest is running right now) and a review-backlog
   callout when units are waiting on a decision (Story 9.2).
5. While the bot runs it also serves the **Import-Monitor endpoint** on
   `http://<host>:8283` (LAN-only, no auth — same posture as the
   MusicGrabber UI): `GET /api/status` returns a JSON snapshot (job
   queue, ingest stand incl. per-unit statuses, review queue,
   `_incoming` backlog, upgrade summary), `GET /api/upgrades` the full
   upgrade state on demand, `POST /api/action` accepts `{action: asis |
   retry | ingest | review | upgrade_scan | upgrade_batch |
   upgrade_decide}` jobs into the same serial queue the
   Telegram bot uses (`review` carries `decisions` in the review.csv
   vocabulary of `accept`, `accept2`, `accept3`, `override`, `unmatched` and
   `ignore`). For K1–K3, send the displayed candidate's `id` as `candidate_id`
   and the displayed unit's `unit_version`. HTTP 409 means the selection
   needs to be made again. The worker checks both values again before
   importing. For CSV review, keep the exported `candN_id` and `unit_version`
   columns unchanged. Use a fresh export for older files. The exception
   is `bot_restart`, the compatibility name for the Pause button.
   It signals the active batch directly. The worker confirms the pause
   after saving progress. The bot and monitor stay online. Write-actions
   that cannot acquire the ingest lock are deferred in the job's `spool`
   field in `state/bot-jobs.json`. Only ingest processes these jobs, even
   after a bot restart. It records the result and releases the job in one
   write. After an interruption it checks the saved attempt ID. If the
   outcome is unclear, the job reports an error for manual inspection
   and the action is not repeated automatically.
   The status API keeps all active jobs and the 100 most recently
   completed jobs. “Meine Aufträge” shows all active
   jobs submitted in this tab and up to eight other entries. A missing ID
   is marked expired only if this tab saw it finish. Otherwise it is
   marked unknown. An unreadable job store returns HTTP 503. Config
   override: `musik: bot_http: {enabled, host, port}`. The **Monitor
   tab** in the MusicGrabber UI (`musicgrabber/overlay/`, EPIC 9)
   renders the snapshot AND drives the actions: per review unit the
   candidate buttons (K1/K2), as-is, override and ignore — each behind
   a confirmation, executed by the bot under the ingest lock, progress
   visible in the Bot-Jobs block. See `musicgrabber/overlay/README.md`.
   The monitor page itself is served by the bot at `:8283/monitor`
   (Story 11.7, same-origin) and carries the "⬆️ Upgrades" section
   (Story 3.3: batch re-downloads + per-track keep decisions).

This bot is **independent** of the ZCode desktop Telegram relay — it runs
as its own service with its own token.

### Plex / Plexamp refresh + playlists (optional)

Run `musik plex --check-playlist "D:\Music\_playlists\Mix.m3u"` to compare
the current export with Plex without scanning or uploading. Exit 0 confirms
the paths and order. Exit 1 means delivery could not be verified. For the
end-to-end test plan see [PI-SETUP.md](PI-SETUP.md#funktionstests-und-monitoring).

Add to `config.yaml` (under `musik:`):

```yaml
    plex:
        url: http://plexpi:32400
        token: YOUR-X-PLEX-TOKEN
        section: Musik          # optional; first music library if omitted
        # playlists: true           # playlist upload (default)
        # playlist_attempts: 5      # retries while PMS scans the new tracks
        # playlist_wait: 10         # seconds between retries
        # playlist_dir: ...         # default: <library>/_playlists
```

After each successful import the bot triggers a section scan; the
"available in Plexamp" follow-up follows with the next Plexamp sync.

**Playlist links become Plex playlists.** A Spotify/YouTube *playlist*
link (not album/track) additionally produces a Plex playlist with the
original order and name: spotDL writes an m3u8 sidecar into the job dir
(`--m3u`), after the import the tracks' final library paths are matched
against the entire beets library. New arrivals and existing tracks compete
on equal terms. Conflicting artists rule out a match. Without an artist,
only a unique exact title qualifies. Tied positions stay open, and repeated
tracks keep their original positions. The resulting
`.m3u` in `<library>/_playlists/` is uploaded to PMS (`POST
/playlists/upload` — the same endpoint python-plexapi uses). The upload
makes up to `playlist_attempts` attempts per run while the scan catches up.
If the paths remain unconfirmed or Plex returns HTTP 500 while the target
music section is scanning, the client waits up to 60 seconds for that scan
to finish. It retries once after completion if the export is unchanged.
Success requires the exported M3U count and the ordered file paths in
Plex to agree, including repeats. The match summary separately lists
source tracks still missing from the export.

MusicGrabber watchlists in append mode keep former tracks. The summary
shows current and former coverage separately. Mirror mode omits removed
tracks. When multiple best matches share a MusicBrainz recording ID or
an identical full audio fingerprint, the highest quality copy wins.
Other ties stay open. When ordinary matching fails, a unique import
recording ID for the same playlist and source filename can recover a
track if its title and at least two artist credits still agree.
The saved track's `unmatched_reason` distinguishes
`no_match`, `ambiguous` and `collision` (competing source IDs).

While Plex has a deferred library scan, watchlists keep their last
delivery and their retry budget. Ingest retries after requesting the scan.
For MusicGrabber watchlists, ingest compares the ordered source tracks
even when the length is unchanged. After a failed or partial upload,
the next ingest with the watchlist available retries the same M3U path
without re-matching an unchanged library. Older upload records without
a verified export are checked by re-uploading once. An empty export
does not delete an existing Plex playlist. When different source IDs map
to one file, only a unique exact artist and title match keeps it. Repeats
of that source retain their positions. After three runs in which Plex
accepts the same export but cannot confirm the ordered paths, automatic
uploads pause until the export changes or a manual retry succeeds.
Connection errors do not count toward this limit.

Tracks still parked in review are left out; a later `/asis`
import fills them in and re-uploads automatically. Manual retry:
`musik plex --playlist "Name"` (or `--playlist all`).

YouTube playlists, including `watch?v=…&list=…` links, use YouTube Music
metadata with a yt-dlp fallback. Each new job stores the order and video
IDs in `_youtube.json`. The worker fetches each ID directly, checks the
duration within three seconds and keeps version labels such as “Extended”.
On retry it reuses verified files and fetches mismatches again. The bot
checks the tags and source before Plex upload. For missing downloads only,
an unlabelled library copy can qualify if artist, title, version and duration
agree. A failed download still shows
as an error in the queue. For signature errors with Deno installed, update
both packages with `.venv\Scripts\python.exe -m pip install -U "yt-dlp[default]" yt-dlp-ejs`.
Spotify
playlists without an m3u8 sidecar (e.g. an interrupted job) resolve
their true name via Spotify's public oEmbed endpoint instead of showing
the job-id slug (`spotify-37i9d…`); playlists still carrying such a
slug name are renamed once at upload time (Story 2.7).

**Interrupted bot jobs recover themselves (Story 2.7).** A restart
killing a running fetch job used to lose the playlist build/upload —
re-imports (ingest timer) brought only the audio. Now: the job record
remembers its staging folder, the ingest timer completes playlist
build + upload for any `fetch-…` staging it imports, and at boot the
bot bounces the killed job (`resume`) so it continues in the SAME
folder without re-downloading (the downloaders skip files they already
wrote); if the staging is already gone, the bounce only re-uploads the
pending playlist state. "Send the link again" remains only for jobs
with nothing left to salvage. Renames are idempotent: the m3u file path
stays stable across renames, so a Plex re-upload replaces the playlist
instead of spawning a second one.

### Runbook

- **`YT-DLP download error` / "n challenge solving failed" → "Requested
  format is not available"**: yt-dlp needs (a) the **`yt-dlp-ejs` solver
  scripts** (pip extra: `.venv/bin/python -m pip install -U
  "yt-dlp[default]"` — in requirements.txt since 2026-09-21) and (b) a
  **JavaScript runtime on PATH** (Deno recommended; Node works too).
  spotDL's own Deno lives in `~/.spotdl` where only spotDL finds it —
  the installers copy it to `/usr/local/bin/deno` (Linux) resp.
  `bin\deno.exe` (Windows, PATH-Bootstrap). Manual fixes:
  `python -m spotdl --download-deno`, then
  Linux: `sudo cp ~/.spotdl/deno /usr/local/bin/deno` ·
  Windows: `copy "%USERPROFILE%\.spotdl\deno.exe" bin\`.
  Probe: `python -m yt_dlp -F "<video-url>"` must list `audio only`
  formats. Failed tracks are retried automatically: 3 rounds, 60 s
  cooldown, single-threaded, only the failed tracks, with alternate
  audio providers (`musik: fetch:` in config.yaml tunes all of this).
- **Mass breakage** (nearly all tracks fail): YouTube changed something —
  update the pinned tools:
  `.venv\Scripts\python -m pip install -U spotdl somedl` (they carry
  their own `yt-dlp`).
- **YouTube Premium (higher quality, fewer challenges)**: export cookies
  from a browser where you are logged into YouTube (Music) Premium —
  browser extension "Get cookies.txt LOCALLY" (or any yt-dlp-compatible
  exporter) on `https://music.youtube.com`, Netscape format — and save the
  file as `cookies.txt` in the tool folder (config `musik: fetch:
  cookies_file`, gitignored). This unlocks **256 kbps** for spotDL
  (instead of the free 128 kbps), reduces bot challenges and covers
  age-restricted videos. A re-export is needed after logging out or a
  password change (expired cookies simply fall back to anonymous
  downloads with a warning in the log).

  Every six hours the bot checks the YouTube account page without
  following redirects. HTTP 200 confirms a valid session. A redirect to
  `accounts.google.com` indicates an expired session. Telegram sends one
  warning per chat when a previously valid session expires. Timeouts and
  unrelated redirects leave the last confirmed state unchanged for alerts.
  The monitor shows the latest check, including an inconclusive result.

  Keeping the risk to the account low — what's already built in:
  authenticated runs use at most 2 download threads, SomeDL paces its
  requests (`--sleep`), failed-track retries wait 60 s+, and a detected
  YouTube bot challenge stretches the pause five-fold (`musik: fetch:`
  `auth_threads` / `botcheck_cooldown_factor`). What you can do:
  - use a **dedicated browser profile** (same account, no new login
    needed) that exists only for the cookie export — if YouTube
    invalidates that session, your everyday browser stays untouched;
    re-export = log in again in that profile;
  - if you have a **Premium family plan**, carry the cookies on a family
    member's account so your main account never touches downloads;
  - keep volumes personal (a few albums a day, not thousand-track
    marathons) and keep the tools updated (runbook above).

  Automated downloading is against YouTube's ToS — at personal volumes
  the realistic worst case is session invalidation, but the residual
  risk stays yours to accept.
- **Big playlists**: authenticated downloads are paced. Expect a playlist of
  hundreds of tracks to take a while. Every job is capped at 60 minutes.
- **Logs**: `reports\fetch\<job>.log` (full downloader output),
  `.errors` (failed tracks), state of the queue in `state\bot-jobs.json`.
- **Duplicates**: a lower-quality singleton duplicate can go to
  `_trash\duplicate\`. Conflicts with album members and unverified
  replacements stay in review.


## Usage

All commands run from the tool folder via the `musik.bat` shim. Where
`<folder>` appears, use any source folder of incoming music — the match is a
prefix, so a whole drive path or a single album folder both work.

**Drag & drop:** the quickest way is to drag a folder of new music onto
**`import-here.bat`** (in the tool folder) — several folders at once work
too and are processed one after another. Each folder runs through scan,
import, interactive review, cleanup and `report --verify`. Any failing
command stops the batch with exit code 1. Keep the sources and check the
last command's output before retrying. A failed import skips cleanup. For
hard-doubt albums it stops and asks per unit with the usual beets-style
options: accept a candidate, search again, apply a MusicBrainz ID,
import as-is anyway, skip, ignore forever, or abort the rest. Every imported
album prints a **track-by-track protocol** (`[direct]` = exact MusicBrainz
match, `[enhanced]` = matched via the forgiving rules, `[unmapped]` =
leftover file archived to the trash) plus an album summary line like
`14 file(s): 12 direct MusicBrainz match(es), 2 enhanced-acceptance`.
The **cleanup step** archives known packaging such as .nfo, .sfv and .m3u
from completed imports to `_trash\source-cleanup\`. It removes emptied
source folders up to and including the dropped folder. Finally a
**session summary** totals the whole action, broken
down by release kind and how each was decided:

```
kind    direct  enhanced  own-tags  undecided  deferred  duplicate  failed  total
album       15         3         1          1         0          0      0     20
ep           3         0         0          2         0          0      0      5
files imported: 318, unmapped archived: 1
```

**Windows-PC → Pi library (`drop-here.bat`):** on a split setup where the
library truth lives on the Pi (see PI-SETUP.md), `import-here.bat` would
write into a dead local copy. Instead drag folders onto **`drop-here.bat`**
(on any Windows machine that has this repo checked out): it COPIES each
folder to the dropzone `\\<pi>\Musik\_incoming\windows\` (override the
share with a `MUSIK_DROP` environment variable), sources stay untouched.
Use a Pi with the hidden-folder cleanup protection from story 12.5.
Each copy starts in a private `.drop-*` folder. Robocopy codes 0–7 allow
a rename into view. Failed copies stay hidden and a retry starts fresh.
Other folders still run. Exit code 1 means at least one folder failed.
The Pi's ingest timer (every 15 min) imports the dropzone like any other
staging root and empties it — same chain, same auto-accept rules, same
duplicate quality comparison, Plex refresh included. The dropzone is a
configured ingest root (`musik: ingest: roots` in the Pi's config.yaml;
default without that key: MusicGrabber staging only, behavior unchanged).
Manual ingest of any folder on the Pi: `musik.py ingest --root <folder>`.
For local MusicGrabber playlists, select either `_incoming/musicgrabber`
or its parent `_incoming`. Both find `musicgrabber/Playlists/<Name>/`
without the watchlist API. An M3U file preserves the track order.
Same-named drops never merge (a `-2` suffix keeps them separate album
folders), leftovers that need review stay in the dropzone until decided.

(EPs/singles come from the matched MusicBrainz `albumtype`; own-tag imports
use a track-count heuristic — 1 track = single, 2–6 = EP, more = album;
one-file live sets count as `mix`.) The same table is written to
`reports\session-report.md`, including the names of anything still undecided.

Automatic retries stay within the initial import selection, including
`--unit`, `--exclude`, `--status` and `--limit`. Use `musik.bat retry` to
retry all eligible network failures. Add `--include-unmatched` to include
unsuccessful searches. For as-is imports, musik fills missing
`original_year` from the incoming track's `year` before beets chooses
its destination. Existing library entries keep their tags and paths.

Command line equivalent:

```bat
musik.bat scan --root "D:\Incoming\2026-09-02"
                                          :: classify that folder into units (read-only)
musik.bat import --dry-run                :: lookups + decisions only, nothing moves
musik.bat import                          :: the real thing: tag, move, fetch art, write DB
musik.bat import --limit 10               :: first 10 pending units only
musik.bat import --unit "D:\Incoming\2026-09-02"
                                          :: import exactly one source folder (prefix match)
musik.bat retry                           :: re-run units whose lookups failed
musik.bat retry --include-unmatched       :: also re-attempt "no match found" units
musik.bat apply                           :: process decisions you made in reports\review.csv
musik.bat review --unit "D:\Incoming\2026-09-02"
                                          :: interactive decisions for doubtful units:
                                          ::    [A] accept best  [2]/[3] candidate 2/3
                                          ::    [O] override search  [I] apply MBID
                                          ::    [W] import as-is  [S] skip  [X] ignore  [Q] abort
musik.bat cleanup --root "D:\Incoming\2026-09-02"
                                          :: archive leftovers of imported albums to
                                          ::    _trash\source-cleanup, remove emptied folders
                                          ::    (--dry-run to preview)
musik.bat asis --unit "D:\Incoming\2026-09-02"
                                          :: explicit: file review units whose own tags are
                                          ::    complete using those tags (no MB match needed)
musik.bat report --verify                 :: reports + library sanity checks
musik.bat dedupe --dry-run                :: album duplicate coverage report
```

Typical per-batch workflow for a folder of new music:

```bat
musik.bat scan --root "D:\Incoming\2026-09-02"
musik.bat import --dry-run --unit "D:\Incoming\2026-09-02"
musik.bat import --unit "D:\Incoming\2026-09-02"
musik.bat review --unit "D:\Incoming\2026-09-02"    :: optional, interactive
musik.bat asis --unit "D:\Incoming\2026-09-02"      :: optional
musik.bat cleanup --root "D:\Incoming\2026-09-02"   :: archive junk, remove emptied folders
musik.bat report --verify
```

Finished albums land in your library root as `<Artist>\<year - Album>\<disc-><track> <title>`,
with `Singles\` and `Compilations\` branches — all configurable in `config.yaml`.

## Daily music tips

The optional Pi reader in [PI-SETUP](PI-SETUP.md#musiktipps) accepts private
daily JSON files from GitHub. Keep the existing Windows fallback until a
scheduled cloud delivery has reached the Pi with Windows offline.

A local Codex schedule reads the completed daily overview. Only the music
recommendations enter `state/musiktipps.db`. The PC must be awake with Codex
running. Schedule the local project after the overview and again later for
retries. On this PC the checks run at 08:20, 10:20 and 19:20 Berlin time.
The source task is unchanged. The schedule belongs to this device.

Since 2026-12-29 the playlist schedule uses a separate metadata inbox.
Use `.venv\Scripts\python.exe -m musik.tip_inbox put` with the issue JSON
described below on stdin. PowerShell 7 runs the pinned SSH helper under
`%LOCALAPPDATA%\MusicBrainz-automated\pi.ps1` sends it to the Pi.
`retry` resends unsent days in `state/listening`. A confirmed receipt
renames the local file to .sent. Read the linked ChatGPT thread for gaps.
Only a verified no_update run permits an empty list with no_update=true.
The Pi checks existing files only. See PI-SETUP for outage detection.

The Pi also reads these JSON issues every five minutes for the simulated
15.2 handoff. Each recommendation gets one local receipt per issue day.
Late additions appear on the next pass. A receipt records delivery of
metadata only. See [Pi setup](PI-SETUP.md#musiktipps) for replay and counts.

### Legacy acquisition inbox (separate status and receipts)

Run `.venv\Scripts\python.exe musik\tips.py status` for issue dates, counts,
pending deliveries, missing issues and recent checks (UTC). For each completed
source run, pass one UTF-8 JSON object to `musik/tips.py --scheduled collect -`
on stdin or substitute its Base64 encoding for `-`. Use the source day as
`date` (YYYY-MM-DD), its UUID as `run_id` and a nonempty `tips` list.
Each tip has `artist`, `title`, `kind` (track, album, ep or unknown), `genre`
and a direct HTTP(S) `source`. Include the optional `pick` only for an
explicit listening recommendation or single named in the issue. For a
recommended title track, use the song title without the EP suffix.
An identical replay can add a missing pick without reordering music.
A conflicting replay fails without changing
the first version. Use `--scheduled missing YYYY-MM-DD` for unavailable or
incomplete issues and retry from the original output. Windows only forwards
metadata. With the optional Pi worker enabled, a confirmed issue triggers
MusicGrabber and a private Telegram summary. Replaying a completed day
does not submit its recordings again.
If Telegram is unreachable at startup, the bot processes queued jobs and
confirmed issues while it retries the connection. Pending daily summaries
remain in SQLite until Telegram acknowledges them.
For each completed tip, MediaFile checks the exact MusicGrabber output
even when the offer only says OPUS. The daily summary flags lossy files
below the configured minimum or below 80% of the advertised bitrate.
The bot records these upgrade suggestions without replacing or deleting audio.
Keep `kind=unknown` when the overview omits the format. The Pi checks the
linked Bandcamp release and can resolve a numbered album or EP even when
the label adds a catalogue number or remix credits. The original tip stays
unchanged. Unverified recordings remain pending.
For existing library tracks, short store tags without “EP” or “(Original
Mix)” also qualify if artist, release, track position, track count and
duration agree. Download candidates still need the specified mix.

With the Pi worker enabled, Monday at 01:00 Berlin time starts one extra
pass over the previous Monday through Sunday. Only missing recordings
qualify, including gaps in partially acquired releases. Windows can be
asleep. The Pi keeps the verified track lists and reuses the daily queue.
No new delivery means no weekly Telegram notification.

The Pi ingest maintains **Musiktipps – Elektronik** and **Musiktipps –
Rock & Metal**, newest issues first. Each recording belongs to at most
one list. Albums and EPs still download in full. At most one track per
release is selected from the issue's pick, a confirmed single or a
featured Bandcamp track. Ambiguous genres and unsupported selections
stay out. Only readable beets items with matching Plex paths qualify.
Update the standalone Pi receiver with `musik-tips.ps1 -Setup` when
upgrading from a version that predates the optional `pick` field.

For Pi delivery see [PI-SETUP.md](PI-SETUP.md#musiktipps).
From the project directory, set up PuTTY once in an interactive Windows shell.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\musik-tips.ps1 -Setup
```

This uploads the receiver, checks that it starts and saves the login with
Windows DPAPI in `%LOCALAPPDATA%\musik\tips-pi.xml` for the current Windows
user and machine. PuTTY receives the password as a process argument during
connections. Use only on a trusted PC. Setup also sends pending issues.
Subsequent checks use `.venv\Scripts\python.exe musik\tips.py sync` when
configured. Removing the saved credential disables future deliveries.

## Library care & discovery

**Verified metadata backups.** `musik.bat snapshot` creates a uniquely named
ZIP in `<library>\_backups`. Before publication, musik reads the ZIP back,
opens the restored beets database and checks SQLite integrity. Allow room
for one temporary database copy plus the ZIP. `snapshot --list` verifies
archives using temporary space. Invalid archives stay on disk and do not
count toward the retention limit.

The ZIP contains `beets-library.db` (including committed WAL changes) and
`config.yaml`, plus `state.json`, `discogs_token.json` and `beatport_token.json`
when present. Protect the ZIP like a password and keep an off-device copy.
Back up audio, bot jobs, playlist state and M3U files, Telegram credentials
and cookies separately. To check a restore, unpack into an empty directory
and run `PRAGMA integrity_check` on the extracted database. Expect `ok`.

```bat
musik.bat snapshot                          :: zip up DB+config+state+tokens
                                            ::    into <library>\_backups (rotating,
                                            ::    last 10 by default); --list shows them
musik.bat guard "<path>"                    :: veto check before deleting a folder
                                            ::    exit 1 for protected paths, DB references
                                            ::    or an unverifiable library
musik.bat trash                              :: quarantine (_trash): its folders, sizes,
                                            ::    newest change — deletes nothing
musik.bat trash --empty --snapshot <name>   :: empty the quarantine for good: only under
                                            ::    the ingest lock, with no beets row
                                            ::    inside it, snapshot name -> manifest
musik.bat doctor                            :: health check: dead DB rows, orphan files,
                                            ::    FLAC bitrot decode test, missing art/genre,
                                            ::    long paths, Plex sections enclosing the library,
                                            ::    .plexignore patterns for _incoming/_trash/_backups
                                            ::    -> reports\doctor-report.md
musik.bat doctor --quick                    :: reuse verified checks for unchanged files
                                            ::    FLAC full decode, other formats fpcalc sample
                                            ::    missing tools and timeouts appear as untested
                                            ::    old cache entries require a fresh check
musik.bat doctor --limit 100                :: check audio for only ~100 files (spot check)
musik.bat doctor --fix                      :: remove dead rows, backfill art/genre,
                                            ::    complete .plexignore
musik.bat stats                             :: totals, formats, decades, top artists,
                                            ::    monthly additions -> library-stats.md
musik.bat similar                           :: artists you don't have yet, based on
                                            ::    ListenBrainz similarity of your MB IDs
                                            ::    -> similar-artists.md (--refresh re-queries)
musik.bat releases                          :: new album/EP release groups of your library
                                            ::    artists since the last complete check -> new-releases.md
musik.bat retag                             :: re-check as-is albums against the sources
                                            ::    (report only) -> retag-report.md
musik.bat dedupe --fingerprint --dry-run    :: report duplicate recordings from a DB copy
musik.bat upgrades                          :: lossy tracks below the quality threshold
                                            ::    -> upgrade-report.md + batch plan; the
                                            ::    re-download runs in the Import-Monitor
                                            ::    (Story 3.3, see below)
```

Notes:

- **Concurrent writers** share `<state_dir>\ingest.lock`. Set the same
  absolute `musik.state_dir` for every process using this library. The CLI
  returns 75 immediately when the lock is busy. Retry after the active job
  finishes. This includes `scan` and `doctor --quick`, which save state.
  Bot downloads and resumes wait up to 120 seconds before reporting a busy
  writer. Windows uses a byte-range lock and Linux uses flock. A stale
  `state.json` save raises `StateConflict` and leaves the newer file intact.
- **Bot job results** appear in Telegram, `/status` and the monitor. Fetch
  and ingest count newly added beets IDs. Review and as-is count decisions
  per unit. `partial` means work remains or only part succeeded. Check the
  indicated source, staging folder or review queue. `unverified` means no
  change was confirmed, including duplicate-only imports. Check the library
  before resending. A queued action is still waiting for the ingest timer.
- **Before cleanup**, run `musik.bat guard "<path>"` even for `_incoming`
  and `_trash`. Only exit 0 means the check found no references. On a
  veto, leave the files in place. Check the drive, `directory` and
  `library` in `config.yaml`. Guard and `trash --empty` open the existing
  beets database read-only, including committed WAL changes. They require
  at least one indexed file on disk under the library root before clearing
  a path. An empty or unverifiable database blocks cleanup.
- **Interrupted quarantine operations** leave `_trash\.pending.json`.
  Keep it with `manifest.csv` and `.trash.lock`. The next quarantine write
  checks the original and destination. It completes a missing or partial
  CSV record once if the destination alone matches the saved SHA-256.
  If only the unchanged source remains, retry the original operation.
  If both copies exist, neither exists or the checksum differs, stop and
  compare the journal with the files and snapshot before intervening.
  Resume an interrupted purge only with the same `--snapshot` name.
  Purge requires one matching receipt per file and no beets references
  to missing originals. Older five-column manifests remain readable.
- **Cleanup sources** can be external folders such as `D:\Incoming`
  or paths within the configured incoming directory. The library root,
  other library folders, links, hidden staging directories, backups and
  paths overlapping the trash are protected. Preview with
  `musik.bat cleanup --root "<folder>" --dry-run`. Cleanup needs a dated
  completion in the import state (`auto`, `asis`, `review-apply` or
  `duplicate`). Audio, partial downloads, unknown files or newer content
  keep the unit in place. A beets reference anywhere under the requested
  source vetoes the entire cleanup. Ingest uses the same checks.
- **Plexamp/Plex**: the library folder is meant to be used directly as a
  Plex/Plexamp music source. The layout (`Artist\year - Album\`, embedded
  artwork, ReplayGain tags) is Plex-friendly. With `musik: plex:` set in
  config.yaml, every `musik` command and every bot job that changed the
  library (imports as well as removals — the Import-Monitor's review
  apply included) asks Plex to rescan at its end, and a scan it could
  not request (playback active, server down) is retried by the next run
  (Story 5.6). An empty ingest ignores SQLite WAL creation and checkpoints.
  After HTTP 503 the next idle run retries once. A successful request
  clears the pending marker (Story 14.12). `musik` also keeps a
  `.plexignore` in the library root so Plex does not index the staging,
  quarantine and tool-backup folders that live there (Story 5.4) — the
  first `musik ingest` writes it, `musik doctor` reports missing
  patterns, your own lines in the file stay.
- ReplayGain (`replaygain` plugin, bundled `bin\ffmpeg.exe`) is applied
  automatically to future imports and was backfilled once over the whole
  library; VLC and Plexamp both pick the tags up. `embedart` embeds the
  fetched cover into every file at import time.
- For a separate genre and cover backfill on the Pi, use
  `bash manual_tests/backfill_retry.sh`. Each attempt holds the configured
  `ingest.lock` only while beets runs. The summary reports both exit codes.
  See PI-SETUP.md for retries and the optional read-only probe.
- FLAC integrity is checked by actually decoding every file against its
  internal MD5 — the first full `doctor` run takes a while, `--quick`
  (mtime/size cache) is what the monthly routine uses.
- **Release checks**. `musik.bat releases` writes `reports\new-releases.md`.
  If a MusicBrainz request fails, the partial report lists the results
  already received and the number of fully checked artists. Exit code 1
  leaves the last successful check unchanged. Run the command again
  to recover missed releases. For an exact start date, use the
  `--since YYYY-MM-DD` shown in the report. A narrower date range
  leaves the regular check window open.
- **Track-Upgrades (Story 3.3)**: `musik upgrades` scans the library for
  lossy tracks below `musik: upgrades: threshold_kbps` (default 200) and
  writes `reports/upgrade-report.md` plus a batch plan
  (`state/upgrades.json`, batches of ≤ `batch_size`, default 109). The
  actual re-download is a **user decision per batch** in the Import
  Monitor's "⬆️ Upgrades" section: "Nachladen" runs the whole batch
  (downloads included) under the ingest lock — the 15-min timer cannot
  sweep staging mid-batch (18.11. lesson). A `running` batch offers
  **⏸️ Pause**. Wait for **▶️ Fortsetzen** before resuming. The worker
  finishes the current step and saves progress per track. After a restart
  it checks the saved receipts. A batch marked `parked` needs investigation
  before any further downloads, including older interrupted batches without
  reliable checkpoints. Open batches reserve their track IDs across rescans.
  Upgrades require a matching artist and
  title and a completed MusicGrabber job naming a new file under
  `/music/Singles`. musik moves it into a private `_incoming/.upgrade-*`
  directory and checks the batch, track, job, path and SHA-256 on reuse.
  Only individually verified files enter the import. Failed quarantine
  leaves the file isolated. If delivery is uncertain, including a timeout,
  `state/upgrade-delivery.json` blocks new upgrades and ingestion of roots
  overlapping MusicGrabber Singles. Confirm the job has stopped and isolate
  any unverified output before clearing the marker manually (Story 3.7).
  Each new or resumed file must pass
  the **identity check** before tagging. The library duration and both
  files must agree within five seconds. Conflicting version labels
  (remix, edit, live) block replacement even with a high fingerprint match.
  pyacoustid must compare both recordings and score at least 0.70.
  Windows needs a loadable `chromaprint.dll` or `libchromaprint.dll`
  for comparison. The bundled `fpcalc.exe` alone cannot compare pairs.
  Missing evidence or a failed tag write or readback sends the download
  to `_trash/upgrade-namesake`. The manifest records the reason.
  After verifying the tags, musik checks the planned beets ID, album,
  position, recording identifiers and original audio again. A better
  copy is written and verified before updating the same item. Playlist
  entries retain their IDs and order, including repeated positions.
  The old track goes to quarantine after the update. Plans made before
  Story 3.6 lack this binding and need a new scan. Files that cannot
  be improved stay in place (`kept`). A successful
  search without usable results yields `no-source`. Search errors are retryable.
  A download timeout parks the batch for investigation. Leftovers
  in staging mark the batch `partial` and re-triggering resumes without
  re-downloading. A busy writer leaves the batch in `ingest-pending`.
  Both states and a safe pause show as `partial` in the bot. Resume from
  the monitor. Only a verified change to the planned beets ID counts as
  replaced. A missing row or an unverifiable switch parks the batch.
  Check the listed track IDs and their delivery records in
  `state/upgrades.json` before taking further action.
  A "Behalten" click removes a track from the batches
  (decisions survive rescans). Dated scope basis: SCOPE.md 2026-11-18.

## How decisions are made

For albums, musik reads the artist and album title from the same file
tags that beets used to score candidates (`task.source.artist` and
`task.source.name` in beets 2.14). A matching folder name and a low
distance cannot override a conflicting artist. The folder can supply
missing information. Compilations keep their separate credit rules.

Identification runs as a **priority chain** — the first tier that accepts a
unit wins:

1. **MusicBrainz strict** — album title, artist, track titles and durations
   all agree directly;
2. **MusicBrainz enhanced** — the same release behind minor noise: small
   spelling deviations, artist-credit formatting (`5MIINUST` vs
   `5MIINUST, nublu`), reissue years, subtitle variants, 1–3 track-count
   differences (leftover files are archived to `_trash\unmapped-track\`),
   duration drift up to 10 s, vinyl side numbering;
3. **own metadata** — when the sources *genuinely don't know the release*
   (no candidates at all, or every candidate is unrelated beyond distance
   0.35), the files' own tags become the source: they must be complete and
   consistent, and for albums the folder-name parse must agree with the
   tags (two independent presentations corroborating each other).
   Downloader staging units (`fetch-…` from `musik fetch`/the bot) skip
   that corroboration: their folder name is job metadata, and a playlist's
   tracks span releases by design — the streaming-catalog tags are
   authoritative per track, so playlist imports resolve to `asis` right at
   import time instead of parking in review. Typical
   beneficiaries: 0-day/scene WEB releases MusicBrainz hasn't indexed yet,
   and DJ mixes/live sets that never will be. Units imported this way are
   marked `asis` and can be re-tagged once MusicBrainz catches up;
4. **VA compilation guard** — album units whose files carry no meaningful
   release credit (no albumartist, several distinct track artists) are
   checked against the live library once no MusicBrainz candidate passed:
   a compilation whose (normalized artist+title) tracks are already
   largely in the library (≥ `va_redundant_threshold`, default 60 %, at
   least `va_redundant_min_tracks` = 5 tagged files) is archived to
   `_trash\va-redundant\` and marked `ignored` — importing it would only
   add duplicates. A mostly-*unique* compilation instead imports on its
   own tags as a clean **Various Artists** album: the per-track tags are
   authoritative, gaps are filled from the filename
   (`NN. Part A - Part B.ext`, orientation majority-voted per unit), and
   `albumartist=Various Artists` is set. Only when a file's identity is
   neither tagged nor filename-parseable does the unit fall through to
   review. The guard never fires in dry runs or after a network failure;
   forced review decisions (accept/override) always win.
   Story 10.7 generalizes the redundancy idea to *any* release: a
   perfect MusicBrainz match whose tracklist is ≥60 % already owned
   under OTHER albums (a Greatest Hits of an artist whose discography
   you hold) is archived too — a release that is itself already in the
   library skips the guard so beets' duplicate machinery can
   quality-compare. Series-style folder names ("2015 - Essential Albums
   - Lynyrd Skynyrd • …" parsing artist "Essential Albums") no longer
   block a perfect match: when the raw folder names both the candidate
   artist and album as contiguous token runs, the folder corroborates.
5. **review queue** — everything else: contradictory tags/folder names,
   middle-band candidates (distance 0.25–0.35, where MusicBrainz might
   still know the release), untagged files.

If a metadata source reports a failure (including HTTP 401, 429 or a
timeout), a verified match from another source can still win. Otherwise
the unit stays `network` after the configured `retry_rounds`. Fetch and
ingest skip automatic as-is and VA processing for these units. Use
`musik retry` after recovery or explicitly choose `musik asis --unit PATH`
to accept complete tags. A successful empty lookup still allows tier 3.
The folder-name year (e.g. `0701. Slint - Spiderland (1991)`)
vetoes candidates that look like a *different recording* (live/broadcast/
demo-style tokens) or drop part of the album title.

Review units can be resolved three ways: the interactive `review` command,
the `review.csv` batch flow, or the explicit `asis` command — plus the
automatic tier 3 above for the self-evident cases. A `scan` retires
review/unmatched/network units whose source files have vanished entirely
(→ `ignored`), so dead rows never clog the queues; `review.csv` leads with
a `unit` identity column ("Artist - Album (N Tracks)") and the short
`blocker` reason right behind it.

**Album re-downloads (Story 2.12).** Before moving any files, `fetch`
and `ingest` check the whole download against one readable beets album.
The artist and album must agree throughout. A tagged MusicBrainz release
ID must select exactly one edition. Without it, the artist and album
must be unique in beets and at least one track must match at the same
disc and position. Conflicting metadata, missing files, ambiguous
numbering, compilations and playlists leave the files for normal import.

Only confirmed repeats go to `_trash\duplicate\`. Free positions can be
added to the existing album. A `duplicate` result covers the downloaded
tracks only. The bot checks album completeness separately. If a database
write fails after a move, look in `_trash\manifest.csv` for `album-gap`.
The entry links the staging path and album ID to the quarantined file.

Singleton lookups reuse an in-memory index of artist, title and beets IDs
while the library is unchanged. After a database write, the next lookup
rebuilds it. Matching rows and audio quality are checked again for each
decision. No additional database or setup is required.

**Duplicate boundaries.** beets' own duplicate detection compares album
identity and misses same-song tracks held under different albums and
singletons with differing album tags. For singletons, including asis
imports, musik compares artist and title within a 15 s duration grace.
It normalizes Unicode (NFC), case and whitespace while preserving punctuation
and version labels such as `(Live)`. Both names must contain a letter or
number. Conflicting recording IDs rule out a match. Multiple matches,
album members, conflicting album tags and proposed replacements stay
in review. Album coverage requires matching edition, disc and track
positions, recording IDs and per-track quality. Album groups remain
report-only. Fingerprint cleanup retains album members. Before discarding
a copy, musik requires separate readable files and checks the audio with
`flac` or `ffmpeg`. Missing tools, unreadable files and path aliases
prevent automatic selection.

**Previewing duplicates.** Use `musik.bat dedupe --dry-run` for albums or
`musik.bat dedupe --fingerprint --dry-run` for tracks. Both read a temporary
SQLite snapshot including committed WAL data. Allow enough temporary space
for a database copy. A preview skips Plex sync and leaves pending switches
untouched. Combining `--dry-run` with `--apply` exits with code 2 before
opening the library. Only `dedupe --fingerprint --apply` archives duplicates.

**Interrupted track switches.** Keep `_trash/.switch.json` together with
`.pending.json` and `manifest.csv`. Retry the same upgrade batch or,
for an interrupted fingerprint cleanup, repeat `musik.bat dedupe
--fingerprint --apply` under the usual snapshot and integrity rules.
The journal binds beets IDs, paths and SHA-256 checksums before a change.
Recovery checks the saved row, redirects playlist entries and requires
receipts for files already in quarantine. A conflict stops recovery.
Keep both copies and compare the journal with the snapshot before proceeding.

Because replacements retire the old library file, the ingest cycle also
re-resolves playlist m3u entries whose target file vanished and
re-uploads the affected playlists (same file path → Plex replaces,
Story 2.8).

### 0-day material and the asis command

As-is imports split valid compact dates such as `20240229` into year,
month and day before building paths. Release and original dates are handled
independently. Conflicts with existing month/day values remain untouched.
With tag writing enabled, the importer updates the affected date tags on
the destination file. Existing library entries are outside this operation.

Brand-new scene/WEB releases are often **not in MusicBrainz or Discogs yet**,
even though their own tags are good. Those are handled automatically by
priority tier 3 (see *How decisions are made*): when the sources have no
usable candidate and the tags are complete, consistent and agree with the
folder name, the unit is imported on its own tags and marked `asis`. For
units the automatic rule rejects (contradictory tags, middle-band
candidates), `musik.bat asis --unit <folder>` remains the explicit escape
hatch, and `review` / `review.csv` + `apply` the deliberate routes.

**Defective tags get repaired from the folder name before the asis gate
decides** (scope change 2026-10-21): vinyl rips with empty tag blocks,
per-LP/CD album-tag variants ("…(LP1)/(LP2)", "…CD1/CD2") and junk artist
tags (the ripper wrote the wrong band into every file) would otherwise sit
in review forever — the folder name is the ripper's authoritative
metadata. The repair derives album/artist from the folder name; ≥2
distinct genuine per-file artists that don't corroborate the folder artist
become a Various Artists import with per-file artists kept (tributes,
samplers); missing titles/track numbers come from the file names, the year
from tags else the folder, discs from CD/LP suffixes. It runs in every
asis path (ingest fallback, monitor tap, bot `/asis`) and is gated by
`musik: asis_folder_repair` (default on); dry-runs write nothing;
singletons and fetch-staging stay excluded.

### Mixed batches: the import playbook

Large mixed drops (albums + chart dumps + label compilations + vintage
collections) import best in phases — different material needs different
sources and different modes:

| Phase | Material | Mode | Sources |
|---|---|---|---|
| 1 | artist albums / EPs / singles | normal import | all |
| 2 | VA compilations (Ministry of Sound, The Annual, …) | normal import — the **VA rule** handles them | musicbrainz, discogs |
| 3 | chart / "best new" dumps (many artists, no real album) | singleton import (`--sources musicbrainz,beatport4` — beatport4 for electronic material) | per flag |
| 4 | vintage / mixed-tag collections | `tools\pretag_from_folder.py <root> --unify-album` then `musik.bat asis --pending --unit <root>` | none |

Rules baked in (no manual work needed):

- **VA rule** (decider): album units without a meaningful release credit
  (albumartist missing/"Various" and ≥3 distinct track artists) skip the
  artist comparison — VA and DJ-mixed releases are credited to "Various
  Artists"/the mixer by design. Identity rests on album title (loosened to
  0.15), a near-complete track mapping, year and the distance cap.
- **Split rule** (scan): loose multi-artist folders split into singletons
  only when their album tags are missing or inconsistent. A folder with
  one consistent album tag across many artists is a real compilation and
  imports as an album.
- **Singles-tree rule** (scan): units below the configured singleton root
  (`paths.singleton`, e.g. `Singles/<Artist>/`) split into singletons —
  the library's own layout puts one release per FILE there and each file
  carries its true album tag, so album consistency must not be required.
  A consistent shared album tag still keeps the unit whole (a real album
  that merely sits under that name). Found in the Phase-5b migration: a
  re-scanned library otherwise strands every multi-single artist folder
  as "inconsistent album tags".
- **`--sources` flag** (`import`/`retry`): limits metadata plugins per run,
  e.g. `--sources musicbrainz,beatport4`. Discogs is excluded from
  singleton passes automatically when you pass sources without it — its
  release-level matches would write album data into singles.
- **Audio read errors** (scan): I/O errors, denied access and unexpected
  parser failures defer the entire unit with status `error`. The next scan
  retries it automatically. After restoring access, run `musik.bat scan
  --root <source>` to retry immediately. For a suspected format defect,
  scan records the parser finding, file identity, size, timestamps and
  SHA-256. Import and as-is check the file again before quarantine.
  Only an unchanged, confirmed defect can enter `_trash\corrupt`. A file
  that changed or became readable stays in place for a fresh scan.
- **`beatport4` token** (preflight): an expired access token is refreshed
  automatically from the stored refresh token before the import starts
  (`tools\beatport_refresh.py` does the same standalone).
- Use the versions in `requirements.txt` (beets 2.14.1 and MediaFile 0.17.0).
  MediaFile 0.18.0 leaves compact Opus dates unchanged during import.
- **Fresh installs** need an initialized beets database before verification.
  The first import initializes it. Only the disposable CI installation creates
  an empty database explicitly. If a previously used database is missing,
  check the mount and configured path before importing.
- **`report --verify` and `doctor --quick`** return exit code 1 for missing
  tracks or inconclusive access, even if `--fix` repaired the rows. Stop the
  batch and rerun the check without `--fix` before continuing. Both commands
  recheck the library, IDs and paths before removing confirmed missing rows.
  An unavailable mount, a busy ingest lock, a changed candidate or a read
  error blocks repair. At least one existing track must confirm the library.
  Automatic removal stops at 10 missing rows or at 10% with at least two
  missing rows. Repairs also reserve the SQLite writer.
- **`tools\va_asis_prepare.py`**: last step for stubborn VA-album reviews —
  completes tags (albumartist=Various Artists, per-CD album tag variants)
  so `asis --pending` can file them.

## Rate limiting & reliability

- MusicBrainz is throttled to its mandated 1 request/second; Discogs,
  AcoustID and last.fm calls are throttled too, with automatic backoff and
  retries on 429/5xx.
- The engine distinguishes **"no match found"** from **"request failed"** —
  a rate-limited lookup is never silently imported untagged; affected units
  are deferred and retried automatically within the run.
- Runs are **resumable**: progress is saved per unit, so Ctrl+C at any point
  and re-run the same command.

## Files and directories (defaults)

| Path | Purpose |
|---|---|
| `install.bat` / `install.ps1` | one-click installer (Python, venv, deps, fpcalc, setup, self test) |
| `install.sh` + `install.d/` | Linux one-shot installer (modular: disks, OMV optional, Docker, Plex, MusicGrabber — see PI-SETUP.md) |
| `musik.bat` | command shim (`musik.bat <command> …`) |
| `import-here.bat` | drag & drop a folder onto this to run the full import cycle |
| `drop-here.bat` | Windows: copy folders to the Pi dropzone (`\_incoming\windows`) for timer ingest |
| `config.yaml` | generated by `setup`; your paths and all tuning knobs |
| `discogs_token.json` | your Discogs token (written by `setup`, local only) |
| `.venv\` | the Python environment the installer creates |
| `bin\fpcalc.exe` | acoustic fingerprinter (downloaded by the installer) |
| `bin\flac.exe` | FLAC decoder for `doctor` bitrot tests (downloaded by the installer) |
| `bin\ffmpeg.exe` | loudness analysis for ReplayGain (downloaded by the installer) |
| `state\state.json` | per-unit progress; crash-safe, resumable |
| `reports\` | `import-report.md`, `dry-run-report.md`, `scan-report.md`, `review.csv`, `unidentified.csv`, `doctor-report.md`, `library-stats.md`, `similar-artists.md`, `new-releases.md`, `retag-report.md` |
| `<library>\_trash\` | displaced files + `manifest.csv` for audit/restore |
| `<library>\_backups\` | `musik snapshot` ZIPs (rotating; move somewhere safe!) |
| `<library>\beets-library.db` | the beets database |

## Tuning

All thresholds live in `config.yaml` under `musik:`:

| Key | Default | Meaning |
|---|---|---|
| `auto_accept_distance` | 0.25 | total-distance cap for auto-accept |
| `review_candidates` | 3 | candidates recorded per review row |
| `retry_rounds` | 2 | automatic retry rounds for failed lookups |
| `retry_cooldown_seconds` | 20 | pause between retry rounds |
| `trash_dir` | `<library>\_trash` | where displaced files go |
| `backup_dir` | `<library>\_backups` | where `musik snapshot` stores its ZIPs |
| `backup_keep` | 10 | how many snapshots to keep (oldest rotated away) |

Beets-level knobs (`match:`, `paths:`, `fetchart:` …) are documented in the
[beets docs](https://beets.readthedocs.io/); the generated config already
contains a tuned starting point.

## Smoke tests

From the repository root, run `.venv\Scripts\python.exe manual_tests/run_smokes.py`.
Append `smoke_runner.py` for the checkout isolation test. On Windows, install
Git Bash for the shell tests. Run tests through the runner so each gets a
temporary copy of the current source, its own home, configuration, beets
database and state. Local edits are included. Keep service calls mocked.
The Python network guard permits loopback for local HTTP tests. Native
programs and shell commands still need test doubles.

Playlist matching shares a candidate index across an ingest run. It checks
audio files when a row could win or tie and checks destinations again before
upload. A missing target leaves delivery pending. Job lookups keep only a
filename index in memory. The first lookup after restart reads existing
states once to discover older sidecars with unrelated filenames.

## Troubleshooting

- **"no config.yaml found"** → run `musik.bat setup`.
- **`discogs=FAIL` in the preflight line** → the token is missing/invalid;
  get a personal access token and re-run `setup` (MusicBrainz-only operation
  works fine without it).
- **Acoustic fingerprinting disabled** → `bin\fpcalc.exe` is missing; rerun
  the installer or download chromaprint manually.
- **Albums without cover art** → fetchart found no source; re-run
  `.venv\Scripts\python -m beets fetchart -f` later.
- **MusicBrainz 503s in the preflight line** → transient service load; the
  built-in retries handle it, nothing to do.

## License

[MIT](LICENSE) — uses [beets](https://github.com/beetbox/beets) (GPL-2.0 as an
installed dependency, not bundled) and chromaprint's `fpcalc` (downloaded at
install time, not bundled).
