# Windows-Entwicklungs-PC — Umgebung, Fallstricke, Fernbetrieb

Pflichtlektüre für Agenten, die auf dieser Windows-10-Box arbeiten. Alles
 hier stammt aus realen Vorfällen (jede Zeile hat sich mindestens einmal
 ausgezahlt). Zugangsdaten/Secrets stehen bewusst NICHT hier — der Nutzer
 übergibt sie persönlich. Stand 2026-12-16.

## Werkzeuge auf dieser Box

- **Kein System-Git.** PortableGit liegt unter
  `%LOCALAPPDATA%\Programs\PortableGit` (`bin\git.exe`; dieses bin\ muss
  für den Git-Credential-Manager auf PATH).
- **Python 3.14** (`C:\Python314`), Pakete im User-Site; pip-Scripts sind
  NICHT auf PATH → immer `python -m <tool>` (z. B. `python -m spotdl`).
  `pip install` in die Projekt-`.venv` funktioniert normal.
- **Bot-Abhängigkeiten und ALLE `manual_tests`-Smokes nur mit
  `.venv\Scripts\python.exe`** — das System-Python fehlen z. B.
  python-telegram-bot.
- Kein Docker, kein WSL, kein `gh` CLI installiert.
- **Adminrechte:** UAC-Dialoge werden standardmäßig abgelehnt/abgebrochen
  (der Nutzer ist oft nicht am Screen; Auto-Cancel nach ~2 min). Admin
  geht nur, wenn der Nutzer am Screen ist: elevierte Arbeit als
  `%TEMP%\*.ps1` schreiben, das in eine Ergebnisdatei loggt, per
  `Start-Process -Verb RunAs -Wait` starten, Ergebnisdatei lesen.
  Ansonsten: exakten Admin-Befehl dem Nutzer übergeben.
- **`os.symlink` braucht Privileg** → verlinkte Ordner in Tests durch
  Patchen von `os.path.realpath` simulieren, nie echte Symlinks bauen.

## Shell-Fallstricke (der große Haufen)

- **Nicht-triviales Python NIEMALS inline:** mehrzeiliges
  `python -c "..."` in `&&`-Ketten no-ops still (Kettenpartner laufen
  nicht); lange Heredocs brechen silent („delimited by end-of-file").
  Immer Datei schreiben (Temp-/tools\-Datei) und `python <datei>`
  ausführen; in generiertem Code keine Backslash-Continuations.
- **PowerShell-One-Liner mit komplexem Quoting brechen** (here-strings
  verlieren Terminator, `@{...}` triggert den Parser, `$_` wird von
  git-bash interpoliert). Zuverlässig: kleine `.ps1`-Datei, inline nur
  einfache Einzel-Statements.
- **MSYS-Pfadverfälschung:** Argumente, die mit `/` beginnen
  (`/api/...`-Muster in git-grep, `/v`, `/r` bei reg.exe/shutdown),
  werden zu `C:/...`-Pfaden umgeschrieben → `MSYS_NO_PATHCONV=1`
  voranstellen, `.ps1`-Datei nutzen, oder `git grep -nF` mit Substrings
  ohne führenden Slash. `taskkill //PID <n> //F` mit doppelten Slashes.
- Git-bash-`/tmp` ist für Windows-python unsichtbar (MSYS-Pfad) →
  Downloads in den Repo-Ordner legen.
- Git-bash-`awk` hat kein `systime()`; Datums-/TSV-Logik in Python.
- **Kein `flock` in git-bash** → Shell-Smokes mit Lock-Semantik nutzen
  env-Overridable-Shims (`MUSIK_FLOCK`, wie `MUSIK_BTRFS` in
  `install.d/lib/musik-fs-snapshot`); der echte-Tool-Fall ist per
  `command -v && uname -s = Linux` auf CI begrenzt.
- **`.bat`-Quirks:** `&&` in `echo`-Text ist Befehlstrenner (escape
  `^&^&`); `%~dp0` nach `shift` verfälscht (vor dem ersten `shift` in
  eine Variable sichern — Muster `import-here.bat`); `:label` in
  geklammerten Blöcken ist illegal → `call :subroutine` + `goto :eof`;
  Drag&drop-Zeilen über ~8k Zeichen kann cmd still verwerfen.
- Hintergrund-python stdout ist block-gepuffert → langlaufende Dienste
  mit `python -u` starten (der Bot macht das).
- Konsole ist cp1252: Umlaut-/Zeichen-Müll nach `python -c` ist meist
  NUR Anzeige-Artefakt; echte Verifikation in eine `%TEMP%`-Datei
  schreiben und lesen.
- `manual_tests/run_smokes.py a b` ANDet seine Filter („no smoke files
  matched", wenn kein File beide Substrings hat) → einen Substring oder
  einzelne Smokes direkt laufen lassen.

## Git-Workflow auf dieser Box

- **Erster GCM-Login braucht eine sichtbare Konsole** (Muster
  `tools\push.bat`); danach ist der Credential gecacht, direkte Pushes
  aus Skripten gehen. Mit `GIT_TERMINAL_PROMPT=0` +
  `GCM_INTERACTIVE=Never` failen Pushes schnell statt zu hängen.
- **Push-Timeout kann serverseitig gelandet sein** → vor dem Retry
  `git ls-remote` prüfen; eigener frischer Commit divergiert →
  `push --force-with-lease`.
- Ship-/Helper-Skripte **nie mit hartcodierter `-m`-Message
  wiederverwenden** (dreimal falsche Message gepusht, 2026-09) — Message
  immer als Parameter.
- **Parallele Agent-Sessions teilen diesen Checkout:** unmittelbar vor
  JEDEM commit/push `git fetch` + HEAD-Vergleich; Dateien, die die
  andere Session anfassen könnte, neu lesen.

## CI (GitHub Actions, öffentliches Repo)

- **Docs-only Commits (`.md`, `.gitignore`) erzeugen KEINEN Run** — der
  Workflow `linux-install-test.yml` hat einen `paths`-Filter
  (install.sh, install.d/**, requirements.txt, musik/**,
  manual_tests/**, workflow-Datei). Kein Run ≠ kaputte CI.
- Status ohne Token über die öffentliche API
  (`api.github.com/repos/.../actions/runs...`); Annotations-Endpoint
  braucht `Accept: application/vnd.github+json` (+ User-Agent). Der
  Workflow druckt Failures als `::error::`-Zeilen → Ursache lesbar ohne
  Log-Zugriff (Log-Download-API: 403 ohne Token, max ~10 Annotationen
  pro Step).
- Review-Subagenten können am Nutzungslimit sterben („Usage limit
  reached") → Fallback: schriftliche Selbstreview entlang Standards +
  Story-Text, im ToDo-Eintrag vermerken.

## Pi-Fernbetrieb (192.168.50.43) — Struktur; Passwort nur vom Nutzer

- **plink nur mit gepinntem Hostkey** (TOFU einmal prüfen, dann jeden
  Aufruf pinnen): `plink -ssh -batch -hostkey
  SHA256:Aoeo68EA1C9kTkLXo+ZB/r/lb3AnjWm+A5oVikUPBUQ -pw <pi-passwort>
  pi@192.168.50.43 …` (pscp nimmt `-hostkey` ebenfalls). Ohne `-pw`
  hängt `-batch` am Password-Prompt. Das Pi-Passwort steht nicht im Repo.
- **sudo:** kein TTY in `-batch` → `echo <pi-passwort> | sudo -S <cmd>`
  (Pi-sudo-Passwort = Pi-Login-Passwort). Fallstricke:
  (1) `echo pw | sudo -S cat > datei` frisst gepiptes stdin → Passwort
  landet als Zeile 1 in der Datei; Dateien in normaler Session schreiben,
  sudo in ZWEITEM Aufruf. (2) `sudo -n` erbt den Credential-Cache aus
  Kindprozessen NICHT (leerer stdout, Fehler nur auf stderr) →
  sudo-Ausgabe in Datei pipen, ohne sudo parsen.
- **Detached-Jobs:** `( cd ~/musik && nohup … & )` hält den plink-Kanal
  offen (lokaler Aufruf hängt bis Job-Ende) → Start in EINEM Aufruf,
  Fortschritt in ZWEITEM kurzen Aufruf pollen. Jede neue plink-Session
  startet in `$HOME` → immer `cd ~/musik &&` voranstellen.
- **Remote-Skripte verteilen:** lokal schreiben, `pscp -hostkey` je
  Datei einzeln hochladen (Batch-Loops können still Dateien überspringen,
  mit `wc -c` verifizieren), in zweitem plink-Aufruf ausführen. Sehr
  lange/escapereiche Heredocs brechen; verschachtelte Quotes in
  plink-Remote-Kommandos ebenso.
- plink-stdout hat CRLF-Zeilenenden → vor diff/comm `tr -d '\r'`.
- **plink-Zeitlimits täuschen:** sudo-Kommandos laufen oft TROTZdem
  durch, wenn der lokale Aufruf am Timeout „hängt" — serverseitigen
  Effekt prüfen (Datei/Service-Status), bevor man annimmt, das
  Kommando sei nicht gelaufen (sonst Risiko der Doppel-Ausführung);
  Zeitlimit großzügig setzen.
- **Große Transfers:** tar-over-ssh statt SMB
  (`tar -cf - <dir> | plink … "tar -xf - -C <dest>"`, je Top-Level-Ordner
  chunked, ~5 MB/s; zwei parallele Worker ≈ doppelt). SMB-Probing von
  dieser Box ist unzuverlässig (Systemfehler 1702 / fehlende
  Credentials) → Share-Verfügbarkeit serverseitig prüfen
  (`sudo smbstatus -S`, `testparm -s`).
- **Pi-Diagnostik:** kein sqlite3/atop/sysstat → `python3 -I` mit
  `sqlite3.connect("file:…?mode=ro", uri=True)`. Plex-Logs (sudo) unter
  `…/Application Support/Plex Media Server/Logs/` enthalten Binäbytes
  (`grep -a`) und Jahreszahlen im Zeitstempel (`Dec 15, 2026 11:49:07`).
- **Live-beets-DB = `/mnt/music/beets-library.db`**; `library.blb` unter
  `/home/pi/musik/` ist toter Leftover (leer/keine items).
  **Nie gegen die Live-DB arbeiten/benchmarken:** DB nach `/dev/shm`
  kopieren und `beets_config["library"]` auf die Kopie zeigen; auch
  Playlist-State + `m3u_dir` in den Bench-Ordner umleiten.
- **Suite auf dem Pi aus isolierter Kopie** (nie im Live-Checkout —
  `smoke_ingest_roots` fährt den echten Spool-Drain ohne Lock):
  `git -C /home/pi/musik archive <commit> | tar -x -C /tmp/x` +
  `echo "{}" > /tmp/x/config.yaml` (Dummy reicht; ohne config.yaml failt
  genau `smoke_guard` — Kopier-Artefakt, nicht Code) + Skripte in /tmp
  brauchen `PYTHONPATH=/home/pi/musik`. Suite synchron mit
  `< /dev/null` laufen lassen oder in zweitem Aufruf pollen.
