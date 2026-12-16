# Workspace conventions

## Projektziel (North Star) — jede Aktion dagegen prüfen

> **Effizient und mit möglichst wenig Nutzerinteraktion qualitativ hochwertige
> Musik beschaffen (bevorzugt lossless, sonst bestverfügbare lossy Qualität),
> konsistent nach config.yaml organisieren (beets-DB ist die alleinige Wahrheit)
> und über Plexamp bereitstellen.**

- **Zielcheck bei jeder Aktion:** Dient die Änderung direkt diesem Ziel —
  Beschaffung, Organisation oder Bereitstellung mit weniger Interaktion oder
  besserer Qualität? Oder behebt sie nur ein Symptom? Symptom-Fixes nur, wenn
  sie den Weg zum Ziel freimachen; strukturelle Lösungen vorziehen und als
  datierten Scope-Change in SCOPE.md dokumentieren (beschlossen 2026-10-08).
- **Staging-Regel für Beschaffung:** externe Beschaffungs-Engines (aktuell
  MusicGrabber) schreiben ausschließlich nach `<library>/_incoming/…`;
  beets/musik bleibt die einzige Instanz, die die echte Bibliothek schreibt.

## Löschverbot im Bibliotheks-Root (PFLICHT seit 2026-12-03)

Hintergrund: Vorfall 7.7 (5.690 Tracks verloren, 461 Alben mussten neu
beschafft werden) — ein Agent-Batch-Skript löschte Quell-Ordner per
`rmtree /mnt/music/<Name>` und zerstörte dabei den kanonischen Bestand,
weil beets dorthin importiert hatte. Diese Regeln sind HARTE Grenzen:

1. **NIEMALS** `rm -rf`, `shutil.rmtree`, `unlink` o. ä. direkt auf Pfade
   unter dem Bibliotheks-Root (`/mnt/music`) ausführen — außerhalb
   `_incoming/` und `_trash/` ist Löschung durch Agents VERBOTEN.
2. Aufräumarbeiten laufen nur über `musik cleanup` (mit eingebautem
   Library-Guard) oder per **Quarantäne-Move** (`mv` nach
   `/mnt/music/_imported-sources/<name>-<datum>/`), nie per direktem
   Löschen.
3. Vor JEDEM Löschen/Entfernen eines Ordners gilt: `musik guard <pfad>`
   muss Exit 0 liefern (die beets-DB hat keine Rows unter dem Pfad).
   Exit 1 = VETO, nichts löschen oder verschieben.
4. Vor Massen-Eingriffen (Batch-Imports, Dedupe-Apply, großflächige
   Moves): manuellen btrfs-Snapshot ziehen
   (`sudo musik-fs-snapshot pre-import` — siehe PI-SETUP.md, Abschnitt
   Snapshots).
5. **Batch-Integritäts-Gate:** nach jedem Import-/Aufräum-Batch einen
   missing-files-Check fahren (`musik doctor --quick` oder
   `report --verify`); bei der ersten toten Row sofort stoppen, nicht
   weiterbatchen.

## Telegram notifications (important)

The ZCode desktop client runs a Telegram bot ("Zai_zcode_remote", bound to this
workspace). The user reads agent activity on Telegram and may be away from the
screen. Therefore:

- **Never end a turn silently.** The final message of every turn is relayed to
  Telegram, so it must be self-contained: what was done, what happens next.
- **When input, approval, or a decision is needed**, end the turn immediately
  with a short message that states (1) current status, (2) the exact question
  or approval needed, (3) what will happen once answered. Prefer AskUserQuestion
  for choice-type decisions so they can be answered remotely with one tap.
- **Announce long-running work** before starting it (e.g. large imports,
  batch moves) and report the result when it finishes.
- Do not pause mid-task to ask questions that can be resolved with a sensible
  default; batch non-blocking questions for the end-of-turn summary.

Workspace purpose: automated music library management with beets
(config.yaml, MusicBrainz/Discogs/last.fm sources, `_trash` staging area).

## How the Telegram relay actually works (verified in client code 2026-09-02)

The ZCode client sends bot messages **directly** to api.telegram.org from the
desktop process (token stays encrypted locally). The mobile-app relay
(web-remote-control) is a separate path and is NOT involved.

**Important:** the bot only mirrors the task attached to it
(`bot-state.v2.json` → `activeTaskId`). Sessions started in the desktop client
are NOT attached, so their output never reaches Telegram. Attachment happens
only when the user interacts from Telegram:
- Sending any plain message to the bot creates a NEW bot-attached task.
- `/task` lists recent workspace tasks as buttons; tapping one attaches the
  bot to that existing task (relay starts with the next message to the bot).
So: if Telegram notifications for a desktop-started session are expected,
the user must attach it via `/task` in the Telegram chat first.

**Rule for new sessions in this workspace:** only ONE task is mirrored at a
time (the bot's `activeTaskId`). If the user's request suggests they want to
follow along on Telegram (e.g. they say "notify me", "I'm on my phone"), remind
them at the start of the first turn: either message the bot from Telegram
(auto-attaches new tasks), or send `/task` there and tap this session. Then
confirm whether the bot state shows this session as attached.

## Two Telegram bots — do not confuse them

- The **ZCode relay bot** ("Zai_zcode_remote", everything above) mirrors agent
  activity. Client feature, not part of the repo.
- The **musik bot** (`musik bot` → `musik/bot.py`, token in
  `telegram_token.json`, allowlist in config.yaml `musik: bot_allowlist`) is
  the project's own download bot: Spotify/YouTube link in → spotDL/SomeDL →
  beets import → Plex refresh. Runs independently as a service
  (`musik-bot.bat` / `musik-bot.service`). Separate BotFather token.

## This Windows dev box — pitfalls (read before working here)

Dieses Repo wird auch auf einer Windows-10-Box entwickelt. Details und
Pi-Fernbetrieb: **`docs/agents/windows-dev.md`** (Pflichtlektüre für
Windows-Arbeit). Die Top-Fallen in Kürze:

- Kein System-Git (PortableGit unter `%LOCALAPPDATA%\Programs\PortableGit`);
  Bot-Deps + Smokes nur mit `.venv\Scripts\python.exe`; System-Python 3.14
  hat nur User-Site-Pakete, pip-Scripts nicht auf PATH → `python -m <tool>`.
- UAC-Elevation wird standardmäßig abgelehnt; Admin-Arbeit nur über das
  `%TEMP%`-ps1-+-RunAs-Muster (s. windows-dev.md), sonst Befehl dem Nutzer
  übergeben.
- Nicht-triviales Python/PowerShell NIEMALS inline oder per Heredoc —
  immer als Datei schreiben und ausführen (MSYS-Pfadverfälschung,
  Quote-Breche, Heredoc-Abbrüche).
- Parallele Sessions teilen diesen Checkout: vor jedem commit/push
  `git fetch` + HEAD-Vergleich.
- Pi nur per plink mit gepinntem Hostkey und `-pw` (Passwort nur vom
  Nutzer, nie ins Repo); sudo per `echo <pw> | sudo -S`; nie gegen die
  Live-beets-DB arbeiten — Details in windows-dev.md.

## Project skills (must-follow doctrine)

The repo carries six project skills under `.agents/skills/` codifying the
user's working doctrine. They trigger automatically; if work has started
without them, apply them anyway:
- `musik-dev-prinzipien` — consistent music DB comes first; relieve the user
  through automation (automatic acceptance over review); rules must be
  globally applicable, never tuned to a single case.
- `musik-story-workflow` — requirements become stories first (backlog in
  ToDo.md, one story = one commit context), worked through a fixed flow:
  goal check → redundancy check (reuse before build; redundancy only when
  it serves the project goal) → implement → test matrix → docs same-commit
  → tick off + push. Audits yield stories, not ad-hoc fix series.
- `musik-testdaten` — test matrix for every import/tagging/fetch change
  (albums, singles, EPs, top-100/compilations, Spotify + YouTube playlists,
  0-day); when test data is missing, record it in ToDo.md and ask the user
  for links/folders instead of degenerate testing.
- `musik-doku-hygiene` — progress, open tasks, and install docs live ONLY in
  README.md (Windows) / PI-SETUP.md (Unix, same-commit rule) / SCOPE.md
  (dated scope changes) / ToDo.md (open items); delete obsolete test/scratch
  files in the same change that makes them obsolete.
- `musik-plex-ops` — Plex/PMS falltraps for any Plex task: Section-API
  (PUT query-string, wholesale replace, idle-only), scan/plan-scan behavior,
  `.plexignore`, m3u upload matching by file path, server prefs.
- `musik-beets-fallstricke` — beets 2.13/2.14 API falltraps for any code
  touching the library DB, queries, import/dedupe/upgrade paths or tagging:
  library access via musik.paths bootstrap only, autotag via
  `tag_album_compat`, fingerprints never grouped by prefix, asis/`_trash`
  truth over outcome counts.

**Skill quality gate (2026-11-20):** skills are validated with NVIDIA
SkillEvaluator (keyless tier 1) via the user-scope `skill-check` skill —
run it after editing or adding any skill (`.agents/skills` here, or the
user's `~/.zcode/skills`); fix critical/high findings before committing.
A SessionStart hook additionally injects the live skill list into every
session, so the doctrine above is re-surfaced each start.

## Agent skills

### Issue tracker

Issues/Specs leben in `ToDo.md` (EPIC-/Story-Struktur mit Checkboxen) —
kein GitHub Issues, keine `.scratch/`-Dateien. Siehe
`docs/agents/issue-tracker.md`.

### Triage labels

Standard-Vokabular der fünf Triage-Rollen (`needs-triage`, `needs-info`,
`ready-for-agent`, `ready-for-human`, `wontfix`), in ToDo.md als
`[label]`-Marker in der Story-Zeile. Siehe `docs/agents/triage-labels.md`.

### Domain docs

Single-Context: `GLOSSARY.md` + `docs/adr/` im Repo-Root (lazy von
`/domain-modeling` angelegt); SCOPE.md und BEETS-DEVIATION.md gelten als
bestehende Entscheidungsrecords. Siehe `docs/agents/domain.md`.
