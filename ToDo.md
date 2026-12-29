# ToDo — offene Punkte & Story-Backlog

- [x] 2.23 **Watchlist-Upload nach Plex-Scan (29.12.2026)**
  Während eines verschobenen Scans die bisherige Plex-Liste erhalten und
  das Wiederholungslimit erst nach einer tatsächlichen Übertragung belasten.

- [x] 2.22 **Importbelege für Watchlists (29.12.2026)**
  Bei abweichenden Künstlerangaben eindeutige MusicBrainz-Zuordnungen aus
  dem Import derselben Playlist mit dem aktuellen Bestand abgleichen.

- [x] 2.21 **Lücken aller Watchlists prüfen (29.12.2026)**
  Für jede offene Position Quellstatus, beets-Kandidaten und Dateipfad
  vergleichen. Sichere Zuordnungen wiederherstellen, verschiedene Aufnahmen
  getrennt halten und fehlende Aufnahmen separat ausweisen. Alle Listen
  auf dem Pi gegen die geordneten Plex-Pfade prüfen.

**Betriebsstand 28.12.2026** Windows, GitHub und Pi verwenden `main`.
Der geprüfte Code liegt in `a86df94`. Die älteren Hinweise auf lokale
Vorarbeiten und noch ausstehende Deployments dokumentieren den damaligen
Stand. Die Windows-Sicherung vor der Integration liegt lokal unter
`sicherung/windows-2812`.

- [x] 6.20 **Datumsfelder auf allen Plattformen gleich schreiben**
  28.12.2026. In isolierten Importen von Single, Album und EP mit beets
  2.14.1 sowie 2.15.0 bleibt mit MediaFile 0.18.0 das Opus-Datum kompakt.
  Mit 0.17.0 bestehen beide Kombinationen inklusive Quellschutz. Für
  Installationen die geprüfte Kombination von Windows und Pi verwenden.
  Vor einer Anhebung `smoke_import_dates.py` mit FFmpeg ausführen.

- [x] 6.19 **Dekodierung in der Linux-Suite prüfen**
  Lauf 52395055985 bestätigt alle vier Qualitäts- und Upgrade-Tests.
  Im separaten Smoke-Job fehlt FFmpeg für die vollständige Dekodierung.
  Akzeptanz sind grüne Qualitäts- und Upgrade-Tests ohne abgeschwächte Prüfung.

- [x] 6.18 **Überholte CI-Läufe ablösen (28.12.2026)**
  Für denselben Workflow und Branch zählt der jüngste Stand. Unabhängige
  Plattformprüfungen innerhalb eines Laufs bleiben erhalten.

- [x] 6.17 **Linux-Erstinstallation in CI prüfen**
  Ubuntu x64 und ARM64 haben den Erststart und Doctor in Lauf 52394471338 bestanden.
  Für 12.6 muss eine fehlende Datenbank beim Doctor ein Fehler bleiben.
  Vor dem positiven Check eine leere Testbibliothek auf den beiden
  frischen Ubuntu-Runnern initialisieren. Beide Installationsjobs müssen bestehen.

- [x] 6.16 **Integration Windows, GitHub und Pi (28.12.2026)**
  Die Story-Branches und den Windows-Arbeitsstand zusammenführen, isolierte
  Suite auf beiden Plattformen und Linux-CI prüfen, main und Pi abgleichen.
  Akzeptanz ist derselbe Commit auf allen drei Systemen mit laufendem Bot.
  Windows 78/78. Der erste Pi-Test im Archiv zeigte vier Fehler durch
  vorzeitigen Zugriff auf den Zuordnungszähler. Die Prüfung verwendet
  jetzt direkt die Pfade. Ein leerer Bestandsabgleich erhält die alte M3U.
  Abschluss mit 78/78 auf Windows und Linux. Pi 77/78 und erfolgreicher
  Einzeltest nach Ergänzung der simulierten Section-Antwort für 2.20.
  [GitHub-Lauf 52396617755](https://github.com/festivalist/beets-music-enhanced-importer-Z.ai/actions/runs/52396617755)
  mit vier erfolgreichen Jobs inklusive x64-Einzelwiederholung.
  Bot und Monitor aktiv, installierter Timer-Wrapper identisch. Erster
  Timer-Lauf 23:15 bis 23:19 MEZ erfolgreich. Integritätsprüfung anhand
  einer Kopie einschließlich WAL mit 47.116 Titeln in 3.699 Alben,
  keine fehlenden Dateien oder Lesefehler.

*Stand 2026-12-16 — Übergabestand für einen neuen Agenten. Der
Agent-Kontext lebt jetzt komplett im git: AGENTS.md (Doktrin,
Telegram-Hinweise), `.agents/skills/`, `docs/agents/`, PI-SETUP, SCOPE
und diese Datei. Ältere Detail-Historie steht in den Story-Einträgen
unten.*

**Historischer Deploy-Stand Pi (192.168.50.43, ArgonEON; 16.12. ~14:00):**
Checkout auf `47fce70` — **5.9/5.10 deployt + live verifiziert
(16.12. 07:20:** Wrapper `/usr/local/bin/musik-ingest-timer` in der
Unit, echter Lauf Exit 0, Lock-Skip-Maske getestet, b011 endete
sauber mit 103/109 nachgeladen**); 13.4/13.8 ebenfalls deployt**
(a0f0d0d Batch-Zombie-Reconcile + TimeoutStopSec=300; bf91ba6/
47fce70 ⏸️/▶️-Buttons im Monitor, offene Batches immer oben).
Jobs: **b012 + Zweit-Record (18867871, 937280d7) `parked`**
(Fortsetzung: Status → `queued`, nur bei gestopptem Bot);
**b006 (72bede37) `queued` auf das Heavy-Fenster**. Bot, ingest-Timer
und Snapshots (daily/weekly) laufen normal.

**Sonstiger Betriebsstand 16.12.:**
- CI: komplett grün — `smokes` (seit cf230c4) + `install` auf
  `--core-only` umgestellt und grün seit 442e347 (Nutzer-Entscheid
  16.12.: Runner validieren detect/base/musik inkl. der Post-Steps —
  plex/musicgrabber/samba scheitern auf Runnern konstruktiv → Dell-Tag
  8.8, s. dort).
- **22.12.2026 – 24-Stunden-Messung vollständig.** 14.3 abgeschlossen.
  Für 14.1 fehlt der Nachweis von Sprachanalyse bei gleichzeitigem
  großem Musikimport und Wiedergabe. Plex-Einstellungen unverändert.
- **Heute ~22:00 (Heavy-Fenster): Live-Abnahme 13.4** — wenn b006 im
  Heavy-Fenster startet: im Monitor ⏸️ Pause → ~30 s → ▶️ Fortsetzen
  (Batch läuft unbeschädigt weiter = Abnahme bestanden). Danach
  b009/b013 (ebenfalls upgrade-pending) entscheiden; b012 bleibt
  geparkt.
- **14.9-Frist:** Plex-DB-Backup auf dem Pi nur bis ~22.12. aufheben,
  danach Löschen (Story 14.9 unten).
- Kleine Betriebs-Reste ohne eigene Story: TBM-Playlist 2 unmatched
  Tracks (Nutzer-Wunsch: MB-Voll-Retitle); Mothers-Genre „Other" ist
  Teil des laufenden doctor --fix-/lastgenre-Backfills (s. Messung
  oben).
- **Seit dem Morgen-Stand erledigt** (Checkboxen unten): 5.2
  (doctor zählt Staging-Drop-Zonen korrekt, eee832f), 5.8
  (Snapshot-Frist), 7.7-NEU (Alt-Kollektion, Nutzer-Bestätigung,
  d5203a8), 13.4/13.5/13.8, 6.7/6.8-Finale (fefe7df), CI-install
  (--core-only).
- Zugangsdaten (Pi-SSH, Plex-Token, Discogs/Beatport-Tokens, Cookies)
  bewusst NICHT im Repo — Übergabe erfolgt durch den Nutzer persönlich;
  Neuanlage ist in PI-SETUP dokumentiert (inkl. Discogs-user_token-
  Gotcha, PI-SETUP f79a7f1).

**Harte Regeln für jeden neuen Agenten (Details: AGENTS.md + Skill
musik-dev-prinzipien):**
1. Löschverbot im Bibliotheks-Root `/mnt/music` — nie `rm -rf`/`rmtree`
   außerhalb `_incoming/`/`_trash/`; Aufräumen nur via `musik cleanup`
   oder Quarantäne-Move nach `musik guard <pfad>` Exit 0 (Vorfall 7.7).
2. Staging-Regel: externe Beschaffung schreibt nur nach `_incoming/`.
3. Batch-Integritäts-Gate: nach jedem Import-/Aufräum-Batch
   `musik doctor --quick`; bei der ersten toten Row stoppen.
4. btrfs-Snapshot vor Massen-Eingriffen (`sudo musik-fs-snapshot
   pre-import`).

**Historische Folgeaufgaben vom 16.12.2026** (Codebasis `01e8615`).
Bestand absichern (12.4–12.6, 12.8 und 5.14 lokal erledigt), weiter mit
Zuordnung und Ersatz (3.4–3.6, 4.6 und 6.10–6.11 lokal erledigt). 2.12 ist seit dem
17.12. lokal umgesetzt und isoliert geprüft. P0 kennzeichnet
kritische Schutz- und Zuordnungsfehler, P1 hohe und P2 mittlere
Priorität. 14.10–14.11 sind Mess- und Optimierungsaufträge. Die
Testbeispiele stammen aus isolierten Versuchen, ohne Live-Abnahme.
Bestehende Betriebs- und Snapshot-Regeln gelten weiterhin.

**Einstieg für eine neue Codex-Sitzung zu diesen 39 Stories**
Die Story-ID genügt als Einstieg in diesem Arbeitsverzeichnis. Zuerst
`AGENTS.md`, Projekt-Skills und den vollständigen Eintrag lesen. Zeilen
beziehen sich auf `01e8615`. Funktionen und verknüpfte Stories am aktuellen
Stand prüfen. Pro Auftrag eine Story bearbeiten. Der genannte Test unter
`manual_tests/` ist ein Einstieg, „neu“ ein Vorschlag. Den Fehler zuerst
isoliert reproduzieren und die Abnahme als Regressionstest festhalten.
Testdaten und State temporär halten, keine Live-Dienste oder echte Bibliothek
verwenden. Offene Linux- oder Hardware-Abnahmen ausdrücklich vermerken.
Die Modellwahl ist eine Empfehlung vom 16.12.2026 für GPT-6.2 und 6.1.

## EPIC 4 — Review-Friktion senken (parallel, unabhängig von MusicGrabber)

- [x] 4.1 Mittleres Band — **abgeschlossen als Analyse 2026-10-08 mit klarem
      Befund**: Die contradiction rule (seit 2026-09-17) deckt den Fall schon
      ab. Offline-Replay der 53 Review-Units mit Kandidaten: **51/53 → asis**,
      2 bleiben korrekt in Review (SCOPE-§5.3-Schutz greift: Dexy's
      different-recording-Veto d=0.055, Style Council Titel-Mismatch d=0.18).
      Zielcheck: eine zusätzliche Mittelband-Regel wäre redundant geworden —
      nicht gebaut. Offen: Re-Decide des Pi-Bestands, sobald erreichbar
      (`musik.py import --status review` + `asis --pending`)
- [x] 4.2 Fetch-Units direkt asis — Tier-3 prüft für `fetch-…`-Units keine
      Ordner-Korroboration mehr (Job-Ordner ist Metadaten, Playlist-Tags pro
      Track autoritativ) → Playlist-Links laufen zur Import-Zeit als asis
      durch, kein Review-Umweg (session.py + smoke_tier3.py + Doku).
      **Offener Live-Test auf dem Pi** (git pull + Bot-Restart, dann Spotify-
      UND YouTube-Playlist-Link schicken): beide müssen ohne Interaktion
      durchlaufen und als Plex-Playlist landen (Testmatrix-Fälle)
- [x] 4.3 Review-Sichtbarkeit — review.csv führt jetzt mit `unit`-
      Identitätsspalte („Artist - Album (N Tracks)") + Kurz-`blocker`,
      `unit_path` bleibt als Apply-Schlüssel hinten (ToDo-Alt-Item #3).
      Nutzer-Check beim nächsten Review offen
- [x] 4.4 Bestandsabbau Windows **erledigt 2026-10-08**: scan retired jetzt
      Review/Unmatched/Network-Units, deren Dateien vollständig weg sind
      (→ `ignored`, reversibel) — Lauf über alle Stale-Roots: 52 Units
      retired, 32 tote Pending-Zeilen gelöscht, 2 echte Review-Fälle
      bleiben bewusst (s. 4.1). Pi-Stock-Check **nachgeholt 2026-10-16** →
      Befunde als 4.5/6.9
- [x] 4.5 Review-Queue auf dem Pi hat keinen Verbraucher + Contradiction-
      Rule feuert nicht + Multi-Disc-asis-Lücke — **Befund 2026-10-16**:
      drei per drop-here.bat gekommene Greatest-Hits-Alben (Clapton/Tom
      Jones/Judas-Priest-Tribute, 12.10.) lagen 4 Tage in
      `_incoming/windows`. Drei geschichtete Ursachen: (1) Decider setzte
      sie auf `review` („below auto-accept confidence") statt der
      **ERLEDIGT 2026-11-16 (nachgetragen; Ursachen alle behoben):**
      (1) Contradiction-Regel feuert live (13.11.-Journal: „all top
      candidates contradict the tags — imported as-is" bei Fetch-Units),
      (2) Multi-Disc-asis-Lücke behoben (16.10: Album vereinheitlichen +
      discnumber), (3) Review-Queue-Verbraucher = Import-Monitor (9.5,
      13.11. Nutzer-live) + asis-Fallback. Box nachgetragen
      (Checkbox-Hygiene). | Original: 
      2026-09-17-Policy folgend as-is zu übernehmen — Tom Jones bekam den
      NACHWEISLICH falschen Kandidaten („Gold" 2005 statt GH 2009), das
      Tribute den echten Judas-Priest-Kandidaten, The Coral (1001-#0950)
      sogar „Coldplay" — alles klare Contradiction-Signale; die Regel
      greift offenbar NICHT, wenn schon die Distanz-Schwelle zuschlägt.
      (2) Multi-Disc-Lücke im asis-Pfad: beide 2CD-Rips tragen pro CD
      unterschiedliche Album-Tags („… CD1"/„… CD2") → `tags_complete`
      meldet „inconsistent album tags across files" → asis-Fallback des
      Ingest meldete jeden Zyklus „0 tag-complete unit(s) eligible" und
      auch `asis --unit` griff nicht; Multi-Disc-Units mit per-CD-Tags
      sind im asis-Pfad strukturell nie wählbar. (3) Review-Units haben
      im 15-min-Ingest keinen Verbraucher (import-Filter ignoriert sie).
      **Behoben 2026-10-16 (Betrieb, nicht Code):** Tag-Normalisierung
      pro Unit (Album-Tag vereinheitlicht, discnumber 1/2 gesetzt, Jahr
      aus Ordnernamen) + `asis --unit` Echtlauf als Waiter-Skript
      (Timer stop → Zyklus-Ende abwarten → fix+asis → Plex-Scan → Timer
      an; Log state/asis-fix3.log); Tribute bleibt bewusst in Review
      (Nutzer-Entscheidung 2026-10-16). Stories daraus: (a) Decider-
      Contradiction-Erkennung auch auf Distanz-Review-Fälle anwenden,
      (b) Multi-Disc-Erkennung in `tags_complete` (per-CD-Album-Konsistenz
      + discnumber genügt), (c) Policy-konformer automatischer asis-
      Fallback für eindeutig widersprüchliche Review-Units im Ingest
      (SCOPE-§5.3-Schutzfälle weiter ausgenommen)

- [x] 4.6 **P0 Künstlerprüfung auf die beets-Quelle stützen**
      Folge zu 4.5. `musik/session.py:165–178,297–346,363–378` liest `cur_artist`,
      der Test `manual_tests/smoke_decider.py:47` setzt ihn selbst. beets 2.14.1
      liefert `task.source.artist` (`importer/tasks.py:259–261,559–567`). Reale
      ImportTasks mit Tags Alpha/Home, Ordner und Kandidat Zebra/Home und gleichen
      Titeln ergaben bei 4/12/24 Tracks dreimal Apply. Mit übergebenem Alpha dreimal
      Skip.
      **Abnahme** Quellkünstler und Album über den tatsächlich unterstützten Vertrag
      lesen. Echte Tasks mit simuliertem Katalog, Distanzgrenze 0,25 und obigem
      Konflikt dürfen nie automatisch umtaggen. Eindeutige Übereinstimmung, VA und
      fehlende Tags als Kontrollen.
      **Umsetzung** `Decider.decide_album` mit echter beets-Quelle prüfen. Die 4, 12
      und 24 Titel dauern jeweils 180 s. Nur die Suche simulieren, kein künstliches
      `cur_artist` setzen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_decider.py`
      **17.12.2026** Künstler und Album kommen aus `task.source.artist`
      und `task.source.name`. Der Ordner dient bei fehlendem Künstler als
      Ersatz. `smoke_decider_source.py` nutzt 180-s-FLACs, echte ImportTasks
      und den beets-Abgleich mit simuliertem Katalog. Alpha gegen Zebra
      wechselte bei 4/12/24 Titeln von Apply zu Review (Distanzen 0,1714,
      0,0800 und 0,0444). Kontrollen für eindeutige Treffer, VA, fehlende
      Tags, abweichenden Albumtitel und eigene Tags bestanden.
      Windows im isolierten Arbeitsstand 51/51 Smokes (139,3 s),
      Debian-VM 3/3 (Decider, beets-Quelle, VA). Kein Live-Lauf.

- [x] 4.7 **P1 Importauswahl auch in Folgerunden einhalten**
      **18.12.2026 unter Windows geprüft.** Fremde Retries und Umzug eines
      älteren Albums reproduziert. Folgerunden verwenden die Erstauswahl.
      As-is ergänzt das fehlende Originaljahr am beets-Task vor dem Anlegen
      der IDs. Der globale Jahres- und Umzugsnachlauf entfällt.
      `smoke_import_scope.py` prüft Auswahl, Limit, Ausschlüsse, explizites
      Retry sowie echte WAV-Importe als Album und Single mit und ohne
      Autotagging. Vorhandenes Originaljahr, fremde Rows und Pfade bleiben
      unverändert. Alle 45 Smoke-Tests auf Basis von `38426d3` mit Story
      4.7 unter Windows bestanden. Linux/Pi offen.
      `musik/engine.py:415–436,565–596` selektiert zuerst mit Filtern, wiederholt
      dann global `network`. Test mit only=want, exclude=other und limit=1 erreichte
      want und other. Auch der Jahresnachlauf kann über alle passenden Alben laufen
      (`musik/engine.py:373–411`), obwohl nur ein Teil beauftragt ist.
      **Abnahme** Retry-Menge an die tatsächlich gewählten Units binden.
      Jahreskorrekturen und Umzüge auf betroffene IDs beschränken. Bei fremder
      Network-Unit und älterem As-is-Bestand bleiben Status, Tags und Pfade
      außerhalb der Auswahl konstant.
      **Umsetzung** In `cmd_import` die IDs der Erstauswahl mit Retry und
      `_rehome_after_asis` abgleichen. `cmd_retry` als ausdrücklich angeforderte
      Wiederholung separat prüfen.
      **Codex** GPT-6.2 Sol · `high` · Test neu `smoke_import_scope.py`

- [x] 4.8 **P1 Ausfälle von leeren Suchergebnissen unterscheiden**
      **18.12.2026 unter Windows geprüft.** Ohne verlässlichen Treffer
      bleiben Quellenfehler nach den Wiederholungen auf `network`.
      Fetch und Ingest lassen diese Units liegen. Geprüfte Zweitquelle,
      echte Leersuche bei 0-day und explizites As-is bleiben möglich.
      MusicGrabber-Suchfehler lassen den Upgrade-Batch offen. Nach einem
      Job-Timeout startet der Lauf keinen weiteren Download.
      45/45 Smoke-Tests auf Basis von 4.7 bestanden, zusätzlich erweiterte
      Upgrade-Tests grün. Linux/Pi offen.
      `musik/session.py:144–162` klassifizierte im beets-Fehlerhandler einen
      simulierten Timeout bei MB als `network`, bei Discogs als `unmatched`.
      `musik/upgrades.py:484–504` meldete `no-source`. Selbst `network` gelangte
      über `musik/ingest.py:575–581`, `musik/fetch.py:899–902`,
      `musik/asis.py:344–407` mit vollständigen Tags in die automatische
      As-is-Auswahl. Eine leere Testsession genügte für `asis`.
      **Abnahme** Quellenfehler einschließlich 401/429 und Timeout bis zum
      Entscheider erhalten. Bei ungeklärtem Ausfall ohne verlässlichen Treffer
      begrenzt wiederholen und nicht automatisch finalisieren. Echte Leersuche mit
      0-day, explizites As-is, funktionierende Zweitquelle und VA getrennt prüfen.
      **Umsetzung** `NetworkErrorRecorder` und `_classify_empty` mit dem
      beets-Fehlerhandler prüfen. Den automatischen Weg bis `cmd_asis` und den
      ausdrücklich gewählten As-is-Aufruf getrennt durchlaufen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_tier3.py`

- [x] 4.9 [ready-for-agent] **P1 Kompaktes Datum im Jahresfeld beim Import erkennen**
      E2E am 22.12.2026 auf einer beets-Kopie. 246 Opus-Einträge haben ein
      gültiges achtstelliges Kalenderdatum als `year` (206 Singles, 40 Albumtitel).
      Darunter alle drei Singles der Musiktipps vom 20.12. Der As-is-Import
      reproduziert z. B. `20261218 - To The Ground.opus` im Singles-Pfad.
      **Abnahme** Herkunft des Datums prüfen. Gültige kompakte Datumswerte
      bei Singles und Alben in Jahr, Monat und Tag aufteilen, ohne vorhandene
      korrekte Werte zu überschreiben. Ungültige Daten und vierstellige Jahre
      separat testen. Tags, DB und Zielpfade nach Wiederholung vergleichen.
      Für den Bestand zuerst einen Bericht über betroffene IDs und Pfade erstellen.
      **Erledigt 22.12.2026** MediaFile liest DATE ohne Trenner als Jahr.
      As-is normalisiert beide Datumsfelder vor der Pfadbildung. Mit write
      werden die betroffenen Tags am Ziel aktualisiert. Opus-Singles, Album
      und EP zweimal auf Windows und Pi importiert, inklusive Schaltjahr,
      Originaljahr und unveränderter Quelle. Bestehende Dateien nur geprüft.
      Bericht reports/importdatum-20261222.csv mit 248 IDs, davon zwei
      ausschließlich beim Originaljahr betroffen.

## EPIC 1 — MusicGrabber auf dem Pi (Beschaffungs-Engine Nr. 2)

- [x] 1.1 Deployment Pi/Docker — **ausgeführt 2026-10-08 per SSH**:
      docker.io (Debian) + Compose-v2-Plugin-Binary (trixie hat kein
      docker-compose-v2-Paket → PI-SETUP 9.1 entsprechend korrigiert),
      Compose-YAML-Fix (Doppelpunkt im Interpolationsfehlertext),
      Staging `/mnt/music/_incoming/musicgrabber` angelegt, `.env` mit
      generiertem API-Key (PUID 1000), Container Up + HTTP 200, Mounts
      verifiziert (nur Staging + /data). Offen aus 9.5: erster UI-Download
      + ffprobe-Check (Nutzer), Settings-Tab-Feinkonfiguration (= 1.2)
- [x] 1.2 Quellen & Qualität konfigurieren: Monochrome (FLAC) + YouTube +
      SoundCloud + FreeMp3Cloud aktiv, MIN_AUDIO_BITRATE an lossless-first
      anpassen, YouTube-Cookies hinterlegen; Telegram-Notify nur mit separatem
      Bot-Token (Polling/Webhook-Konflikt mit musik-bot) — sonst verzichten
      **ERLEDIGT (Stand 2026-11-16):** Quellen aktiv + Monochrome-FLAC
      (seit MG 4.5.4 robuster); Cookie-Überwachung LIVE seit 14.11.
      (musik/cookies.py: Session-Prüfung alle 6 h — GET youtube.com/
      account mit dem Jar, 200=fresh / Google-Redirect=stale;
      Telegram-Warnung an die Allowlist bei fresh→stale-Kante;
      Monitor-Kopf „🍪 frisch/⚠️ ABGELAUFEN"; siehe auch 5.18).
      cookies.txt vom Nutzer 13.11. erneuert — Live-Check „fresh",
      somedl End-to-End 256 kbps AAC (itag 141) verifiziert; die
      ~130-kbps-Batches von 13.11. waren Stand VOR dem Refresh.
      **Optionaler Mikrorest (parkt):** MIN_AUDIO_BITRATE-Tuning —
      gehört thematisch zu 3.3 (Upgrade-Report).
- [x] 1.3 Abnahme gegen Testmatrix (musik-testdaten): Single-Suche, Album-Link,
      Spotify-Playlist-Link, YouTube-Playlist-Link, 0-day ohne MB-Eintrag —
      jeweils: landet im Staging, Tagging-Qualität, ffprobe-Bitrate; Ergebnis
      protokollieren
      **ERLEDIGT 2026-11-13/14 (Protokoll: reports/acceptance-1.3.md):**
      Alle 5 Zeilen gegen den 11.1-Stack (MG 4.5.3→4.5.4, spotdl 4.6.0,
      yt-dlp 2026.10.26) gefahren. **1 Single-Suche** Turnstile – Never
      Enough: MG/jiosaavn AAC 317 kbps ✓ (Behauptung 320, Abw. ~1 %),
      Junk-Tags → 10.3-Guard korrekt im Review → Abschluss via Monitor-
      Apply accept2 (K2) — **9.5/9.10 erstmals live abgenommen**; Lehre:
      accept/accept2 liest unit.candidates (Task-Raum), Override mit
      file_results-Recording-IDs scheitert sauber. **2 Album-Link**
      Chastity Belt – All My Friends (2026, YT-Music-Link): 11/11 asis
      AAC 255 kbps (MB kennt 2026 nicht); re-home-Welle „moved 3588
      items" = regulärer original_year-Fill, Integrität 25.599 Items/
      0 fehlende Dateien. **3 Spotify-Playlist** „Klare Kante" (75):
      geladen ✓, durch Nutzer-Restart unterbrochen → 11.6-Recovery ✓,
      Re-Import ohne Re-Download per `ingest --root` (Timer kennt
      fetch-dirs nicht); 74/75 als Singletons, Tags gut; Qualität
      ~130 kbps = Stand vor dem Nutzer-Cookie-Refresh (kein Kette-
      Defekt — 14.11. 256 kbps live verifiziert); GOTCHA: ingest --root
      als root macht state.json root-owned → bot_http PermissionError,
      chown nachziehen/als pi fahren. **4 YouTube-Kette** durch 2
      abgedeckt (identisches Routing). **5 0-day** QOTSA „Run Away
      From The Mob" + Album „Perfecth" (2026): Single **auto/direct**
      (MB war schneller als der 0-day-Gedanke), Album **asis/fetch**
      („sources don't know these tracks") — damit BEIDE Frisch-Release-
      Pfade der Matrix abgedeckt; FLAC ~846 kbps, Perfecth 10 Tracks
      alsis, Bibliothek-Rows verifiziert. Rest offener Punkte: Klare-
      Kante-256k-Upgrade + Frankie/Spool-Flush laufen (siehe 3.1-Stand
      + Hintergrund-Wächter), 3.1-Tick nach 24-h-Refresh-Beweis.

## EPIC 2 — Ingest-Kette MG-Staging → beets → Plexamp

- [x] 2.1 `musik ingest --root` (Kette aus `fetch --import` ohne
      Download-Teil: scan → prepare → import → asis → cleanup → enrich →
      Plex-Refresh) + systemd-Timer auf dem Pi (15 min, flock) + Telegram-Abschlussbericht —
      **code-fertig 2026-10-08, Deploy/Erstlauf läuft**; MG-Staging gilt
      jetzt als Downloader-Staging (from_fetch erkennt musicgrabber-Pfade,
      per-Track-Albumtags autoritativ); smoke_tier3 Fall 6 deckt das ab
- [x] 2.2 MG-Playlists-M3U (`Playlists/…` im Staging) in die playlists-Kette
      einspeisen (prepare/build/matching/Plex-Upload, Nachzügler rebuild);
      smoke_playlists um MG-M3U-Fall erweitern
      **ERLEDIGT 2026-10-21:** `playlists.prepare_mg()` (Name+Reihenfolge
      aus MGs eigener M3U, sonst Tags alphabetisch als Fallback) +
      `_mg_playlist_plans()` im Ingest: Units unter
      `musicgrabber/Playlists/<Name>/` werden zu Singletons gesplittet
      (nicht als VA-Album importiert, Hint mg-playlist), Specs werden vor
      dem Import geschnappt (item_id-Snapshot), nach dem asis-Lauf
      build() + nach dem Plex-Refresh upload(). Nachzügler laufen über das
      bestehende rebuild() (job_dir=MG-Ordner ist der Schlüssel).
      Synergie: die 2.3-Singleton-Dedup greift bei Playlist-Re-Downloads.
      smoke_playlists Fall 9 (m3u-Order, Build, alphabetischer Fallback).
      PI-SETUP 9.4: „Create M3U" in MG aktivieren für echte Reihenfolge.
- [x] 2.3 Duplikat-/Qualitätsgrenzstelle absichern + dokumentieren: MG-Downloads
      vorhandener Alben laufen durch `fetch.prepare_units` (Gap-Fill, _trash mit
      Manifest); MG-Library-Index zeigt NICHT auf die echte Bibliothek.
      Live-Befund 2.5-Probe (Here We Stand): Doppel-Tracknummern im MG-
      Release (Mistress Mabel #6+#17, Look Out Sunshine #4+#18) legten 2
      mindere Duplikate INS Album statt in _trash (manuell geräumt) —
      Gap-Fill sollte Items mit identischem Titel/Tracknr. desselben Albums
      der Qualitätsvergleich unterziehen. Live-Befund 2026-10-10: Cross-
      Engine-Dedup greift bei SINGLETONS nicht (Do Wrong Right als YouTube-
      Fallback-Singleton UND MG-320k-Singleton parallel in der DB, kein
      Trash-Eintrag; manuell geräumt) — Singleton-Neuimport sollte per
      artist+title-Fingerprint gegen vorhandene Singletons verglichen werden
      **ERLEDIGT 2026-10-21:** `MusikSession._singleton_dupe` (choose_item,
      greift für den Singleton-Import, direkte Albumergänzungen siehe 2.12): Vergleich
      gegen die Bibliothek per normalisiertem Artist+Title mit 15-s-
      Dauergrace (andere Aufnahmen desselben Titels passen durch);
      Qualitätsverlierer → _trash/duplicate, besserer Neuzugang ersetzt den
      gehaltenen Item (alter Trash+DB-Remove wie im Duplicate-Action-Pfad).
      Status „duplicate" faltet im Singleton-Aggregat. smoke_decider Fall 5.
      Doku: README „Duplicate boundaries". Grenze dokumentiert: echt
      verschiedene Aufnahmen mit identischem Artist+Title erkennt nur
      `dedupe --fingerprint`.
- [x] 2.4 Bot-Routing Freitext → MG-API mit Fallback — **2026-10-08**:
      `musik/musicgrabber.py` (dünner Client: available/search/download/
      wait_for_job; Fehlerklassen MGUnavailable/MGNoResults/MGJobFailed;
      Auswahl-Regel: Artist-Token-Guard gegen Cover-Rang-1, dann MG-Ranking),
      Bot routet Freitext zu MG mit sofortigem ingest nach Download,
      Links unverändert auf spotDL/SomeDL; automatischer Fallback mit
      Grund-Meldung; smoke_musicgrabber.py mit echten API-Fixtures;
      setup.py-Template + PI-SETUP 9.8 (inkl. Crash-Loop-Troubleshooting)
- [x] 2.5 Track-Anfrage → Album-Angebot via MG (Top-3 inkl. neuester) —
      **2026-10-09**: nach Freitext-Track-Import Inline-Buttons mit den
      MB-Kandidaten (releases.track_album_candidates: Recording-Suche →
      Album/EP-RGs, Kompilationen/Live/Singles gefiltert, Cover-Guard,
      neueste RG garantiert, ASCII→Umlaut-Fallback „Eisbaer");
      Tap → MG-Albumpipeline (resolve-release-group → albums/download →
      bulk-import-Status, alles live gegen 4.3.0 verifiziert) → sofortiger
      ingest → Entfernung des Singletons (seit 2.10 aufgehoben). Teilerfolge
      namentlich gemeldet; kein stiller Lossy-Abstieg (Spotify-Link-
      Hinweis); /status zeigt MG-Live-Zähler; Config album_offer/
      album_job_timeout; smokes: track_album_candidates + album_offer +
      musicgrabber-Albumbfälle; README + PI-SETUP 9.9; Live-Probe: Here
      We Stand 13→18er-Release (Gap-Fill + 3× FLAC-Ersatz), 2 minder-
      qualitative Duplikate als Known-Edge an EPIC 2.3 gemeldet.
      **Nachbesserung (Nutzer-Feedback Bowie „Heroes"):** 5 statt 3
      Vorschläge, Soundtracks gefiltert (2009er OST rangierte über dem
      1977er Album), Jahre per gebündeltem rgid-Lookup nachgereicht
      (Recording-Suche liefert first-release-date kaum) + autoritatives
      Re-Filtern, Ranking Score→Reissue-Gewicht→Jahr aufsteigend
      (Original zuerst; MB-Scores großer Kataloge sind 100-Gleichstände).
      **Zwischenfall 2026-10-10 („/music/Singles" ENOENT):** cleanup
      räumte geleerte MG-Staging-Anker weg → alle MG-Track-Jobs
      scheiterten, Fallback-Imports bekamen kein Album-Angebot; gefixt:
      keep_root schont Top-Level-Ordner, `ensure_staging_layout()` heilt
      vor jedem Download/nach jedem Ingest, Angebot jetzt engine-
      unabhängig (auch im Fallback-Pfad); smoke_cleanup_staging.py neu
- [x] 2.7 Fetch-Playlist-Recovery + echte Spotify-Playlist-Namen — **2026-11-18**:
      (a) Recovery dreistufig, ohne Nutzerinteraktion und ohne Re-Download:
      (1) Job-Record merkt sein Staging (`staging_dir`, via on_job_dir
      BEVOR der Download läuft) und jede Fetch-Mappe trägt `_fetch_job.json`
      (Query/Kind — cleanup archiviert den Marker mit der leeren Mappe);
      (2) der Ingest-Timer ist playlist-bewusst für `fetch-…`-Dirs
      (dieselbe prepare/build/upload-Kette wie die Bot-Route, Sidecar
      bevorzugt, sonst oEmbed-Name + mtime-Ordnung) — der Interrupt-Fall
      heilt sich im nächsten 15-min-Zyklus selbst; (3) 11.6-Bounce:
      recover_interrupted bounct gekillte Fetch-Jobs (resume=True) mit
      erhaltener Mappe → Worker setzt im GLEICHEN Ordner fort
      (run_fetch(resume_dir) — Downloader skippen vorhandene Dateien) oder
      — Staging schon weg, Playlist-State unuploaded — holt nur den Upload
      nach (state_for_job); „Link erneut schicken" nur noch für echte
      Verlustfälle (auch Smoke).
      (b) Namen: Spotify ohne Sidecar → echter Titel per Spotify-oEmbed
      (authfrei, live verifiziert 37i9dQZF1DXcBWIGoYBM5M → „Today's Top
      Hits"; MG-Watchlist-Zuordnung bewusst NICHT gebaut — oEmbed ist
      global und ohne Pi-Container-Abhängigkeit); Bestands-/Leak-States
      mit `spotify-<id>`-Namen werden beim Upload einmalig umbenannt.
      Umbenennung idempotent: m3u-DATEI-Pfad bleibt über Namensänderungen
      stabil (write_m3u(prev_m3u)) → Plex-Re-Upload ERSETZT statt zweite
      Playlist (upload_playlist matched per Pfad). KK-GOTCHA verankert:
      Playlist-Matches nur auf Items mit existierender Datei
      (_items_since Stale-Filter). prepare-Gate: Sidecar-Anwesenheit ist
      Playlist-Beweis auch ohne Query (Pre-Marker-Resume).
      Smoke: manual_tests/smoke_playlist_recovery.py (28/28 Suite grün;
      Matrix Spotify/YT-Name, Interrupt+Recovery, Umbenennung idempotent —
      netzfrei gemockt, oEmbed-Live-Probe in der Story). README
      „Playlist links"/Recovery-Absatz, PI-SETUP 9.10. Offen für die
      Abnahme: Live-End-to-End (Spotify-Playlist-Link + Restart-Mitten-
      im-Job) am nächsten echten Playlist-Request — KK selbst ist längst
      75/75 in Plex.
- [x] 2.9 MG-Watchlist ohne Playlists-Dir → keine Plex-Playlist
      + Matcher-/Integrity-Lücken — **ERLEDIGT 2026-11-18** (Befund:
      „Techno Beats Mix", Spotify 37i9dQZF1EIhi15O2hEGJA, 50 Tracks,
      Nutzer-Anlage mit use_playlists_dir=0):
      (a) `_watchlist_playlist_plans()` im Ingest: für ALLE enabled
      Watchlists kommen Name+volle Track-Ordnung direkt aus MGs
      Watched-API (GET /api/watched-playlists[/id/tracks]) — egal, wo
      MG die Dateien abgelegt hat und unabhängig von MGs m3u-
      Regeneration; gleiche State-Benennung wie 2.2 (mg-<Name>) →
      idempotent. Die Watchlist-Spec SUPERSEDET die 2.2-Pläne desselben
      Namens (2.2 bleibt für den Singleton-Split + Nicht-Watchlist-
      Dirs); Steady-State-Gate: nur planen, wenn State fehlt/unvoll-
      ständig (neue Downloads)/unmatched (Heal) — sonst nur 2 kleine
      API-Calls pro Zyklus; leerer Erst-Build (noch nichts importiert)
      wird nicht hochgeladen, der State heilt nach. MG-unreachable
      degradiert zu []. **Lehre aus dem 16:00-Lauf:** die Erstfassung
      gate'te auf use_playlists_dir=0 + pending>0 und überließ
      dir=1-Watchlists stillschweigend der 2.2-Maschinerie — die im
      großen Zyklus keinen Plan lieferte (leer, ohne Log-Zeile);
      Watchlist-API als alleinige Spec-Quelle ist die robustere Regel.
      Übergang vorab: Watchlist per PUT auf use_playlists_dir=1
      gestellt, Übergangs-Playlist manuell aus der archivierten m3u
      gebaut (43/50 live in Plexamp).
      (b) Matcher in playlists._score um zwei Regeln erweitert
      (jeweils +3, nur wenn <3): Mid-Titel-Varianten (Common-Präfix
      ≥12 + kompatible Rest-Schwänze — „… - Techno Mix" vs „…
      (Extended Techno Mix)", live 1 Match gewonnen) und
      Featuring-Credits (Entry „X (feat. Y)" vs MB-kanonisch „X",
      Live-Fall „Amor (feat. CERES)"). smoke_playlists 3b.
      (c) 3 Credit-Mismatch-Fails (Disney-/„feat./&"-Varianten)
      GEHEILT per MGs eigener match-API: beste verworfene Kopien aus
      MGs .trash nach Playlists/<Name>/ kopiert (267–271k opus /
      256k m4a — alles über der Linie) und gegen
      /music/…-Pfade gematcht → MG-Buchstellung geführt, Dateien
      gehen durch den normalen Ingest (Tags mit Varianten-Credit —
      der (b)-Präfix-Match ordnet sie der Playlist zu).
      (d) downloaded_count-Schrumpfung nach Ingest-Move als
      Normalzustand bestätigt und durch die Matches geheilt
      (15→36/50, unresolved 15→1); m3u-Regeneration-Ordnungsrisiko
      (Multi-Wellen-Append) ist durch (a) wurzelaufgelöst — die API
      liefert IMMER die volle Playlist-Ordnung.
      (e) 5 Opus 128–133k (<200k): retry-track je Track angestoßen
      (MG sucht neu, landet jetzt in Playlists/<Name>/) → der nächste
      Ingest-Import entscheidet per 2.8-Dupe-Check (bessere Kopie
      ersetzt, gleiche Quelle wird als Dupe verworfen). **Verifiziert
      live:** FOVOS 128k → Opus 260k ersetzt (Mechanik funktioniert
      Ende-zu-Ende), HYPERKID/KXXMA/Ordinary Kid/STVW behalten ihre
      ~130k-Kopien (MG lieferte erneut nur YouTube-opus — Ersatz-
      Downloads korrekt als Dupe verworfen; beste verfügbare Qualität).
      **Endstand Techno Beats Mix: 48/50 in Plexamp** (2 Einträge
      unmatched wegen MB-Retags mit Voll-Retitle — „Montagem Coral"
      statt des YT-Titels; Titel-Fuzzy-Grenze, kein Datenverlust —
      beide Tracks sind in der Bibliothek). KK unberührt 75/75.
      mg-<Name>-States existieren für beide Watchlists (Steady-State-
      Gate ab jetzt aktiv). Smoke: smoke_playlist_recovery Fall 11
      (Watchlist-Pläne: supersede, steady-state, heal, MG-down),
      smoke_playlists 3b (beide Matcher-Regeln + Negativfall); Suite
      28/28 auf Win und Pi. PI-SETUP 9.4-Watchlist-Absatz ergänzt.

- [x] 2.10 **P0 Albumangebot darf keinen Bestand direkt löschen**
      `musik/bot.py:736–765,792–821,880–910` sucht den jüngsten
      Artist-/Titel-Treffer ohne Bindung an die Anfrage oder Prüfung auf fehlende
      album_id. Ein echtes Testalbum lieferte seine Album-Row. MG meldete im Test
      abgeschlossen bei 0/10, der Lock-Versuch lieferte False. Trotzdem folgten
      `remove(delete=True)` am Testdouble und `done` außerhalb des Locks. Auch
      `manual_tests/smoke_album_offer.py:113–128` erlaubt Löschung bei Teilresultat.
      **Abnahme** Direktes Löschen entfernen. Bestand bewahren, allenfalls die
      eindeutig zugeordnete Einzelkopie nach bestätigtem, lesbarem und mindestens
      gleichwertigem Ersatz unter Lock per protokollierter Quarantäne ablösen. Bei
      busy, 0/10, fehlendem Zieltrack bei 11/12, gleicher Schreibweise anderer
      Aufnahme und Album-Row bleiben Datei und DB unverändert. Kein falsches `done`.
      **Umsetzung** In `_execute_album` zuerst die unbedingte Entfernung verhindern.
      Bis ein Ersatz gemäß 2.11 nachweisbar ist, bleibt der Bestand erhalten.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_album_offer.py`
      **Erledigt 2026-12-16, lokal.** Mit temporärer beets-DB und WAV-Dateien
      vor dem Fix reproduziert. Bei 0/10 und belegtem Lock verschwand der
      Albumtrack, bei 11/12 ohne Zieltrack die Single, jeweils mit `done`.
      Der Bot verwendet nur noch eine eindeutige Künstler-MBID als Suchhilfe.
      Albumangebote enthalten keine Item-ID, alte IDs bleiben wirkungslos.
      Der Job speichert Typ und Angebot gemeinsam. Der Ingest läuft nur bei
      neuen Downloads unter Lock und übernimmt den Plex-Scan. Bei belegtem
      Lock bleibt das Staging für den Timer. Bis zur Bestandsprüfung in
      2.11 endet der Job mit `unverified` oder bei Fehler mit `error`.
      **Abnahme** 10 Albumfälle mit Vergleich der Dateiinhalte und des
      DB-Dumps, darunter gleichnamige Aufnahmen, EP, alte Jobs und Neustart.
      Windows-Suite isoliert 44/44, beide Monitoransichten geprüft.
      Testauswahl nach Jobtyp (Einzeltrack → Album/EP). Playlist-, VA-
      und asis-Pfade unverändert, in der Suite mitgeprüft. MG, Telegram,
      Lock und Ingest für den Albumtest simuliert. Kein Live- oder
      Linux-Lauf. README, PI-SETUP 9.9, SCOPE §4.7 und Glossar aktualisiert.

- [x] 2.11 **P1 MG-Alben am tatsächlichen Bestand messen**
      Konkretisierung des offenen Nachtrags „NEU 13.7“ in 7.7 vom 16.12. Die
      abgeschlossene 13.7 unter EPIC 13 betrifft Plex.
      `musik/musicgrabber.py:260–282` akzeptiert auch abgeschlossene Fehldownloads,
      `musik/bot.py:169–205,880–910` wertet den Importerfolg nicht aus. 0/10 ist
      reproduzierbar. Die 23/58 stammen aus 7.7.
      **Abnahme** Edition und unabhängige Soll-Liste mit lesbaren DB-Treffern je
      Disc, Position und Aufnahme vergleichen. Bei fehlender Referenz unverifiziert,
      bei Lücken teilweise oder fehlgeschlagen melden. Nur nachweisliche Lücken
      wiederholen, §4.9 nur dort anwenden. Mit 0/10, 7/14, doppelter Nummer auf zwei
      Discs, vollständigem Altbestand und Wiederholung ohne Duplikate testen.
      **Umsetzung** `wait_for_import` liefert den Downloadstand. Nach dem Ingest Soll
      und Ist je Edition vergleichen. Für die Regeln siehe 7.7 und SCOPE §4.9. Nur
      bei einer Lücke im Teilalbum ohne Quelle ab 192 kbit/s sind ab 64 kbit/s
      zulässig. Keine Bestandsreparatur in diesem Ticket.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_musicgrabber.py`
      **Erledigt 2026-12-16, lokal.** Vor dem Fix mit temporärer beets-DB
      reproduziert. 10/10 Downloads bei leerem Bestand und 14/14 bei
      sieben vorhandenen Tracks ergaben `unverified`. Vollständiger
      Altbestand mit 0/10 Downloads ergab `error`.
      Der Bot prüft die konkrete Release-ID und eine unabhängige
      Trackliste je Disc, Position und Aufnahme. Editionsgebundene
      Deezer-Daten ergänzen MusicBrainz. Nur lesbare Bibliotheksdateien
      zählen. Die Abschlussmeldung und `album_check` im Job trennen
      Bestand und MG-Zähler. `partial` ist ein abgeschlossener Bot-Job.
      Bei bestehender Edition entfällt der Bulk-Download. Unter Lock
      einmal freie Positionen eines Teilalbums nachladen, Dauer und
      Bitrate der Lieferung prüfen und den Bestand neu zählen. §4.9
      gilt pro Lücke ohne globale Einstellungsänderung. Keine Entfernung
      der Single, keine Reparatur der 23 Alben. Für den Vorabgleich
      im regulären Ingest siehe 2.12.
      **Abnahme** 30/30 Fälle in `smoke_album_offer.py` mit echten temporären WAV-Dateien,
      beets-Einfügen, Wiederholung, Multi-Disc, konkurrierender Edition,
      falscher Aufnahme, beschädigten und fehlenden Dateien, Lock,
      Ausfall und 63/64/128/160/192 kbit/s. `smoke_musicgrabber.py`
      prüft Polling und getrennte Download-Parameter. Beide Monitoransichten
      mit Node geprüft (12/12). Matrix für das Albumangebot nach Einzeltrack mit Album/EP
      sowie fehlender Referenz. VA, Playlists, asis, Upgrades und Plex
      über die isolierte Windows-Suite mitgeprüft (44/44 in 67,9 s). Externe Dienste,
      Ingest-Gesamtlauf und Unterprozesse im Albumtest simuliert.
      README, PI-SETUP 9.9, SCOPE §4.9 und Glossar aktualisiert.
      Kein Live- oder Linux-Lauf.

- [x] 2.12 **P0 Lücken nur der richtigen Edition zuordnen**
      `musik/ingest.py:550–565` ruft vor der MG-Playlist-Aufteilung
      `musik/fetch.py:676–685,701–733,781–854` auf. Die Suche fällt auf das erste
      gleichnamige Album zurück, Tracknummern kollidieren über Discs. Im Test mit
      echten Bestandsdaten und simulierten Tags ging Beta/Home an den Einfügepfad
      von Alpha/Home und nach dessen Erfolg auf `auto`. Das umgeht die normale
      Entscheidung.
      **Abnahme** Bei Künstlerwiderspruch, gemischter Quelle oder unklarer Edition
      keine direkte Zuordnung. Disc und Position sowie lesbaren Bestand prüfen.
      Gleichnamige Alben, VA, zweimal Track 1 und fehlende Datei testen. Nach Fehler
      zwischen Move und Store bleibt die Datei mit Herkunft wiederauffindbar.
      **Umsetzung** `prepare_units` entscheidet vor `_insert_gap_tracks`. Unklare
      Treffer dürfen weder als vollständig gelten noch im Zweig für bekannte Tracks
      aussortiert werden.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_gapfill.py`
      **Erledigt 2026-12-17, lokal.** Sieben Regressionen am gesicherten
      Ausgangsstand mit temporärer beets-DB und getaggten MP3s bestätigt.
      Beta/Home wurde Alpha/Home zugeordnet oder als bekannt aussortiert.
      Auch gemischte Quellen, mehrere Editionen, Disc 2 mit Track 1,
      eine fehlende Datei und der Fehler nach dem Move waren reproduzierbar.
      `prepare_units` prüft jetzt die vollständige Unit vor dem ersten
      Move. Ohne Release-ID braucht es bei eindeutigem Künstler und Album
      mindestens eine übereinstimmende Position. Unklare Fälle bleiben
      im normalen Import. Playlist-Planung und MG-Aufteilung laufen vorab.
      Der Vorabgleich nutzt dieselbe Dateiprüfung wie 2.11. Bei einem
      Store-Fehler nach dem Move führt der Manifest-Eintrag `album-gap`
      vom Staging-Pfad und der Album-ID zur erhaltenen Datei.
      **Abnahme** 36/36 in `smoke_gapfill.py` mit echten beets-Moves,
      Wiederholung, Multi-Disc, Einzeltrack, Album, EP ohne MB-Eintrag,
      VA und Playlist-Fällen (MG, Spotify-Recovery und YouTube-Fetch).
      Im Kettentest sind externe Dienste, regulärer Import, asis, Cleanup
      und Unterprozesse simuliert. Die isolierte Windows-Suite bestand
      mit beets 2.14.1 alle 44 Smoke-Dateien in 81,5 s, einschließlich
      Albumangebot, VA, Upgrades und Plex. README, PI-SETUP und SCOPE §4.9
      aktualisiert. Kein Linux- oder Live-Lauf. Zuordnung und gesicherter
      Ersatz siehe 6.10–6.11. Albumschutz siehe 3.6.
      Schreiberkoordination siehe 5.14, Quarantäne-Abbrüche siehe 12.8.

- [x] 2.13 **P1 Playlist-Treffer gegen Künstlerwiderspruch absichern**
      **18.12.2026 unter Windows geprüft.** Beta/Quartz wurde vor der
      Änderung Alpha zugeordnet. Ein gemeinsamer Index bewertet Neuzugänge
      und Bestand. Künstlerwidersprüche scheiden aus, Gleichstände bleiben
      offen. Ohne Künstler zählt nur ein eindeutiger exakter Titel.
      Kollaborationen, Versionen, vertauschte Reihenfolge und Wiederholungen
      bis zur M3U geprüft. 600 Vergleiche mit der Vollsuche und 44/44
      Smoke-Tests auf Basis von `38426d3` bestanden. Pi/Plex live offen.
      `musik/playlists.py:357–404,446–477,702–709` lässt für den Schwellwert schon
      einen identischen Titel genügen. Ein entsprechender Neuzugang kann die Suche
      vor dem passenden Bestand beenden. Im Test wurde Beta/Quartz zu Alpha/Quartz.
      **Abnahme** Bei explizitem Widerspruch keinen Treffer allein über den Titel
      akzeptieren. Richtigen Bestand einbeziehen und Mehrdeutiges offen lassen.
      Gegenprobe mit identischen Titeln, kollaborierenden Künstlern, fehlendem
      Künstler und Versionen, Reihenfolge und Wiederholungen bewahren.
      **Umsetzung** In `_match_entries` die Kandidaten aus Neuzugängen und Altbestand
      vergleichen. Einen Konflikt auch mit vertauschter Suchreihenfolge testen.
      **Codex** GPT-6.2 Sol · `high` · Test `smoke_playlist_index.py`

- [x] 2.14 [ready-for-agent] **P1 Watchlist-Änderungen und Plex-Zustellung getrennt verfolgen**
      Folge zu 13.5/14.5. `musik/ingest.py:462–484` überspringt volle Listen nach
      Länge. `musik/playlists.py:768–789,873–898` merkt gescheiterte Übertragung
      nicht zum Wiederholen vor. Ein gültiger lokaler Pfad verhindert Repath. Nach
      simuliertem Ausfall ergaben gleiche und gleich lange geänderte Liste je null
      Pläne. `musik/plex.py:594–619` akzeptierte 1 von 3.
      **Abnahme** Geordnete Quellidentitäten und letzten bestätigten Upload getrennt
      speichern. Unbestätigte oder unvollständige Übertragung nach Scan begrenzt
      wiederholen. Tausch, Sortierung, Schrumpfen, unveränderte Liste nach Ausfall
      und eine von drei übernommenen Positionen testen. Erst bei bestätigter
      Übernahme synchron melden, ohne Doppelplaylist.
      **Umsetzung** `_watchlist_playlist_plans` und `upload` mit demselben
      gespeicherten Zustand zweimal aufrufen. Soll für Plex sind die tatsächlich
      exportierten M3U-Einträge. Offene Quelltreffer separat ausweisen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_plex_upload.py`
      **ERLEDIGT 2026-12-17 (lokal, kein Deploy).** Vor dem Fix meldete
      der isolierte Test 1/3 als Erfolg und null Pläne für Wiederholung,
      Tausch, Sortierung und Kürzung. Jetzt vergleicht Ingest die geordneten
      Quelltracks samt verfügbaren IDs und hält die letzte Bestätigung
      (`plex.export`) getrennt von `plex_pending`. Wiederholung nach der
      Scan-Entscheidung am selben M3U-Pfad ohne erneutes Matching bei
      unverändertem Stand (13.5/14.5). Plex muss Anzahl und geordnete
      Part-Pfade der M3U bestätigen. Quelllücken bleiben separat sichtbar.
      Geprüft mit JSON-Roundtrip, Teilübernahme, HTTP 503, falscher
      Reihenfolge, Wiederholungen, Repath, Bot-Resume und leerer Liste
      (keine Löschung). Testmatrix auf Playlist- und Zustellpfade begrenzt,
      da Download, Tagging und Albumimport unverändert bleiben. Windows,
      isolierte Kopie mit simuliertem MG/PMS, 44/44 Smokes in 78,4 s.
      Kein Live-Test gegen Pi oder Plex.

- [x] 2.15 **P2 MG-Playlist-Verzeichnis bei direktem Einstieg erkennen**
      **Erledigt 2026-12-19** Gemeinsame Erkennung des MG-Verzeichnisses.
      `smoke_ingest_roots` prüft beide Einstiege ohne Watchlist-API mit
      zwei WAV-Dateien, mit und ohne M3U, Singleton-Aufteilung und fremden
      Nachbarordnern. Die Änderung betrifft nur lokale Playlist-Planung.
      `musik/ingest.py:56–75,295–334,550–565` ergänzt am direkten MG-Root nochmals
      `musicgrabber`. Eine gewöhnliche Playlist unter `Playlists/` ergab im Test
      null Pläne am MG-Root und einen am Elternverzeichnis. API-Watchlists decken
      diesen Fall nicht ab.
      **Abnahme** Beide erlaubten Root-Varianten auf dasselbe Staging auflösen.
      Dieselbe lokale MG-Playlist in beiden Fällen genau einmal planen. Fremde
      Nachbarverzeichnisse auslassen.
      **Umsetzung** `_mg_playlist_plans` mit derselben lokalen Liste unter beiden
      Root-Varianten prüfen. Die API-Watchlist dabei abschalten.
      **Codex** GPT-6.1 Sol · `medium` · Test `smoke_ingest_roots.py`

- [x] 2.16 [ready-for-agent] **P2 Leere Plex-Playlist trotz gemeldeter Titel erkennen**
      E2E am 22.12.2026 auf dem Pi. Bei „The Fratellis – In Your Own Sweet
      Time (track by track)“ meldet Plex für Playlist 70991 elf Titel.
      Zwei GETs auf `/playlists/70991/items` lieferten HTTP 200 und null
      Tracks. Alle elf M3U-Pfade stimmen mit den beets-IDs überein, existieren
      und sind einzeln in Plex indiziert. Die beiden Musiktipp-Listen stimmen.
      **Abnahme** Eine leere Antwort trotz positiver Titelzahl als ungeklärte
      Zustellung erkennen. Nach Wiederherstellung alle Part-Pfade in Reihenfolge
      bestätigen. Eine Wiederholung lässt Playlist-ID und Titelzahl unverändert.
      **Erledigt 22.12.2026** `plex --check-playlist M3U` prüft per GET
      dieselben geordneten Part-Pfade wie die Upload-Bestätigung. Ein erneuter
      Upload am bisherigen Pfad hat die Fratellis-Liste unter ID 70991
      wiederhergestellt. Zwei Nachprüfungen bestätigten jeweils 11/11.
      Auch Indie Rock Hits unter 200711 wieder 105/105 statt 103/105.
      Auf dem Pi und Windows jeweils 54/54 Smokes.

- [x] 2.17 **P2 Wiederholte Playlist-Pfade nach Upgrades prüfen**
      28.12.2026. MG liefert 119 bzw. 405 unterschiedliche Track-Hashes.
      Die Reihenfolge entsprach dem gespeicherten Zustand, dessen M3U
      alle zugeordneten Positionen enthielt. Unterschiedliche Künstler und
      Versionen belegten dieselben Dateien. Auf der DB-Kopie ergibt die
      neue Zuordnung 109 bzw. 333 eindeutige Pfade ohne Wiederholungen.
      10 bzw. 72 Positionen bleiben ohne sicheren Treffer. Bestätigte
      Wiederholungen und Repath sind im Plex-Smoke abgedeckt. Nach drei
      Läufen ohne Bestätigung desselben angenommenen Exports pausiert der
      automatische Upload. Im ersten regulären Lauf bestätigte Plex alle
      neun M3U-Exporte. Lesende Nachprüfung für Housewerk und Techno Beats
      Mix bestätigte 109 bzw. 333 Part-Pfade in der erwarteten Reihenfolge.
      22.12.2026. Housewerk liefert 114/115, Techno Beats Mix 354/368
      Positionen. Jede fehlende Position wiederholt einen M3U-Pfad. Alle
      Pfade und IDs stimmen mit beets überein. Ein Pfad war per Plex-Dateisuche
      nicht auffindbar. Die Ursache der Wiederholungen ist noch offen.
      **Abnahme** Quellreihenfolge und Track-IDs mit Zuordnung und Repath
      vergleichen. Beabsichtigte Wiederholungen von versehentlichen
      Mehrfachzuordnungen unterscheiden. Eine unbestätigte Reihenfolge
      darf keine endlose Folge von Uploads auslösen.

- [x] 2.18 **P1 YouTube-Playlists bei Downloadfehlern**
      22.12.2026. yt-dlp und EJS aktualisiert. Auch ohne neue Dateien
      Bestandstreffer in Reihenfolge zustellen und Downloadfehler melden.
      Abgedeckt durch smoke_playlists und smoke_playlist_recovery.
      Windows mit Git Bash 54/54. Live-Abnahme nach Wiederholung und
      Versionskorrektur am 22.12.2026 auf dem Pi: Plex bestätigt 28/28
      und 50/50 Pfade in Reihenfolge, doctor ohne tote DB-Zeilen.
- [x] 2.19 **P1 Aufnahme bei YouTube-Playlists erhalten**
      22.12.2026. Neue Aufträge speichern die Video-IDs, laden direkt
      über yt-dlp und prüfen Version und Dauer vor Import und Plex-Upload.
      Pi-Test in separater Bibliothek mit drei Aufnahmen aus zwei Listen.
      Eine absichtlich vertauschte Mau-P-Datei wurde neu geladen,
      die Extended-Version blieb erhalten. Wiederholungsimport mit drei
      Bestandstreffern, report --verify ohne fehlende Pfade. Kein
      produktiver Playlist-Upload im Test. Regression in smoke_yt_recording.
- [x] 2.20 **P2 Playlist nach Plex-Scan vervollständigen**
      28.12.2026. Nur bei unbestätigten Pfaden oder HTTP 500 und laufendem
      Scan der Ziel-Section wartet der Client bis zu 60 Sekunden. Nach
      beobachtetem Scanende prüft er die M3U und versucht genau eine weitere
      Zustellung. Tests mit Teilimport, falscher Reihenfolge, Dauerlauf,
      fremder Section und unbekanntem Status in smoke_plex_delivery.py.
      Der Musiktipp-Test simuliert bei HTTP 500 auch die Abfrage der
      Musik-Section. Ein inaktiver Scan löst keinen Zusatzversuch aus.
      Bei der Live-Abnahme endeten die Upload-Versuche mit 31/50 Pfaden.
      Nach dem Scan bestätigte ein weiterer Upload 50/50. Nur bei noch
      laufendem Scan einen begrenzten Nachlauf vorsehen, anschließend
      Part-Pfade prüfen und Fehler sichtbar lassen (siehe auch 2.17).

## EPIC 3 — Beschaffung ohne Nutzerinteraktion

- **3.3-Report-Fall 1 (16.11., Klare Kante):** Playlist vom Nutzer abgenommen
  (Plexamp ✓ abspielbar, 75/75). Qualitätsverteilung aus beets: 38 FLAC,
  20 ≥200k (256er-Stand), 2 opus 200–249k, **17 m4a 128–132k = Vor-Cookie-
  Refresh-Restbestand** (Upgrade-Kandidaten: Jennifer Rostock, ZSK, Pascow,
  Jupiter Jones, Haller/Lumpenpack u. a.). Upgrade-„los" steht beim Nutzer;
  Mechanik wäre Watchlist-Re-Download → beets-Qualitätsvergleich →
  Verlierer nach _trash (2.3/3.1-Maschinerie, kein Eingriff nötig).
  **ERLEDIGT 16.11. Abend („los"): 17/17 ersetzt** — MG-Downloads
  (12× jiosaavn AAC 320k, 5× zarz FLAC), Import über asis-Singleton-
  Pfad (MG schrieb Unknown-Artist → Credits aus den Bestands-Rows
  nachgetragen, Junk/Redundanz separat getrasht), Paar-Dupes manuell
  per Qualitätsvergleich aufgelöst (asis-Lücke → Story 2.8), Störtebeker-
  Credit kanonisiert (Multi-Credit → In Extremo, FLAC bleibt).
  **Endstand: 53 FLAC / 16 m4a ≥250k / 4 opus ≥250k / 2 opus 200–249k,
  0× <200k, 0 Paar-Dupes; Playlist 75/75 in Plexamp.**

- [x] 3.1 Watched Playlists in MG (Spotify/YouTube; Append für wachsende,
      Mirror für kuratierte Listen; Intervalle; Cookie für private Listen)
      **Stand 2026-11-14 (146483f): STRUKTUR LIVE** — die Re-Download-
      Falle ist geschlossen (MG-Default redownload_missing_files=TRUE
      hätte jede Watchlist bei jedem Refresh komplett neu geladen, weil
      unser Ingest die Dateien wegverschiebt): compose-ENV
      `REDOWNLOAD_MISSING_FILES=false` (global, gelockt — v15/v16:
      off = Track bleibt 'downloaded' + unresolved-Zähler, M3U ehrlich
      dünner). Erste Watchlist **„Klare Kante"** (Spotify-Editorial,
      75 Tracks, append, use_playlists_dir + make_m3u an) registriert
      und im Initial-Sync (14.11.). **TICK 2026-11-16: ERSTER REFRESH
      VERIFIZIERT** — 15.11. 10:52 (20,5 h nach Registrierung),
      unresolved 0, Playlists-Staging leer, KEIN Re-Download ✓ (die
      Inget-Verschiebung triggert die Policy nicht). Zweiter Refresh
      fällig 16.11. ~10:52 (2-h-Poll überwacht). Upgrade-Nota (16.11.):
      256k-Re-Download der Playlist lief — Ergebnis: **256 kbps nur wo
      YouTube sie anführt** (itag 141 pro Video unterschiedlich; ~4–20
      von 75), der Rest bleibt bei YouTube-Max ~130 kbps (Premium
      hebt das Ceiling NICHT für reguläre Uploads) — Quality-Upgrades
      für die 130er geht nur via lossless-Quellen (3.3/Monochrome).
      Nicht duplicate-frei gewesen: 3-fach-Import-Interleaving
      (spotdl-Orphan + Retry + nohup) erzeugte kurz Multi-Rows/
      Orphan-Files — bereinigt (Paar-Inventar 0 Dups, 4 Files →
      _trash, kaputte Staging-Rows entfernt).
- [x] 3.2 Artist-Watch: MB-Artist-Follow für Kernkünstler (Kandidaten aus
      `musik stats`), from-date = Einrichtungsdatum (kein Retro-Download);
      Rollentrennung dokumentieren (MG handelt, `musik releases` bleibt Report)
      **ERLEDIGT 2026-11-14/16: 13 KERNKÜNSTLER LIVE** (Nutzer-Auswahl
      aus Top-Albumartisten; MBIDs score-100 aufgelöst, POSTs 200):
      Pearl Jam, Bob Dylan, Bruce Springsteen, Rolling Stones, The Who,
      Queen, The Kinks, The Strokes, Beastie Boys, Fontaines D.C.,
      Wet Leg, Turnstile, Chastity Belt — from_date 2026-11-14,
      watch_singles an, auto_add_albums aus (kein Retro-Download),
      Refresh 24 h. **Erster Refresh-Zyklus 15.11. 10:53 sauber durch
      (13/13 enabled, kein Retro-Chaos)**. Rollentrennung dokumentiert
      (PI-SETUP 9.4). Der erste echte Neuzugang kommt, wenn einer der
      13 released — MG lädt ins Albums/<Artist>-Staging, Ingest
      importiert wie gewohnt; Beobachtungspunkt bleibt im ToDo-Kontext.
- [x] 3.3 Track-Upgrades lossy→besser (lossless first) — Report-first +
      batchweiser Re-Download per Nutzer-Entscheid im Import-Monitor
      **ERLEDIGT + DEPLOYED 18.11. Abend (81f1fec, a71583b, 36926f0):
      Suite 29/29 auf Win und Pi, Bot-Restart, Live-Verifikation: /api/
      upgrades + /monitor rendern 12 Batches (11×109 + 1×91) mit
      Nachladen-/Behalten-Buttons; erster Scan 1290 Kandidaten <200k;
      2 Browser-Befunde gefixt (details-Open-State über 5-s-Poll retten,
      upgOpen-Key-Mismatch DOM-Id vs. Batch-Id); ingest.timer beim Deploy
      NICHT angefasst (aktiv verifiziert). Erster Batch-Klick steht beim
      Nutzer.** (Scope-Change 2026-11-18: Apply nicht mehr generell
      manuelle Ausnahme, sondern UI-entschieden je Batch; SCOPE §8
      entsprechend datiert geändert. Datenbefund 18.11.: 1290 lossy
      <200k (Massenbasis 192k-MP3-Alt-Kompilationen + 128k AAC/Opus
      YouTube-Restbestand), 467 in 200–249k (nicht Teil der Batches;
      threshold konfigurierbar). Teilstories:
  - [x] 3.3a `musik upgrades`-Scanner + Report (state/upgrades.json,
        reports/upgrade-report.md; threshold_kbps=200, batch_size=109,
        Junk ohne Artist/Title ausgenommen; Behalten-Entscheidungen
        überleben Rescans; CLI `musik upgrades`)
  - [x] 3.3b Monitor-UI-Sektion „⬆️ Upgrades": Batchliste je ≤109 mit
        Nachladen-Button, Track-Liste mit Behalten-Toggle, Scan-Button;
        bot_http /api/upgrades (Detail, on-demand) + Summary im Snapshot
  - [x] 3.3c Batch-Executor (kind=upgrade_batch): je Track MG-Suche
        (ranked_results, lossless-first, Cover-Guard) → Download → EIN
        Ingest unter ingest.lock (2.3/2.8-Dupe-Check entscheidet,
        Verlierer → _trash) → Reconcile je Kandidat
        (replaced/kept/kept-user/no-source/dup_risk/gone) → Plex-Refresh
        via Ingest; ingest-pending-Wiederaufnahme ohne Re-Download;
        Behalten nach Planung gilt für den laufenden Batch; Batch-IDs
        sekundensicher fortlaufend (Smoke-Befund)
  - [x] 3.3d Smoke smoke_upgrades.py (Scanner/Planung/Entscheidungen/
        Batch-Flows mit FakeMG; Suite 29/29), Doku (SCOPE-Dated-Change/
        README/PI-SETUP) — Deploy Pi + Live-Check offen
  - [x] 3.3e Batch-Executor-Härtung + b001-Nachlauf **ERLEDIGT + DEPLOYED
        20.11. (b9b0e3d + Live-Heilung):** erster Echtlauf b001 lief schief
        — Timer importierte während der ~1,5-h-Download-Phase die MG-
        Singles als Ein-Track-Alben über die MB-Albensuche → 26 Namens-
        vetter-/Karaoke-Kopien (Sunfly/Tribute/Panpipes) landeten neben
        den Originalen, 62 Downloads parkten als `Singles/Unknown`-
        Review-Einheit (MG schrieb Unknown-Artist), Auswertung meldete
        fälschlich „88 behalten" (real 0 Ersetzungen, 19 korrekt
        verworfen, 6 echt behalten). Fix: GESAMTER Batch unter
        ingest.lock, Identitäts-Gate je Download (Dauer ±5 s + fpcalc-
        Fingerprint vs. alte Datei → `upgrade-namesake`), Tag-Stamping
        aus dem Bestands-Row, Einzelordner→Singleton-Isolation, asis-
        Import (2.3/2.8-Gate), statusgetreue Auswertung (`staged`/
        `namesake`/`partial`). Nachlauf: 26 Junk-Kopien per ID-Tabelle
        mit Tag-Assertionen rückgerollt, Heal-Lauf über den neuen Pfad
        (Gate: 27 bereit / 26 Namensvetter verworfen), ein übereifriger
        Pair-Swap (121 Removes, Stale-Pool-Bug bei Mehrfach-Kandidaten)
        vollständig aus `_trash` restauriert (115/115 + Rows via
        Item.from_path) und korrekt wiederholt (28). **ENDSTAND b001:
        26 Kandidaten mit nachweislich besserer Kopie (320k-Klasse), 66
        unangetastet (Quelle nicht besser), 17 verworfen; Review 0,
        Staging 0, tote Rows 0, Lib 34.416 Items, Plex-Refresh lief.**
        Suite 29/29 Win+Pi. Rest-Risiko dokumentiert: Karaoke mit
        identischer Dauer OHNE Fingerprint-Abweichung kann das Gate
        theoretisch passieren (Quotenrisiko, Trash reversibel);
        dup_risk-Liste = Alt-Dubletten (dedupe --fingerprint-Territorium).

- [x] 3.4 **P0 Fingerprint vor dem Stempeln wirksam machen**
      Folge zu 3.3. `musik/upgrades.py:521–578` übergibt die Dauer an den Decoder.
      pyacoustid 1.3.1 liefert (Dauer, Fingerprint) und vergleicht solche Paare
      selbst (`acoustid.py:340–353,388–401`). Der Fehler wird zu None.
      Vertragsdouble mit (1.0, b'fp') ergab float am Decoder, null Vergleiche,
      einmal Stempeln und `ready`. Auch fehlende Referenz und Länge ließen `ready`
      zu.
      **Abnahme** Die Originalpaare vergleichen. Ohne überprüfbare Identität, bei
      widersprüchlicher Version oder fehlgeschlagenem Tag-Schreiben kein
      automatischer Ersatz. Gleich lange andere Aufnahme, Remix, Edit, Live,
      fehlende Bibliothek, defekte Datei, Schreibfehler und echten Positivfall
      prüfen. Native Prüfung zusätzlich unter Linux, Gate dabei nicht mocken.
      **Umsetzung** `_fp_similarity` und `_gate_file` im Test wirklich ausführen. Für
      native Vergleiche ein Paar identischer und ein Paar verschiedener Audios
      verwenden. Bei unklarer Identität vor `_stamp_tags` stoppen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_upgrades.py`
      **17.12.2026 lokal** Fehler am pyacoustid-Vertrag reproduziert.
      Originalpaare, Dauer beider Dateien und Versionshinweise vor dem
      Schreiben prüfen, Tags zurücklesen. Auch bei Fortsetzung erneut prüfen.
      `smoke_upgrade_identity.py` erzeugt gleich lange FLACs mit verschiedenen
      Akkordfolgen. Einzeltrack und VA-Albumkünstler decken den dateibezogenen
      Schritt unabhängig von Quelle und Release-Form ab. Debian 12 (QEMU),
      pyacoustid 1.3.1 nativ ohne Gate-Mock ergab 1,000 und 0,037.
      Debian 3/3 Upgrade-Smokes grün. Windows isoliert 48/48 Smokes grün
      (110,9 s), ohne Chromaprint-DLL sperrt musik den Ersatz. Kein Pi-Lauf.
      Auftragszuordnung siehe 3.5, Schutz vollständiger Alben siehe 3.6.

- [x] 3.5 **P0 Upgrade-Dateien an ihren Auftrag binden**
      `musik/upgrades.py:394–441,582–635` durchsucht das gemeinsame MG-Staging
      einschließlich versteckter Ordner nach Tokens und Zeit. Für Alpha/Quartz wurde
      Alpha different.wav gewählt. Der beanspruchte Pfad kann sich beim Move ändern.
      Fehler bei der Quarantäne lassen Dateien für andere Läufe zurück.
      **Abnahme** Vor dem Stempeln eindeutige Herkunft je Auftrag und stabilen
      Besitz nach Move verlangen. Ungeprüfte und abgelehnte Dateien vom normalen
      Ingest isolieren. Bei zwei gleichzeitigen Quellen, abweichendem Titel, zweiter
      Suche nach dem Move und gescheiterter Quarantäne darf kein fremder oder
      bereits beanspruchter Track importiert werden.
      **Umsetzung** `_batch_body` vom Beschaffungsergebnis bis `_find_staged_file`
      verfolgen. Den Dateibezug auch nach `_isolate_file` und Neustart überprüfen.
      Den Wiederanlauf behandelt 3.7.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_upgrades.py`
      **Lokal 2026-12-17** Fehler mit Alpha different.wav reproduziert.
      Gemeinsame Reservierung mit Album-Gapfill über MG-Auftrag und neuen
      Zielpfad. Verstecktes Einzelstaging, Besitzer- und SHA-256-Prüfung,
      gezielter As-is-Import. Unklare Lieferung sperrt den MG-Singles-Ingest
      über `upgrade-delivery.json`. `smoke_upgrade_ownership.py` prüft
      Parallelquelle, Titelkonflikt, Doppelanspruch, erneutes Laden,
      Dateiaustausch, Timeout, Quarantänefehler und FLAC-Import in eine
      temporäre beets-DB. Windows isoliert 49/49 (112,4 s), Debian-VM
      3/3 Upgrade-Smokes grün. MG simuliert, kein Pi- oder Live-Lauf.

- [x] 3.6 **P0 Ein Track darf kein vollständiges Album verdrängen**
      `musik/upgrades.py:452–475,562–600` gibt einzeln verpackte Tracks direkt an
      As-is. Bei Albumtag entsteht eine Album-Unit
      (`musik/scan.py:369–393,531–532,583–589`, `musik/asis.py:423–441`). beets ruft
      die Album-Duplikatbehandlung. `musik/session.py:1116–1154` vergleicht die
      jeweils beste Datei. Im Test mit realer beets-Dublettensuche forderte ein WAV
      gegen drei MP3-Testeinträge mit Platzhalterdateien drei Quarantäne-Moves und
      Entfernung aller drei Rows plus Album an. Alle Eingriffe abgefangen.
      **Abnahme** Upgrade an Ziel-ID und Aufnahme binden, Mitgliedschaft und übrige
      Tracks bewahren. Allgemeiner Albumersatz auch in `musik/dedupe.py:28–62` nur
      bei bewiesener vollständiger Abdeckung. Einzel-WAV gegen drei Tracks,
      Bonus-Track, EP, andere Edition und Abbruch vor DB-Commit prüfen. Kein
      unbeteiligter Pfad oder Playlistbezug darf verloren gehen.
      **Umsetzung** Echten `ImportTask` mit `Action.ASIS` und `find_duplicates` gegen
      eine temporäre beets-DB nutzen. Den Einzelersatz auf die zugeordnete Ziel-ID
      begrenzen. Bei fehlender Absicherung gemäß 6.11 den Bestand erhalten.
      **Codex** GPT-6.2 Astra · `xhigh` · Test `smoke_upgrades.py`
      **Lokal 2026-12-17** Reale beets-Dublettensuche reproduzierte drei
      angeforderte Moves und Row-Entfernungen. `track_upgrade.py` prüft
      die geplante ID, Albumposition, Aufnahme und Referenzdatei. Erst
      nach verifizierter Kopie folgt das Update derselben Zeile. Playlists
      behalten ID und Reihenfolge, die Quarantäne folgt danach. Allgemeine
      Ersetzungen ohne Zielbindung bleiben zurückgestellt. Album-Dedupe meldet
      Abdeckung pro Edition und Position, Fingerprint-Dedupe erhält Albumtracks.
      `smoke_upgrade_album.py` prüft ASIS, Singleton, Bonus, EP, Edition
      und fehlende Position. `smoke_upgrade_ownership.py` prüft den realen
      Wechsel WAV → FLAC mit temporärer beets-DB, wiederholten Playlist-
      Einträgen, Abbruch vor dem Speichern und erneutem Versuch. MG, Plex
      und Fingerprint-Gate im Wechseltest simuliert. Debian-VM 5/5 mit
      separatem nativem Fingerprint-Test. Windows isoliert 50/50 Smokes
      grün (96,7 s). Zusätzlicher Test mit Fingerprint-Apply und zwei
      Albumzuordnungen grün. Kein Pi- oder Live-Lauf.

- [x] 3.7 **P1 Pause und Wiederanlauf am einzelnen Track absichern**
      **18.12.2026 unter Windows geprüft.** Vor dem Fix verschwand die
      MG-Sperre vor dem Speichern des Dateibelegs. Der Worker bestätigt
      Pausen nach gesichertem Fortschritt und lässt den Bot laufen.
      Auftrag, Job-ID und Pfade werden pro Track gespeichert. Nur geprüfte
      Lieferungen sind wiederverwendbar. Ungeklärte Abbrüche und alte
      laufende Batches ohne Belege bleiben zur Klärung geparkt.
      Tests mit simuliertem MG vor und nach dem Speichern, zwischen zwei
      Tracks, mit geänderter Datei und fremder oder defekter Sperre.
      47/47 Smokes auf dem isolierten Branch, 57/57 im gemeinsamen
      Checkout bestanden. Pi und Live-MusicGrabber offen.
      Folge zu 13.4/13.8. `musik/bot_http.py:215–259` und `musik/bot.py:89–97`
      erlauben Prozessende. `musik/upgrades.py:322–324,376–410,790–810` sichert
      Ergebnisse erst nach der Beschaffungsschleife. Simulierter Neustart mit
      gespeichertem running und einem nur im RAM bestätigten Download ließ dessen
      Status fehlen. Reconcile kennt die Datei nicht.
      **Abnahme** Vor und nach jeder externen Aktion Auftrag und Dateibezug
      dauerhaft sichern, Pause an sicherer Grenze bestätigen. Bei Abbruch zwischen
      Antwort und Save Besitz gemäß 3.5 prüfen. Nach Neustart genau einmal
      fortsetzen oder sichtbar zur Klärung parken, nie blind neu beschaffen oder
      freigeben.
      **Umsetzung** Die Auftragszuordnung aus 3.5 mit `reconcile_stale` prüfen. Den
      Prozessabbruch zwischen zwei Tracks am gespeicherten Zustand nachstellen. Alte
      Batches ohne sicheren Dateibezug ausdrücklich berücksichtigen.
      **Codex** GPT-6.2 Astra · `xhigh` · Test `smoke_upgrades_reconcile.py`

## EPIC 6 — Code-Health (Audit 2026-10-08: Totcode/Datentypen/Struktur/Konventionen)

*Audit-Grundlage: 3 Parallel-Recherchen über alle 27 musik/-Module; P1-Befunde
im Code verifiziert. Deploy-Gate: 6.1 + 6.2 + 7.1 müssen vor dem Pi-Deploy
drin sein.*

- [x] 7.1 Story-Workflow-Skill `musik-story-workflow` (Anforderung→Stories→
      fester Ablauf mit Zielcheck+Redundanzcheck; AGENTS.md-Skilliste; dieses
      Backlog) — **Deploy-Gate**
- [x] 6.1 P1-Fixes — **erledigt 2026-10-08**: (a) Override-Apply hängt
      Suchergebnis an `task.candidates` (falscher Kandidat/SKIP-Crash),
      (b) retag `tag_album`-Signatur (Suche aus eigenen Tags statt Pfad),
      (c) `_run_logged` Reader-Thread + Prozessgruppen-/taskkill-T + EIN
      globales Job-Budget über alle Retry-Runden; smoke_decider.py deckt
      Override-Pfad + stummen Timeout-Kill ab
- [x] 6.2 P2-Fixes — **erledigt 2026-10-08**: openable()-Routing (doctor
      dead-rows/Cache/art, report --verify, quality.score, scan stale+
      retirement, session tier3/va_like, asis meta-files, interactive),
      `_album_file_map` TrackInfo-Key („enhanced" wird jetzt gemeldet),
      `_release_kind` chosen.albumtype, gap-fill TimeoutExpired-Handler,
      Singleton-Override-Guard in apply, per-unit-Guard in interactive
      `_run_forced`, plex `_num`-Fallbacks + weitere Exception-Typen;
      smoke_quality.py (Long-Path-Routing)
- [x] 6.3 Redundanz-Dedup — **ERLEDIGT 2026-11-16 (586037e)**:
      engine.open_library() als EINZIGE Factory (14 baugleiche
      Konstruktionen + 4 identische _open_library-Kopien weg),
      asis._tag entfällt mit dem 6.4-Move (Rest-asis nutzt scan.tag_of),
      state.norm_key/path_under ersetzen ~26 normcase/normpath- und
      Prefix-Stellen, review.cand_id public — interactive erbt damit
      den Story-9.8-String-Fix (latenter Discogs-int-Bug im interaktiven
      Pfad geschlossen), original_year-Fill → engine.
      fill_empty_original_years (asis-Loop entfällt), MBID-Extraktion →
      engine.first_mbid (bot/releases/similar), Totcode: engine.
      _item_paths + fetch._OPEN_STATUSES raus; **jobs.get_job bleibt** —
      der 10.08-Audit-Verdacht galt nur Produktionscode, smoke_spool
      (9.6/10.10) ist legitimer Konsument (Read-API des Job-Stores);
      state.STATUSES als Single-Truth um die reale Wertedomäne ergänzt
      (+„asis"/„review-apply" fehlten!) mit set_status-Guard (ValueError
      bei Fremd-Status), Privat-Zugriffe public: engine.merge_result/
      release_kind/trash_unreadable, fetch.fetch_config/cookie_path/
      prepare_units/enrich_albums (Aufrufer ingest/bot), fetch._unit_label
      →_imported_label (Semantik trennt sich von engine/review-Varianten),
      scan.junk_files → _junk_files + junk_files()-Accessor. **Nebenbefund
      (bewusst nicht behandelt):** scan-„loose"-Kind wird nie erzeugt
      (1-Track-Ordner = 1-Track-Alben, Singleton-Split kommt später —
      smoke_scan Fall 4 dokumentiert das); scene-Parse lässt Dump-Präfix
      im Artist („2HOT2PLAY…"), FOLDER_NAME_TOLERANCE schluckt das
      downstream.
      **Nachtrag 16.11. Abend: die 6.3-Import-Zusammenführung
      riss 2× Namen aus cmd_asis' engine-Import (setup_beets, open_library)
      → NameError im asis-Fallback JEDES Ingest-Zyklus mit eligible Units —
      live am 16.11.-Timer gefunden (KK-Upgrade lief zufällig drüber),
      gefixt 2adb9df+df286eb. Lehre: function-level Import-Zusammenführungen
      mit AST-Check gegen die Body-Namen absichern; compileall/Smokes sehen
      Runtime-NameErrors nicht.**
- [x] **Dedupe-Nachlauf 16.11. Abend (Nutzer-„los"):** Album-Level-Dedupe
      (default apply) löste 2 Album-Dubletten (42 Dateien → _trash,
      reversibel) — Mothers-Keeper (20T) blieb, die 38T-Expanded-Edition
      auf Nutzer-Wunsch als eigenständiges Album (Suffix „(Expanded
      Edition)", eigener Dedupe-Schlüssel) per asis zurückgeholt (38/38
      Items, Genre „Other" vermerkt). Fingerprint-Dedupe `--apply`: **130
      Case-Varianten-Paare aus der Migration aufgeräumt** (130 Dateien →
      _trash/duplicate, 4 suspicious groups bewusst übersprungen). Rest-
      Konsolidierung: 7 Geist-Album-Rows (0 Items) entfernt, Case-Split-
      Dirs zusammengeführt, 0 tote Item-Rows. **Bibliothek 34218 Items,
      0 Multi-Row-Album-Keys, KK-Playlist heil.** Verbleibend bekannt:
      Mothers-Genre „Other" (doctor --fix-Kandidat).
- [x] 2.8 asis-Singleton-Lücken — **ERLEDIGT 2026-11-18:** (a) choose_item's
      apply-asis-Zweig ruft jetzt NACH fill_artist denselben
      _singleton_dupe-Check auf wie der apply-Zweig (match=None →
      Fallback auf die eigenen Item-Tags): schlechtere asis-Kopie einer
      gehaltenen Track-Instanz wird als duplicate übersprungen, bessere
      ersetzt den Verlierer (_trash/duplicate + DB-Remove) — die
      KK-Lücke (17 stiller Paar-Dupes, 16.11. manuell aufgelöst) ist
      geschlossen; Album-Units (choose_match) bewusst unverändert
      (Singleton-spezifische Regel). (b) playlists.repath(): veraltete
      m3u-Ziele (Datei weg nach Upgrade/Dedupe/Manuell) behalten
      Artist/Title, verlieren dest/item_id und matchen neu gegen die
      Bibliothek (nur existierende Dateien, KK-GOTCHA);write_m3u
      schreibt denselben Dateipfad → Plex-Re-Upload ERSETZT; Hook im
      Ingest nach dem Plex-Refresh (deckt ALLE Ersetzungsquellen
      innerhalb eines 15-min-Zyklus ab: 2.3/2.8-Singleton-Dedup,
      dedupe --apply, manuelles Trashen), gesunde States werden nicht
      angerührt. Smoke: smoke_decider 2.8-A/B/C (loser skip / Upgrade
      ersetzt / ohne Bestand importiert), smoke_playlist_recovery Fall
      10 (repath re-matchet, leerer Bestand → Eintrag fällt, zweiter
      Lauf = no-op); Suite 28/28 grün. README „Duplicate boundaries".
      Testmatrix-Abnahme live: benötigt einen echten Upgrade-Lauf
      (asis-Singleton ersetzt Bestand) — als Beobachtungspunkt für den
      nächsten MG-Upgrade-Fall vermerkt; offline-Smokes decken die
      Entscheidungslogik vollständig ab.
- [x] 6.4 Zyklus session↔asis auflösen — **ERLEDIGT 2026-11-16
      (fb104a1)**: scan bekommt die Datei-/Text-Ebene (from_fetch,
      tags_complete, artist_present+_UNKNOWN_ARTISTS, enrich_from_meta_
      files, token_seq/token_seq_in), session die VA-Entscheidungs- und
      Apply-Logik (va_like_unit, plan_artist_fill/apply_artist_fill,
      plan_va_normalize/apply_va_plan/apply_va_normalize_files,
      va_gate_unit); session importiert asis NICHT mehr, es bleibt genau
      eine Abwärts-Kante asis→session. **Wichtig:** Der Audit-Rezept-
      Klammerzusatz allein hätte den Zyklus nicht gelöst — der war vom
      08.10., und 10.5/10.6/11.5 hatten die session→asis-Kante über die
      VA-Helfer NEU aufgebaut; vollständig heißt daher beides: Gates nach
      scan, VA-Domäne nach session (Entscheidungsebene gehört zum
      Decider-Modul). Schichten jetzt: scan (Dateien/Tags) ← session
      (Entscheidungen) ← asis (Befehl/Bot-Aktionen). Aufrufer umgestellt
      (engine/bot/interactive + smoke_tier3/va_guard/artist_fill/
      repair_folder + tools/va_asis_prepare lokal); smoke_tier3 patcht
      nur noch scan.tag_of. Smokes: Smokes patchen tag_of jetzt
      modulgenau (scan-Funktionen über scan-Globals, session-Funktionen
      über session-Globals — seit dem Move verbindliche Konvention).
- [x] 6.5 Config/Doku/Installer-Drift: auto_accept_distance-Fallback 0.25,
      scripts/ tracken (pretag_from_folder, va_asis_prepare; beatport_refresh-
      Verweis auf Automatik umstellen), PNGs löschen, --get-playlist-Wortlaut,
      install.ps1 Self-Test + install.sh fpcalc-Label, SCOPE §4.5-Zeile,
      mutagen-Pin
      **GRÖSSTENTEILS ERLEDIGT 2026-11-16 (c94175a):** mutagen>=1.48
      explizit in requirements (asis/scan importieren direkt), PNGs
      (manual_tests 1–3) entfernt, va_gate_unit liest auto_accept_distance
      config-driven statt hardcoded 0.25 (Verhalten unverändert — im
      Gate-Pfad nicht für Auto-Entscheidungen genutzt), smoke_va_guard/
      tier3 grün. **Verifiziert-ohne-Befund:** scripts/ existiert nicht
      mehr (Punkt entfällt), beatport_refresh-Verweis im README bereits
      Automatik-korrekt, --get-playlist-Wortlaut im README 204 korrekt.
      **Mikropunkte ERLEDIGT 2026-11-16:** SCOPE §4.5-Zeile an die
      gelebte Realität angepasst (asis hieß „never automatic, always
      user-invoked" — seit 9.6 läuft der Automatic-Fallback; jetzt mit
      Gates korrekt beschrieben, datiert). Installer-Parität tief
      verifiziert, KEINE Drift: fpcalc-Label sitzt korrekt in
      install.d/10-base.sh (libchromaprint-tools, „6.5-Drift-Label"-
      Kommentar), Self-Test in install.d/60-musik.sh — bewusste
      Divergenz dokumentiert: Unix fatal mit --resume-Flow (EPIC 8,
      headless), Windows warning-only (interaktiv). Story 6.5 damit
      VOLLSTÄNDIG geschlossen.
- [x] 6.6 Tests/CI — **ERLEDIGT 2026-11-16 (cf2da90)**:
      manual_tests/run_smokes.py als Einstiegspunkt (alle smoke_*.py als
      Subprozesse, utf-8 erzwungen, Fail-Tails, 27/27 in ~16 s lokal);
      CI: linux-install-test.yml führt die Suite nach install.sh auf
      x64+arm64 aus, Trigger-Pfade um manual_tests/** + install.d/**
      erweitert; smoke_scan.py NEU (12-Fall-Klassifizierungsmatrix:
      Album/Multidisc-Collapse/Nested-Bonus/1-Track-Album/Playlist-
      Verpackung+Missing/Split-Hint/VA-Ganzheit/Szene-Parse/Hidden-Dirs
      10.1/Junk-Zählung/Corrupt-Exclusion/Empty), smoke_decider um
      Entscheidungsmatrix M1–M6 erweitert (apply/auto, review mit
      Blocker, tier-3-Distanz, tier-3-Kontradiktion/Nutzer-Regel,
      network-statt-unmatched, forced-id-Miss). Die Suite ist netzfrei
      und bibliotheksfrei — gleicher Lauf auf dem Pi möglich.
- [x] 6.7/6.8 später (Befund-Update 16.12.2026: Großteil obsolet —
      engine↔review/report-Kopplung existiert nicht mehr (engine importiert
      weder review noch report; review/interactive laden engine lazy);
      fetch↔playlists ist inzwischen lazy + einseitig; Decider-Logik sitzt
      als eigene Entscheidungsschicht in session.py mit Konstanten am
      Modul-Kopf; systemd-Template lebt in install.d/60-musik.sh inkl.
      TimeoutStopSec=300 (Story 13.4); beatport-Token-Pflege ist eigenes
      Modul musik/beatport.py; Sprachregel CLI/Bot: kein konkreter Bruch
      gefunden — verworfen): verbleibende 2 umgesetzt
      **ERLEDIGT 16.12.2026:** (a) manual_tests/smoke_gapfill.py —
      prepare_units gegen echte Mini-beets-Library im Temp-Dir (Album-Zeilen
      bewusst angelegt + Items via album_id, beets 2.14; gap-Inserter und
      trash als Captures gemockt, kein Subprozess/Netz): 6 Fälle — kompletter
      Re-Download → duplicate+trash, Gap → fehlender Track an
      _insert_gap_tracks + unit auto, fehlgeschlagene Einfügung → Rest
      bleibt für normalen Import, Titel-Match ohne Tracknummer, 1-Track-Unit
      ohne Library-Match → singleton, Units außerhalb Root/entschieden
      unangetastet; Suite 44/44 lokal grün (CI smoke-Job zieht nach).
      Seit 2.12 laufen Einfügen und Quarantäne real in der Testbibliothek.
      Ein Titel ohne Position bleibt beim normalen Import.
      (b) install.ps1 -Library <Pfad> → `musik.py setup --library`
      (Parität zu install.sh --library; PS-Parse-Check OK, README ergänzt).
- [x] 6.9 IndexError im Pi-Ingest — **Befund 2026-10-16**: Unit „0773.
      G. Love & Special Sauce - G. Love & Special Sauce [1994]" (1001-
      Kollektion, `_incoming/windows`) hängt mit Status `error` und
      „IndexError: list index out of range" (siehe unidentified.csv);
      Ursache ungeklärt — Stacktrace fangen, Unit-Fehlerklasse schärfen
      und den Fall in smoke_scan/smoke_decider abdecken
      **ERLEDIGT 2026-11-16 (4dd10fa+c94175a, Pi live):** (1) Repro-Versuch
      mit den Bibliotheks-Kopien unter dem 14.11.-Code: **kein IndexError** —
      der Fall läuft sauber als duplicate durch („bereits vollständig
      vorhanden, 15 Re-Downloads verworfen"); der Okt-16-Crash stammt aus
      längst überholten Import-Pfaden (6.1/6.2-P1/P2, 9.11, 10.x/11.x
      kamen danach). (2) Der bleibende Wert: cmd_scan retire-Block
      erfasst jetzt auch **error-Units mit verschwundenen Dateien →
      ignored** (Live-Verifikation 16.11.: „1 gone-file unit(s) retired
      to ignored" — genau die G.-Love-Unit; Error-Count 52→1→0).
      smoke_error_retire.py (Seed mit normcase-Keys — die Pipeline
      normcased Unit-Keys, mixed-case-Seeds matchen nie).

- [x] 6.10 **P0 Schwache Namensähnlichkeit darf keinen Bestand verdrängen**
      **18.12.2026 lokal geprüft.** Fehlklassifikation 水/空 gegen 甲/乙
      reproduziert. Eigener Vergleich für Einzeltracks erhält Schrift und
      Versionszusätze. Mehrfachtreffer und Albumkonflikte gehen vor der
      Qualitätswahl ins Review. `norm_name` bleibt unverändert.
      Sieben isolierte Windows-Smokes grün (`singleton_identity`, `singles_split`,
      `decider`, `decider_source`, `upgrade_album`, `va_guard`, `playlists`).
      Auswahl für Einzeltrack-Entscheidung mit und ohne Match und angrenzende
      Importpfade. Fetch unverändert. Linux/Pi-Abnahme steht aus.
      `musik/scan.py:119–125` verliert Schriftzeichen und Klammerzusätze.
      `musik/session.py:1056–1102` prüft nur vor der Normalisierung auf leere Namen
      und vergleicht gegen alle Items innerhalb von 15 s. Bei 水/空 gegen 甲/乙 und bei
      Quartz (Live) gegen Quartz wurde jeweils eine Entfernung angefordert. Die
      Qualitätswahl beweist keine Identität.
      **Abnahme** Unicode und Versionsmerkmale erhalten. Leere Schlüssel, fremde
      Albumzuordnung und mehrdeutige Treffer nie automatisch ersetzen. Beide Fälle
      mit besserer Neuqualität und einen eindeutigen Doppelimport testen.
      Albumkontext und Varianten müssen bestehen bleiben.
      **Umsetzung** Die Entscheidung in `_singleton_dupe` testen. `norm_name` hat
      weitere Aufrufer. Änderungen an der gemeinsamen Funktion auch gegen Playlist-
      und VA-Fälle prüfen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_singles_split.py`

- [x] 6.11 **P0 Lesbarkeit und gesicherten Wechsel vor Qualitätsentscheidung verlangen**
      **18.12.2026 lokal geprüft.** Fehlende FLAC vor gültigem WAV reproduziert.
      Vor dem Aussondern beide Dateien dekodieren und Aliase ausschließen.
      Für gezielte Upgrades und Fingerprint-Bereinigung verbindet
      `_trash/.switch.json` beets, Playlists und die Move-Belege aus 12.8.
      Wiederanlauf über denselben Auftrag. Allgemeiner Albumersatz bleibt gesperrt.
      `smoke_quality.py`, `smoke_upgrade_album.py` und `smoke_upgrade_ownership.py`
      prüfen fehlende, defekte und identische Dateien, leere Move-Ergebnisse,
      ENOSPC, DB-Fehler, Abbruch nach Commit, vor und zwischen den Moves.
      WAV → FLAC mit temporärer beets-DB und wiederholten Playlistpositionen.
      Windows isoliert 52/52 Smokes grün (99,0 s). Linux/Pi und echte
      Stromausfälle offen. Absicherung des Dry-runs siehe 6.12.
      `musik/quality.py:19–51` gab fehlendem FLAC (6,0,0,0), gültigem WAV
      (5,16,8000,128000). `musik/dedupe.py:139–161` kann den letzten lesbaren
      Treffer aussortieren. `musik/session.py:1083–1098,1132–1154` entfernt Rows vor
      gesichertem Neuzugang, auch bei leerem Move-Ergebnis im Test.
      **Abnahme** Nur überprüfte Dateien als Gewinner zulassen. Pfadidentität
      einschließlich Aliasen ausschließen, Ersatz zuerst sichern und Wechsel mit dem
      Protokoll aus 12.8 nachvollziehbar machen. Fehlend, korrupt, gleicher Pfad,
      gescheiterter Move, ENOSPC und Fehler beim neuen DB-Eintrag lassen mindestens
      eine lesbare, korrekt referenzierte Kopie zurück.
      **Umsetzung** `score_files`, `_singleton_dupe` und `get_duplicate_action` unter
      Fehlern prüfen. Für den dauerhaften Wechsel das Protokoll aus 12.8 verwenden.
      Bis dahin unsichere Ersetzungen zurückstellen.
      **Stand 3.6** Allgemeiner Albumersatz ist gesperrt. Abdeckung über
      `covers_album` und die gezielte Aktualisierung in `track_upgrade.py`
      wiederverwenden. Den Abbruch nach DB-Commit vor der Playlist-Umstellung
      sowie vor der ersten Quarantäne im Wechselprotokoll berücksichtigen.
      **Codex** GPT-6.2 Astra · `xhigh` · Test `smoke_quality.py`

- [x] 6.12 **P1 Dry-run der Fingerprint-Deduplizierung erzwingen**
      **18.12.2026 lokal geprüft.** Durchgereichtes `apply=True` reproduziert.
      CLI (Exit 2) und `cmd_dedupe` (ValueError) weisen die Kombination
      vor dem DB-Zugriff ab. Expliziter Dry-run über temporäre SQLite-Kopie
      ohne Schreiber-Lock, Plex-Sync und Wiederaufnahme offener Wechsel.
      `smoke_dedupe_dry_run.py` prüft alle 16 Kombinationen aus Einstieg,
      Modus und Schaltern, fehlende DB sowie echte WAV-Dateien und eine
      beets-Testdatenbank mit WAL. Originaldateien blieben bytegleich.
      Isolierte Windows-Suite 53/53 grün (97,5 s). Linux/Pi offen.
      `musik/cli.py:119–125,327–332` erlaubt widersprüchliche Schalter. In
      `musik/dedupe.py:25–26,151–161` erhielt der abgefangene Fingerprint-Aufruf mit
      dry_run=True und apply=True tatsächlich apply=True. Damit wären Moves und
      Row-Entfernungen aktiv.
      **Abnahme** Widerspruch beim Parsen und am Funktionseinstieg abweisen. Alle
      Kombinationen in beiden Modi mit Spies prüfen. Dry-run bewirkt null
      Dateibewegungen und null Bibliotheksänderungen.
      **Umsetzung** Sowohl den Parser in `cli.py` als auch `cmd_dedupe` direkt
      testen. Die Grenze zum Schreiben mit einem Testdouble beobachten.
      **Codex** GPT-6.1 Sol · `medium` · Test neu `smoke_dedupe_dry_run.py`

- [x] 6.13 **P2 Smoke-Suite vom Entwickler-Checkout trennen** — erledigt 2026-12-20.
      Pro Test kopiert der Runner die benötigten Quellen in ein eigenes
      temporäres Projekt mit separatem Home, BEETSDIR, State und Reports.
      `smoke_runner.py` prüft zwei Durchläufe mit unveränderten lokalen
      Testdaten (Konfiguration, DB, State und Zugangsdaten), gesperrtem
      externem Python-Netzwerk und echtem Loopback. Eigener Windows-CI-Job.
      Windows lokal 66/66, auf dem separaten Story-Branch 45/45.
      Debian 12 (QEMU) 4/4 mit Loopback-HTTP, Runner, echtem beets-ImportTask
      (4.6) und konkurrierenden Prozessen (5.14). Die letzten beiden Tests
      stammen aus dem lokalen Arbeitsstand und laufen bei vorhandenen
      Testdateien automatisch mit. Sie fehlen noch auf der Basis 38426d3.
      `manual_tests/run_smokes.py:61–87` lenkt HOME und Konfiguration um.
      `musik/__init__.py:7` und `musik/paths.py:12–35` leiten weitere Vorgaben wie
      BEETSDIR und State aus dem Projekt ab. Das isoliert projektlokale Daten nicht
      generell. `.github/workflows/linux-install-test.yml:11–45,63–95` deckt Windows
      und reale Dienstkoordination nicht ab.
      **Abnahme** Suite in temporärer Quellkopie mit eigenen Pfaden, ohne externe
      Dienste und mit erlaubtem Loopback ausführen. Sentinel für lokale
      Konfiguration, DB und State unverändert lassen. Mindestens einen echten
      beets-Task nach 4.6 und zwei konkurrierende Linux-Prozesse nach 5.14 ergänzen.
      **Umsetzung** Den Checkout-Schutz mit einer synthetischen Quellkopie prüfen.
      Die Integrationsfälle aus 4.6 und 5.14 einbinden, sobald vorhanden. Keine
      zweite Implementierung ihrer Fachlogik.
      **Codex** GPT-6.2 Sol · `high` · Test `run_smokes.py`

- [x] 6.14 **P1 Lesefehler von beschädigtem Audio trennen**
      **18.12.2026 lokal geprüft.** Einmaliges EIO beim zweiten WAV und
      anschließende falsche Quarantäneanforderung reproduziert.
      Zugriffsfehler setzen die Unit auf `error` mit `read_errors`. Der
      nächste Scan prüft sie neu. Import und As-is verlangen für `corrupt`
      denselben Formatbefund, dieselbe Dateiversion und SHA-256.
      `smoke_scan_read_errors.py` prüft EIO, EACCES, verpackte Fehler,
      Altzustand, Wiederherstellung während des Imports, Austausch bis
      unmittelbar vor dem Move und Quarantäne eines echten Defekts.
      Isolierte Windows-Suite 54/54 grün (98,6 s). Linux/Pi offen.
      `musik/scan.py:98–105,485–493,537–542` stuft jede Ausnahme beim Lesen
      als unlesbare Datei ein. Im Test mit zwei WAVs und einmaligem EIO
      für die zweite Datei blieb die Unit pending. Beide Dateien waren
      anschließend lesbar. `musik/engine.py:186–195,227–239` forderte beim
      Aufräumen trotzdem Quarantäne als corrupt für die zweite an. Die
      Existenzprüfung bemerkt die Erholung nicht. As-is nutzt denselben Pfad.
      **Abnahme** Zugriffsfehler getrennt erfassen und die betroffene Unit
      zurückstellen. Vor Quarantäne Dateiversion und Befund erneut prüfen.
      Temporäres EIO, EACCES, zwischenzeitlich ausgetauschte Datei und
      echter Formatdefekt müssen unterscheidbar bleiben. Wieder lesbare
      Dateien weder verschieben noch als erledigt übergehen.
      **Umsetzung** `make_unit` mit zwei lesbaren WAVs aufrufen und beim ersten Lesen
      der zweiten Datei EIO auslösen. Vor `trash_unreadable` die Lesbarkeit erneut
      nachweisen.
      **Codex** GPT-6.2 Sol · `high` · Test `smoke_scan.py`

- [x] 6.15 **P1 Lange Windows-Netzpfade korrekt auflösen**
      **18.12.2026 unter Windows geprüft.** Fehlenden UNC-Teil reproduziert.
      `openable` verwendet für absolute Langpfade `beets.util.syspath`.
      `smoke_scan_paths.py` prüft Laufwerk und UNC, 240/241/300 UTF-16-Einheiten,
      Unicode, bereits präfixierte Namen und wiederholte Konvertierung.
      Sieben gezielte Smokes im gemeinsamen Checkout und 45/45 auf isolierter
      Basis von `38426d3` grün. Datei- und Tagzugriff auf isolierter Freigabe offen.
      Folge zu 6.2. `musik/scan.py:52–57` setzt bei mehr als 240 Zeichen
      dasselbe Präfix vor Laufwerks- und UNC-Pfade. Der lokale Testpfad
      entsprach beets 2.14.1, beim UNC-Pfad fehlte der UNC-Teil gegenüber
      `beets/util/__init__.py:418–436`. Zweimaliges Anwenden veränderte
      das Ergebnis nochmals. Betroffen sind Tag- und Existenzprüfungen
      einschließlich `musik/doctor.py:283–286`.
      **Abnahme** Absolute Pfade mit der passenden beets-Konvertierung
      behandeln. Kurze und lange lokale Pfade, UNC, bereits präfixierte
      Namen und Unicode rein als Strings prüfen. Konvertierung ist stabil.
      Wenn später ein isoliertes Testshare verfügbar ist, zusätzlich
      Datei- und Tagzugriff ohne falsche Totmeldung prüfen.
      **Umsetzung** `openable` gegen `beets.util.syspath` für absolute Langpfade
      prüfen. Unter Windows das Ergebnis nochmals umwandeln, ohne eine Netzfreigabe
      zu öffnen.
      **Codex** GPT-6.1 Sol · `medium` · Test `smoke_scan.py`

## EPIC 5 + Späteres

- [x] 5.1 Routing umstellen (MG primär, spotDL/SomeDL Fallback) + README-
      YouTube-Breakage-Runbook straffen — **ERLEDIGT 2026-11-16
      (nachgetragen):** Routing lebt seit den MG-Integration-Stories
      (bot: free-text/Albums → _try_musicgrabber zuerst, YouTube-Kette
      als Fallback; Story 1.x/2.x), Runbook im README (yt-dlp-Absatz)
      mit 11.1 aktualisiert. EPIC 3 (Watched) heute abgeschlossen —
      Bedingung erfüllt. (Checkbox-Hygiene)
- [x] Phase 5b Windows-Bestand übernehmen — **AUSGEFÜHRT 2026-10-09**:
      Windows verify/snapshot (306 Alben/3.864 Items, 0 tote Pfade) →
      tar-over-ssh-Transfer (269 Ordner/4.137 Dateien/39 GB, 0 Fehler;
      SMB-Freigabe wäre ohne Admin nicht skriptbar) → Vollständigkeit exakt
      (nur die 12 bewusst ausgeschlossenen DB-Dateien fehlen) → Trockenlauf
      780 Units/751 would-as-is → Echtlauf 751 importiert, 0 Fehler, 97
      original_years gefüllt → **438 fälschlich als Ein-Track-Alben
      importierte Windows-Singletons zu Singletons konvertiert** und ins
      Singles/-Layout verschoben (34 echte Ein-Track-Alben per Windows-DB-
      Abgleich geschützt) → 29 Units mit unvollständigen Tags bleiben
      unangetastet im Staging (77 Dateien, später review/retry). Endstand:
      **322 Alben / 4.005 Items / 720 Künstler / 38,8 GB, 0 tote Pfade**,
      Plex-Scan, Snapshot, Bot aktiv; doctor --fix (48 Art / 63 Genre)
      nachgelaufen. Pi ist damit die vollständige alleinige Wahrheit;
      Windows-Kopie bleibt eingefrorene Sicherung.
- [x] 5b-Nachlauf Singles-Tree-Regel — **AUSGEFÜHRT 2026-10-09 Abend**:
      Scan erzwingt split_into_singletons für Units unter dem
      konfigurierten Singleton-Root (Root-Name aus dem paths.singleton-
      Template; konsistenter Album-Tag bleibt Album-Einheit) — die 29
      gestrandeten Multi-Single-Ordner (77 Dateien: je Datei Artist/
      Title + wahres Ursprungsalbum, als Album-Unit aber "inkonsistente
      Album-Tags"; should_split feuert bei einem Artist nie) liefen
      29/29 als Singletons, Genres/12 original_years inline gefüllt;
      Staging win-lib leer und entfernt; Endstand **323 Alben /
      4.087 Items / 0 tote Pfade**; smoke_singles_split.py (5 Fälle),
      README-Regel, PI-SETUP 5b nachgezogen.
- [x] 5.2 [ready-for-agent] **doctor: Staging-Roots zählen als
      „incoming", nicht als Orphans** — ERLEDIGT 2026-12-16:
      `find_orphans` leitet die Drop-Zonen jetzt aus der Config ab
      (`paths.incoming_path()` inkl. aller Unterordner wie
      `_incoming/windows`, `_incoming/musicgrabber`) plus Legacy-
      `<library>/unsorted`; Report-Wording auf „staging" umgestellt.
      Smoke smoke_doctor_orphans.py (10 Checks: Staging-Routing,
      Legacy-Zone, echter Orphan, _trash-Skip, Non-Audio, Custom-
      incoming_dir, DB-Row-Ausschluss).
- [x] 5.3 [needs-info] **Eine Stray-Datei im Bibliotheksbestand:**
      `The Fratellis/2008 - Here We Stand/18 Look Out Sunshine!.m4a`
      (10.10., 9,9 MB) hat keinen DB-Row (Album-Track 4 ist als FLAC in
      der DB), Plex zeigt sie als zusätzlichen Track — dasselbe Album
      wie der 2.3-Befund (Look Out Sunshine #4+#18, s. EPIC 2). Per
      `musik cleanup` entfernen oder als Bonus-Track importieren —
      Entscheidung des Nutzers (s. „Beim Nutzer anfragen"); Löschen nur
      über `musik guard`/Quarantäne. **ERLEDIGT 2026-12-15** (Nutzer:
      „datei löschen"): `musik guard` auf die Datei → Exit 0, dann über
      den Quarantäne-Flow nach `_trash/stray/20261215-204931/` mit
      Manifest-Zeile (außerhalb von `_trash` löscht kein Agent direkt);
      mit dem Leeren der Quarantäne (5.7) endgültig weg.
- [x] 5.4 [ready-for-agent] **Plex zeigt `_trash/` und `_incoming/`**
      (Befund 15.12., Plex-DB gegen beets-DB): die Musik-Section steht
      auf `/mnt/music`; Quarantäne- und Staging-Ordner liegen darin und
      werden mit indiziert — 69.074 Plex-Tracks gegen 46.629 beets-Items,
      die Differenz ist exakt 22.219 Teile unter `_trash/` (duplicate,
      va-redundant, source-cleanup …) plus 226 unter `_incoming/`, davon
      0 in der beets-DB. Ein Drittel von Plexamp ist aussortiertes
      Material, und jeder Musik-Scan (70 s) walkt es mit. Fix:
      `.plexignore` im Bibliotheks-Root (`_trash/*`, `_incoming/*`,
      `_backups/*` — Syntax nach Plex-Support „Special Keyword File/
      Folder Exclusion"), angelegt von `musik` beim Layout-Anlegen
      (idempotent; nur musik schreibt die Bibliothek); `musik doctor`
      meldet eine fehlende oder unvollständige Datei. Abnahme live:
      Plex-Teile unter `_trash` und `_incoming` = 0, Alben und Playlists
      unverändert, Musik-Scan kürzer. Braucht Owner-Freigabe — Plexamp
      verliert sichtbar rund 22.400 Tracks (s. „Beim Nutzer anfragen").
      **Freigabe 15.12. („ja, _trash/ und _incoming/ ausblenden") —
      UMGESETZT 2026-12-15 (233465f, 610fc97), live abgenommen:** Muster
      werden aus den konfigurierten Ordnern abgeleitet
      (`trash_path()`, `incoming_path()`, `backup_path()` — reine
      Abfragen ohne `makedirs`; ein Ordner außerhalb des Bibliotheks-Roots
      braucht kein Muster, der Root selbst kann nie eins werden);
      `plex.ensure_plexignore()` läuft als Layout-Schritt in jedem Ingest
      und in `doctor --fix`, nur bei konfiguriertem `musik: plex:`;
      `doctor` meldet fehlende Muster (Zeile „plex ignore file
      (.plexignore)"). Ohne Plex-Zusicherung vorher geprüft: keine
      Playlist-Zuordnung zeigt unter `_incoming`. Smokes:
      smoke_plex_ignore (9 Teile), smoke_ingest_roots 4/5 (Layout-Schritt
      ruft den Ensure). Review: Selbstreview in zwei Achsen (Standards +
      Story-Text) — die unabhängigen Review-Agenten scheiterten am
      Nutzungslimit; dabei gefunden und behoben: eine in ANSI
      abgespeicherte Owner-Datei hätte jeden Ingest-Lauf crashen lassen
      (jetzt byteweise erhalten), verlinkte Systemordner bekamen kein
      Muster, `trash_dir: null` hätte einen Ordner „None" angelegt.
      **Live-Abnahme 15.12. (Pi):** der 21:00-Ingest legte
      `/mnt/music/.plexignore` an (Kopfzeilen + `_trash/*`, `_incoming/*`,
      `_backups/*`) und vermerkte den Scan (Wiedergabe lief); der 21:15-Lauf
      holte ihn nach. Danach in der Plex-DB: Teile unter `_trash` 22.219 →
      0, unter `_incoming` 226 → 0, gesamt 69.074 → 46.628 bei 46.629
      beets-Items — kein Plex-Teil ohne beets-Row, und der eine beets-Row
      ohne Teil ist die vorbestehende `/mnt/music/_/0000 -/00.mov`;
      verschwunden sind nur Trash-/Staging-Einträge (Artists 4.389 →
      4.334, Alben 9.518 → 7.177). Playlists identisch (23 Playlists,
      2.235 Einträge, gleiche Zeitstempel). `doctor`: „0 pattern(s)
      missing", Vermerk gelöscht. **Scan-Dauer nicht belegt:** der einzige
      Leerlauf-Scan im Log (15.12. 16:08, vor der Umstellung, 69.074
      Teile) dauerte 34 s; alle Scans danach fielen in laufende
      Upgrade-Batches (21:15: 1.023 s — dabei entfielen 22.445 Teile;
      23:44: 75 s; 01:03: 897 s) und sind damit nicht vergleichbar. Die
      Leerlauf-Messung gehört zur 14.1/14.3-Nachmessung.
- [x] 5.5 [wontfix] **Musik-Section ohne Echtzeit-Erkennung** — Probe
      15.12.: eine neue sichtbare Datei unter `/mnt/music/_incoming/`
      löste in 108 s keinen Scan aus; dieselbe Probe in `Filme`,
      `Serien` und `Serien2` jeweils in derselben Sekunde (versteckte
      Dateien löst Plex nirgends aus). Vermutung (nicht belegt): Events
      tragen den echten Pfad `/srv/dev-disk-by-uuid-…/Musik/…`, die
      Location ist der Symlink `/mnt/music`. **VERWORFEN:** für musik
      folgenlos, weil `musik` den Scan selbst anstößt (5.6); ein Wechsel
      der Location auf den echten Pfad würde 69.000 gespeicherte
      Plex-Pfade umschreiben (m3u-Fallstrick).
- [x] 5.6 [ready-for-agent] **musik benachrichtigt Plex nach jedem
      ändernden Befehl** — **ERLEDIGT 2026-12-15 (64ea75b):** vorher
      fragte nur der Ingest nach (und nur bei neu hinzugekommenen
      Item-Ids), asis, der Bot und `musik plex`; Löschungen, der
      Review-Apply des Import-Monitors (läuft im Bot-Prozess, ohne CLI)
      und ein während Wiedergabe übersprungener Scan blieben am
      Plan-Scan hängen — die Meldung „wird beim nächsten Ingest
      nachgeholt" war uneingelöst, sobald der nächste Lauf nichts
      importierte. Jetzt läuft alles, was die Bibliothek ändern kann,
      durch `plex.run_with_sync` — der CLI-Dispatch (`import`, `retry`,
      `apply`, `review`, `dedupe`, `cleanup`, `asis`, `ingest`, `fetch`,
      `report`, `doctor`) und jeder Bot-Job (`bot._run_job`) — und endet
      in `plex.sync_library(token_vorher)`: angefragt wird nur bei
      geänderter beets-DB (Datei-Token statt Item-Ids — Importe UND
      Löschungen kommen an) oder offenem Scan, nie zweimal pro Befehl
      und DB-Zustand. Ein Scan, der nicht angefragt werden konnte
      (Wiedergabe länger als `scan_defer_max`, HTTP-Fehler, Server nicht
      erreichbar, Warten mit Ctrl+C beendet), oder ein Befehl, der nach
      einer DB-Änderung starb (auch der Ingest, egal wer ihn ruft), steht
      in `<state_dir>/plex-refresh-pending` und wird vom nächsten Lauf
      nachgeholt — **ohne Warteschleife** (ein Lookup, sonst bleibt der
      Vermerk stehen), damit ein ruhiger Timer-Lauf nie bei laufender
      Wiedergabe auf dem Ingest-Lock sitzt. Der Exit-Code bleibt der des
      Befehls; nach Ctrl+C (Exit-Code 130) wird nicht mehr gewartet, und
      ein Warten wird vorher angesagt. Ein Bot-Job ist ein Befehl:
      der nächste Job holt einen offenen Scan nach. Abweichungen vom
      Story-Text: `musik cleanup` räumt nur Quell-Reste im Staging auf
      (Nicht-Audio-Müll wandert nach `_trash/source-cleanup`) — keine
      Audiodatei und keine beets-Row ändert sich, es braucht keinen
      Scan; der pfadbezogene Refresh wurde nicht gebaut (ein
      Section-Refresh ist nicht-forciert und damit gleich billig); der
      Bot behält seine direkten `refresh_library()`-Aufrufe, sie tragen
      die Meldung an den Nutzer. Der Plan-Scan bleibt nur für Änderungen
      außerhalb von `musik` die Obergrenze. Smokes: smoke_plex_sync
      (11 Teile), smoke_ingest_perf_gates 9/13/14, smoke_plex_defer
      3b/4, smoke_ingest_roots (Haken abgekoppelt). **Live-Abnahme
      15.12. auf dem Pi:** Suite 37/37 aus isolierter Kopie (ohne
      `config.yaml` scheitert `smoke_guard` am Setup-Gate der CLI —
      Artefakt der Kopie, nicht des Codes); echter Haken: genau ein
      `POST /library/sections/4/refresh` → 200 → „Scanning Musik",
      Wiederholung und unveränderte DB stumm, kein Vermerk liegen
      geblieben; `musik cleanup --dry-run` stumm, Exit 0; erster
      Timer-Lauf mit neuem Code (16:15) still — 53 s / 26 s CPU, kein
      Scan im Plex-Log; Bot neu gestartet (16:09:57, Queue leer), Monitor
      200. Damit ist der Weg frei, das Plan-Scan-Intervall hochzusetzen
      (14.3).
- [x] 5.7 [ready-for-agent] **Quarantäne leeren — nur über einen
      gegürteten Befehl** (Nutzer 15.12.: „_trash auch mal löschen").
      Die Quarantäne hielt 214,2 GB in 33.593 Dateien (duplicate 170,6 GB,
      source-cleanup 15,2, va-redundant 13,9, orphans-mp3-20261210 10,7
      GB, Rest Kleinkram); ein Befehl zum Leeren fehlte — nur Handarbeit
      mit `rm -rf`, das Muster des Vorfalls 7.7. Fix: `musik trash`
      (Bestand) und `musik trash --empty --snapshot <Name>` mit
      Geländern: (1) nur unter dem Ingest-Lock (neu
      `paths.ingest_lock()`), (2) direkt gegen die beets-DB geprüft, dass
      kein Item unter `_trash` liegt (`guard.db_rows_under()` — `musik
      guard` überspringt die DB-Prüfung für Sicherungszonen), (3) ohne
      Snapshot-Angabe kein Löschen (wird im Manifest protokolliert; das
      Snapshot-Verzeichnis ist root-only, musik kann es nicht prüfen),
      (4) nur echte Ordner der obersten Ebene einer Quarantäne, die
      innerhalb der Bibliothek oder an ihrem Standardort liegt;
      `manifest.csv` bleibt und erhält eine `purged`-Zeile je Ordner.
      Danach Integritäts-Gate `musik doctor --quick`. Keine
      Altersschwelle und keine automatische Rotation — bewusst: die
      Quarantäne war beim Vorfall 7.7 die Rettungsquelle; wer eine
      Aufbewahrungsregel will, macht dafür eine eigene Story. Smokes:
      smoke_trash_empty (8 Teile), smoke_guard unverändert grün.
      **UMGESETZT 2026-12-15 (352a084), live geleert und abgenommen:**
      Dry-Run-Liste geprüft, Snapshot `Musik-pre-import-20261215-210139`
      gezogen, `musik trash --empty --snapshot …` hat 15 Ordner /
      33.594 Dateien / 214,2 GB in 50 s entfernt (Exit 0); in `_trash`
      steht nur noch `manifest.csv` mit 15 `purged`-Zeilen. Gate `musik
      doctor --quick`: 46.629 Items / 3.615 Alben, 0 tote Rows, 0
      korrupt. Der Platz ist damit noch nicht frei (5.8).
- [x] 5.8 [ready-for-human] **Platz der geleerten Quarantäne freigeben
      (214,2 GB) — ERLEDIGT 2026-12-16:** die gelöschten Ordner
      liegen in den älteren Snapshots, die sie mitgenommen haben —
      Tages-/Wochen-Snapshots rotieren von selbst (7 Tage / 4 Wochen);
      der Nutzer hat am 16.12. die beiden rotier-never
      `Musik-pre-import-20261210-*` per `btrfs subvolume delete`
      löschen lassen; auf Nachfrage auch
      `Musik-pre-import-20261215-210139` (exklusiv 120 KiB, vollständig
      von Daily-20261215/Weekly-20261213 gedeckt). Der RO-Snapshot
      `Musik-2026-12-03-manual-ro` bleibt unberührt.
- [x] 5.9 [ready-for-agent] **Bot läuft nach einem Pull mit gemischtem
      Code** — der Bot importiert viele Module erst bei Gebrauch. Vier
      Pulls am 15.12. (20:45–21:34) ohne Neustart, weil die Queue nie
      leer war: als b012 um 22:00 anlief, lud der seit 16:09 laufende
      Prozess die neue `ingest.py` in den alten Stand und starb an
      `ImportError: cannot import name 'ensure_plexignore' from
      'musik.plex'` — Batch auf „error". Behoben durch Requeue am 16.12.
      um 05:38 (Job 18867871; ein erneutes Anstoßen bucht nur nach, kein
      Re-Download). Die Regel „nach Pull Bot neu starten" (PI-SETUP
      5.7d Punkt 2) hängt am Menschen und an einer leeren Queue — genau
      die fehlt während einer Batch-Nacht. Fix: der Bot merkt sich beim
      Start den Codestand (`mtime` je `musik/*.py`) und vergleicht ihn vor
      jedem Job; bei Abweichung führt er den Job nicht im Mischbestand
      aus, sondern startet sich geordnet neu (wie nach einem Absturz)
      und nimmt den Job danach wieder an. Akzeptanz: ein Pull bei
      laufender Queue führt nie zu Misch-Code; ein Job geht dabei nicht
      verloren. Smoke mit angefasster `.py` zwischen zwei Jobs.
      **UMGESETZT 2026-12-16:** `bot.code_state()` = Fingerprint
      (`mtime_ns`+Größe je `musik/*.py` — bewusst nur diese Package:
      MusicGrabber läuft im Container, ein Pull kann ihn nicht mit dem
      Bot-Prozess mischen), aufgenommen in `cmd_bot()` vor dem
      Polling-Loop; Gate im `_worker` vor JEDEM Job (Telegram-Links,
      Callbacks und Monitor-HTTP-Jobs laufen alle durch diese eine
      Queue). Bei Abweichung: Job bleibt „queued" in der Persistenz,
      Chat-Notice (best effort, timeout 10 s), dann geordneter
      Selbst-Restart per `os._exit(75)` → systemd `Restart=on-failure`
      (RestartSec 15), `recover_interrupted()` reiht die Jobs im
      frischen Prozess wieder ein. Smoke `smoke_bot_code_guard`
      (4 Fälle: Fingerprint-Erkennung gegen isoliertes Fake-Package,
      Gate blockt + bleibt queued + Notice, Gate lässt frischen Code
      durch, Pull zwischen zwei Jobs) lokal grün. PI-SETUP 5.7d
      Punkt 2: manuelle Restart-Regel bleibt erste Wahl, Wächter
      dokumentiert.
- [x] 5.10 [ready-for-agent] **Ingest-Timer meldet „failed", wenn das
      Ingest-Lock belegt ist** — `ExecStart` der Unit ist `flock -n …
      musik.py ingest`; bei belegtem Lock endet `flock` mit Exit 1 und
      die Unit steht auf `failed` (16.12. 05:00/05:15/05:30 während
      Batch b011): kein Fehler, sondern der vorgesehene Ausfall, weil der
      Bot-Job dasselbe Lock hält. Es sieht aber wie ein Defekt aus und
      übertönt echte Fehler. Fix in `install.d/60-musik.sh`: `flock -n
      -E 75`, Exit 75 wird zu einer Journal-Zeile („ingest: Lock belegt
      — Bot-Job läuft, Lauf übersprungen") mit Exit 0, jeder andere
      Exit-Code bleibt erhalten. Akzeptanz: während ein Batch läuft,
      bleibt die Unit aktiv bzw. clean; ein echter Fehler (Exit ≠ 0 ≠
      75) steht weiter auf failed. Smoke für den Wrapper.
      **UMGESETZT 2026-12-16:** Wrapper `install.d/lib/musik-ingest-timer`
      (im Repo wie `musik-fs-snapshot`; = `flock -n -E 75` + Skip-Zeile
      mit Exit 0, jeder andere Exit-Code durchgereicht; `MUSIK_FLOCK`-
      Override für den Smoke, gleiche Masche wie `MUSIK_BTRFS`).
      `install.sh` installiert ihn nach `/usr/local/bin/musik-ingest-timer`
      und verdrahtet die ExecStart der Unit um. Smoke
      `smoke_ingest_lock_skip` (6 Fälle: Usage, frei+ok, echt failed,
      busy→Skip-Zeile/Exit 0, echtes flock auf Linux/CI, Installer-
      Verdrahtung) lokal grün. PI-SETUP 9.6 dokumentiert Verhalten und
      den Zwei-Zeiler-Rollout auf dem bestehenden Pi.
- [x] 5.11 [ready-for-agent] **Review-Apply bucht einen Abbruch als
      „angewandt"** — Befund 16.12.: Override auf Korn „2002 -
      Untouchables" (gültige MBID d8bb2b08…, alle 14 .wma ungetaggt)
      scheiterte am 15.12. 08:52 im Forced-Pfad an einem
      MusicBrainz-Hickser („forced id … not among candidates",
      session.py:700-705), Unit flog zurück an `review` — aber
      review.py:248 zählt `applied += 1` unabhängig vom Outcome-Status,
      und Job-/Spool-Summary meldeten „📋 Review … 1 angewandt"
      (spool.py:177). Aus Nutzer-/Agenten-Sicht war die Entscheidung
      damit „erledigt", während die Unit weiter in der Review-Queue
      stand. Fix: `applied` nur bei End-Status erhöhen
      (asis/review-apply/duplicate/ignored/unmatched); ein Zurückfallen
      nach review/unmatched wird als eigene Kategorie berichtet
      („zurückgestellt: <Grund>") — in Job-Summary UND Monitor-Feedback.
      Akzeptanz: ein Override, der nach review zurückfällt, erzeugt nie
      wieder ein „angewandt".
      **UMGESETZT 2026-12-16:** `apply_decisions_rows` liefert jetzt
      (angewandt, zurückgestellt, Meldungen); ein Outcome in
      `state.OPEN_STATUSES` (neue gemeinsame Quelle, ersetzt die
      verteilten Listen inkl. `spool._OPEN_STATUSES`) zählt als
      „⤴️ zurückgestellt [status]: <Grund>" — Konsumenten bot.py
      (`_execute_review`) und spool.py (Spool-Summary, Fehler-Gate jetzt
      „weder angewandt noch zurückgestellt") umgestellt. Smokes
      `smoke_review_apply_rows` (Fall 5 Bounce) + `smoke_spool`
      (3-Tupel-Mocks) grün; Suite 44/44.
- [x] 5.12 [ready-for-agent] **„As-is"-Klick auf tag-unvollständige
      Units wird still verschluckt** — Befund 16.12.: „As-is (eigene
      Tags)" auf 0000- (album=''), Real Rarities (alle Titel leer) und
      Laika Come Home (3 Dateien ohne Titel) importiert NICHTS:
      `cmd_asis` wählt nur tag-complete Units (asis.py:359-367,
      scan.py:190-220), die Units bleiben mit altem Zeitstempel in der
      Review-Queue, der Job endet als error mit ⚠️ „Status jetzt
      „review"" (asis.py:301) — sichtbar nur in der sitzungsgebundenen
      Auftragliste; die Spool-Zeile verfällt nach 5 Zyklen
      (spool.py:161). Der Nutzer klickt erneut, dieselbe Schleife
      (3 asis-Jobs am 14./15.12. für dieselben Units). Fix: das
      Scheitern muss an der Unit hängen und im Monitor sichtbar sein —
      z. B. `unit['last_action'] = {"action": "asis", "ts": …,
      "result": "abgelehnt: Titel fehlt in 11.mp3"}`, gerendert in der
      Review-Queue; alternativ/zusätzlich Button-Zustand aus den
      Snapshot-Unit-Daten vorab deaktivieren. Akzeptanz: kein stiller
      Klick mehr; jede abgelehnte Entscheidung ist mit Grund an der
      Unit lesbar.
      **UMGESETZT 2026-12-16:** `state.record_action(unit, action,
      result, note)` (Note-Deckel 200 Zeichen) wird von ALLEN
      Entscheidungs-Applys gesetzt — review.py (ignore/unmatched/
      angewandt/zurückgestellt) und asis.py `import_units`
      (importiert/abgelehnt + Grund, eigener load/save). Snapshot
      (`/api/status` review-Liste) trägt `last_action`, der Monitor
      rendert sie an der Unit: „🖱️ Entscheidung (asis) vor 2 h:
      abgelehnt — incomplete tags in f1". Smokes: review_apply_rows
      (ignore + Bounce), smoke_bot_http (Snapshot-Feld + Marker).
- [x] 5.13 [ready-for-agent] **Monitor-Kopf: „N Unit(s)" ist
      Pool-Gesamt, nicht offen** — Befund 16.12.: `headHtml` zeigt
      `sum(counts.values())` (bot_http.py:143) über ALLE Statusse —
      5704 = 2858 asis + 1758 auto + 1077 duplicate + 6 review +
      3 review-apply + 2 unmatched. Die Zahl schrumpft nie und wirkt
      zusammen mit „Ingest läuft" (Lock-Probe) und eingefrorener
      „letzte Änderung" den ganzen Tag wie ein hängender Ingest, obwohl
      der Lauf arbeitet (16.12.: pending 31→3, +32 asis-Imports,
      14:29 [unknown] importiert). Fix: Kopf trennt „offen: X
      (review/unmatched/pending/network)" von „Pool: Y (davon erledigt
      Z)"; „letzte Änderung" ggf. um aktuelles Phase-Heartbeat
      (ingest-current.json) ergänzen. Akzeptanz: während eines normalen
      Laufs zeigt der Kopf Fortschritt in den offenen Units statt der
      Pool-Gesamtzahl.
      **UMGESETZT 2026-12-16:** Snapshot `ingest.open` =
      Σ `state.OPEN_STATUSES` (pending/review/unmatched/network) neben
      `total` (Lifetime-Pool); Kopf zeigt „🗄 <offen> offen · <total>
      Unit(s)" mit Tooltip und labelt die Unit-Änderung ehrlich als
      „letzte Unit-Änderung" (die Lauf-Phase steht weiterhin am
      Ingest-Status). Smoke_bot_http: open==2 gegen seeded State +
      „ing.open"-Marker auf der Seite.
- [x] 5.14 **P0 Bibliothek und Unit-State über alle Schreiber koordinieren**
      Erweitert die offene Lock-Frage in EPIC 14. `musik/cli.py:12–48` koordiniert
      den Plex-Scan, sichert aber keine allgemeinen Schreibzugriffe. Bot-Fetch und
      Resume rufen `musik/bot.py:308–325` → `musik/fetch.py:887–910` direkt. Auch
      `musik/doctor.py:301–308` speichert ohne fix den ganzen State. Zwei Leser von
      `musik/state.py:49–68` genügten im Test, um review durch einen älteren
      Meta-Save auf auto zurückzusetzen. WAL schützt das JSON nicht.
      **Abnahme** Gemeinsamen Lock-Pfad für Timer (`install.d/60-musik.sh:169`), Bot
      und CLI aus `musik/paths.py:150–175` ableiten. Vor Lesen sperren oder
      Versionskonflikte abweisen. Unteraufrufe ohne Selbstblockade. Zwei
      Linux-Prozesse mit eigener state_dir und gleichzeitigem Resume, Doctor und
      Timer testen. Keine verlorenen Units, doppelte Imports oder unbegrenzten
      Wartezeiten.
      **Umsetzung** Am Timer liegt der Lock bereits außen. Für `ingest_lock`,
      `_run_exclusive` und `_deliver_fetch` den Besitzer klären. Der Windows-Test mit
      flock-Ersatz belegt keine Linux-Sperrwirkung.
      **Codex** GPT-6.2 Astra · `xhigh` · Test `smoke_ingest_lock_skip.sh`
      **17.12.2026 lokal** Verlorenes Review beim Meta-Save reproduziert.
      CLI und Bot nehmen `paths.ingest_lock` vor dem Zugriff, auch Fetch
      und Resume vor der Staging-Prüfung. Verschachtelung im selben Thread.
      Timer-Wrapper übersetzt CLI-Exit 75 in Skip. State-Saves prüfen die
      Dateiversion unter Lock. `smoke_writer_lock.py` testet getrennte
      Prozesse mit eigener state_dir. Download, Medienimport, beets und
      Plex isoliert bzw. simuliert. Windows isoliert 47/47 Smokes grün
      (105,7 s). Debian 12 in QEMU mit echtem flock, Timer-Wrapper,
      Resume und Doctor-Cache erfolgreich. Pi-Rollout mit Unit und Wrapper offen
      (PI-SETUP §9.6). Separates Backfill-Skript bleibt 5.15.

- [x] 5.15 **P1 Backfill muss Lock und Fehlerstatus beachten**
      **18.12.2026 unter Windows geprüft.** Falschen Erfolg bei zwei
      fehlgeschlagenen Schritten und fehlgeschlagener Probe reproduziert.
      Jeder beets-Versuch hält die konfigurierte Schreibsperre aus 5.14.
      Zwischen Versuchen ist sie frei. Der Abschluss meldet beide
      Einzelergebnisse und gibt Fehler einschließlich der optionalen
      Probe weiter. Probe explizit per `MUSIK_BACKFILL_PROBE` auswählen.
      `smoke_backfill_retry.py` prüft das Bash-Skript mit beets-Double,
      konkurrierendem Prozess, Retry, Erfolg und endgültigem Fehler.
      45/45 isolierte Smokes grün, lokaler Writer-Lock-Test ebenfalls.
      Linux/Pi offen. Laufende Backfills blieben unberührt.
      Das lokal vorhandene `manual_tests/backfill_retry.sh:6–25` startet beets
      direkt, wartet bei Fehlern und kann nach ausgeschöpften Versuchen durch die
      letzte Ausgabe Erfolg melden. Das konkurriert mit Bot und Timer, unabhängig
      vom SQLite-Timeout.
      **Abnahme** Folgeläufe über denselben Schreibschutz wie 5.14 führen. Lock
      zwischen Versuchen freigeben, erschöpfte oder endgültige Fehler mit Ergebnis
      je Schritt und Exit ungleich null melden. Mit beets-Double Lock belegt, Erfolg
      nach Retry und dauerhaftes Scheitern prüfen. Laufende Backfills unberührt
      lassen.
      **Umsetzung** Das Skript war beim Audit lokal ungetrackt. Vorher mit `git
      status` prüfen und den Nutzerstand erhalten. Fehlt es im Checkout, den
      Originalstand anfordern. Den Lock-Vertrag aus 5.14 verwenden.
      **Codex** GPT-6.2 Sol · `high` · Test neu `smoke_backfill_retry.sh`

- [x] 5.16 **P1 Jobabschluss an erreichte Ergebnisse koppeln**
      Lokal umgesetzt am 19.12.2026. Bot und Spool zählen angewandte,
      unveränderte, zurückgestellte und fehlgeschlagene Schritte gemeinsam.
      Neue beets-IDs belegen Zugänge. As-is unterscheidet reine Dubletten von
      Importfehlern. Erneut eingeplant werden nur vorübergehend blockierte
      Entscheidungen. Job, Telegram und Monitor zeigen dieselbe Bilanz.
      Abnahme mit `smoke_job_results.py`, `smoke_review_apply_rows.py`,
      Spool-, Resume- und Monitor-Tests. Die Tests isolieren die Jobsteuerung
      mit temporärer beets-DB und simulierten Diensten. Formatabdeckung über
      die bestehenden Album-, Singleton-, VA-, Tier-3- und Playlist-Smokes,
      da die Story weder Matching noch Formatregeln ändert.
      Zusammen mit Lock und Spool am 28.12.2026 in main integriert.
      Folge zu 5.11/5.12. `musik/bot.py:169–205,280–297,434–458,552–573,598–609`
      unterscheidet Lock-Erwerb, Rückgabecode und Erfolg unvollständig. Fetch-Double
      mit Timeout, RC 1 und null Dateien endete als done. Nach simuliertem
      Read-only-Fehler erhöhte `musik/review.py:267–273` applied und der Job meldete
      done bei Unit-Status error. Auch `musik/asis.py:459–478` verlangt keinen
      nachgewiesenen Zugang.
      **Abnahme** Pro Schritt angewandt, unverändert, zurückgestellt und
      fehlgeschlagen zählen. Timeout, busy, Import-RC ungleich null, Review-Ausnahme
      und nur Dubletten ohne Zugang im direkten und im Spool-Pfad prüfen. Job,
      Telegram und Monitor zeigen dasselbe Ergebnis und die mögliche Folgeaktion.
      **Umsetzung** `apply_decisions_rows` einmal direkt und einmal über
      `drain_and_execute` mit demselben Fehler prüfen. Für Fetch zusätzlich einen
      `FetchJob` mit Timeout und leerer Dateiliste verwenden.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_review_apply_rows.py`

- [x] 5.17 **P1 Upgrade-Erfolg je Auftrag verifizieren**
      Lokal umgesetzt am 19.12.2026 auf Basis von 3.6. Der Wechselbeleg
      verknüpft die geprüfte Aufnahme mit Batch, MG-Auftrag, beets-ID,
      Dateiversion und beiden Qualitätswerten. Fehlende oder unbestätigte
      Ziele parken den Batch. Staging-Reste und Pause liefern RC 2,
      Lock-Timeout RC 75. Der Bot zeigt jeweils `partial` mit Folgeaktion.
      11/11 Smokes und Monitor-Test bestanden. Das unveränderte Paar mit
      128/320 kbit/s zählt null Wechsel, der echte WAV-zu-FLAC-Wechsel
      im Testalbum nach Wiederaufnahme genau einen. Getestet wurden
      gezielt Wechsel, Identität, Qualität, Playlist, Lock und Jobsteuerung.
      Matching und Quellenformate bleiben unverändert.
      Zusammen mit 3.6 am 28.12.2026 in main integriert.
      `musik/upgrades.py:345–362,679–712` vergleicht den besten Namens- und
      Dauertreffer mit dem Kandidaten. Ein unveränderter Testbestand mit 128 und 320
      kbit/s ergab replaced=1 trotz Mehrfachtreffer. Partial und ingest-pending
      liefern RC 0, den `musik/bot.py:652–668` in done übersetzen kann.
      **Abnahme** Vorher und nachher Ziel-ID, überprüfte Aufnahme, Dateiversion,
      Qualität und Batch-Bezug vergleichen. Unverändertes Paar muss null Ersetzungen
      ergeben. Echten Einzelwechsel, fehlende Row, staged, partial und Lock-Timeout
      im Batch und Auftrag konsistent anzeigen.
      **Umsetzung** `_reconcile` vor und nach unverändertem Bestand aufrufen.
      `cmd_batch` und Bot-Abschluss auch bei `partial` und `ingest-pending` gemeinsam
      prüfen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_upgrades_reconcile.py`

- [x] 5.18 **P2 Abgelaufene Anmeldung bei Redirect erkennen**
      Am 20.12.2026 aus `217fe63` in den lokalen Arbeitsstand übernommen.
      Die Prüfung wertet Status und Location ohne Weiterleitung aus. Nur
      der bestätigte Wechsel von fresh zu stale löst pro Chat eine Warnung
      aus. Unklare Antworten ändern den letzten bestätigten Zustand nicht.
      `smoke_cookies.py` prüft den echten urllib-Opener mit synthetischen
      Antworten, Timeout, Cache, Warnungen und Schutz der Cookie-Werte.
      `musik/cookies.py:86–124` erwartet die Location als Rückgabewert. Der reale
      urllib-Opener mit synthetischer 302-Antwort und unterbundenem Redirect warf
      HTTPError. Die Prüfung meldete unknown, damit fehlt das Stale-Signal für
      `musik/bot.py:1015–1043`.
      **Abnahme** Status und Location der erwarteten Redirect-Antwort direkt
      auswerten, ohne ihr zu folgen. Login-Redirect, sonstige Umleitung, 200 und
      Timeout am Transport testen. Nur bestätigten Wechsel einmal melden, keine
      Cookie-Werte protokollieren.
      **Umsetzung** Die Antwort unterhalb von `_http_get` simulieren, damit
      `_NoRedirect` und die urllib-Fehlerbehandlung tatsächlich laufen.
      **Codex** GPT-6.1 Sol · `medium` · Test `smoke_cookies.py`

- [x] 5.19 **P2 Release-Prüfzeit bei Quellfehler beibehalten**
      Am 20.12.2026 aus `1e9e83f` übernommen und mit der Zustandsverwaltung
      aus 5.14 getestet. Erst wenn alle Künstler und Seiten geprüft sind
      und der Bericht geschrieben ist, wird der Prüfzeitpunkt aktualisiert.
      Bei 429 und 5xx höchstens zwei Wiederholungen nach 5 und 10 Sekunden.
      Längeres Retry-After hat Vorrang, über 60 Sekunden endet der Lauf.
      Der Teilbericht zeigt die Abdeckung und den Wiederholungsbefehl.
      `smoke_releases.py` bestätigt mit zwei Künstlern, dass die beim ersten
      Lauf verpasste EP im zweiten Lauf erscheint. Der Test lädt vor dem
      Zurücksetzen des Prüfzeitpunkts den aktuellen Stand von state.json.
      `musik/releases.py:83–123` schützt bei Transportfehler, zählt HTTP-Fehlschläge
      aber als geprüft. Ein einzelner simulierter 429 verschob den Zeitstempel bei
      RC 0. Das überspringt das bisherige Suchfenster bei der nächsten Ausführung.
      **Abnahme** Nur vollständig abgedeckte Zeiträume bestätigen. 429 und 5xx mit
      begrenztem Backoff und Retry-After behandeln, Teilergebnis melden. Mit einem
      erfolgreichen und einem fehlgeschlagenen Künstler prüfen, dass das offene
      Fenster beim nächsten Lauf wieder erfasst wird.
      **Umsetzung** `cmd_releases` mit vorbereitetem `releases_last_check` zweimal
      ausführen. Beim zweiten Lauf muss der zuvor übersprungene Zeitraum noch offen
      sein.
      **Codex** GPT-6.1 Sol · `medium` · Test neu `smoke_releases.py`

- [x] 5.20 **Context Mode für lange Diagnosen auf Windows erproben**
      Bei wiederholten Suchen in großen Ausgaben aus Ingest, Bot und Plex kann
      der lokale Index das erneute Einlesen vermeiden. Windows-MCP-Stichprobe
      vom 18.12.2026 mit v2.2.21: Drei Befunde in 501 kB synthetischen Logs
      wiedergefunden. Indexierung und Suche lieferten zusammen 4,4 kB Text.
      `rg` lieferte bei bekannten Suchbegriffen dieselben Befunde in 0,9 kB.
      **Abnahme** Bei wiederkehrender Log-Friktion dieselbe mehrstufige Diagnose
      mit bereinigten Logs in einer separaten Codex-Sitzung mit und ohne das
      Plugin durchführen. Gleiche Befunde nach Kontextkomprimierung wiederfinden
      und weniger Tool-Ausgabe oder Wiederholungsaufrufe messen. PowerShell,
      PortableGit und die Koexistenz mit bestehenden Hooks im jeweiligen Client
      prüfen. Der ZCode-Desktop ist upstream nicht getestet. Der Versuch bleibt
      auf der Dev-Box und verwendet keine Zugangsdaten oder Live-Bibliothek.
      [Upstream und Installationshinweise](https://github.com/mksglu/context-mode/tree/v2.2.21/docs/install).
      **Erledigt 2026-12-18, keine Einführung.** Zwei getrennte Codex-CLI-Sitzungen
      auf Windows mit GPT-6.2 Sol und 559 kB identisch bereinigten lokalen Logs
      (nur Ereignisklassen und ursprüngliche Zeilennummern). Codex bestätigte in
      beiden die manuelle Kontextkomprimierung. Alle Sollbefunde stimmten davor
      und danach. Ohne Plugin 935 B bei 9 Tool-Aufrufen vor und 410 B bei 2
      danach. Mit Plugin 1.647 B bei 10 Aufrufen vor und 159 B bei 3 danach.
      Die Hauptdiagnose nutzte nach der Komprimierung in beiden Fällen `rg`.
      Im gezielten Nachtest fand `ctx_search` nach der Komprimierung den Befund
      aus dem bestehenden Sitzungsindex (821 B, ein Aufruf). `rg` lieferte denselben
      Befund mit 42 B in einem Aufruf. PowerShell, PortableGit und ein zusätzlicher
      Test-Hook liefen mit dem Plugin. `ctx_index` benötigte im Test eine auf
      diesen Prozess begrenzte Tool-Freigabe. Die Abnahme zeigt funktionierenden
      Indexabruf, aber keinen Effizienzgewinn für diesen Diagnoseablauf.

- [ ] Offene Testfälle aus PI-SETUP Phase 8 (mobiler Netz-Test, 256-kbps-
      ffprobe-Check)
- [ ] SCOPE §8 unverändert: retag --apply, Deezer-Plugin, slskd/Soulseek,
      aktive Bestands-Upgrades

## EPIC 7 — Plex-Konsolidierung: eine Instanz, Musik auf die OMV-HDDs des Ziel-Pis

> **⚠️ VOR START Pflicht-Check (Nutzeranweisung 2026-10-09):** Jüngste
> Entwicklungen aus parallel laufenden Feature-Implementierungen (anderer
> Chat, u. a. bot.py/musicgrabber.py/setup.py/README — Stichwort
> Album-Angebot/Freitext-Alben) einarbeiten und den aktuellen Code-Stand
> prüfen, bevor eine dieser Stories begonnen wird.
> **Start ausschließlich nach explizitem Go des Nutzers.**

Entscheidungen (2026-10-09): Ziel-Pi **192.168.50.43** (SSH wie Pi 5,
Zugang siehe Chat/Memory — nichts Sensibles ins Repo). Darauf laufen der
bestehende TV/Film-Plex sowie **zwei HDDs im Gehäuse, verwaltet über
OpenMediaVault** (SMB nur für andere Geräte; Tool+Plex nutzen lokale
Pfade). Pi 5 wird danach anderweitig genutzt (kein Backup nötig), ABER
vor jedem Eingriff in den Ziel-Plex: **Backup der Plex-Metadatenbank**
(Story 7.0). Beets-DB bleibt lokal auf SD (SQLite niemals auf Netz-
Shares); Musik/_incoming/_playlists/_trash/_backups auf die HDD. Der
TV/Film-Erkennungsfehler verschwindet durch die Konsolidierung selbst
(nach Löschung der Musik-Server-Instanz gibt es genau einen Home-Server).

Vorwissen aus Exploration (Stand a61b489): install.sh ist im Wesentlichen
idempotent (config.yaml bleibt, venv bleibt, Units werden sauber neu
geschrieben, Plex wird nie angefasst, Tokens/State unberührt); Lücken =
Stories 7.1. Hardcodiert: MG-Staging-Mount in docker-compose.yml:32 und
kein first-class Re-Home → Story 7.2.

- [x] 7.0 Sicherungsnetz + Ist-Aufnahme — **AUSGEFÜHRT 2026-10-10**:
      Ziel-PMS-DB-Backup **3,6 GB tar auf HDD2/Rest** (library.db +
      blobs.db + Preferences.xml + LocalAdminToken, aus „Plug-in
      Support/Databases" nach kurzem Stopp). Inventur: ArgonEON, Debian 13
      trixie aarch64, OMV, 2×16,4-TB-btrfs (Musik/Filme/Serien2 auf HDD1,
      Serien/Rest auf HDD2), 238-GB-SSD-Root, Plex 1.43.4, kein Docker.
      ÜBERRASCHUNG: Musik-Share enthielt bereits **581 Alt-Ordner / 108 GB**
      (alte Kollektion, Nutzer-Entscheidung: „Importieren" → neues 7.7).
- [x] 7.1 Installer-Härtung — **2026-10-12 aufgegangen in EPIC 8**: die
      Exploration-Lücken (Idempotenz, state/-Erst-Lücke — letztere direkt
      gefixt: mkdir vor systemd, Live-Fall Ingest-Timer exit 66/NOINPUT —,
      fehlende Resume-Fähigkeit, keine OS-Erkennung) werden dort als
      Framework-/Modul-Stories 8.1–8.6 gebaut; rebuild --refresh bleibt
      als separates Playlist-Thema offen (Kandidat EPIC 2-Umfeld).
- [x] 7.2 — **ENTFALLEN (Redundanzcheck)**: Symlink /mnt/music → HDD-Share
      hält alle Pfade identisch (DB/config/Playlists/compose-Mounts) —
      rehome-Befehl und compose-Env-Gerung werden nicht gebraucht; Symlink-
      Trick in PI-SETUP Phase 10 dokumentiert.
- [x] 7.3 Ziel-Pi vorbereiten — **AUSGEFÜHRT 2026-10-10**: Symlink, Docker
      (docker.io + docker-cli — CLI ist auf trixie nur ein Recommends,
      OMV-apt überspringt es!), Compose-Binary v5.6.0, Clone cdc81a4,
      install.sh „Ready" (config unangetastet), config+cookies+discogs
      kopiert (md5-identisch), Plex-Token der Ziel-Box übernommen, SSH-Key
      Pi-zu-Pi.
- [x] 7.4 Bibliothek transferieren — **AUSGEFÜHRT 2026-10-10**: Pi-5-Dienste
      gestoppt/deaktiviert + MG compose down; rsync 44 GB/31 MB/s (exit 23
      nur Verzeichnis-mtimes); **report --verify: 4.101 Items / 325 Alben /
      0 fehlende Pfade**. Plex-Musik-Section: API-Anlage an PMS 1.43
      gescheitert (location[0] abgelehnt; Scanner heißt „Plex Music");
      Alt-Section-API-DELETE brachte den PMS zum ABSTURZ (Neustart ok,
      TV/Film unversehrt — Backup stand bereit) → **Section-Anlage =
      Nutzer-UI-Schritt**, Playlists folgen nach Scan (offen in 7.6).
- [x] 7.5 Bot + MusicGrabber umziehen — **AUSGEFÜHRT 2026-10-10**: MG-Daten
      (62 MB) übernommen, Container healthy, API 200, min_audio_bitrate
      nachgezogen (fiel auf 128 zurück → wieder 192), Staging durch Symlink
      sichtbar+schreibbar; Pi-5-Bot VORher gestoppt (Single-Poller), Token
      kopiert, Ziel-Bot aktiv (journal sauber), Ingest-Unit läuft.
- [x] 7.6 Abkoppeln + Abnahme — **AUSGEFÜHRT 2026-10-10**: Nutzer-UI
      erledigt (Musik-Section „Musik" auf /mnt/music, key=4; Pi5-Server
      im Konto gelöscht → ein Home-Server). Erster Fullscan: 1.100
      Künstler stabil. CLI-Akzeptanz: YouTube-Download (Cookies aktiv)
      → Import → korrekte Duplikat-Erkennung (Grauzone-Re-Download
      verworfen, bessere Kopie existierte). Playlists: state/playlists/
      nachgezogen, dests aus item_ids regeneriert (zwei Fallstricke:
      veraltete Dateinamen in m3us + Library()-relative-Pfade-Gotcha,
      beide in PI-SETUP Phase 10 dokumentiert) — **alle 5 Playlists
      serverseitig verifiziert** (6/51/11/57/5 Tracks). Plexamp-Endcheck
      beim Nutzer. Nachtrag-Backlog: rebuild --refresh (dests aus
      item_ids neu auflösen als first-class Option) — Kandidat für 7.1.
- [x] 7.8 Windows-Ablage (Nutzer-Wunsch 2026-10-10) — **AUSGEFÜHRT**:
      ingest-Roots konfigurierbar (`musik: ingest: roots`, Default =
      MG-Staging nur → bestehende Setups unverändert; Smoke
      smoke_ingest_roots.py, 5 Fälle, alle 11 Smokes grün);
      drop-here.bat (robocopy-Kopie auf `\<pi>\Musik\_incoming\windows`,
      Multi-Drop, Namenskollisionen mit -2-Suffix, MUSIK_DROP-Override,
      Share-Probe vor dem ersten Kopieren); README „Windows-PC → Pi
      library" + Dateitabelle, PI-SETUP Phase 10; Deploy auf Ziel-Pi
      (config-Roots + Dropzone) im selben Zug.
- [x] 7.7 NEU (Nutzer-Entscheidung 2026-10-10 „Importieren"): Alt-Kollek-
      tion im Musik-Share (581 Ordner / 108 GB) über musik importieren —
      scan → Trockenlauf → asis-Echtlauf (stundenlang, nohup) → cleanup →
      doctor → Plex-Scan; Überschneidungen mit dem Bestand klären die
      Qualitätstiers; beets organisiert die Dateien nach config-Regeln um.
      **ERLEDIGT — Nutzer-Bestätigung 16.12.2026 (Import abgeschlossen).**
      **⚠️ VORFALL 2026-12-03 (Datenverlust, Agent-Schuld — offene
      Wiederherstellung):** Der Agent betrieb 7.7 eigenständig (Batches à
      ~45 Ordner kopieren → Timer importieren → verifizieren → Originale
      löschen). **Root-Cause:** die Batch-Aufräum-Skripte löschten
      Quell-Ordner per `rmtree /mnt/music/<Name>` — bei Alt-Ordnern, deren
      Name EXAKT dem beets-kanonischen Albumartist entspricht (z. B.
      „Böhse Onkelz"), schrieb der Import die kanonischen Dateien in
      denselben Pfad, und das spätere räumende rmtree zerstörte den
      KANONISCHEN Bestand mit. **Befund:** 5.690 DB-Rows ohne Datei
      (224 Artist-Tops; davon 166 Rows Alt-Bestand vor 30.11., 5.524
      Rows = frische Alt-Kollektions-Imports). Keine btrfs-Snapshots,
      Dateien NICHT im _trash (rmtree umgeht Manifest), Pi-5-Kopie
      verworfen (7.6). **Wiederherstellung:** (a) 162 Okt-Rows +
      Alt-Bestand über die eingefrorene Windows-Kopie (Stand 9.10.,
      Phase 5b) zurückspielen; (b) Rest über Beschaffung neu holen
      (MG/lossless-first, 3.3-Maschinerie); (c) tote Rows `doctor`-pflegen.
      **Regel ab sofort:** Originale-Quellen nur noch per SSH `mv` in
      einen Quarantäne-Ordner (z. B. `/mnt/music/_imported-sources/`),
      Löschung erst nach Gegencheck „Top-Name nicht als DB-Albumartist
      in Nutzung" — oder ganz dem user überlassen. ToDos: Wiederher-
      stellung B/C-Fälle, Sweeps um Per-Unit-Pfadprüfung härten.
      **Stand 2026-12-07 (Wiederherstellung + Dedupe):** Trash-Rückholung
      1.392 + Neu-Tagging/asis der Reste erledigt; Nutzer hat Offline-
      Backup der Alt-Kollektion gefunden, kopiert chargenweise selbst
      (Restore-Listen `_RESTORE-196-ARTISTS.txt` / `_RESTORE-461-ALBEN.md`
      im Share; `_ALT-KOLLEKTION-nicht-in-DB.txt` veraltet, nicht nutzen).
      MG-Neubeschaffung (Nutzer-Entscheidung, 2. Chat) erst NACH PC-Restore
      für den echten Rest. DB ~41.8k Items, 0 tote Rows. Fingerprint-
      Backfill 21.3k Items (custom `state/fp_backfill.py`, Batches mit
      Lock-Retry); `dedupe --fingerprint --apply` erledigt: 200 cross-
      album-Gruppen, 271 Dateien → _trash (reversibel). White-Album-
      Dubletten vom 20.10. geräumt (30/30). Offen: MG-`Singles/Unknown`-
      Stau (129 Dateien, Alt-Bestand), Snapshot-Automatisierung als
      eigene Story, `discogs_token.json` fehlt auf dem Pi.
      **⚠️ VORFALL 2026-12-16 (Hardware): Musik-HDD ausgefallen.** Beide
      HDDs verschwanden aus dem System (ArgonEON-USB-Bridge/Strom;
      sdb 3.718 rd-errs → RO → device gone); DB-Datei hatte 16 btrfs-
      csum-Korruptionen. Reboot re-detekte beide Platten (ro→rw);
      `sqlite3 backup-API`-Salvage aus der korrupten DB ergab eine
      VOLLSTÄNDIG intakte DB (integrity ok, 46.5k Items, letzter Import
      14:28 des Tages) → als live-DB getauscht (`beets-library.db.corrupt-
      20261216` bleibt als Beweis-Stück im Share). Bot+Timer neu gestartet.
      btrfs-Scrub läuft (mappt weitere korrupte Dateien — Audio-Treffer
      wären via Nutzer-Backup/MG zu ersetzen). **Hardware-Empfehlung an
      Nutzer:** Gehäuse/Stromversorgung prüfen (beide Platten gleichzeitig
      weg = Bridge/PSU, nicht die Platten selbst); Upgrade-Scans/Batches
      erst nach Scrub-Ergebnis + Stabilitätsbeobachtung fortsetzen (32
      Batches queuiert, Heavy-Fenster-Gate aktiv). Upgrade-Scan vom 9.12.:
      3.860 Kandidaten (fresh), b010–b012 done (u. a. 28 ersetzt/41
      Namensvetter verworfen), b006 wartet im Heavy-Fenster.
      **Nachtrag „NEU 13.7“ (Gate lokal erledigt in 2.11) — MG-Album-Jobs liefern teilweise UNVOLLSTÄNDIGE
      Tracklists still ab — Audit 16.12. hat es bestätigt.** Befund
      16.12.: Mehnersmoos „saufen" kam mit 7/14 Tracks an (Downloader
      lässt fehlende Tracks weg statt zu failen, Unit zählt trotzdem als
      „importiert"). **Voll-Audit aller 58 MG-Album-Imports gegen
      Deezer (state/mg_albums.json → audit_mg_albums.py):
      23 Lücken-Alben, 17 nicht auf Deezer (unverifizierbar).** Härte-
      grade: 0-Track-Imports: Fontaines D.C. „In the Modern World",
      Mehnersmoos „Pennergang", Sans Froid „Hello, Boil Brain",
      Whiplash „Power and Pain"/„Ticket to Mayhem", Xentrix „For Whose
      Advantage", Chemical Brothers „Come With Us (2002)"-Variante.
      Schwer: Mehnersmoos Sexy 2/13, Neues von 4/13, Avalanches „No
      Bad Memories" 1/31, Fontaines Dogrel/Dopamine 5/11. leicht:
      Stadium Arcadium 28/29, Xentrix Allied 10/11. Einzelfall saufen
      live behoben (Deezer-Trackliste, 7 nachgeladen; 3 bleiben Lücke:
      YT führt nur Remixe, Originals nicht verfügbar; Ausländer kam als
      SoundCloud-Original 160k per Gap-Fallback ≥64k, SCOPE §4.9).
      **Ursprüngliches Gate-Design (Umsetzung siehe 2.11):** nach MG-Bulk-Import Trackzahl gegen
      Zweit-Source (Deezer, MB-Fallback) prüfen; Gap-Erkennung über
      Tracknummern; Lücken → automatischer Retry je fehlendem Track
      (strikter Titel-Token-Match + Dauer-Check ±8s (SoundCloud-Intro
      bis +45s tolerabel), Remix/Edit/„Free DL"-Marker ablehnen;
      Gap-Fallback ≥64k); Unit-Status ehrlich „partial" statt
      „importiert". Bechte: MG-Container startete nach dem 16.12.-Crash
      NICHT selbst (`docker start musicgrabber` — Restart-Policy prüfen).
      Reparatur der 23 Alben bleibt separat offen (ein Album als Pilot,
      dann Rest). Die globale Qualitätslinie bleibt auf 192 kbit/s.

Reihenfolge: 7.1+7.2 sofort baubar (deploy in 7.3/7.4); 7.0+7.3 live,
dann 7.4→7.5→7.6 an einem Abend. Rollback bis 7.6: Pi 5 unangetastet.

## EPIC 8 — Portabler One-Shot-Installer (Plan genehmigt 2026-10-12)

> Nutzerentscheidungen (2026-10-12): **beide Pfade gleichwertig** — OMV nur
> auf Debian/Raspberry Pi OS, Ubuntu bekommt den ohne-OMV-Pfad (fstab +
> Samba mit force user, kein Hack für OMV-auf-Ubuntu); **Plex nativ** per
> Paket (apt-Repo, trixie-SHA1 → auto Plan B direktes .deb); **Tests in
> QEMU-VMs** auf dem Windows-PC. Der laufende Pi (192.168.50.43) bleibt
> unangetastet — kein Installer-Code gegen ihn, er sieht den Epic nur per
> git pull; install.sh bleibt über `--core-only` abwärtskompatibel.
> Architektur: modularer Treiber + install.d/-Module, State/Resume unter
> /var/lib/musik-installer, Destruktiv-Guards, --dry-run/--answers/
> --non-interactive, offene Modul-Registry für spätere Tandoor/Immich-
> Stories. Nicht-Ziele: Datenmigration Pi→Dell (später eigene Story),
> Plex als Docker, OMV auf Ubuntu erzwingen.

- [x] 8.1 Installer-Framework — **2026-10-12**: install.sh = modularer
      Treiber (Module als eigene Prozesse: 0=ok/77=skip/78=fail; Pflicht-
      modul-Fail stoppt mit Resume-Hinweis, Optionalmodul-Fail fragt/
      läuft weiter), install.d/lib/common.sh (State %q-atomar, Prompts
      never-ask-twice, menu/confirm, run()=Dry-Run-fähig, sudocmd),
      Module 00-detect (OS/Arch-Matrix, OMV nur Debian-Familie, RAM/Platz-
      Warnung, sauberer Abbruch auf Nicht-Linux VOR jeder Änderung),
      10-base (Grundpakete, fpcalc-Label-Drift aus 6.5 korrigiert),
      60-musik (bisheriger install.sh-Kern, Verhalten unverändert,
      --library/--no-systemd weiter gültig); CLI: --core-only/--only/
      --list/--fresh/--resume/--add-disk/--dry-run/--answers/--non-
      interactive; Treiber-Logiktests unter Git Bash: Pflichtfail-Stop,
      Resume-Skip, Optionalfail-Weiterlauf, Dry-Run ohne MOD-Persistenz
      (Laufzeit-Statustabelle gefixt), Answers-Parser zeilenweise (kein
      source), Prompt-Rückgabe stderr-getrennt; .gitattributes pinnt *.sh
      auf LF (autocrlf=true hätte CRLF-Checkouts produziert); subsummiert
      7.1. **Offen bis 8.7:** QEMU-Matrix gegen echte Debian/Ubuntu-VMs
- [x] 8.2 Platten-Modul — **2026-10-12**: install.d/20-disks.sh — Kandidaten
      nur ganze, NICHT eingehängte Datenplatten (Root-Platte fällt unter
      dieselbe Regel), Identitätsanzeige (Modell/Serie/Größe/alter Typ/
      Partitionen) vor Formatierung, Bestätigung nur durch Eintippen von
      JA — bewusst NICHT State-speicherbar (confirm_destructive; nicht-
      interaktiv nur mit --force), wipefs+mkfs btrfs (single/raid1,
      1–2 Platten) oder ext4, fstab per UUID+nofail mit Backup+mount -a-
      Probe+Rollback, Idempotenz (bereits gemountet/OMV-Symlink → ok ohne
      Format), OMV-Bestandserkennung → nur /mnt/music-Symlink auf den
      Share (+Schreibprobe, force-user-Hinweis), Strategie-Menü fstab|
      OMV|ohne Platte; --add-disk: separater Mount oder btrfs device add
      (Balance nur als Hinweis — Stunden auf Multi-TB); Mock-Harness
      manual_tests/harness_disks.sh (6 Szenarien, 23 Assertionen, läuft
      auch Git Bash): fstab-Lauf, Idempotenz, OMV-Skip, beide Add-Disk-
      Wege, destruktiv-ohne--force → alles grün; INSTALLER_MUSIC_MOUNT/
      INSTALLER_FSTAB als dokumentierte Harness-Overrides
- [x] 8.3 OMV- + Samba-Modul — **2026-10-12**: 30-omv — nur bei
      ANSWER_omv_supported=1 (Ubuntu → ehrlicher Skip mit Pfad-Verweis);
      Bestands-OMV (ArgonEON) → nichts ändern, Integrations-Checkliste
      (force user, smbmd-Probe, --only disks nach Share-Anlage); frische
      Installation über das offizielle omv-extras-InstallScript mit
      Vorab-Warnung (10–20 min, apt-Übernahme, SSH-HÄRTUNG — Key-Login
      sichern!), Install-Entscheidung durch disks_mode=omv vorbefriedigt
      oder explizites Menü; 32-samba — skippt bei OMV, braucht
      Musik-Root (ANSWER_library), samba apt + idempotenter Share-Block
      „Musik“ (Marker) mit force user + guest ok (drop-here.bat-Parität,
      Live-Lektion Phase 10), map to guest per sed in den BESTEHENDEN
      [global]-Block (kein Dublett-Abschnitt — testparm duldet das nicht),
      smbd enable+Probe Port 445, kein Port-Forwarding-Hinweis;
      finish(skip) gibt Meldung jetzt auch auf Konsole (stderr);
      Harness manual_tests/harness_samba.sh: 9/9 grün (Share-Anlage,
      Idempotenz byte-identisch, OMV-Rückzug, Ubuntu-Skip), disks-
      Harness 23/23 unverändert
- [x] 8.4 Docker- + Plex-Modul — **2026-10-12**: 40-docker — Distribution-
      pakete (docker.io + docker-cli explizit: trixie-Recommends-Falle aus
      7.3), Compose-v2-Standalone-Binary arch-bewusst (aarch64/x86_64 statt
      hartkodiertem aarch64 aus 9.1), Dienst-Probe, Run-User in docker-
      Gruppe mit Neu-Anmelde-Hinweis, Menü ja/nein; 50-plex — nativer
      apt-Repo-Weg mit automatischer SHA1/sqv-Erkennung → Plan B (Repo
      .disabled + neuestes .deb arch+distro-bewusst von plex.tv-API),
      danach Assistenz: Claim-URL, PlexOnlineToken aus Preferences.xml,
      plex-Block-Setter für config.yaml per Inline-Python (ersetzt
      kommentierte Platzhalter ODER fügt unter musik: ein, Backup vorher;
      ohne config.yaml → --only plex später), Berechtigungs- und Remote-
      Access-Hinweise; finish(ok) meldet jetzt auch auf Konsole;
      hostname -I unter pipefail robust (Git-Bash-Live-Fund); Harness
      manual_tests/harness_dockerplex.sh 17/17 (Frischinstall, Idempotenz,
      Claim-Pfade, Setter mit kommentierten Platzhaltern UND ohne
      plex-Block — echtes venv-Python), Regression disks 23/23 +
      samba 9/9
- [x] 8.5 musik-Modul polished + MusicGrabber-Modul — **2026-10-12**:
      60-musik per Kommentar-Diff gegen den alten install.sh-Kern
      verifiziert (nur intendierte Rahmen-Änderungen: run/sudocmd/have,
      finish-with-Resume-Hinweis, Dry-Run-Guards; systemd-Units und
      venv-Gate waren Dry-Run-undicht — gefixt); 70-musicgrabber —
      Staging-Anker host-seitig als Run-User (Crash-Loop-Lehre 9.8),
      .env aus Example mit PUID/PGID (KEIN API-Key — UI-Lockout-Lektion),
      compose up nur wenn Container nicht läuft (2,6-GB-Pull),
      HTTP-Probe mit Geduld (INSTALLER_MG_WAIT, Default 600 s),
      ohne Musik-Root sauberer Skip; install.ps1 Self-Test nachgerüstet
      (6.5-Drift, Parität zu install.sh) + README-Satz, PI-SETUP-Statusnote;
      Harness 9/9 (seit 8.10 in manual_tests/smoke_mg_mount.sh), Regression: disks 23/23,
      samba 9/9, dockerplex 17/17
- [x] 8.6 Verify-Modul — **2026-10-12**: 90-verify tastet jede Komponente
      REAL ab (nicht dem State glauben): Musik-Root (Mount/Symlink/Ordner +
      Schreibprobe als Run-User), musik-Tool (venv+config) + Erinnerungen
      für fehlende Tokens/Cookies/Allowlist, systemd-Units (enabled/aktiv),
      Docker (docker info) + MG (Container + Web-UI-Probe), Plex (API
      :32400/identity + Claim-Check), SMB (OMV-Zweig vs. samba-Share +
      Dropzone-Pfad), OMV-Hinweis nur wenn Musik-Root nicht verdrahtet;
      sammelt „manuell offen“-Liste (bewusste UI-/Einmal-Schritte) statt
      zu failen — Modul ist reine Diagnose; doctor-Empfehlung mit
      --limit 50 (Erstlauf ohne Limit = Stunden, PI-SETUP-Warnung);
      Harness manual_tests/harness_verify.sh 13/13 (Voll-Host und leerer
      Host)
- [x] 8.7 QEMU-Testmatrix + Doku — **2026-10-12**: VM-Harburg auf dem
      Windows-PC aufgebaut (scoop-QEMU ohne Admin, da choco/UAC scheiterte;
      Debian-12- + Ubuntu-24.04-Cloud-Images, Cloud-init-NoCloud per
      SMBIOS+HTTP-Seed, virtuelle 8-GB-Datenplatten als echte
      mkfs/mount/fstab-Kandidaten; WSL2-Komponenten wurden versehentlich
      mitinstalliert — brauchen Neustart, ungenutzt gelassen).
      manual_tests/qemu_matrix.sh (setup/boot/run/stop) dokumentiert die
      Prozedur inkl. der beiden VM-Wartfälle (Cloud-Root 3–3,5 GB zu klein
      für Docker+Plex+venv → Resize+growpart; dpkg-interrupt nach Voll-Disk).
      **Matrix-Ergebnisse echt grün:** Debian 12: detect, disks (btrfs auf
      vdb, fstab verifiziert), base+musik (Self-Test, Units enabled),
      Resume-Idempotenz (3 Skips), --add-disk (vdc → /mnt/disk2 inkl.
      fstab), docker (Compose v5.6.0 amd64 + hello-world-Container-Run),
      plex (Repo-Weg, Dienst aktiv, Claim-Ausstieg sauber), samba (testparm
      bestätigt force user/guest ok), verify (Report-Karte trifft den
      Ist-Zustand exakt, 5 manuelle Schritte). Ubuntu 24.04: detect mit
      OMV-Ablehnung, disks btrfs, base+musik (Self-Test, Units), docker,
      verify. **7 echte Modul-Bugs fand und fixte die Matrix** (btrfs-progs
      fehlt, blkid ohne sudo-PATH, Deno-Pfad ~/.config/spotdl + unzip,
      --add-disk vom Resume-Skip verschluckt, fstab-Doppelcheck auf falsche
      Variable, docker-cli-Paket nur trixie, gpg ohne --yes, dpkg-Lock-
      Retry) — Commit-Kette c180591…; Mock-Harnesses 71+ Assertionen
      grün gehalten. **Bewusst NICHT in der VM:** OMV-Installation (10–20 min
      InstallScript, übernimmt die VM — Erst-Test auf dem Dell-Tag geplant;
      Ubuntu-Ablehnung + Bestands-OMV-Integration sind gedeckt), MG-
      Container-Deploy (2,6-GB-Pull; Logik im Mock-Harness). Doku:
      PI-SETUP Phase 1+2 zum One-Shot-Kapitel verschmolzen (Modultabelle,
      Robustheit, manuelle Varianten), 5.1/9.1 Installer-Verweise, README
      (Linux-Absatz + Dateitabelle). Offen vom Epic: nichts — Dell-Tag:
      OMV-Modul erstmalig real, 7.7 Alt-Import, 8.8-Migrationsstory
- [ ] 8.8 Dell-Tag: One-Shot-Installer auf echter Hardware + Migration
      Pi→Dell **[STATUS 2026-11-16 (Nutzer, nach Selbstkorrektur): der
      Dell läuft SEITENFREMD — 192.168.50.171, Ubuntu Server 24.04.5,
      Dienste Immich/Mealie/Audiobookshelf; das Musik-Tool läuft
      WEITER auf dem Pi mit Plex. Damit: (a) Hardware = Dell OptiPlex
      (Modell/RAM/Disk offen), (b) OS = Ubuntu Server 24.04.5 ✓
      (Nutzer-Wunsch: beide Maschinen Ubuntu-Server-kompatibel halten —
      falls 8.8 EINMAL kommt: Installer-Ubuntu-Pfad, OMV/Debian entfällt;
      Ubuntu-Pfad ist dauerhaft abgesichert via CI ubuntu-latest +
      ubuntu-24.04-arm und EPIC-8-QEMU-Matrix), (c) SSH-Zugang Dell
      unbekannt (ED25519-Hostkey erfasst), (d) Plex-Rolle: bleibt
      erstmal auf dem Pi, (e) 7.7-Timing offen. Story bleibt vertagt/
      grilling-ready bis der Nutzer die Migration anstoßen will.]**
      **CI-Fund 16.12.** (install-Job, seither `--core-only`): das
      Plex-Modul scheitert am Repo-Weg auf ubuntu-latest („plexmediaserver-
      Installation fehlgeschlagen") — vor einem 8.8-Start das Modul gegen
      Ubuntu 24.04 härtetesten (der Plan-B-.deb-Weg greift nur bei
      SHA1/Sequoia, QEMU-Matrix hat bislang nur Debian-Pfade gesehen).
      Ursprüngliche Offen-Liste: (a) Dell-Hardware konkret (Modell/RAM/Disk-Layout,
      Btrfs-Array-Form), (b) Ziel-OS (Installer-Matrix: Debian-Pfad,
      OMV nur Debian), (c) neue IP/Hostname, (d) **Plex-Rolle — die
      größte Frage**: wandert PMS vom Pi mit (PMS 1.43.4 + Watch-State +
      ~254 GB Medien) oder bleibt der Pi Plex-Host und der Dell wird
      nur Beschaffung + Bibliothek? Bestimmt Downtime und cutover,
      (e) 7.7 (108 GB Alt-Kollektion): Import-Zeitpunkt auf dem Dell,
      NACH der Migration (Erstdrop auf die neuen Disks).
      Migrations-Inventar (Pi → Dell): /mnt/music-Medien (254,5 GB,
      ~26.8k Items) + beets-library.db; ~/musik/state (state.json mit
      Units/Review-Historie, action-spool, ingest.lock); tokens +
      cookies.txt (telegram_token.json, beatport_token.json,
      discogs_token.json, cookies.txt — alles gitignored, manuell
      übertragen!); MG-/data-Volume (sqlite: Index + **Watched-Playlists/
      Artists-Konfig** + Library-Filesystem-Identity aus 4.5.4); MG-
      Checkout (git pull); systemd-Einheiten (musik-bot/timer); Plex-DB
      falls mitwandern.
      Sonderfälle: **LIBRARY_MOUNT_CHECK=false** für die Umzugsphase
      (11.8-Guard merkt sich fs-Identität — beim Disk-Wechsel „It moved
      on purpose" oder Env; danach Guard wieder an), Watched Artists/
      Playlists ziehen mit /data um (from_date bleibt — KEIN Retro-Re-
      Download, solange redownload=false und /data mitkommt).
      Verify-Matrix: Bibliothek-Count 1:1, beet-ls-Stichproben, Plex-
      Scan, Bot-End-to-End (Spotify- + YT-Link), Watchlist-Refresh
      ohne Re-Download (3.1-Invariant). Rollback: Pi bleibt bis grüner
      Verifikation komplett intakt; **kein Doppelnutzen** — Telegram-
      Long-Polling und MG-Port nur auf EINER Maschine aktiv.

- [x] 8.9 **P1 Installer-Dry-run ohne Verlust des Resume-Stands**
      18.12.2026 lokal unter Git Bash geprüft. Der Treiber gibt allen
      Modulen dasselbe temporäre State-Verzeichnis. `disks` und `verify`
      teilen die exklusive Schreibprobe. `smoke_installer_dry_run.sh`
      reproduzierte den Verlust und prüft Fresh, Resume, Answers, Library,
      Abbruch und bestehende Probendateien. `harness_disks.sh` 23/23,
      `harness_verify.sh` 13/13. Keine Live-Installation auf Linux.
      `install.sh:175–202,209,300` entfernt bei fresh den State und persistiert
      Antworten vor der Erfolgsmeldung. Im isolierten Bash-Treiber mit Dummy-Modul,
      `--fresh --dry-run --library after` ging MOD_check=ok verloren und der
      Bibliothekspfad änderte sich. Auch `install.d/90-verify.sh:34–35` verwendet
      eine feste Schreibprobe.
      **Abnahme** Dry-run ausschließlich mit flüchtigem Antwortstand planen, keine
      Probe auf dem Ziel erzeugen. Bei echten Prüfungen exklusiv eigene temporäre
      Datei anlegen. Fresh, Answers, Library, Resume und vorhandene gleichnamige
      Probe testen. Vorhandener State und Nutzerdaten bleiben beim Dry-run
      bytegleich.
      **Umsetzung** Testtreiber wie im Audit mit eigener State-Datei und genau einem
      wirkungslosen Modul starten. `MOD_check=ok` und `ANSWER_library=before` müssen
      erhalten bleiben.
      **Codex** GPT-6.2 Sol · `high` · Test neu `smoke_installer_dry_run.sh`

- [x] 8.10 **P1 Denselben Staging-Pfad für Installer und MG verwenden**
      19.12.2026 unter Git Bash mit Compose 5.8.1 geprüft.
      `smoke_mg_mount.sh` übernimmt die Tests aus 8.5. Geprüft sind
      Standardpfad, anderer Root mit Leerzeichen, simulierter Symlink,
      fehlender oder gewechselter Datenträger, falsche Rechte, abweichende
      Ingest-Konfiguration und veraltete Mounts beim Resume. Docker-Daemon,
      Dateisystemauskunft und HTTP simuliert. Linux-Live-Abnahme steht aus.
      `install.d/70-musicgrabber.sh:27–39,63–80` legt Staging unter dem
      konfigurierten Root an. `musicgrabber/docker-compose.yml:51` bindet fest unter
      /mnt/music. Laufender Container und HTTP-Verfügbarkeit beweisen keinen
      gemeinsamen Pfad. Bei abweichendem Root ohne Alias können Abruf und Ingest
      getrennte Ordner benutzen.
      **Abnahme** Bind-Mount aus der bestätigten Bibliothek ableiten und beim Resume
      die effektive Quelle, den erwarteten Datenträger und Rechte prüfen. Standard,
      alternativer Root, korrekter Symlink, fehlendes Volume und laufender Container
      mit altem Mount in isolierter Compose-Testumgebung abnehmen.
      **Umsetzung** Die Staging-Quelle anhand der aufgelösten Compose-Konfiguration
      prüfen. Docker-Aufrufe im Test ersetzen. Den Resume-Zweig bei bereits laufendem
      Container mit erfassen.
      **Codex** GPT-6.2 Sol · `high` · Test neu `smoke_mg_mount.sh`

- [x] 8.11 **P1 Windows-Übergabe erst nach vollständiger Kopie**
      Lokal umgesetzt am 18.12.2026. **Pi-Einsatz erst mit 12.5** und
      Prüfung über SMB. `smoke_windows_drop.py` reproduzierte RC 8 mit
      sichtbarem Fragment und falschem Gesamterfolg. Geprüft mit echter
      lokaler Robocopy-Kopie, simulierten Codes 0–9, parallelem Scan und
      Cleanup-Plan, Namenskollision und Fehlern je Import-Schritt über zwei
      Ordner. `report --verify` vor jedem Ordnerwechsel. Auch
      `smoke_cleanup_staging.py` und `smoke_ingest_dotdirs.py` grün.
      Formatunabhängiger Batch-Ablauf, keine Änderung an Tags oder Matching.
      `drop-here.bat:47–67` erstellt das sichtbare Ziel vor Robocopy und endet auch
      bei Kopierfehler mit 0. Ein überlappender Timer-Lauf kann unfertige Dateien
      sehen. `import-here.bat:31–74` fährt nach fehlgeschlagenen Schritten bis
      Cleanup fort.
      **Abnahme** Erst in einen vom Ingest ausgeschlossenen Geschwisterordner
      kopieren und nach Erfolg am selben Volume veröffentlichen. Fehlerstatus
      aggregieren, abhängige Schritte sperren. Bei Robocopy 8, abgebrochener Kopie,
      parallel laufendem Scan und gescheitertem Import kein sichtbares Fragment und
      kein Folge-Cleanup. Robocopy 0–7 als Kontrollen.
      **Umsetzung** Die Batch-Einstiege mit temporärer Dropzone und simulierten
      Rückgabecodes testen. Den Zwischenordner auch gegen die Filter von Scan und
      Cleanup aus 12.5 prüfen.
      **Codex** GPT-6.2 Sol · `high` · Test neu `smoke_windows_drop.py`

## EPIC 9 — Import-Monitor (Grilling 2026-10-19; Scope-Change in SCOPE §2 dokumentiert)

*Alle Stories 9.1–9.11 faktisch erledigt und Pi-deployed (EPIC-9-Sessions + 13.11.: 9.5/9.10 sogar Nutzer-live über die Klare-Kante/QOTSA-Decisions); Boxen nachgetragen 2026-11-16 (Checkbox-Hygiene).*

Sichtbarkeit der Automatisierung ohne SSH: Web-Tab in der MusicGrabber-UI
zeigt Laufstatus, Unit-Status, Review-Queue und `_incoming`-Stau; Aktionen
laufen über den Bot-Executor. Schließt die Sichtbarkeitslücke aus 4.5(3)
(Review-Units lagen tagelang unbemerkt). Entscheidungen 2026-10-19:
Overlay-Fork auf gepinntem MG-Image 4.3.1 (ADR-0001), Aktionen nur über
Bot-HTTP-Endpoint mit ingest.lock (ADR-0002), LAN-only ohne Login (gleiche
Betriebsart wie MG), kanonischer Begriff „Import-Monitor“ (GLOSSARY.md).

- [x] 9.1 Bot-HTTP-Endpoint (Executor-API) — bot.py bekommt LAN-Endpoint
      (Bind nur LAN-Interface, keine Auth wie MG-UI): GET-Snapshot
      (Job-Queue + state.json-Counts + Units je Status + Review-Liste +
      `_incoming`-Stau) und POST-Aktionen (enqueue in die bestehende
      Job-Queue: review-apply, retry, asis, ingest-trigger). Wiederverwendet
      `_run_exclusive`/jobs vollständig, keine neue Executor-Logik. Test:
      Smoke gegen seeded state.json; Abnahme auf dem Pi mit echtem Ingest.
      — **Code erledigt 2026-10-19** (`musik/bot_http.py` + Job-Kinds
      retry/ingest im Bot; chat_id 0 = kein Telegram-Push; Smoke
      manual_tests/smoke_bot_http.py inkl. HTTP-Roundtrip grün; Port
      8283, config `musik: bot_http: {enabled, host, port}`). **Offen:
      Abnahme auf dem Pi** (endpoint live gegen echten Ingest) —
      review-apply als Aktion bewusst auf 9.5 verschoben
      (apply_decisions ist CSV-zentriert, bekommt mit dem Web-Tab seine
      per-Unit-API)
- [x] 9.2 `/status`-Erweiterung — Telegram-Kurzüberblick (Nutzer-Wunsch
      „ganz kurz“): eine Zeile Timer-Ingest-Stand aus state.json (Counts +
      letzte Änderung + „läuft gerade“ via ingest.lock-Probe; Windows-Dev
      ohne fcntl → „unbekannt“) + Review-Stau-Zeile. Freistehend,
      kleinster Tracer. Test: seeded state.json; echte `/status` auf dem
      Pi beim nächsten Bot-Deploy. — **Code + Smoke
      (manual_tests/smoke_status_state.py) erledigt 2026-10-19; offen:
      /status-Echtprüfung auf dem Pi beim nächsten Deploy**
- [x] 9.3 Overlay-Deployment — docker-compose pinnt
      `g33kphr33k/musicgrabber:4.3.1` (statt latest) + Bind-Mount
      `musicgrabber/overlay/static` → MG-static (Tab-Dateien aus diesem
      Repo, Upstream-Backend unangetastet); install.d-Modul + PI-SETUP.md
      same-commit; Testmatrix-Punkt „Overlay-Verträglichkeit bei Bump“.
      Blockiert: — — **erledigt 2026-10-19 (Repo-Seite)**: Pin + ro-Mount
      im Compose, alle 6 static-Dateien von Tag v4.3.1 vendored
      (`.gitattributes -text`), Bump-Prozedur in overlay/README.md,
      Modul prüft Overlay + `/static/app.js` (Harness 11/11), PI-SETUP
      9.3b + Update-Zeile. **Offen: Rollout auf dem Pi** (git pull +
      compose up — beim nächsten Pi-Tag mit 9.1/9.2-Abnahme)
- [x] 9.4 Web-Tab „Import-Monitor“ (Anzeige) — Vanilla-JS-Tab in
      `musicgrabber/overlay/static`: Laufstatus (a), Statuszahlen +
      filterbare Unit-Liste (b), Review-Queue (c), `_incoming`-Stau (d);
      Poll ~5 s gegen den 9.1-Endpoint. Blockiert von 9.1, 9.3. Test:
      Browser-Check gegen Mock-Endpoint + Pi. — **erledigt 2026-10-19
      (Code + Mock-Abnahme)**: `monitor.js` (standalone, eigenes CSS,
      XSS-escaping, 5-s-Poll mit Visibility-Pause), 3 markierte Blöcke in
      index.html + 3 Zeilen in app.js (Sentinel `musik-monitor`), CORS +
      OPTIONS-Preflight im Endpoint. Browser-Check gegen echte
      bot_http-Instanz mit Test-Daten grün: Tab rendert (Kopf, Review-
      Box, Jobs, Chips-Filter, Tabelle), Filter-State über Tab-Wechsel
      stabil, Upstream-Tags unbeschädigt, Dark-Theme-Passung im
      Screenshot geprüft. **Offen: Pi-Abnahme** (echte Daten, Hell/Dunkel-
      Theme, Poll über mehrere Minuten gegen echten Ingest)
- [x] 9.5 Aktionen im Tab — Review annehmen/override, Retry, asis,
      Ingest-Trigger als Buttons → POST auf 9.1; Bestätigungsstufe für
      bibliotheksschreibende Aktionen; Fortschritt aus der Job-Queue.
      Blockiert von 9.4. Test: je Aktionstyp ein Echtlauf auf dem Pi.
      — **Code erledigt 2026-10-19**: `review.apply_decisions_rows()`
      (CSV-freier Kern, apply_decisions delegiert nur noch), Bot-Job-Kind
      `review` (apply unter ingest.lock), Endpoint-Aktion `review`
      (Vokabular accept/accept2/override/unmatched/ignore, Pre-Validierung
      gegen Status+Pfad), Snapshot-Review trägt jetzt Kandidaten-Labels;
      Tab-Buttons K1/K2/As-is/Override/Ignorieren je Review-Unit + global
      „Ingest jetzt“/„Netz-Retry“, Bestätigungsdialoge, Erfolgsmeldung
      überlebt Poll-Re-Renders. Smoke smoke_review_apply_rows.py (gemockter
      Engine-Layer: accept/accept2 forcieren die richtigen Kandidaten-IDs,
      Abfänger-Zweige, CSV/Report-Refresh) + erweiterter smoke_bot_http
      grün; Browser-Abnahme gegen echte bot_http-Instanz: K1/K2/Ignore/
      Ingest-Trigger mit confirm-Dialog, Queue-Zähler wächst, Screenshot
      ok. — **Pi-Rollout + Echt-Abnahme 2026-10-19 Abend**: Pi auf
      d12432a (3 Smokes grün auf dem Pi), MG-Container auf 4.3.1 +
      Overlay-Mount (ro) recreiert, Bot-Restart (Endpoint im Journal
      bestätigt), Monitor-Tab am echten Bestand: „🔄 Ingest läuft“-
      Lock-Probe live korrekt (1147 Units, 9 Review, Stau 299, The-Coral-
      Coldplay-Kandidaten sichtbar), Ingest-Trigger-Echtlauf ee80ee72:
      POST→Queue→Executor→120 s Lock-Warte→ehrliche Deferral-Antwort.
      **Offen (Nutzer-Taps):** Review-Entscheidungen zu den 9 echten
      Units (Tribute bleibt bewusst in Review!), Telegram-/status-Tap
      (Story 9.2), Hell-Theme-Blick, Override-prompt-Fluss
- [x] 9.6 Entscheidungen verfallen nicht + ehrliches Job-Feedback —
      **Befund 2026-10-20 (erste echte Nutzertaps)**: (a) Lock-Deferral
      verwirft Entscheidungen still: 4 K1-Taps (Mingus/Byrds/Traffic/
      Kinks) liefen in „⏳ Ein Ingest läuft gerade" und galten im UI als
      „✅ eingereiht" mit Job-Status done — der Pi-Ingest steht durch die
      Timer-Kette (>1-h-Zyklen, Enrich dominiert) faktisch im
      Dauerbetrieb, patience=120 ist strukturell wirkungslos. Fix-
      Richtung: Aktionsspool unter `state/` (decisions-pending.json),
      den `cmd_ingest` bei ZYKLUSBEGINN selbst abarbeitet — der Ingest
      hält den Lock ohnehin; der Monitor-Job wird dann erst nach realer
      Ausführung „done" und trägt das echte Ergebnis. (b) Tab-Feedback:
      Job-ID nach POST verfolgen und den Ausgang (done/error/
      Deferral-Text) sichtbar machen statt nur „eingereiht". (c) Alt-
      Last: `_execute_asis` (Telegram-/asis, Sept.) läuft OHNE
      ingest.lock — concurrent-writer-Restrisiko, denselben Spool-/
      Lock-Weg geben. Nacharbeit 2026-10-20: Waiter `state/monitor-
      apply1.py` zieht die 4 Taps + Coral-Asis nach Lock-Freigabe
      (Coral-Befund: 9/11 Dateien trugen Coldplay-Junk-Tags →
      Normalisierung auf Ordner-Identität vor dem Asis-Lauf;
      tags_complete hat den Fehlimport verhindert). — **Code erledigt
      2026-10-20**: `musik/spool.py` (add/take atomar, Clobber-fest;
      `flip_retry` als gemeinsamer Kern; `drain_and_execute`), Ingest-
      Hook am Anfang von `cmd_ingest` (führt Spool unter dem Lock aus,
      Job-Records bekommen das echte Ergebnis), `_execute_asis` läuft
      JETZT unter dem ingest.lock (Alt-Last gefixt) mit
      `asis.import_units` als gemeinsamem Kern, review/retry/asis-
      Executor spoolen bei Dauerbelegung statt zu verwerfen (Job bleibt
      ehrlich „queued"), Snapshot trägt `jobs_all` (slim) und der Tab
      einen „Meine Aufträge“-Block, der jeden eigenen Auftrag bis zum
      echten Ausgang verfolgt. smoke_spool.py grün (Roundtrip, Race-
      Muster, flip_retry, Drain mit Job-Fortschreibung, Fehlerfall),
      alle anderen Smokes + Harness unverändert grün. **Deploy 2026-10-20
      auf dem Pi** (086676e, smoke_spool grün auf dem Pi, Bot-Restart,
      jobs_all live) — der monitor-apply1-Waiter wartete zu dem Zeitpunkt
      weiterhin (kein Lock-Fenster seit 09:13 = Dauerbetrieb-Bestätigung
      in vivo); nächster Zyklusbeginn führt den Drain-Knob erstmals real
      aus. Offen: erste Spool-Echtausführung beobachten
- [x] 9.7 Monitor zeigt Ingest-Aktivität + Enrich-Gate (Dauerbetrieb-
      Fix) — **Befund 2026-10-20 (Nutzer: „es hängt, Stau 299, nichts
      geht voran")**: (a) **Enrich-Bug**: `_outcome` listete historisch
      ALLE auto/asis-Units des Roots als Enrich-Kandidaten (~1000 Paare
      im windows-Root) → jeder Ingest-Zyklus lief >1 h durch beets-
      Subprozess-Paare, selbst bei 0 Importen im Lauf (Journal 08:38:
      „nothing to import" → trotzdem 1 h+ „enriching") → Dauerbetrieb,
      der Lock blockierte Bot, Monitor-Aktionen und Waiter. **Fix:
      Enrich-Gate** — `_outcome(only_new_vs=pre_decided)`: nur Units,
      die DIESEN Lauf entscheiden, werden angereichert (counts bleiben
      whole-root). (b) Activity-Heartbeat: `state/ingest-current.json`
      (Phase/Detail/ts, atomar, best-effort) an jeder Phase; Snapshot-
      Feld `ingest.current`; Tab-Kopf zeigt „🔄 Ingest: <phase> ·
      <detail> · vor X min". (c) Stau-Aufschlüsselung: `backlog.by_root`
      + Klammern im Tab — Antwort auf „was IST der Stau": 198 Dateien in
      den 9 Review-Units (Nutzer-Entscheidungen stehen aus bzw. Waiter),
      101 unregistrierte 7.7-Kollektionen (bewusst auf „los"). Test:
      smoke_enrich_gate.py; Wirkungscheck: Zyklen ohne Importe schrumpfen
      von >1 h auf Sekunden → Lock-Fenster entstehen → Waiter/
      Monitor-Aktionen kommen dran
- [x] 9.8 Forced-Apply verträgt int-Jahre nicht + Waiter-Hygiene —
      **Befund 2026-10-20 (Waiter-Lauf)**: Traffic + Kinks schlugen im
      review-apply fehl: „expected string or bytes-like object, got
      'int'" — MB-Kandidaten tragen `year` als INT, irgendwo in der
      Forced-Apply-Kette (engine.build_decider/run_unit_real) läuft ein
      regex/str-Vergleich darüber. Fix: `_normalize_id` + beide
      Kandidatenvergleiche str()-tolerant, `_cand_id` koerziert an der
      Grenze (int durchgeleitet → str); smoke_decider Abschnitt 4
      (int-Id end-to-end durch decide_album + _cand_id-Grenze); alle
      anderen Smokes grün. Deploy 89230fe + **Echtlauf über den Spool
      (erste echte 9.6-Ausführung)**: Traffic + Kinks auf review
      gesetzt, als review-Decisions gespoolt (Job a7855215) → Zyklus
      11:30 drainete → **beide applied [review-apply] 11:33/11:38**,
      Job done mit echtem Ergebnis. Outcome: review-apply=4 (Mingus/
      Byrds/Traffic/Kinks), review=4 (Beatles/Mothers/Willie Nelson/
      Tribute), error=1 (alter 6.9er-Fall), asis=124 (Coral).
      Waiter-Doppelinstanz: Log sah wie Doppel-Apply aus, beet-Check:
      keine Dubletten. Künftig: Skripte dieser Art mit Lockfile/pid-
      Check starten (Gotcha im Memory). **Deploy 2026-10-20** (fde282c+
      26ab8f4 auf dem Pi; Gate-Smoke grün auf dem Pi — erster Lauf
      flog auf Windows-Backslash-Seed-Paths, Test jetzt os.sep-
      neutral; Bot-Restart, backlog.by_root live: windows 299).
      Der aktuell laufende Zyklus (seit 08:38) ist der LETZTE im
      Alt-Code — nach seinem Ende: Waiter-Fenster + neue Zyklen in
      Sekunden; Activity-Phase ab dem ersten Neu-Code-Zyklus sichtbar.
      **Hotfix cf91391 (2026-10-20, Nutzer: „Monitor-Tab zeigt gar
      nichts"):** Der 9.7-Stau-Loop rief `incoming_dir()` pro Datei auf
      (≈600 YAML-Parses je Snapshot — paths parste config.yaml bei JEDEM
      Aufruf) → Bot-HTTP-Threads in CPU-Sättigung (15 min CPU/18 min
      Wall, py-spy: alle Spinner in yaml.safe_load) → Endpoint-
      Timeouts → leere Tab-Fläche (render nie gelaufen, setError
      no-op, da #monitorErr fehlt). **Fix: mtime-gegate Prozess-Cache
      in paths (`_config_data`, Kopie-Semantik via deepcopy) +
      Loop-Hoisting**; smoke_config_cache.py (1 Parse für viele
      Aufrufe, mtime-Bump → Re-Parse, Copy-Semantik); Deploy + Browser-
      Abnahme: Tab rendert, Endpoint 200 in ~1,1–1,5 s, „💤 Ingest
      idle" live, Zyklus 10:38 in **9 Sekunden** (Gate wirkt).
      **Waiter-Ergebnis 10:38:** Coral-Tags normalisiert → asis
      importiert; Mingus + Byrds applied (review-apply); **Traffic +
      Kinks ERROR „expected string or bytes-like object, got int"**
      (int-Jahr aus MB-Kandidaten vs. String-Erwartung im Forced-Apply)
      → Story 9.8; Review 9→4 (Beatles, Mothers, Willie Nelson,
      Tribute bleiben); Stau 299→246; keine Dubletten (beet-Check).
- [x] 9.9 Asis-Tag-Reparatur aus Ordner-Identität (Auto-Regel) —
      **Auslöser 2026-10-21 (Nutzer: „los“ + „das muss zukünftig
      automatisch passieren“):** Die 13 GREATEST-HITS-Rips (Vinyl-LPs +
      JP-Tribute, windows-Root) fallen wegen defekter Tags durchs
      tags_complete-Gate und hängen deshalb in Review — drei Asis-Taps
      auf den JP-Tribute liefen jeweils wieder zurück („Status jetzt
      review"). Bisher per Hand-Waiter repariert (monitor-apply1/2:
      Tags auf Ordner-Identität normalisieren → asis). **Neue Regel:**
      cmd_asis versucht bei tag-unvollständigen Album-Units (keine
      Singletons/Fetch-Staging) eine Reparatur aus der Ordner-Identität:
      Album-Konsens aus den Datei-Tags nach CD/LP-Suffix-Strip
      („…CD1/CD2“, „…(LP1)/(LP2)“), sonst Ordner-Parse („•“-Marker,
      Präfix-Jahr, Klammer-Suffixe); Artist einheitlich→aus Tags/Ordner,
      ≥2 verschiedene→Various Artists (Albumartist), fehlende
      Titel/Tracknummern aus Dateinamen bzw. fortlaufend, Jahr aus Tags
      sonst Ordner. Config-Gate `musik: asis_folder_repair` (Default
      an), Dry-Run schreibt nichts. Zielcheck: Beschaffung mit weniger
      Interaktion — die Sackgasse „Review-Tap → nix passiert“
      verschwindet; Vinyl-Rips ohne MB-Treffer landen ohne Zutun in der
      Bibliothek. Test: smoke_repair_folder.py
      (5 Defektklassen gegen echte Mini-MP3s) + Echtlauf gegen die 13
      Pi-Units. **Ergebnis:** Echtlauf-Evidenz 2026-10-21 (Live-
      Snapshot nach dem c149712-Deploy): JP-Tribute („Breaking The
      Law“, 41 Files) und Louis Armstrong 1971 status=**asis** mit
      Reparatur-Hinweis „Tags repariert aus Ordner-Identität“ — die
      vorher bouncenden Asis-Taps sind durchgelaufen, die Review-
      Queue ist erstmals leer. (Die beiden K1-Fehlerfälle Shadows/
      Armstrong-Vinyl sind Story 9.11, kein 9.9-Defekt.)
      **Abschluss 2026-10-21 12:05 (zweite Session, Ergänzung):** Deploy
      4d0b3ea auf dem Pi; Dry-Run „11 eligible (11 aus Ordner-
      Identität repariert)“; Echtlauf Zyklus 11:45: **alle 11
      Review-Units importiert** (Bob Dylan/Armstrong-Live/Orbison/
      Beach Boys/Buddy Holly/Elton/10CC/ABBA/Aerosmith/Who/JP-Tribute),
      JP als VA-Album „Various Artists – A Tribute To Judas Priest's
      Greatest Hits“ mit erhaltenen Band-Artists + Discs 01/02 (beet-
      Check). Shadows + Armstrong-Vinyl (9.11-Error-Units) per Reset
      auf pending in den 12:00-Zyklus gegeben → MB-Kette lief OHNE
      Crash (Shadows→unmatched, Armstrong→review) → **Asis-Fallback
      fischte beide im selben Zyklus: „2 tag-complete unit(s)
      eligible (2 aus Ordner-Identität repariert) → 2 imported“** —
      damit auch sie in der Bibliothek (Ordner-Identität statt der
      gekippten K1-Kandidaten; MB-Nachdaten holt ggf. ein späteres
      retag, siehe 9.11). **0 GREATEST-HITS-Ordner in _incoming
      übrig**, Review/Unmatched leer, error=1 (alter G.-Love-6.9er,
      dateilos → nächster Scan retiert), Bibliothek 1332 Alben /
      18471 Items. Die 12:00-Kette beweist zugleich die Auto-Regel
      für künftige Fälle: pending/unmatched/review + defekte Tags →
      Reparatur → asis, ohne Nutzerinteraktion.
- [x] 9.10 Review-Queue zeigt Track-Anzahl je Kandidat —
      **Auslöser 2026-10-21 (Nutzer):** Die Unit zeigt bereits „n
      Datei(en)“, die Kandidaten-Buttons aber nicht, wie viele Tracks
      der jeweilige Release hat — Sampler-/Single-Fallen sind erst
      nach dem Tap sichtbar. `candidate_preview` liefert `n_tracks`
      ohnehin (seit 4ef7e99), der Snapshot schnitt sie weg: Fix ist
      nur Durchgriff + Anzeige — bot_http-Review-Kandidaten nehmen
      `n_tracks` auf, Monitor-Tab hängt „· N Tracks“ an K1/K2/K3 an
      („?“ bei Alt-State ohne Feld). Keine neue Entscheidungsklasse,
      nur Infosättigung der bestehenden Review-Fläche (Zielcheck ✓).
      Test: smoke_bot_http (Kandidaten-Seed mit n_tracks +
      Snapshot-Durchgriff) + Live-Blick im Pi-Tab. **Ergebnis:**
      smoke_bot_http grün (n_tracks==12 wandert durch, fehlendes Feld
      → null/„?“), `node --check monitor.js` ok. Deploy c149712 auf
      dem Pi (git pull + Bot-Restart 11:53, Journal „http monitor auf
      Port 8283“): Live-Snapshot trägt n_tracks (Tribute-Unit
      K1=30/K2=10/K3=10), Container liefert neue monitor.js aus.
      Visueller Live-Blick im Tab entfiel — die Review-Queue leerte
      sich im Zug (s. 9.9-Ergebnis); Abnahme am nächsten echten
      Review-Fall.
- [x] 9.11 [ready-for-agent] Forced-Apply/Override/retag: tag_album
      an beets-2.14-Source-API anpassen — **Befund 2026-10-21 11:22
      (Nutzer-Taps K1 im Monitor-Tab, Journal musik-bot):** review-
      apply auf „1963 … The Shadows - Greatest Hits [US Vinyl Mono
      LP]“ und „1967 … Louis Armstrong - Greatest Hits [US Vinyl LP]“
      flog jeweils auf `AttributeError: 'list' object has no
      attribute 'desc'` → beide Units status=error (windows-Staging,
      Dateien intakt). **Wurzel:** beets 2.14.1 hat `tag_album`
      umgestellt auf `tag_album(source: Source, …)` — `Source` ist
      ein NamedTuple (beets/autotag/source.py: `type/artist/name/
      data/items/id/id_consensus`, `.desc`/`.va_likely` Properties,
      Konstruktion via `Source.from_items(items)`); derImporter
      ruft `tag_album(self.source, search_ids=…)`. musik ruft noch
      im 2.13-Stil mit roher Item-Liste auf → erster Zugriff
      `source.desc` (match.py:403) crasht. **Call-Sites:** session.py
      :468 (Forced-Apply-Fallback „id nicht unter Kandidaten“ →
      search_ids), session.py:487 (Override-Suche), retag.py:69
      (retag v1 — report-only, betrifft dieselbe Bruchstelle).
      Betroffen ist nur der Fallback — normaler accept mit getroffener
      Kandidaten-Id (Mingus/Byrds/Traffic/Kinks 9.8) läuft an der
      Stelle nicht rein. **Fix:** neuer Modul `musik/beetscompat.py`
      mit `tag_album_compat(items, …)` — wählt je nach beets die
      2.13-Form (Item-Liste, 3-Tupel-Rückgabe) oder 2.14-Form
      (`Source.from_items`, reine Proposal) und liefert immer die
      Proposal; zweite Bruchstelle entdeckt: 2.14 änderte AUCH den
      Rückgabe-Typ. Call-Sites session.py (2×), retag.py (1×)
      umgestellt; smoke_decider mockt jetzt `S.tag_album_compat`.
      **Retry-Regel erweitert:** `spool.flip_retry` nimmt mit
      expliziten Pfaden auch error-Units zurück auf pending
      (Sammel-Retry ohne Pfade bleibt network/unmatched-only) —
      künftig ist „Monitor-Retry → Ingest“ der Weg für Error-Fälle
      (der parallele 9.9-Abschluss holte die zwei Error-Units am
      2026-10-21 12:00-Zyklus noch per Hand-Reset rein: MB-Kette
      crash-frei, Asis-Fallback importierte beide aus Ordner-
      Identität — K1-Intent damit überholt, siehe 9.9-Ergebnis).
      Test: smoke_beetscompat (2.13-/2.14-Simulation gegen Fakes +
      auf dem Pi gegen ECHTE beets-2.14-Source-Objekte),
      smoke_bot_http 4b (error-Retry explizit ✓ / Sammel-Retry lässt
      error in Ruhe), smoke_decider 1–4 grün, tier3/quality/
      review_apply_rows/repair_folder grün.
      **Ergebnis:** Deploy 144fecf auf dem Pi (12:21, Bot-Restart,
      Journal „http monitor auf Port 8283“, Endpoint 200). Shim auf
      dem Pi gegen ECHTE beets-2.14-Objekte verifiziert
      (smoke_beetscompat Sektion 3: `Source.from_items` mit echten
      Items, `desc='A - B'` — exakt der vorher crashende Zweig).
      Echter Forced-Apply-Fallback tritt beim nächsten Review-Fall
      mit nicht getroffener Kandidaten-Id auf; Override-/retag-Pfad
      ist mitgedeckt. Die zwei Befund-Units waren zu diesem Zeitpunkt
      bereits über den 12:00-Zyklus asis importiert (9.9-Abschluss,
      Hand-Reset) — K1-Intent überholt, Abnahme der Track-Anzeige
      (9.10) fällt mit dem nächsten Review-Fall zusammen.

Bewusst später (eigene Story, kein Teil dieses EPICs): generelles
Versions-Pinning für alle Import-Abhängigkeiten (Nutzer-Strategie
2026-10-19).

- [x] 9.12 **P1 Review an die angezeigte Aufnahme binden**
      19.12.2026 lokal geprüft. Monitor und CSV binden K1–K3 an ID und
      Unit-Version. Der Executor prüft beide erneut unter dem Ingest-Lock.
      Alte oder veränderte Auswahlen bleiben zur erneuten Prüfung offen.
      Auch die direkte ID-Suche akzeptiert nur den gewünschten Treffer.
      Smokes für HTTP, Apply, CSV, Spool und Decider sowie JavaScript-Test
      mit Aktualisierung zwischen Anzeige und Klick bestanden. Isolierte
      Album- und Singleton-Fälle, keine Live-Importe oder Änderungen am Fetch.
      Folge zu 9.5/9.6. `musik/monitor.html:445–448` und `musik/bot_http.py:318–348`
      übermitteln für K1/K2 Pfad und Rang. `musik/review.py:198–204` ermittelt die
      ID erst beim Ausführen. Im Test wurde nach Wechsel der Kandidaten statt orig
      die ID changed erzwungen.
      **Abnahme** Angezeigte ID und Unit-Version beim Einreihen festhalten, unter
      Lock vor Ausführung vergleichen. Reihenfolge geändert, Unit erneuert und
      verzögerter Spool müssen ohne fremde Anwendung eine neue Prüfung anfordern.
      Unveränderte Auswahl genau einmal anwenden.
      **Umsetzung** Die ID von `doReview` über `_action_review` bis
      `apply_decisions_rows` verfolgen. Verzögerte Entscheidungen ohne verifizierbare
      ID zur erneuten Auswahl zurückgeben. CSV-Review separat berücksichtigen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_bot_http.py`

- [x] 9.13 **P1 Eine dauerhafte Zuständigkeit für zurückgestellte Aktionen**
      19.12.2026 lokal geprüft. Spool und Job teilen einen Datensatz.
      Übernahme und Quittung prüfen die Zuständigkeit unter Dateisperre.
      Ein Abbruch mit unklarem Ergebnis bleibt als Fehler sichtbar.
      `smoke_spool_recovery.py` reproduzierte Doppelzustellung und Verlust
      bei Entnahme. Getestet mit getrennten Prozessen, parallelem Add,
      Abbruch vor und nach Apply, alten Spool-Dateien und Bot-Neustart.
      Für 9.14 sind die Schreibsperre und der Schutz aktiver Jobs vor
      Kürzung vorbereitet. Monitor und vollständige Abnahme bleiben dort.
      Keine Live-Aktionen an Bibliothek oder Pi.
      `musik/bot.py:472–483,1045–1063` belässt Spool-Aufträge queued.
      `musik/jobs.py:137–159` und `musik/spool.py:42–110,146` lieferten bei Neustart
      dieselbe ID an beide Ausführer. Nach take vor Ausführung war ein zweites take
      leer. Ein älterer Schreibstand brachte A zusammen mit B zurück.
      **Abnahme** Auftrag prozessübergreifend eindeutig übernehmen und erst nach
      gespeichertem Ergebnis quittieren. Nach Abbruch vor oder nach Apply über
      dieselbe ID abgleichen. Zwei Prozesse, paralleles Add, Boot mit Spool und
      doppelte Zustellung ergeben höchstens eine Zustandsänderung und kein
      unsichtbares Verschwinden.
      **Umsetzung** `_spool_or_note`, `recover_interrupted` und `drain_and_execute`
      auf dieselbe Job-ID ansetzen. Ergebnis und Übernahme nach Neustart abgleichen.
      Persistenz mit 9.14 abstimmen.
      **Codex** GPT-6.2 Astra · `xhigh` · Test `smoke_spool.py`

- [x] 9.14 **P1 Aktive Jobs vor Kürzung und verlorenen Updates schützen**
      **Erledigt 2026-12-19** Gemeinsame Sperre aus 9.13 um Prüfung des
      Dateistands ergänzt. API und Monitor verwenden denselben Stand.
      Getestet mit 101 offenen Jobs, verspätetem Abschluss, zwei Prozessen,
      veralteten Schreibversuchen, defektem JSON und Monitor-Sitzungsdaten.
      Isolierte Tests ohne Bibliothekszugriff.
      `musik/jobs.py:16–67` schneidet unabhängig vom Status auf 100 ab. Im Test
      verschwand der laufende erste Job nach 100 weiteren Aufträgen. Der Thread-Lock
      reicht nicht über Prozesse, Lesefehler ergeben eine leere Liste.
      `musik/bot_http.py:128–141` liefert nur 30, `musik/monitor.html:407–425` zeigt
      fehlende IDs als wartend.
      **Abnahme** Nur abgeschlossene Historie begrenzen, atomare Änderungen zwischen
      Bot und Timer koordinieren und Lesefehler sichtbar machen. 101 offene Jobs,
      defektes JSON und konkurrierende Updates prüfen. Ältere aktive IDs bleiben
      abfragbar und unbekannte oder abgelaufene IDs werden im Monitor unterschieden.
      **Umsetzung** Bei `_save` und `load_jobs` auch alten Dateistand und defektes
      JSON testen. In `myJobsHtml` aktive, abgeschlossene und unbekannte IDs
      unterscheiden. Zuständigkeit für den Spool bleibt in 9.13.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_job_watchdog.py`

## EPIC 10 — MusicGrabber 4.4-Flip (Analyse 2026-10-21, „los" 2026-10-21)

Zielcheck: direkt am Nordstern — Reject-Keywords/Live-Version-Backstop
laufen in 4.4 erstmals auf ALLEN Quellen (Karaoke-/Tribute-Klasse wie der
JP-Fall), Staging-Workshop hält Halbfabrikate aus `_incoming` heraus,
Album-Folder-/Interludes-Fixes senken manuelle Reparaturen; Queue-Poll
entlastet das Pi. Redundanzcheck: kein Voll-Fork (ADR-0001 bleibt) —
Overlay-Bump nach overlay/README.md-Prozedur + ein Guard in der
Ingest-Kette; alle 7 Wrapper-Endpunkte in musik/musicgrabber.py sind in
4.4.0 unverändert kompatibel (Analyse gegen Upstream-Clone v4.3.1..v4.4.0).

- [x] 10.1 [ready-for-agent] Overlay-Revendor auf v4.4.0 + Ingest-Dot-Dir-Guard (Branch, Pi-Flip erst nach Testmatrix)
  **ERLEDIGT 2026-10-21, Branch `story/mg-4.4-flip`** (Flip aufs Pi = 10.2,
  wartet auf „los"): Overlay 16/16 byte-exakt gegen Tag v4.4.0 (12
  Dateien unverändert, 4 neu: app.js/index.html/style.css/release-notes.js;
  Blobs via `git show` statt Clone-Checkout — autocrlf/MSYS-tar macht aus
  LF CRLF), Monitor-Stellen neu eingesetzt (index.html 3 Blöcke, app.js 3
  Zeilen; Overlay-Diff gegen Upstream = exakt die Monitor-Passage, node
  --check grün). compose: Tag 4.4.0 + Mount
  `/opt/musicgrabber/static:ro`. Installer-Check erweitert:
  `/static/monitor.js` (nur ours) als Mount-Beweis. Ingest-Guard global:
  Dot-Dirs sind für den Ingest unsichtbar (scan.subdirs_of/
  collect_audio_tree filtern, ingest._prune_empty_children/
  _scene_packaging_junk neu — Pruner-Jagdgrund: os.walk(topdown=False)
  wertet dirnames-Filterung zu spät aus). TDD rot→grün, Testmatrix:
  smoke_ingest_dotdirs (NEU, 4 Seams), test_scan, smoke_ingest_roots,
  smoke_cleanup_staging, smoke_decider, smoke_status_state,
  smoke_bot_http (venv) — alle grün; compose-YAML + bash -n grün.
  Zwei-Achsen-Review eingearbeitet: `scan.walk_visible` als EINE Heimat
  der Dot-Dir-Regel für Walker (statt 3× Filterzeile), Pruner behält den
  alten `root_set`-Schutz für verschachtelte konfigurierte Roots
  (`keep`-Parameter, Smoke-Case 5).
  **Offen (10.2):** echter MG-4.4-Import (Album + Single) auf dem Pi,
  Monitor-Tab live, Overlay-Bump-Realcheck nach compose pull.
  - **Bruchstelle A (Overlay-Mount):** Image wohnt jetzt in
    `/opt/musicgrabber`, `/app` nur noch Home — Mount
    `./overlay/static:/app/static:ro` trifft ins Leere, Monitor-Tab
    verschwindet STILL (UI läuft upstream weiter, Check auf
    `/static/app.js` bleibt blind, weil Upstream-Datei). → Mount nach
    `/opt/musicgrabber/static:ro`, Verify-Check auf `/static/monitor.js`
    (nur ours) schärfen (install/install.d/70-musicgrabber.sh).
  - **Bruchstelle B (Ingest vs. `.mg_staging`):** 4.4 arbeitet pro Job in
    `{music_dir}/.mg_staging/<job>/` = `_incoming/musicgrabber/.mg_staging/…`.
    `collect_audio_tree()` (musik/scan.py) filtert keine Dot-Dirs → Ingest
    würde halbfertige Downloads importieren; der Leerordner-Pruner
    (musik/ingest.py cmd_ingest) kann MGs frisch angelegte, noch leere
    Job-Dirs rmdir'en (Race). → Dot-Verzeichnisse in beiden Walks
    überspringen (globale Regel, kein Einzelfall-Filter).
  - **Overlay-Revendor:** 12 der 16 statischen Dateien sind in 4.4.0
    byte-identisch; nur `app.js`, `index.html`, `style.css`,
    `release-notes.js` ändern sich. Monitor-Stellen neu einsetzen
    (Sentinel-Marker): index.html 3 Blöcke, app.js 3 Zeilen,
    monitor.js 1:1. `__CACHE_BUST__`-Mechanismus unverändert (jetzt
    routes/basic.py). docker-compose.yml: Tag `4.4.0`, Mount-Pfad,
    Pin-Kommentar. Entrypoint/Multi-Arch/PUID kompatibel (Docker Hub:
    amd64+arm64).
  - **Testmatrix:** Unit-Tests Dot-Dir-Guard (Audio in `.mg_staging` wird
    NICHT zur Unit; Pruner rmdir't keine Dot-Dirs; normale Units
    unverändert), Overlay-Checks (16 Dateien vollständig, Sentinel-Marker
    je 3/3, byte-identische 12 gegen Upstream-Tag), compose-Parameter.
    Danach Story 10.2.
- [x] 10.2 [ready-for-human] Flip aufs Pi — **ERLEDIGT 2026-10-21, main `8600fbd` live auf dem Pi (192.168.50.43):**
  git pull → compose pull/up → Image 4.4.0 healthy, Mount
  `/opt/musicgrabber/static:ro` korrekt; Probes `/`, `/static/app.js`,
  **`/static/monitor.js`** (Mount-Beweis, nur ours), `/api/settings`
  alle 200; Bot-Restart auf 8600fbd, bot_http :8283 live verifiziert.
  **Echtlauf:** Single „Wet Leg – Chaise Longue" (Job completed;
  **`.mg_staging/<job>` während des Downloads sichtbar, danach von MG
  komplett entfernt** — Staging-Workshop live bestätigt) + Album
  „Fontaines D.C. – Romance" (resolve-release-group → 14 Tracks
  queued → 12 completed, 2 MG-Dauer-Mismatch-Fails; Import-Status-API
  OK) → Ingest: Romance unter Auto-Accept-Doctrine importiert (Review
  wegen missing_tracks d=0.098 → Asis-Fallback mit eigenen Tags),
  korrekt in beets (12 Items, Opus, Plex-Scan angestoßen). Staging
  danach leer. **Nicht-Ursache:** ein verdächtiger 404 auf
  `/api/bulk-import/{id}/status` war mein Testscript (Wrapper
  `download_album` liefert Dict, Bot nutzt `d["import_id"]` korrekt) —
  KEIN Upstream-/Wrapper-Bruch. **Aufgeräumt:** 2 jiosaavn-Junk-Items
  des Tests entfernt (falscher Track „mangetout"/moisturizer-Tagging
  per Fallback-MP3 + AAC mit leerem Artist-Tag → „Unknown" importiert).
  Rollback bliebe: compose-Tag 4.3.1 + Overlay-Revert.
  **Befunde aus 10.2 (eigene Stories, kein Teil dieses Flips):**
  - [x] 10.3 [ready-for-agent] Decider-Guard: Units mit leerem/„Unknown"-
    Artist oder offensichtlicher Quellen-Junk-Metadaten niemals auto
    importieren (10.2-Echtlauf: jiosaavn lieferte AAC ohne Artist-Tag →
    als-own-tags mit artist=Unknown importiert; + Fallback-MP3 mit
    konsistent FALSCHEN Tags (mangetout/moisturizer statt Chaise
    Longue) flog durch Auto-Match — Dauer kam aus demselben Junk-Result,
    daher selbstkonsistent). Global-Regel, keine jiosaavn-Sonderlocke;
    Qualitäts-Badge-Verifikation nach Import (behauptete 320-AAC vs.
    gelieferte 128-MP3) mitprüfen.
    **ERLEDIGT 2026-10-21:** (1) `asis.artist_present()` —
    leer/„Unknown"/„Unknown Artist" gilt NICHT als Identität:
    tags_complete verweigert den Own-Tags-Pfad, plan_va_normalize
    behandelt Unknown als fehlend (Dateinamen-Füllung greift, sonst
    Review) und Unknown-Credits zählen als AA-Bedarf. Unit mit
    artist=Unknown rutscht also nie mehr als eigenes Tags-Import
    durch → Review. smoke_tier3 Fall 7. (2) Qualitäts-Badge:
    `musicgrabber.verify_delivered_quality()` misst nach dem Download
    die reale Bitrate der neuesten Staging-Datei gegen den behaupteten
    kbps-Wert; Abweichung >20 % → ⚠️ in Chat + Job-Summary (advisory,
    Import läuft weiter). (3) Selbstkonsistent FALSCHE Tags
    (mangetout/moisturizer): ohne Audio-Fingerprinting lokal
    unerkennbar — die Datei IST der falsche Song; Dauer/Tags stimmen
    mit der (falschen) Quelle überein. Erkannt werden kann das nur per
    AcoustID-Vorabprüfung → als spätere Story-Option notiert, hier
    bewusst nicht umgesetzt (kein Pseudo-Guard).
  - [x] 10.4 smoke_ingest_roots-Harness — **ERLEDIGT 2026-11-16
    (fix, nicht wontfix)**: Wurzel exakt verifiziert — confuse's
    ConfigView hat in der beets-2.14-Kette kein `__delitem__`
    (AttributeError), das „Key löschen" des Smokes scheiterte lautlos
    im try/except → der reale Config-Wert leakte in den Default-Fall
    (nur Maschinen MIT dem Key = der Pi; Win hat den Key nicht, CI
    keine config.yaml). Fix: `set_roots(None)` emuliert Unset über
    eine LEERE Liste — `_configured_roots` nimmt für fehlenden UND
    leeren Key denselben `if not roots:`-Zweig, und confuse-setitem
    funktioniert zuverlässig (Pi-verifiziert). Smoke-Verifikation in
    BEIDEN Welten auf Win (ohne Key / mit temporär gesetztem Key =
    exakte Pi-Situation) + Pi live. Erwartung: Pi-Suite jetzt 27/27.
- [x] 10.5 [ready-for-agent] VA-Kompilations-Redundanzguard: Album-Units
  mit va_like-Identität, die den Auto-Accept nicht schaffen, gegen die
  beets-Bibliothek prüfen (normalisiertes Artist+Title-Set); Überlappung
  ≥ Schwelle (`musik: va_redundant_threshold`, Default 0.6; min_tracks
  5) → Status `ignored` mit dokumentiertem Grund + Audio-Dateien ins
  `_trash` (Kind `va-redundant`), damit die Dropzone selbstreinigend
  bleibt. Auslöser 2026-10-21: windows-Alt-Kollektion kippt Dutzende
  „Essential Albums"-Kompis ins Review; Nutzer bewilligte automatische
  Ablehnung echter Redundanz (z. B. Lynyrd-Skynyrd-Essential 62 % in
  der Bibliothek), lehnte Einmal-Durchlauf ab (weitere Kompis kommen).
  Kein Fire ohne Bibliothekszugriff (Dry-Run bleibt beobachtend).
  **ERLEDIGT 2026-10-21 (1bb5a2a+d869258+4107ff3+ba57ae9, live auf dem
  Pi):** Guard im Decider (vor tier3) UND im asis-Fallback
  (`va_gate_unit`); Überlappung wird auf der AUFGELOESTEN Identität
  gemessen (Tags autoritativ, Dateinamen füllt Lücken) — zwei
  Echtlauf-Fixes: dünne Tags (Latin Lounge) und Junk-Albumartist
  („Essential Albums" nicht in artists_seen ⇒ va_like; Plan ersetzt
  den Junk-Credit). smoke_va_guard 11/11 (Win+Pi gegen beets 2.14).
  **Echtlauf:** 1 Unit ignored (Clubhouse Summer 2014 [3CD], 60/60
  Dupes → _trash/va-redundant).
- [x] 10.6 [ready-for-agent] VA-Survivor-Import: Kompis, die den Guard
  überleben (überwiegend NEUE Musik — 26/27 windows-Units haben 0 %
  Überlappung), ohne Review importieren: pro Track sind die eigenen
  Tags autoritativ (Datenbefund: Tags korrekt, wo der DATEINAME den
  Fehler hat — „Yargbourgh" vs. Tag „Yarbrough"); fehlende
  Artist/Title-Tags aus dem Dateinamen füllen (Konvention
  „NN. Artist - Title.ext"), albumartist=Various Artists setzen, dann
  As-is-Import als sauberes VA-Album. Voraussetzung je Datei: Tags ODER
  parsebarer Dateiname, sonst bleibt das Unit im Review. Nur
  Album-Units (va_like), Singleton/Fetch-Pfade unberührt.
  **ERLEDIGT 2026-10-21 (gleiches Commit-Set, live):** VA-Block im
  Decider vor tier3 (junk Ordner+Tags bestätigen sich sonst gegenseitig
  — Ray-Charles-Fall), VA-Gate im asis-Fallback; Decider-Pfad
  normalisiert In-Memory-Items, asis-Pfad schreibt die Dateien
  (apply_va_normalize_files). **Echtlauf:** 9 Kompis als Various
  Artists importiert (Trance Vol. 05, Summer Trance, Nu-Disco 06,
  Prog House 3, Summer Essentials, Vocal Trance 15, Analog Tapes,
  Latin Lounge, Clubhouse Summer 2015 [3CD, 14/60 — Alt-Import wurde
  vom Duplicate-Vergleich aufgelöst]), Bibliothek 19.269 Items.
  Rest-Review 13 Units = Single-Artist-Junk-Ordner-Klasse → 10.7.
- [x] 10.7 [needs-triage] Single-Artist-Essentials mit Junk-Ordnerartist:
  windows-Units wie „2015 - Essential Albums - Lynyrd Skynyrd • Essential
  Lynyrd Skynyrd" scheitern NUR am Ordner-Guess (Artist „Essential
  Albums"), obwohl der MB-Kandidat perfekt ist (Distanz 0.000–0.032) —
  Dateien ungetaggt → Ordner-Abgleich blockt. Der 10.5-Guard greift hier
  bewusst nicht (Single-Artist ≠ va_like); zwei Baustellen: (a) Junk-
  Ordnerartist-Erkennung („Essential Albums" ist kein Artist — Kandidat
  auf Distanz <0.05 gewinnt), (b) Redundanzguard-Generalisierung auf
  Single-Artist-Units (Greatest-Hits eines bereits vorhandenen Artists
  → ignored), erst nach (a). Befund aus dem 10.5/10.6-Echtlauf
  2026-10-21 (Units 5/10/11 von 28).
  **ERLEDIGT 2026-10-21 (e6eab52, live):** (a) `_names_ok`-Ordnerzweig
  fällt auf Raw-Folder-Korroboration zurück (Artist UND Album als
  kontinuierliche Tokenfolgen im Ordnernamen — Distanz/Track/Jahr-Checks
  liefen schon); (b) `_release_redundancy` prüft JEDE perfekte Auto-
  Match-Kandidaten-tracklist gegen die Bibliothek (≥ Schwelle →
  ignored+Archiv; Release SELBST in der Bibliothek → Guard verzichtet,
  beets-Duplicate-Maschinerie qualitätsvergleicht weiter). smoke 14/14
  (Win+Pi). **Echtlauf:** 5 Units auto (R. Kelly, Rainbow, Billy Joe
  Shaver, David Allan Coe #2, James Taylor — letzterer korrekt import,
  da erst 1 Taylor-Album in der Bibliothek liegt, Überlappung <60 %);
  Skynyrd war zwischenzeitlich korrekt via asis-Fallback+9.9-Reparatur
  gelandet („Lynyrd Skynyrd - Essential"); Joe Stump bleibt review
  (Jahresveto, mögliche andere Aufnahme — korrekt); Pat Metheny:
  beets-Plugin-Stage-Reload-Race nach Duplicate-Skip → status error,
  retrybar (Vorher-existing-Klasse, kein 10.7-Code betroffen). Review
  13 → 5.
- [x] 10.8 [needs-triage] Datenfix Junk-Credits in der Bibliothek:
  140 Rows mit albumartist='Essential Albums' (4 Alben: Michael
  Jackson, Ray Charles, Sparks, David Allan Coe — als tier3-asis mit
  Junk-Tags importiert, BEVOR der ba57ae9-Fix live war; Ordner+Tags
  bestätigten sich gegenseitig) + ~160 Legacy-Rows mit AA='VA'
  (Phase-5b-Altbestand, inkl. „Essential Club Guide-Ibiza 2014 " mit
  Leerzeichen-im-Albennamen-Artefakt). Vereinheitlichen auf den echten
  Artist bzw. 'Various Artists' (beet modify + move), Albumnamen
  säubern. Erst nach 10.7 (a) bewerten, ob ein Re-Decide der Units
  einfacher ist als ein Retag der Rows.
  **ERLEDIGT 2026-10-21:** Einmal-Migration `tools/fix_junk_credits.py`
  (lokal, gitignored — explizite Aktions-Tabelle nach MB-Handverifikation,
  KEINE Heuristik; erste Script-Version mit Kandidaten-Heuristik wurde im
  Dry-Run als falsch erkannt und verworfen): Sparks → echtes MB-Release
  „New Music For Amnesiacs: The Essential Collection" (2013, 40 Tracks,
  apply_metadata+Album-Row); Ray Charles → 40-Track-2CD ist NICHT in MB →
  Artist-Fix lokal, Albumname erhalten; Michael Jackson → kein MB-Release
  (Ripper-Wasserzeichen „-Ruda") → Titelsurgery („Artist - Title-Ruda" →
  Title), Artist/Album gefixt; David-Allan-Coe-Junk-Kopie → Duplikat der
  sauberen 10.7-Importes, 40 Dateien → _trash/duplicate. Danach
  `beet modify`: AA 'VA' → 'Various Artists' (160 Rows), Trailing-Space-AA
  getrimmt, Ibiza-Album umbenannt + year/original_year 2014. 60 tote Rows
  (VA-Clubhouse-Alben zeigten ins Staging, Dateien vom 10.5-Guard
  archiviert) entfernt; Datei-Moves nachgezogen (apply_metadata bewegt
  nicht — Item.move nötig!), leere Ordner gepingt, Plex-Scan angestoßen.
  **Endstand: 0 Junk-Credits, Bibliothek 19.506 Items, alle Essentials
  korrekt unter echten Artists bzw. Various Artists.**
- [x] 10.9 [ready-for-agent] asis-Folder-Reparatur versteht Serienordner
  nicht: `repair_from_folder` wirft „keine Artist-Identität im
  Ordnernamen" für das Pattern `YYYY - Label - Artist • Album`
  (Bullet-•-Separator + Serien-Label wie „Essential Albums"). Befund
  2026-11-16 (Frankie Valli • Essential Collection): Decider-Korrobo-
  ration (10.7) kannte den Ordner, der asis-eigene Reparatur-Parser
  NICHT → bei inkonsistenten Tags bleibt der Unit totdeterministisch in
  review (Decider: d=0.485 unter Auto-Confidence; asis: tags_complete
  failt; Repair: Parser failt). 27 von 28 Dateien hatten korrekte Tags,
  1 Datei trug Fremdalbum „Rarities (Volume 2)" — die Reparatur hätte
  exakt diesen einen Wert aus der Ordner-Identität glattziehen können.
  **ERLEDIGT 2026-11-16:** `asis.token_seq`/`token_seq_in` als geteilte
  Quelle (session._token_seq delegiert jetzt darauf — 10.7-Korroboration
  und Repair nutzen denselben Tokenizer); `repair_from_folder` fällt bei
  unvollständigem/Junk-Parse auf die DATEI-MEHRHEIT zurück, aber nur,
  wenn der RAW-Ordnername Artist UND Album als kontinuierliche
  Tokenfolgen enthält (10.7-Korroboration, keine Teil-Korroboration).
  Regeln damit global: Valli (fehlender Parse-Artist) ✓, Ray-Comma-Klasse
  (Junk-Parse-Artist „Essential Albums" wird NIE geschrieben) ✓,
  Willie/Vinyl-Klasse ohne korroborierte Mehrheit unverändert Parse ✓.
  smoke_repair_folder 12 Sektionen grün (Win + Pi, f702a88 deployed),
  12 weitere Smokes der betroffenen Module grün.
- [x] 10.10 [ready-for-agent] Spool-Aktionen verfallen lautlos, wenn der
  Eligibility-Check sie nicht ausführt: Befund 2026-11-16 — Nutzer
  klickte 14.11. as-is auf den Valli-Unit, 6 Spool-Einträge; alle 6
  wurden geflusht und als „[done] ⚠️ … Status jetzt review" gemeldet,
  KEINER erzeugte einen Import oder einen neuen Spool-Eintrag. Der
  Nutzer-Entscheid war damit verzehrt, ohne je ausgeführt zu werden
  (Import lief erst 2 Tage später per Hand, nachdem der Tag-Fix die
  Eligibility herstellte). **ERLEDIGT 2026-11-16:** Spool-Einträge
  tragen `attempts`; `drain_and_execute` klassifiziert nach dem Apply
  auf Unit-/Row-Ebene: transiente Voraussetzungs-Fails (Unit unbekannt
  oder pending; asis-Unit weiterhin in review/pending/unmatched/
  network) kehren mit attempts+1 in den Spool zurück (MAX_ATTEMPTS=5
  ≈ 75 min), danach Verfall mit explizitem Hinweis (Job error bei
  applied=0). End-Statusse (asis/auto/ignored/duplicate/error …)
  verbrauchen die Entscheidung — review-Applies, die deterministisch
  wieder in review landen, werden bewusst NICHT re-gespült (Forced-Pfad
  wäre identisch). Gemischte Batches kehren nur mit den offenen Pfaden
  zurück, Job zeigt Teil-Ergebnis. Snapshot-Key `spool`
  (`open_actions()`: open/oldest_queued/max_attempts), Monitor-Kopfzeile
  „⏳ offene Nutzer-Entscheidungen: N · älteste X" solange N>0.
  smoke_spool 10 Sektionen grün (Win + Pi, f702a88 deployed; Bot-Restart
  jobfrei, spool-Key live im Snapshot (0 offen), Monitor-Marker served).
  **Offen: Echtlauf des Retry-Pfads beim nächsten Monitor-Klick.**

## EPIC 11 — Dependency-Updates (Audit 2026-11-13)

Zielcheck: direkt am Nordstern — yt-dlp/spotdl sind die Download-Arbeiter
der Bot-Kette, MusicGrabber die Beschaffungs-Engine Nr. 2; Security-Fixes
und YouTube-Extraktions-Robustheit verhindern Beschaffungsausfälle, die
beets-Parität Win↔Pi verhindert Dev/Prod-Drift in den Smokes.
Redundanzcheck: kein Neubau — Versions-Bumps nach etablierter Prozedur
(Testmatrix je musik-testdaten, Overlay-Revendor nach 10.1-Vorbild).
Empfohlene Reihenfolge: 11.1 → 11.3 → 11.2.

Befund (Ist → Neueste, geprüft 2026-11-13 gegen PyPI/Docker Hub/GitLab):

| Paket | Ist | Neueste | Bewertung |
|---|---|---|---|
| MusicGrabber (Pi, gepinnt) | 4.4.0 | **4.5.3** (08.11.) | → 11.2, Overlay-Kritisch |
| yt-dlp (Pi venv + Win) | 2026.8.19 | **2026.10.26** | → 11.1, Security + YouTube-Robustheit |
| spotdl (Pin ~=4.5.2) | 4.5.2 | **4.6.0** (26.10.) | → 11.1, Pin schließt 4.6 aus |
| somedl | 1.7.1 | 1.7.1 (05.08.) | aktuell, nichts zu tun |
| beets (Pi) | 2.14.1 | 2.14.1 (17.09.) | aktuell |
| beets (Win, dev) | 2.13.1 | 2.14.1 | → 11.3, Parität |
| beets-beatport4 (Pi) | 1.3.0 | **1.4.0** (22.10.) | → 11.3 |
| python-telegram-bot | 22.8 | 22.8 | aktuell (Pin ~=22.0 deckt ab) |
| discogs-client | 2.3.0 | 2.3.0 | latest, aber upstream INAKTIV — Risiko-Notiz, keine Story |

Risiko-Notiz discogs-client: PyPI meldet „Development Status :: 7 -
Inactive", letzte Release Juni 2020. Bei einem Discogs-API-Bruch ist mit
keinem Upstream-Fix zu rechnen; beets-2.14.1-Plugin-Fixes (month/day-
Erhalt) mildern. Beobachten; falls Discogs bricht, Wrapper/Plugin-Bypass
als eigene Story.

- [x] 11.1 [ready-for-agent] yt-dlp → 2026.10.26 + spotdl → 4.6.0
  koordiniert heben (Pi-venv zuerst, dann Win)
  **ERLEDIGT 2026-11-13 (e59fc26):** Deps überall auf dem Zielstand
  (Pi + Win: yt-dlp 2026.10.26, spotdl ~=4.6.0, beets 2.14.1,
  beatport4 1.4.0); spotdl-4.6-CLI-Syntax verifiziert; Echtlaufdecke =
  1.3-Abnahme (Single + Album + Playlist über den neuen Stack).
  Warum wichtig: (a) Security — brotli 1.2.1/curl-cffi 0.17.0 schließen
  einen certifi-MITM-Vektor (2026.10.21/26) — relevant für die
  Download-Maschine; (b) YouTube-Robustheit — neuer Default-Player-Client
  `tv_samsung` (2026.10.21) gegen den häufigsten Betriebsfehler
  („n challenge"/format-not-available, YouTube-Breakage-Runbook EPIC 5);
  (c) spotdl 4.6.0 fixt Artist-Credit-Matching + YT-Music-Viewcounts-als-
  Artist (Tag-Qualität → Decider), Pin in requirements.txt (~=4.5.2)
  explizit auf ~=4.6.0 heben.
  Breaking: yt-dlp ab 2026.10.26 Python ≥3.11 (Pi 3.13.5 ✓, Win
  3.14.7 ✓), Win-Binaries Win10+ ✓. Gemeinsam bumpen, weil spotdl 4.5.2
  als Bibliothek gegen yt-dlp 2026.10.x ungeprüft ist; somedl 1.7.1 nutzt
  dasselbe venv-yt-dlp → mittesten.
  Testmatrix: Spotify-Single + -Album (spotdl), YouTube-Single +
  -Playlist (somedl), Bot-End-to-End inkl. Deno/n-challenge-Pfad
  (installers kopieren Deno). Fehlende Testlinks beim Nutzer erfragen
  (musik-testdaten). Rollout: Pi → Echtlauf → requirements.txt
  same-commit → Win.
  **ERLEDIGT 2026-11-13 (e59fc26 + Pi-Rollout):** Pi-venv
  (spotdl 4.6.0 → zieht yt-dlp 2026.10.26, yt-dlp-ejs 0.8.0 bleibt) +
  Win-.venv gleich — ACHTUNG: das echte Win-Env ist `<repo>/.venv`
  (musik.bat), der System-Python 3.14.7 war ein Nebenschauplatz.
  Pi-Smokes alle grün (beetscompat inkl. Sektion 3, va_guard, decider,
  tier3, playlists, ingest_dotdirs). Funktionstest Pi: somedl
  „Chemical Brothers – Galvanize" opus in 15 s ✓, spotdl 4.6.0 „Massive
  Attack – Teardrop" ✓ (CLI-Syntax 4.6: `spotdl download Q --output
  tpl`, kein --download-directory mehr). Bot-Restart gesund (running 0).
  Rest (beim nächsten echten Bot-Link): Nutzer-Echtlauf über Telegram
  als Abnahme. **Nebenbefund (eigene Story 11.6):** Bot-Job e3eba9be
  hing seit 12,8 Tagen auf „running" (somedl-Playlist-Pfad, kein
  Kindprozess, kein Timeout) — Worker-Warteschlange (asyncio.Queue,
  nur Speicher) stand still; Record per Hand auf error gesetzt.
- [x] 11.2 [ready-for-agent] MG-Flip 4.4.0 → 4.5.3 mit Overlay-Revendor
  (Branch, Pi-Flip erst nach Testmatrix — 10.1/10.2-Prozedur)
  Overlay-Sensitivität (KERN): unsere 16 statischen Dateien sind gegen
  v4.4.0 byte-exakt; **4.4.1 hat app.js (13.676 Zeilen) in 12 Dateien
  unter static/js/ gesplittet** + erzwingt CSP (keine Inline-Scripts/
  Handler) + named JS actions. Die alten statics über das 4.5.3-Backend
  zu mounten = UI/Backend-Mismatch (stille-Ausfall-Klasse wie Bruchstelle
  A in 10.1). → Revendor wie 10.1: Blobs via `git show` (autocrlf-Falle),
  Sentinel-Marker neu einsetzen (Monitor-Blöcke liegen jetzt vermutlich
  in static/js/* statt app.js), monitor.js 1:1, Mount bleibt
  /opt/musicgrabber/static:ro, Verify-Check /static/monitor.js.
  Wrapper-Endpunkte (musik/musicgrabber.py, 7) gegen 4.5.3 re-verifizieren:
  4.5.0 änderte `POST /api/albums/download` (additive
  source_id/source_album_id) und ergänzte u. a. GET /api/jobs?slim=1.
  Lücke: 4.5.1–4.5.3 haben KEINE öffentlichen Release-Notes (nur
  Docker-Hub-Tags 03./07./08.11.) → vor dem Flip Commit-Bereich
  v4.5.0..HEAD im GitLab-Repo (zarguell/musicgrabber) sichten.
  Nutzen: 4.4.2 Year-in-Folder-Fix (weniger Track-by-Track-Fallback-Junk),
  4.4.3 Entrypoint-Fix (Container-Recreate), 4.5.0 Soulseek Multi-Disc/
  Kompilation-Verbesserungen + zip-CVE-Fix — direkt am Nordstern
  (lossless-Beschaffung, weniger Reparaturen). Rollback: Tag 4.4.0 +
  Overlay-Revert.
  **ERLEDIGT 2026-11-13, Pi LIVE auf 4.5.3 (97e37ae):** Prozedur-Anpassung
  nötig — das GitLab-Repo publiziert seit 4.5.1 KEINE Tags mehr (public
  main = v4.5.0), Revendor-Quelle ist das DOCKER-IMAGE (docker create +
  docker cp /opt/musicgrabber/static — byte-exakt, LF; auf dem Pi
  ausführen, root-ownership beachten). Overlay 31 Dateien byte-exakt
  (11 davon 4.4.0-identisch: fonts/images/icons), app.js entfernt,
  js/ (12 Dateien) + theme.js neu; Monitor-Stellen: index.html 3 Blöcke
  (Nav nach Queue, Panel vor Stats, script nach boot.js) + js/core.js
  3 Stellen (const/allTabPanels/panelMap); Overlay-Diff gegen Upstream =
  exakt die Monitor-Passage, node --check grün. Alle 7 Wrapper-Endpunkte
  im extrahierten 4.5.3-Backend verifiziert (@router-Routen: settings,
  search, download, jobs/{job_id} jobs.py:479, albums/
  resolve-release-group, albums/download, bulk-import/{id}/status).
  Flip: git pull → `sudo -E docker compose pull && up -d` (compose-
  Plugin liegt in ~/.docker/cli-plugins des pi-Users — sudo resettet
  HOME, -E nötig; KEIN docker-compose-standalone auf dem Pi!) → healthy.
  Probes: / 200, /static/js/core.js 200, /static/monitor.js 200 mit
  unserem Header (Mount-Beweis), /api/settings 200, /static/app.js 404
  (korrekt weg), ausgeliefertes index.html mit Monitor-Markern +
  Cache-Bust ?v=4.5.3.<ts> live ersetzt. Echtlauf über den Wrapper:
  „Wet Leg – Chaise Longue" (jiosaavn) → job completed, .mg_staging
  restlos entfernt; Import-Kette → asis-Import (siehe 11.4/11.5-Befunde).
  Pi-deployed + Abnahme im Monitor-Tab steht beim nächsten Review-Fall.
- [x] 11.3 [ready-for-agent] Dev-Umgebung auf Pi-Parität (beets 2.14.1 +
  beatport4 1.4.0, lokal UND Pi)
  Lokal läuft beets 2.13.1 während das Pi auf 2.14.1 ist —
  smoke_beetscompat Sektion 3 (2.14-only, echte Source-Objekte) läuft
  lokal GAR nicht; Dev/Prod-Drift-Risiko. beets 2.14.x-Fixes sind für uns
  relevant: „ft"-Distance-Fix (Wörter wie draft/gift zählen nicht mehr
  als Feat.-Suffix — Decider-Distanzen), `duplicate_action: upgrade`
  (Bitrate-Vergleich — Dedupe-Klasse 2.3/EPIC 12-Kandidat),
  `tempfile_prefix` (Cross-FS-Moves Win/Samba — _trash/_incoming-Flüsse),
  Discogs month/day-Erhalt. beatport4 1.3.0 → 1.4.0 auf Pi UND Win
  (requires Python ≥3.11: Pi 3.13.5 ✓, Win 3.14.7 ✓). requirements.txt:
  `beets>=2.13` auf `>=2.14` heben, um die Parität festzuschreiben.
  **ERLEDIGT 2026-11-13 (e59fc26):** .venv lokal beets 2.14.1 +
  beatport4 1.4.0 + Pi .venv beatport4 1.4.0 (beets war auf dem Pi schon
  2.14.1). smoke_beetscompat Sektion 3 läuft jetzt ERSTMALS auch lokal
  („2.14 echt: Source.from_items OK"). Alle 18 lokalen Smokes grün;
  smoke_ingest_roots bleibt lokal grün (der 10.4-Quirk ist Pi-spezifisch,
  Story bleibt wontfix-Kandidat). requirements >=2.14.
- [x] 11.4 [ready-for-agent] Re-Decision bei Unit-Datei-Änderung: Neue
  Dateien in einer bereits ENTSCHEIDENEN Unit erben deren Status — im
  11.2-Echtlauf (2026-11-13) landete der frische Chaise-Longue-Download
  in `Singles/Unknown` (Unit seit 08.11. `ignored` via Review wegen
  Master-At-Work-Junk), Scan mergte die Datei in die Unit (n_files 1→2),
  Status blieb `ignored` → „nothing to import", Datei rot für immer
  („Dropzone selbstreinigend" für Re-Downloads in entschiedene Ordner
  gebrochen). Operativ per 9.9-Ordner-Reparatur gelöst (eigener Ordner
  → neue Unit → saubere asis-Entscheidung). Fix-Richtung: Scan vergleicht
  Unit-Fingerprint (Datei-Set/Hashes) — Abweichung → Status zurück auf
  `pending` (ignorierte Units inklusive; Ignore-Entscheid gilt für das
  DAMALS gefundene Datei-Set, nicht für den Ordner für alle Zeit).
  Testmatrix: ignored-Unit + neue Datei → pending; duplicate-Unit +
  bessere Datei → pending; auto-Unit unverändert → bleibt.
  **ERLEDIGT 2026-11-13 (57987a8, Pi live):** `scan.merge_unit()` —
  File-Set-Vergleich (normcase) VOR dem Facts-Refresh; Abweichung bei
  entschiedenem Status → `pending` + reason „re-opened: unit file set
  changed since decision" + Entscheidungs-Felder (decision_kind/type,
  file_results, chosen/candidates/guessed, unmapped_files) geräumt.
  Unverändertes Set = Entscheidung bleibt (ignored/review stabil).
  cmd_scan-Journal erweitert: „N re-opened (file set changed)".
  smoke_scan_reopen 6 Cases (unchanged-kept, added-reopens, removed-
  reopens, pending-refresh, review-kept, added-pending) Win+Pi grün.
  **Live-Beweis beidseitig:** (1) Kopie der importierten Wet-Leg-Datei
  in die ignored-Unit → nächster Ingest re-opened → Decider lief NEU
  an (`[1/1] review Unknown … artist mismatch 'Unknown' vs 'Wet Leg'`);
  (2) nach Wiederherstellung des 08.11.-Zustands (Test-Artefakt
  zurückgerollt, Backup state.json.bak-1133) → „1 known", KEIN re-open,
  Baseline counts wiederhergestellt.
- [x] 11.5 [ready-for-agent] tags_complete-Lücke: `albumartist OR artist`
  lässt AA-gültig/Artist-junk durch — im 11.2-Echtlauf importierte
  jiosaavn-Datei (albumartist='Wet Leg' ✓, artist='Unknown' ✗, Titel ✓)
  passierte `asis.tags_complete` (asis.py:79 nimmt AA als Artist-Proxy)
  und landete mit artist='Unknown' in der DB (10.3-Guard-Ziel „Unknown
  nie Own-Tags-Import" nur bei BEIDEN junk erfüllt). Operativ gefixt
  (beet modify artist='Wet Leg' + beet move per musik-config — Achtung:
  bare `beet` liest ~/.config/beets (Stale-DB/~/Music!), immer
  `-c ~/musik/config.yaml` oder musik-API nutzen). Fix-Richtung:
  (a) tags_complete verlangt artist_present(ARTIST-Tag) für Nicht-VA-
  Units (VA-Albums: AA autoritativ, per-track-junk ok); asis-Import
  schreibt bei junk-artist + gültigem AA den AA in artist (Reparatur
  statt Verweigerung? — 10.3-Doctrine: review bevorzugen, wenn nicht
  eindeutig; Singleton mit AA=artist-Identität ist eindeutig genug für
  Auto-Fill). (b) Datenfix-Backlog: /mnt/music/Singles/Unknown/ hält
  ~5 Legacy-Singletons mit Junk-Artist („0000 - Ain't No Rest for the
  Wicked" = Cage the Elephant usw.) — explizite Tabelle wie 10.8.
  **ERLEDIGT 2026-11-13 (a19aa6d, Pi live):** (a) `va_like_unit()` aus
  session._va_like extrahiert (single source of truth); `plan_artist_fill()`
  — nur Nicht-VA-Units, {path: AA} für junk-artist + validen AA;
  `apply_artist_fill()` an choose_match UND choose_item (Live-Fall war
  ein Singleton), Plan hängt am _tier3_check-Record — decide_item routet
  alle apply-asis durch _tier3_check, also auch der asis-Fallback.
  Both-junk bleibt Review (10.3 unberührt). smoke_artist_fill 6 Cases +
  13-Smoke-Regression Win+Pi grün; Bot neu gestartet (live ab dem
  nächsten jiosaavn-Fall). (b) Datenfix nach 10.8-Doctrine (explizite
  Tabelle, MB-Dauerabgleich ENTSCHEIDET): 4 Rows in Singles/Unknown →
  **Cage the Elephant** „Ain't No Rest for the Wicked" (2008, 2:55 ≈
  MB 2:56, Cage in der Bibliothek), **The Devil Makes Three** „Do Wrong
  Right" (2009, exakt 4:21; Haddix 4:44 ✗) — dabei Kollision mit einer
  row-losen Alt-Datei vom 10.10-Drop entdeckt → 2.3-Qualitätsvergleich
  (259 vs. 325 kbps) → Alt-Datei → _trash/duplicate, `.1`-Suffix
  aufgeräumt; **The Avalanches** „No Bad Memories" (2026-10-16, exakt
  1:54 — 0-day!, Antarctigo 2:15/2:54 ✗); **„Break Break" (18579)
  bewusst UNVERÄNDERT** — MB hat keinen 6:00-Treffer, Identität nicht
  verifizierbar → kein Pseudo-Fix (10.8-Doctrine), bleibt artist=Unknown
  dokumentiert. Alle Moves in Artist-Ordner, Plex-Scans angestoßen.
- [x] 11.6 [ready-for-agent] Bot-Job-Watchdog: Job e3eba9be (somedl-
  Playlist-Pfad) hing 12,8 Tage auf „running" ohne Kindprozess und ohne
  Timeout — der Serial-Worker (asyncio.Queue, in-memory) blockiert
  dadurch ALLE neuen Links (queued-Jobs laufen nie; in-memory-Queue
  heißt auch: Restart verwirft queued-Jobs ohne Nachricht). Fix-Richtung:
  (a) subprocess-timeout in fetch.run_fetch (somedl/spotdl-Aufrufe
  hart begrenzen,Playlist-Größe berücksichtigen); (b) Worker-Heartbeat/
  Job-Max-Alter → status error + Telegram-Nachricht; (c) Startup:
  „running"-Jobs aus bot-jobs.json beim Boot auf error setzen (Zombie-
  Aufräumung, da Queue in-memory); (d) queued-Jobs beim Boot restaurieren
  oder Nutzer informieren. Getroffen 2026-11-13 im 11.1-Rollout.
  **ERLEDIGT 2026-11-13 (53f6f7c, Pi live):** Ursachenanalyse verschärft —
  e3eba9be hing NICHT im Code: der Bot wurde 31.10. 16:13 MANUELL neu
  gestartet, mitten im Download (Journal: „starte long polling" 16:13:26,
  2 min nach dem Running-Stamp); die in-memory Queue starb, der Record
  blieb als Zombie stehen. (a) existierte bereits (DOWNLOAD_TIMEOUT 3600 s
  + kill_tree via fetch._run_logged); (b) bewusst NICHT gebaut — ein
  Watchdog ohne Kill-Möglichkeit wäre Split-Brain-Schreiberei
  (musik-dev-prinzipien: kein Pseudo-Guard); (c)+(d) neu:
  `jobs.recover_interrupted()` — Boot-Cleanup VOR Worker-Start
  (running → error mit ehrlichem Summary), queued-Jobs werden in
  Datei-Reihenfolge re-enqueued (bisher silently lost) und die betroffenen
  Chats bekommen `_restart_notice`-Nachricht (max 5 Texte + „+N weitere").
  smoke_job_watchdog (3 Cases) Win+Pi grün; Live-Beweis: gepflanzter
  running-Record + Neustart → Journal „restart killed 1 job(s)
  (re-enqueued 0 queued)", Record → error, Testrecord wieder entfernt.
- [x] 11.7 [ready-for-agent] Import-Monitor wandert auf den Bot
  (:8283/monitor) — **ERLEDIGT 2026-11-13 (03a7efb, Pi live,
  Browser-verifiziert)**: Nutzerbefund „Monitor-Tab zeigt nichts" —
  Ursache: MG 4.4.1+ erzwingt CSP `connect-src 'self'` als
  HTTP-Header (`core/middleware.py`, hart kodiert — für das
  Static-Overlay unantastbar; kein Settings-Schalter). Der Overlay-Tab
  durfte :8283 nicht mehr fetchen → stiller Leer-Tab (meine Flip-Probes
  mit curl sahen CSP nicht — nur echte Browser; Lehre: Overlay-Checks
  brauche einen echten Browser-Lauf). Fix: der Monitor wird vom
  musik-Bot SELBST ausgeliefert — `musik/monitor.html` (voller
  Funktionsumfang: Review-Entscheidungen K1/K2/asis/override/ignore,
  Unit-Filter, Bot-Jobs, Ingest/Retry), bot_http GET /monitor + /
  →302, same-origin ohne CSP-Konflikt. Overlay: Panel = Öffnen-Link
  (slim monitor.js setzt href dynamisch — externes Script ist
  CSP-konform), core.js-Marker unverändert. Doku: overlay/README,
  PI-SETUP 9.3b (+ PI-IP .47→.43, c390779). smoke_bot_http um
  /monitor-Cases erweitert; Live im Browser: Tab-Panel ✓, Monitor-
  Seite mit Review-Queue/Units/Jobs ✓. Nebeneffekt-Demo: ein manueller
  Bot-Restart des Nutzers mitten im Spotify-Job wurde von 11.6 korrekt
  behandelt (error + Telegram-Notice); der fertige Download wurde
  ohne Re-Download per `ingest --root` importiert.
- [x] 11.8 [ready-for-agent] MG-4.5.4-Flip — **ERLEDIGT 2026-11-14
  (dae987f, Pi live, Browser-verifiziert)**: Release-Notes diesmal IN
  DER UPDATE-NOTICE (release-notes.js im Image — weiterhin kein
  Changelog/GitLab-Tag; Lese-Befehl für künftige Bumps: erst
  release-notes.js extrahieren, dann revendoren!). Inhalt 4.5.4:
  Monochrome zurück auf offiziellem FLAC (Indiachrome-MP3-Backup,
  Auto-Switch, Resume — Nordstern: lossless robuster), Late-NAS-Guard
  (merkt fs-Typ/Root hinter /music via /proc/self/mountinfo; reiner
  Filesystem-Vergleich — unser selbstreinigendes Staging triggert ihn
  NICHT; schützt vor Downloads in den nackten Ordner bei spät
  mountendem OMV-Disk; Pi-Log bestätigt „remembering /music as btrfs
  from /dev/sdb"; bei Dell-Umzug „It moved on purpose" oder
  LIBRARY_MOUNT_CHECK=false), Watched-Playlist „not on disk" + M3U-
  Speedup (**Design-Notiz für 3.1:** MG-Watched-Playlists tracken
  Dateien auf Disk — unser Ingest moved sie absichtlich weg; MGs
  „From Library"-Matching braucht MG-Sicht auf die echte Bibliothek,
  die unser Staging-Mount bewusst nicht hat → in 3.1 klären, ob
  Re-Downloads drohen), Artists-Dark-Theme-Fix. Overlay: 7 Dateien
  aktualisiert (index.html, core.js, artists, search, watched,
  release-notes, style.css), 21 byte-identisch, Datei-Set 28
  unverändert; Monitor-Blöcke programmat. aus dem Vorstand extrahiert
  und eingesetzt (Diff gegen Upstream = exakt Monitor-Passage;
  core.js-Marker byte-identisch bestätigt). 7 Wrapper-Endpunkte im
  4.5.4-Backend verifiziert. Flip: git pull → compose pull/up →
  healthy; Probes 200 (/, js/core.js, monitor.js, settings; app.js
  404 korrekt); Mount-Guard verankert; Update-Notice zeigt „What's
  New in v4.5.4", Banner ohne Warnung. Echtlauf-Abnahme (Download
  über die neue Version) beim nächsten Nutzer-Link.

## EPIC 12 — Vorfall-Härtung 7.7 (Datenverlust 2026-12-03)

> Zielcheck: direkter Nordstern-Dienst — schützt Beschaffung/Organisation
> gegen Wiederholung des 7.7-rmtree-Datenverlusts (5.690 Rows, 461 Alben
> mussten neu beschafft werden). Kein Einzelfall-Patch: vier globale
> Schichten. Redundanzcheck: `musik snapshot` (backup.py) sichert nur
> DB+Config+Tokens, NICHT Audio; btrfs-Snapshot-Automatik und DB-Pfad-
> Guard existieren nicht; cleanup._guard-Prinzip wird verallgemeinert.
> Hintergrund: siehe VORFALL-Block in 7.7 oben. Sofortmaßnahme live:
> Read-Only-Snapshot `.snapshots/Musik-2026-12-03-manual-ro` auf dem
> Ziel-Pi gezogen (2026-12-03, root-only, Schreibtest negativ ✓).

- [x] 12.1 [ready-for-agent] **AGENTS.md-Löschverbot + `musik guard`-
      DB-Pfad-Guard:** (a) Verbindliche Regel (getrackte Heimat:
      `.agents/skills/musik-dev-prinzipien` — AGENTS.md ist gitignored,
      die Regel muss in jede Session injiziert werden; lokaler AGENTS.md-
      Eintrag zusätzlich): kein `rm -rf`/`rmtree`/`unlink` auf Pfade unter
      dem Bibliotheks-Root außerhalb `_incoming`/`_trash`; Massen-
      Aufräumarbeiten nur über `musik cleanup` oder Quarantäne-Move;
      Löschung von Quellen erst nach `musik guard <pfad>` (Exit 0).
      (b) `musik/guard.py`: Kommando prüft
      einen Pfad gegen die beets-DB (mind. 1 Item unter dem Pfad → Exit 1
      mit Liste der ersten Treffer; Pfad außerhalb der Bibliothek → Exit 0
      mit Hinweis); CLI-Eintrag `guard`; Smoke `manual_tests/smoke_guard.py`
      (Treffer/kein Treffer/außerhalb/Bundle-Root-Fall). Testdaten: echte
      beets-DB-Fixtur, keine Pi-Zugriffe nötig.
- [x] 12.2 [ready-for-agent] **btrfs-Snapshot-Automatik:** rotierender
      systemd-Timer auf dem Ziel-Pi (täglich + vor Massen-Importen
      manuell triggbar via `musik-fs-snapshot pre-import`): Read-Only-
      Snapshots von `<Musik-Dev>/Musik` nach `<Musik-Dev>/.snapshots/`
      (root-only 700), Rotation 7 daily + 4 weekly; btrfs-fremde Setups
      skippen sauber (Modul-Verhalten 77). Umsetzung als Installer-Modul
      `install.d/75-snapshots.sh` (Skript in `install.d/lib/` — `tools/` ist
      gitignored) + Doku in PI-SETUP (Phase Backup) und
      manuelles Deploy der Units auf dem Live-Pi im selben Change; Smoke:
      Unit-Syntax + Rotation-Logik lokal testbar (Skript-Funktion, kein
      Root-FS nötig).
- [x] 12.3 [ready-for-agent] **Restore-Playbook:** PI-SETUP-Abschnitt
      „Datenverlust-Wiederherstellung" — Reihenfolge Snapshot-Prüfung →
      `_trash`-Manifest → Offline-Backup → `doctor` → MG-Restbeschaffung;
      Referenz auf die Vorfall-Lehren (Batch-Integritäts-Gate: nach JEDEM
      Import-Batch missing_files-Check, Abbruch bei 1 tot Row). Klein,
      kann mit 12.1 oder 12.2 same-commit wandern.

Reihenfolge: 12.1 sofort (billigste Schicht mit größter Wirkung gegen
Agent-Fehler), 12.2 direkt danach (Deploy auf Live-Pi), 12.3 als Same-
Commit-Beigabe. Abnahme: `guard`-Smoke grün Win+Pi, Snapshot-Timer auf
dem Pi feuert einmal nachweislich, Doku-Stand in PI-SETUP/README.
**ERLEDIGT 2026-12-04 (bb1ccc6 + 5950c03, Win-Push + Pi-Pull):** guard
(Smoke 9 Fälle grün Win), Snapshot-Skript + Modul 75-snapshots + Smoke
(6 Fälle inkl. Unit-Template-Checks), PI-SETUP-Playbook; Review-Funde
behoben (Pi-UUID-Hardcode → dynamisch, st_dev-Subvolume-Falle →
findmnt-SOURCE-Vergleich, .snapshots liegt jetzt außerhalb des SMB-
Shares). Live auf dem Pi: Units deployed, daily manuell nachweislich
gefeuert (Snapshot `Musik-daily-20261204-002158` im root-only-.snapshots),
Timer daily 03:30 + weekly So 04:00 aktiv, ingest-timer unberührt.
Suite 31/31 Win; Pi 30/31 (smoke_album_offer-Timing-Flake unter
Restore/Backfill-Volllast — Smoke ist monkeypatched, kein Code-Defekt).

- [x] 12.4 **P0 Guard braucht eine nachweislich vorhandene Bestands-DB**
      Folge zu 12.1. `musik/guard.py:47–84,91–92` nutzt `musik/engine.py:40–52`. Bei
      fehlender DB in vorhandenem Elternordner entstand eine leere DB und der
      belegte Testpfad bekam Exit 0. Unter `_incoming` ergab ein relativer Eintrag
      direkt einen DB-Treffer, der Zonen-Kurzschluss trotzdem 0.
      `musik/trash.py:185–208` umgeht den Zonen-Kurzschluss, nutzt aber denselben
      DB-Öffner.
      **Abnahme** Vor einer Freigabe den richtigen Bestand und Mount prüfen,
      konsistent und ohne Neuanlage mit WAL lesen. Zonenregel und tatsächliche
      Referenzprüfung trennen. Fehlende, falsche, unlesbare DB, relative Row unter
      Incoming oder Trash sowie Symlink auf Bestand dürfen keine Freigabe auslösen.
      Testpfad ohne Referenzen bei gültiger DB als Kontrolle.
      **Umsetzung** `check_path` und `db_rows_under` getrennt prüfen. Auch
      `empty_trash` nutzt den DB-Zugriff. Nach abgelehnter Prüfung darf eine vorher
      fehlende DB weiterhin nicht existieren.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_guard.py`
      **ERLEDIGT 2026-12-17 (lokal, kein Deploy).** Vorher erzeugte Guard
      die fehlende DB und gab belegte Pfade in beiden Zonen frei. Guard
      und `trash --empty` lesen jetzt die vorhandene SQLite-DB mit
      `mode=ro` samt WAL. Vor der Freigabe müssen Projekt- und beets-Pfade
      übereinstimmen, Schema und Bibliotheksverzeichnis lesbar sein und
      mindestens ein referenzierter Track im Bestand existieren. Unter
      `/mnt/`, `/media/` und `/run/media/` wird zusätzlich der Mount
      geprüft. Ein paralleler Commit während des Lesens führt zum Veto.
      Testschwerpunkt Pfade, DB und Quarantäne, da Import, Tagging und
      Beschaffung unverändert bleiben. Isoliert auf Windows 44/44 Smokes
      grün, zusätzlich CLI mit belegtem und freiem Pfad sowie fehlender
      DB geprüft. Symlink und Mount simuliert. Echte Linux-Symlinks und
      Pi-Mount noch offen. Schreiberkoordination siehe 5.14.

- [x] 12.5 **P0 Cleanup auf freigegebene Quellen begrenzen**
      `musik/cleanup.py:17–56,60–98` schließt Eltern der aus dem Trash-Pfad
      abgeleiteten Bibliothek aus, aber nicht den Root selbst. Der Dry-run am
      exakten Root plante `_backups/previous.zip` und `.mg_staging/working.part`
      ein. Auch beim Incoming-Lauf mit keep_root blieb die aktive Teildatei im Plan.
      Die Filter anderer Ingest-Schritte schützen diesen Walk nicht.
      **Abnahme** Kanonische Quellgrenzen gegen echten Bibliotheks-Root und Trash
      prüfen. Nur bestätigte, inaktive Quellreste zulassen. Root, Unterordner im
      Bestand, Backup, Alias, verschachteltes Ziel, Dot-Staging und DB-Bezug auch
      beim zweiten Durchlauf unangetastet lassen. Normale abgeschlossene Quelle als
      Kontrolle.
      **Umsetzung** `cmd_cleanup` sowohl über den Ingest als auch mit direkt
      angegebenem Quellordner testen. Zulässige externe Windows-Quellen bewahren. Die
      Referenzprüfung aus 12.4 berücksichtigen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_cleanup_staging.py`
      **ERLEDIGT 2026-12-17 (lokal, kein Deploy).** Vorher standen
      `previous.zip` und `working.part` im Dry-run, die Teildatei auch
      bei `keep_root`. Cleanup prüft jetzt die aufgelösten Quell- und
      Zielpfade, den datierten Abschluss der Unit und den DB-Guard aus
      12.4. Nur bekannte Begleitdateien in inaktiven Quellen kommen in
      den Plan. Bei Änderungen während der Prüfung bricht Cleanup ab.
      Die separaten Ingest-Schritte für Begleitdateien und leere Ordner
      entfielen, damit kein zweiter Durchgang das Veto umgeht.
      Tests auf die geänderte Quellenbereinigung begrenzt, darunter
      externe Windows-Quelle, Mehrfachalbum, Fetch- und MG-Metadaten,
      geschützte Ordner, laufende Downloads, WAL-Verweise, neue Datei
      während der Prüfung und wiederholter Ingest mit simuliertem Import.
      Windows isoliert 44/44 Smokes grün (82,6 s). Alias simuliert,
      Linux-Symlinks, Pi und echte Netzfreigaben noch offen.

- [x] 12.6 **P0 Bei unklarem Dateizugriff keine DB-Rows ausbuchen**
      Erweitert den offenen doctor-Hinweis in EPIC 14.
      `musik/doctor.py:276–315,400–403` übernimmt negatives isfile als tot und
      entfernt bei fix nach ID ohne erneute Pfadprüfung. `musik/report.py:309–316`
      wertete im Test False bei existierender Datei als fehlend. Der Fix-Pfad ist
      statisch belegt, ein echter Mount-Ausfall wurde nicht simuliert. Exit 0
      signalisiert auch Befunde nicht maschinenlesbar.
      **Abnahme** Mount, DB-Zuordnung und Pfad unter Lock erneut prüfen. Abwesenheit
      von EIO, EACCES, fehlendem Mount und veralteter ID unterscheiden. In diesen
      Fällen sowie bei Massenabweichung stoppen. Tests mit umgezogener Row,
      relativen Pfaden und sicher fehlender Datei. Striktes Batch-Gate liefert
      Fehlerstatus bei toten Rows oder ungeklärtem Zugriff.
      **Umsetzung** Bei `cmd_doctor` statt eines pauschalen False konkrete
      Zugriffsfehler simulieren. Zwischen Prüfung und Fix die Zuordnung derselben ID
      ändern. Schreiberkoordination mit 5.14 abstimmen.
      **Codex** GPT-6.2 Astra · `high` · Test `smoke_doctor_orphans.py`
      **17.12.2026 lokal** Fehler an temporärer beets-DB reproduziert.
      Gemeinsame Prüfung in `musik/integrity.py` mit Guard aus 12.4,
      ingest.lock und SQLite-Schreibtransaktion. Exit 1 auch bei repariertem
      Befund. `smoke_doctor_integrity.py` prüft EIO/EACCES, relative Pfade,
      Mount- und Lock-Veto, Pfadwechsel, Rückkehr, Massenabweichung,
      sichere Entfernung und Rollback. Windows isoliert 45/45 Smokes grün
      (84,5 s). Linux-flock und echter Pi-Mount offen.
      Allgemeine Schreiber- und State-Koordination siehe 5.14.

- [x] 12.7 **P1 Doctor darf nur tatsächlich geprüfte Dateien positiv cachen**
      **Erledigt 2026-12-19** Nur erfolgreiche Tests mit stabiler Dateiversion
      und bekanntem Verfahren zählen. Zeitlimit 120 Sekunden pro Datei.
      Geprüft mit simuliertem Toolausfall, Nachinstallation, Dateitausch und
      echten lokalen Tools an synthetischem WAV, gültigem und defektem FLAC.
      `musik/doctor.py:23–107` zählt und speichert auch ohne Decoder. Test ohne
      Tools mit WAV und kaputtem FLAC ergab null Aufrufe, zwei positive
      Cache-Einträge und anschließende Quick-Skips. `musik/paths.py:21` zeigt auf
      fpcalc.exe, Linux stellt fpcalc über PATH bereit. Der Schlüssel nutzt Sekunden
      und Größe.
      **Abnahme** Systemtool auflösen, Decoder zeitlich begrenzen, ungeprüft separat
      ausweisen und nur erfolgreiche Prüfungen mit genauer Dateiversion und
      Prüfverfahren cachen. Altcache invalidieren. Tool fehlt, wird nachinstalliert,
      hängt, Datei wechselt bei gleicher Größe in derselben Sekunde und echter
      Cache-Hit sind unterscheidbar. Fingerprint nicht als vollständigen Decode
      ausgeben.
      **Umsetzung** `check_audio` erst ohne Tools, dann mit verfügbarer Prüfung und
      anschließend im Quick-Modus aufrufen. Decoderaufrufe und gespeicherte
      `doctor_ok`-Einträge zählen.
      **Codex** GPT-6.2 Sol · `high` · Test neu `smoke_doctor_audio.py`
      Nachtest 19.12. bei 5.16 – die Testdoubles in `smoke_doctor_integrity.py`
      und `smoke_writer_lock.py` verwenden jetzt die echte Statistik für eine leere Prüfliste.

- [x] 12.8 **P0 Quarantäne nach Teilfehlern wiederherstellbar machen**
      `musik/trash.py:43–71` bewegt die gesamte Liste vor dem Manifest. Simulierter
      Erfolg beim ersten und ENOSPC beim zweiten Move ergaben keinen Manifestaufruf.
      Auch beim Purge (`musik/trash.py:159–209`) folgen Prüfung, Löschung und
      Protokoll zeitlich getrennt.
      **Abnahme** Quelle, Ziel und Vorgangs-ID vor dem Move dauerhaft dokumentieren,
      je Datei bestätigen und unter Lock mit DB abgleichen. Nur vollständig
      nachvollziehbare Vorgänge zur Bereinigung zulassen. Abbruch vor und nach jedem
      Move, Manifestfehler und doppelter Neustart lassen jede Datei eindeutig
      zuordnen und stellen keinen Eintrag doppelt her.
      **Umsetzung** `trash_files` und `empty_trash` an den Grenzen zwischen Move und
      Manifest testen. Nach jeder Unterbrechung denselben Zustand erneut öffnen.
      Bestehende Manifeste weiterhin lesen können.
      **Codex** GPT-6.2 Astra · `xhigh` · Test `smoke_trash_empty.py`
      **17.12.2026 lokal** ENOSPC beim zweiten Move reproduziert.
      `trash_journal.py` sichert pro Datei ID, Pfade, SHA-256 und CSV-Position.
      Leerung mit protokolliertem Ordnerinhalt, gleichem Snapshot und
      Guard gegen fehlende Originale mit DB-Row. Alte CSV bleibt lesbar.
      `smoke_trash_recovery.py` prüft Abbrüche vor/nach beiden Moves,
      CSV-Teilzeilen, doppelte Wiederaufnahme, geänderte und unbekannte
      Dateien sowie Teilabbruch beim Purge. `smoke_guard.py` prüft das
      Veto mit temporärer beets-DB. Windows isoliert 46/46 Smokes grün
      (81,0 s). Linux-flock, echte Stromausfälle und
      Pi-Dateisystem noch offen. DB-Wechsel bei Ersatz siehe 6.11.

- [x] 12.9 **P1 Nur wiederherstellbare ZIP-Snapshots veröffentlichen**
      **18.12.2026 unter Windows geprüft.** ENOSPC mit identischem Zeitstempel
      reproduziert. Eindeutige ZIP-Namen, temporäre Erstellung am Ziel,
      Prüfung der Inhalte und SQLite-Wiederherstellung vor atomarer Freigabe.
      Defekte Archive bleiben außerhalb von Liste und Rotation erhalten.
      `smoke_snapshot_restore.py` prüft offene WAL-Daten, Abbruch, ENOSPC,
      fehlerhafte Archive, alte ZIP-Namen und Rotation. State und vorhandene
      Quelltokens sind enthalten. Jobs, Playlists und Audio separat sichern.
      Isolierte Windows-Suite auf Basis von `38426d3` mit 12.9 grün (45/45).
      Linux/Pi und echte Stromausfälle offen.
      `musik/backup.py:67–109` nutzt SQLite-Backup korrekt. WAL-Testwert 42 und
      integrity_check ok nach Restore. Der ZIP-Endname hat Sekundenauflösung und
      wird direkt mit w geöffnet. Zweiter Versuch mit demselben Zeitstempel und
      ENOSPC hinterließ statt der gültigen Sicherung ein leeres gelistetes ZIP.
      **Abnahme** Eindeutige temporäre Datei verwenden, Pflichtinhalt und DB-Restore
      prüfen, dann atomar veröffentlichen. Nur gültige Archive rotieren. Bei
      gleichem Zeitstempel, Abbruch oder Schreibfehler bleibt die vorangehende
      Sicherung lesbar. Umfang für State, Jobs, Playlists und getrennten
      Audio-Snapshot im Restore-Test ausweisen.
      **Umsetzung** Bei `cmd_snapshot` die Uhr fixieren, eine WAL-Verbindung offen
      halten und den zweiten ZIP-Schreibversuch abbrechen. Die DB aus dem ersten
      Archiv separat öffnen und Testwert 42 sowie `integrity_check` prüfen.
      **Codex** GPT-6.2 Astra · `high` · Test neu `smoke_snapshot_restore.py`

## EPIC 13 — Plex/Ingest-Last-Entzerrung (Diagnose 2026-12-14, Streaming-Ruckler)

*Befund: 14.12. gegen Mittag stockte der Plex-Stream (Simpsons S37E07, Fire TV).
Ursache: musik-ingest lief gleichzeitig mit ~100 % CPU (windows-Restore +
b011-Kette + Watchlist-Playlists), jeder Durchlauf stieß einen Plex-Full-Scan
„Musik" an, dazu lief 12:20 die Plex-Deep-Analyse — alles auf demselben
Pi-USB-Disk-Subsystem wie der Stream. Kein Netzwerkproblem. Zusätzlich:
Plex loggt seit 14:07 im DEBUG-Modus mit ~10 MB/Min (Log-Flut), wodurch die
Logs des Mittags-Fensters schon rausrotiert waren.*

- [x] 13.1 [ready-for-agent] **Ingest entdüsen + Plex-Scan zurückhalten
      während Playback** — **ERLEDIGT 2026-12-14 (0c6eddf, Pi-pull +
      Drop-ins live):** `refresh_library` pollt `/status/sessions` vor dem
      Scan-Anstoß (`scan_defer_max` 600 s / `scan_defer_poll` 20 s,
      fail-open bei API-Fehler; läuft der Stream länger, Skip mit
      „beim nächsten Ingest nachgeholt"). systemd-Drop-ins
      `musik-{ingest,bot}.service.d/10-resources.conf` auf dem Pi:
      Nice=10, IOSchedulingClass=idle, CPUQuota=50%. Smoke
      smoke_plex_defer 4 Fälle (sofort/defer-then-scan/skip/fail-open).
- [x] 13.2 [ready-for-agent] **Große Batches nachts statt stündlich im
      Streaming-Fenster** — **ERLEDIGT 2026-12-14 (0c6eddf, Pi-pull):
      ** `musik: heavy_window` (Pi: "22:00-08:00") —
      Upgrade-Nachladen-Batches außerhalb des Fensters bleiben queued
      (Job-Summary vermerkt Aufschub), Daemon-Thread legt sie bei
      Fenster-Öffnung zurück in die Bot-Queue; Bot-Restart heilt über
      recover_interrupted. smoke_heavy_window 16 Fälle (wrap-around,
      fail-open bei kaputtem Wert).
- [x] 13.3 [ready-for-agent] **Plex-Debug-Logging wieder auf Standard** —
      **BEFUND KORRIGIERT, keine Umsetzung nötig (2026-12-14):**
      Preferences.xml enthält keinen Debug-Schalter — Plex schreibt
      DEBUG-Zeilen immer ins Server-Log; die ~10 MB/Min waren reine
      Scan-Dauer-Flut des Voll-Scans. Dokumentiert in PI-SETUP 5.7c.
      (Logverlust des Vorfalls-Fensters ist damit ungeklärt-akzeptiert:
      Scan flutet, Rotation zieht ältere Logs weg.)

Reihenfolge: 13.3 sofort (Minuten-Aufgabe, verhindert weiteren Logverlust),
13.1 als Kern, 13.2 danach (hängt an der Retry-Kette). Abnahme: Stream
während eines Import-Batches ohne Ruckler (Testfall: Playlist-Drop während
Playback), Plex-Logs wieder kompakt.
**ERLEDIGT 2026-12-14 (0c6eddf, Win-Push + Pi-Pull, Suite Pi 32/33 — nur
der bekannte album_offer-Timing-Flake unter Ingest-Volllast, HEAD~1
identisch):** siehe Story-Boxen oben. Abnahme-Testfall „Stream während
Batch" steht noch aus (Nutzer-Playback-Beobachtung beim nächsten
 Import-Fenster).

- [x] 13.4 [ready-for-agent] **Batch-Zombie-`running` nach Bot-Kill:
      Reconcile + TimeoutStopSec** — ERLEDIGT 2026-12-16:
      `upgrades.reconcile_stale()` flippt beim Bot-Start JEDES
      `running` auf `ingest-pending` (der Bot ist die einzige
      Batch-Instanz — Boot heißt: Thread tot; kein X-min-Heuristik-
      Alter nötig), Journal-Zeile „reconciled zombie batch(es)";
      Unit-Vorlage bekam `TimeoutStopSec=300`. Smoke
      smoke_upgrades_reconcile.py (11 Checks) grün; Abnahme live
      (Pi-Deploy + Restart eines laufenden Batches) steht noch aus.
      Ursprungsbefund 14.12. 17:09: systemd-Stop-
      Timeout des musik-bot tötete einen laufenden b011-Job; der Batch
      blieb in `state/upgrades.json` als `status: running` ohne lebenden
      Job hängen. Weder `recover_interrupted` (kennt nur Fetch/Playlist-
      Jobs) noch der Executor (setzt `running` bedingungslos, bot.py:322)
      heilen das — Retry-Ketten bekommen endlos „running — nicht
      anstoßbar" (Workaround per Hand: status→ingest-pending). Fix:
      (a) beim Bot-Start Batches mit `running`+`started_ts` älter X min
      und keiner lebenden Job-ID auf `ingest-pending` reconcilen;
      (b) `TimeoutStopSec` im musik-bot.service erhöhen bzw. Graceful
      Shutdown, damit der Stop-Kill gar nicht erst passiert.
      Abnahme: Batch laufen lassen, `systemctl restart musik-bot` während
      der Ausführung → Batch danach wieder anstoßbar ohne Handgriff.

- [x] 13.5 [ready-for-agent] **Watchlist-Re-Match nur bei Änderung** —
      BEREITS ERLEDIGT (Checkbox nachgezogen 16.12.): implementiert in
      76ce31a + 4c745a6, seit 14.5 (630e472, Pi-live 15.12.) entscheidet
      das Gate am DB-Datei-Token (`prev.lib_token` =
      `library_token()` mtime+size) plus Watchlist-Gleichstand
      (`matched`/Einträge) — Re-Match nur bei neuem Bibliotheksstand
      oder neuer Watchlist; „nichts importiert"-Zyklausen skippen.
      Originalem Befund 15.12. (Nutzer: „wieso hängt der ingest"): der Ingest wirkt
      „permanent beschäftigt", weil jeder 15-Min-Zyklus ALLE
      Watchlist-Playlists (~970 Tracks in 6 Playlists) komplett neu gegen
      die Bibliothek matcht, obwohl der eigentliche Import längst durch
      ist („nothing to import"). Mit der 13.1-CPUQuota von 50 % dauert
      ein Zyklus ~50 min → der nächste Timer-Tick queut hinter flock.
      Fix: Playlist-Re-Match nur, wenn sich der Zustand geändert hat
      (neue Watchlist-Einträge oder neue Bibliotheks-Items; Hash/
      Vergleich in state), sonst Skip. Senkt die Zykluszeit auf Minuten,
      ohne die Entdüfung rückzubauen. Zielcheck: direkt am Nordstern —
      weniger Dauerlast, schnellere Verfügbarkeit neuer Tracks.

- [x] 13.6 [ready-for-agent] **CPUQuota nur tagsüber, nachts volle CPU**
      — **ERLEDIGT 2026-12-15 (Pi-live + PI-SETUP 5.7c):** Nutzer-Vorgabe:
      Drosselung relevant tagsüber (So–Do 07:00–23:30; am Wochenende
      läuft das Streaming später → Fr/Sa-Nächte bis 01:00 gedrosselt),
      nachts volle CPU. Umsetzung: Drop-ins mit CPUQuota sind jetzt
      NICHT mehr statisch, sondern werden von
      `/usr/local/sbin/musik-cpu-throttle on|off` gesetzt/entfernt +
      daemon-reload (wirkt live auf laufende Units). Timer:
      on täglich 07:00, off So–Do 23:30 + Sa/So 01:00. Nachts arbeiten
      Ingest/Bot mit voller CPU (dort läuft auch das Heavy-Fenster
      22:00–08:00 — überlappend gut).

- [x] 13.5 [ready-for-agent] **Watchlist-Re-Match nur bei Änderung** —
      **ERLEDIGT 2026-12-15:** der Steady-State-Skip existierte schon,
      scheiterte aber an dauerhaft unmatchbaren Einträgen („fehlend:
      White Wedding …" jedes Mal neu). Jetzt zählt zusätzlich der
      13.5-Steady-Check in `_watchlist_playlist_plans`: gleiche Entry-
      Files + gleicher `matched`-Zähler + gleiche Bibliotheksgröße
      (beide Marker schreibt `playlists.build()` in den State) → Skip.
      Jeder neue Import erhöht `lib_items` und re-armed den Rebuild
      (Heil-Pfad bleibt intakt). smoke_ingest_perf_gates 8 Fälle.
- [x] 13.7 [ready-for-agent] **Plex-Refresh nur bei Import** —
      **ERLEDIGT 2026-12-15:** `_ingest_one` snapshottet die beets-Item-
      IDs um den Import herum; `refresh_library()` läuft nur bei
      Id-Delta (neue Items), sonst Skip-Log. Fail-open bei kaputtem
      Snapshot. Befund: der Refresh walkt sonst jede 15 min den ganzen
      Baum („Updating/Skipping directory"-Flut), ohne dass ein File neu
      wäre. smoke_ingest_perf_gates Fall 5.

- [x] 13.8 [ready-for-agent] **13.4-Abnahme ohne Terminal: Pause/Resume-
      Buttons im Import-Monitor** — Nutzer-Vorgabe 16.12.: die
      Live-Abnahme von 13.4 („Restart mitten im Batch → Batch danach
      wieder anstoßbar ohne Handgriff") läuft KOMPLETT aus dem Browser,
      nichts wird im Terminal getippt. Umsetzung: neue Monitor-Aktion
      `bot_restart` — validiert gegen state/upgrades.json (nur ein
      Batch im Status `running` ist pausierbar) und beendet den
      Bot-Prozess nach der HTTP-Antwort per 5.9-Primitiv
      (os._exit(75) → systemd Restart=on-failure, RestartSec=15).
      Absichtlich NICHT als Job über die Queue: der serielle Worker
      würde einen Restart-Auftrag erst NACH dem laufenden Batch
      ausführen. Beim Boot heilt `reconcile_stale()` den Zombie auf
      ingest-pending (exakt die 13.4-Funktion); der Batch erscheint
      dann mit ▶️ Fortsetzen — derselbe vorhandene upgrade_batch-Pfad,
      kein Re-Download bereits geholter Tracks. Dazu Monitor-Fix: die
      Batch-Liste aktualisierte Statusse bisher nur bei neuem
      Upgrade-Scan — jetzt auch bei Statuswechseln (Signatur-Vergleich
      im 5-s-Poll), sonst bliebe Pause→geheilt→Fortsetzen unsichtbar.
      smoke_bot_http +6 Fälle. Abnahme (browser-only): B013 Nachladen →
      ⏸️ Pause → ~30 s warten (Monitor zeigt „Endpoint nicht
      erreichbar" — normal) → ▶️ Fortsetzen → Batch läuft weiter,
      Ergebnis-Check bei den Bot-Jobs.
      **Nachbesserung aus der ersten Nutzung (16.12.):** (1) Batches,
      die nicht komplett durchgelaufen sind, stehen JEDERZEIT oben —
      die alte Partitionierung nahm nur `queued` nach oben, sodass
      ingest-pending-Batches (b009/b013!) unter „Frühere Batches"
      verschwanden; jetzt: alles Nicht-`done` oben, nur Abgeschlossenes
      in „Frühere Batches (N abgeschlossen)". (2) Die Sektion klappte
      sich nach 1–2 s von selbst zu — der 5-s-Poll baute die Seite
      neu, ohne den Aufklapp-Zustand zu kennen; jetzt persistiert er
      über `upgOpen` (dasselbe Muster wie die Track-Listen).
      Marker-Check im Smoke erweitert (upgdone).

## EPIC 14 — Performance-Audit Pi (nach 13.5–13.7, Baseline messen)

*Diagnose-Runde nach dem Lastentzug; Reihenfolge nach vermutetem
Hebel, jeder Punkt erst messen (was kostet er wirklich), dann fixen.*

**Messrunde 2026-12-15 (09:44–10:20 Uhr, live auf dem Pi; atop/sysstat
sind dort nicht installiert → Thread-, Journal-, Plex-Log- und
DB-Stichproben):**

- **PMS:** ~80 % eines Kerns im 18-h-Mittel (cgroup 51.340 CPU-s seit
  14.12. 15:51). Zwei Threads: `PMS LibUpdater` 77 % + `PMS Logger`
  16 % — das ist der **Scanner**, nicht die Analyse (EAE idle, alle
  69.074 Musik-Items auf media_analysis_version 4, kein Rückstand).
- **Ursache außerhalb aller vier Story-Annahmen:** die Plex-Section
  „Filme" hat seit 19.05.2026 den **ganzen Datenträger** als Location
  (`/srv/dev-disk-by-uuid-…/`), nicht `…/Filme`. Ihr Scanner walkt bei
  jedem Plan-Scan (`ScheduledLibraryUpdateInterval=900`) und bei
  **jedem** Schreibzugriff auf `Musik/beets-library.db` oder
  `_playlists/*.m3u` (inotify; 9 von 9 Triggern im Fenster) durch den
  kompletten Musikbaum — 5,5-min-Fenster: 49.060 Verzeichnisse unter
  `Musik/` gegen 958 unter `Filme/`, nach 18 min bei 1,6 %, dann
  Neustart. 309.081 Logzeilen = 10 MB/min. Nebenbefund: 236 Serien-
  Episoden aus `Serien2/` und 5 .MOV-Clips aus `_trash` liegen als
  „Filme" in der Bibliothek.
- **Ingest:** `musik-ingest` läuft rund um die Uhr back-to-back — 66–85
  min wallclock, 32–43 CPU-min pro Lauf, der nächste Start folgt
  sofort (das 15-min-Intervall ist wirkungslos). Im „nothing to
  import"-Lauf: (a) Watchlist-/Playlist-Kette **pro Staging-Root**
  (musicgrabber + windows = 2×); (b) `playlists.build()` lädt pro
  Playlist die ganze Bibliothek (`lib.items()` = 12,0 s) und matcht
  jeden dauerhaft-unmatchbaren Eintrag per difflib gegen alle 42k
  Items (**10–17 s pro Eintrag**; 32 Einträge × 2 Roots); (c) das
  13.5-Gate zahlte pro Watchlist einen weiteren Full Load und verglich
  zwei unterschiedlich ermittelte Item-Zählungen.
- **Keine** Beets-Lock-Kollisionen: 0× „database is locked" in 48 h.
- PMS transcodiert Video (HEVC/PGS-Session im Transcoder-Log) → ein
  `Nice` auf PMS bremste genau die Streams, die es schützen soll.

- **Ursprünglicher Messplan 16.12. (14.1+14.3, abgebrochen):** Sampler
  `/home/pi/pms-cpu-sample.sh` schreibt 24 h lang alle 5 min die
  PMS-cgroup-`usage_usec` nach `/home/pi/pms-cpu.log` (288 Samples,
  Ende ~17.12. 07:38); parallel läuft `musik doctor --fix --quick`
  (581 Cover, 203 Genres, Log `/tmp/doctor-fix.log`) — dessen
  Import-Schreibzugriffe geben gleichzeitig die „Analyselast bei
  Import“-Probe für 14.1. Auswertung danach: Falls Analyselast im
  Streaming-Fenster messbar, `GenerateVADBehavior` asap → scheduled;
  Plan-Scan-Intervall entscheidet der Nutzer selbst (14.3).
- **NEU (Befunde 16.12. aus dem doctor --fix-Lauf — 3 Teile):**
  1. `beet lastgenre genre:` → deprecation-Abbruch → Query auf
     `genres:` umgestellt (38607fa, Pi-deployt).
  2. **Query-Semantik falsch:** `artpath:` (missing-Feld-Query) matcht
     KEINE Album-Rows mit NULL-artpath (Realbefund: 580 artpath_null,
     Query → 0 Treffer — fetchart hatte nichts zu tun); `genres:`
     matchet ALLE 3629 Alben (Listenfeld). Richtige Ziele: fetchart
     braucht einen Query/Trick für NULL-artpath (z. B. ohne Query
     fahren — fetchart skipped Alben mit Art selbst; aber 1 toter
     artpath muss vorher weg), lastgenre ohne Query (Plugin füllt nur
     leere, ohne -f).
  3. **Lock-Kollision (zweifach bestätigt):** Backfill schrieb NICHTS —
     Commit scheiterte an `database is locked`, erst parallel zu
     Upgrade-Batch b013 (07:46-12:34, Import-Phase ~3,5 h; py-spy-Stack
     bewies legitime Arbeit in cmd_asis/fill_empty_original_years),
     dann parallel zum Ingest-Timer. **NEU 16.12.: die DB läuft im
     rollback-journal-Modus (`pragma journal_mode` = `delete`, KEIN
     WAL)** — library_token()s `-wal`-Suffix ist eine totes Relikt; im
     delete-Modus blockiert jeder offene Leser den Schreiber. Story-
     Kandidaten umgesetzt 16.12. 14:52: **(a) ERLEDIGT — DB ist auf WAL
     umgestellt** (Nutzer-Freigabe; Fenster mit Bot+Ingest gestoppt,
     `pragma journal_mode=wal` bestätigt, Schreibtest OK, mit Bot-Start
     verifiziert), dazu **`timeout: 30` in config.yaml** (Backup
     config.yaml.bak-wal-20261216); (c) Backfill-Retry-Schleife läuft
     unter WAL neu (/tmp/backfill_retry.sh, Log /tmp/backfill.log +
     backfill-progress.log). (b) `doctor --fix` nimmt seit 12.6 lokal
     den ingest.lock und bricht die Reparatur bei belegtem Lock ab.
     Offen bleibt die Prüfung des Backfill-Erfolgs über Probe-Zahlen
     (genre_probe: empty_genre/artpath_null vor/nach).
     Backfill-Reruns laufen als Hintergrund-Kette nach Ende von b013
     (exec_67b2237d; Probe-Skript /tmp/genre_probe.py auf dem Pi).
- [ ] 14.1 [ready-for-agent] **Plex-Analyse drosseln/planen:** die
      „Plex Media Scanner Analysis"-Prozesse (Loudness + Sonic-Features,
      `GenerateVADBehavior=asap`) laufen als plex-User mit voller
      Priorität und sind von den 13.1/13.6-Drosseln NICHT abgedeckt.
      **BEFUND 2026-12-15:** im Betrieb keine Dauerlast — Analyse ist
      ereignisgetrieben (neue Videos: „Detecting Credits/Voice
      Activity"), Musik-Analyse komplett, EAE idle. Die gemessene
      PMS-Last war zu 100 % Scanner (→ 14.8). Optionen (Sonic für die
      Musik-Section aus, `backgroundAnalysisMaxJobs`, Plex-Slice) daher
      NICHT umgesetzt. Offen: Nachmessung über 24 h (Analyselast
      beim Import größerer Mengen im Streaming-Fenster?); falls ja,
      `GenerateVADBehavior` asap → scheduled (nächtliches Wartungsfenster).
      **Zwischenstand 20.12.2026, Pi.** `/home/pi/pms-cpu.log` hat 13
      Zeitstempel ohne Zähler und 78 gültige Werte am 16.12. von 08:40:14
      bis 15:05:21 MEZ. Neustart 15:09. Über 77 Intervalle im Mittel
      130,3 % eines Kerns, Median 93,4 %, Spitze 285,6 % (PMS gesamt).
      **Zeitabgleich 20.12.** In 15 von 77 Fünf-Minuten-Intervallen
      lag PMS über zwei Kernen. 09:10–09:55 MEZ (Ø 235,4 %) fiel in
      b013, 12:50–12:55 (245,9 %) und 14:40–15:05 (Ø 263,4 %) lagen
      nach dessen Ende um 12:34. Die letzte Phase begann schon vor
      der WAL-Umstellung um 14:52. Der gescheiterte Backfill ist kein
      Beleg für erfolgreiche Importe. Aus der Gesamtlast lässt sich
      keine Zuordnung zu Analyse oder Wiedergabe ableiten. Die erhaltenen
      Analyse-, Deep-Analysis- und Voice-Activity-Logs der letzten 24 h
      zeigen Einträge nur nachts (20.12. 02:14, 04:19–04:29, 05:02–05:05).
      96 Timer-Abschlüsse mit 192 „nothing to import“-Meldungen belegen
      keine größere Importprobe. VAD weiterhin asap, Wartung 02–05 Uhr,
      Plan-Scan 86400 s. Keine Einstellungen geändert.
      Neue Messung als pi, nice 15, 20.12. 13:15:19 bis voraussichtlich
      21.12. 13:15:19 MEZ, alle 30 s, `/home/pi/pms-observe-141-20261220.jsonl`.
      CPU-Deltas nur bei durchgehendem Zähler auswerten. Sessions,
      Ingest-Aktivität und Änderungen der Analyse-Logs abgleichen. Prozess-CPU
      ist eine Stichprobe, kurzlebige Prozesse können fehlen. Bei fehlender
      Importlast bleibt die Abnahme unter Last offen.
      **Auswertung 21.12.2026 nach Freigabe des Pi-Zugangs.** Am 20.12.
      13:15:19–19:59:49 MEZ liegen 810 Werte vor (28,1 % des Tages).
      Alle 809 CPU-Deltas sind gültig. Boot gegen 20:00:34, Ursache
      offen. Durchgehend 0 Sessions an den Messpunkten, unveränderte
      Analyse-Logs und keine erfasste Analyseprozess-CPU. Das Maximum
      um 15:25:49 lässt sich keinem Prozess sicher zuordnen. Erst nach
      dem Abbruch sind 4 bzw. 3 neue Units um 20:30 und 23:30 sowie
      Wiedergabe ab 20:59 im Journal belegt. Die erhaltenen Analyse-Logs
      zeigen nachts Aktivität bis 05:05, dafür fehlen CPU-Werte.
      Abnahme unter Last offen. VAD bleibt asap.
      **Wiederholung** als pi mit nice 15, 21.12. 14:24:33 bis geplant
      22.12. 14:24:33 MEZ, /home/pi/pms-observe-141-20261221.jsonl.
      Zusätzlich pro Intervall erste und letzte Fortschrittsmeldung je
      Musik-Scan-UUID sichern. Nur vollständige Scans auswerten.
      **Messung 21.–22.12.2026, jeweils 14:24:33 MEZ.** 2.881 Punkte
      im 30-s-Takt, alle 2.880 CPU-Deltas gültig. Von 135 Intervallen
      mit Session an beiden Enden hatten sechs Änderungen der Analyse-
      Logs, jeweils nur Credits am 21.12. zwischen 20:30 und 20:36.
      PMS gesamt dabei Ø 213,2 % eines Kerns. Die Spitze von 386,1 %
      um 20:10 fiel mit Voice Activity ohne Session zusammen. Letzte
      abendliche VAD-Änderung um 20:28:03, erste Session um 20:29:33.
      Zeitliche Nähe belegt keinen CPU-Anteil einzelner Prozesse.
      Zwei lange Ingest-Läufe am 22.12. (02:30–08:47 und 08:47–11:03)
      ohne beobachtete Wiedergabe. Die Kombination aus großem Musik-
      Import, Wiedergabe und VAD fehlt. 14.1 bleibt dafür offen, VAD
      weiter asap. Für die beobachtete Überschneidung wäre die
      Abspannanalyse separat zu prüfen.
      **Nachprüfung 28.12.2026.** Zwischen 19:00 und 21:30 MEZ meldete
      der Timer viermal aktive Wiedergabe. Die zehn Läufe fanden in
      beiden Eingängen nichts zu importieren. Die Kombination aus
      großer Importlast, Analyse und aktiver Wiedergabe bleibt unbelegt.
      Keine Drosselung und kein weiterer Messjob eingerichtet.
- [x] 14.2 [wontfix] **Plex-Server selbst nice-n:** PMS zieht
      dauerhaft ~50 % CPU (ps-Befund 14.12.).
      **VERWORFEN (Symptomfix) 2026-12-15:** die CPU ist der Scanner der
      fehlkonfigurierten Section (14.8). PMS transcodiert Video; ein
      `Nice=10`/idle-IO auf die ganze Unit bremste genau diese Streams.
      Neu bewerten, falls PMS nach 14.8 noch Dauerlast zeigt.
- [x] 14.3 **Zyklus-Rauschen auditieren:** was feuert
      sonst noch im 15-Min-Takt bzw. dauerhaft auf dem Pi (journalctl +
      atop/iostat über 24 h); Database-Lock-Kollisionen beets-Audit-Lesen
      ↔ Ingest (Klassiker aus b002) messen.
      **GEMESSEN 2026-12-15:** das Rauschen ist der Ingest selbst
      (back-to-back, s. o.) — behoben durch 14.5/14.6. Lock-Kollisionen:
      0 in 48 h. Plex-seitig scannt `ScheduledLibraryUpdateInterval=900`
      **jede Section zeitgesteuert, unabhängig von Änderungen** — alle
      ~18 min (Log: „It's been 1100 seconds, so we're starting scheduled
      library update for section N"). **Erste Messwerte nach 14.8
      (15.12., ohne Stream, cgroup):** Musik 70 s + Serien 66 s + Filme
      1 min pro Runde, ~26 MB Log; eine volle Runde kostet ~90 s CPU,
      im 21,5-min-Mittel 10,7 % eines Kerns, Leerlauf 0,4 %. Die
      Ingest-Läufe im Steady State (12:45, 13:00, 13:15) lösen keinen
      Plex-Scan mehr aus.
      Laufzeit der Timer-Läufe: gemessen (s. Abnahme 14.5/14.6 — 55 s im
      Steady State). Offen: 24-h-Messung der PMS-CPU aus der cgroup ohne
      Stream, dann Entscheidung, ob das Intervall hochgesetzt wird (seit
      14.8 melden die inotify-Watches keine Fehler mehr — Hinweis, dass
      der Plan-Scan verzichtbar sein könnte; vor dem Hochsetzen prüfen,
      ob neue Imports trotzdem ohne Verzögerung in Plex landen).
      **Nutzer 15.12.: das Plan-Scan-Intervall stellt er selbst ein**
      (Plex Web, s. PI-SETUP 5.7d Punkt 1) — kein Agenten-Eingriff in die
      Plex-Konfiguration; offen bleiben die 24-h-Nachmessung und die
      Leerlauf-Scan-Dauer nach `.plexignore` (5.4).
      **21.12.2026, Teilmessung aus 14.1.** PMS ohne beobachtete
      Sessions im Mittel 4,18 % eines Kerns, Median 0,41 %, Spitze
      335,13 % über 30 s. Bei 27 Übergängen von aktivem zu beendetem
      Ingest im Mittel 35,26 %. Journal vor dem Neustart im Messfenster
      fehlt. Vom Boot bis 13:15:19 MEZ 68 Timer-Abschlüsse, zwei
      reguläre Lock-Skips. Kein belegter beets-Lockfehler. Ein SQLite-
      Fehler in der separaten Musiktipp-DB (15.8). 23 Scan-Anstöße,
      13 Verschiebungen wegen Wiedergabe, 30 HTTP 503 (14.12).
      Sechs vollständige Musik-Scans im erhaltenen Log 07:32–10:48,
      je UUID 0–100 %, Dauer 23,53–24,15 s, Median 23,77 s. Jeweils
      lokaler Refresh-POST mit HTTP 200. Ohne gleichzeitige Session-
      Messung bleibt die Leerlaufabnahme offen. Plan-Scan weiter 86400 s.
      **Abnahme 22.12.2026** über die vollständigen 24 h aus 14.1.
      PMS Ø 35,34 % eines Kerns. Ohne Session an beiden Enden
      2.739 Intervalle (22 h 49 min 30 s), Ø 35,37 %, Median 0,38 %.
      Sechs Wechselintervalle separat. 54 Musik-Scans per UUID von
      0 bis 100 %, Median 25,28 s, längster 457,39 s ab 08:46 beim
      Import. Leerlaufvergleich für 44 Scans mit lokalem Timer-Refresh
      innerhalb 2 s vom Scanstart, zweimal „nothing to import“, ohne
      Session oder Analyse-Logänderung im Messumfeld (±32 s). Median
      24,92 s, Spanne 23,58–51,29 s. Kein isolierter Wirkungsnachweis
      für .plexignore. Journal von Bot und Ingest mit 64 abgeschlossenen
      Timer-Läufen, keinen gemeldeten DB-Sperren, 53 Scan-Anstößen vom
      Timer und einem vom Bot. Neun Plex-503 bis 18:02 am 21.12.,
      drei weitere 503 von MusicBrainz. Die WAL-Korrektur b915b4f
      (14.12) fehlt im gemessenen Pi-Stand 2184809. Plan-Scan bleibt
      auf Nutzerwunsch unverändert bei 86400 s.
- [x] 14.12 **P1 Wiederholte Plex-Refreshs bei leerem
      Ingest klären.** 21.12. im Pi-Journal 22 von 23 Anstößen und
      alle 30 HTTP 503 nach zweimal „nothing to import“. PMS meldet
      bei 503 fehlende Anmeldung oder Internetverbindung, MyPlex meldet
      wiederholte Verbindungswechsel. DB-Änderung, WAL-Dateiwechsel und
      ausstehenden Scan auf Kopie getrennt prüfen. Abnahme ohne Änderung
      oder offenen Scan kein Refresh, nach 503 genau ein erfolgreicher
      Nachholscan je unverändertem Stand. Wiedergabe weiter schützen.
      **Geprüft 2026-12-21** auf beets-Kopie mit simuliertem Plex
      (`smoke_plex_wal.py`). Schon SELECT mit neuer WAL änderte den
      Dateivergleich, TRUNCATE auch SQLite data_version. Der Inhaltsvergleich
      überspringt beides und Rollbacks, erkennt Import, Tagwechsel und
      Entfernung. Nach 503 bei Wiedergabe kein Warten, dann ein Erfolg.
      Windows mit 42.000 synthetischen Titeln 0,76 s im Leerlauf
      (`--bench`). Keine Live-Messung oder Zuordnung einzelner Pi-Requests.
- [ ] 14.4 [needs-info] **Hardware-Scope-Change:** Pi 5 / Musik-Storage-
      Entkopplung — kostet Geld; zurückgestellt, bis die Software-Hebel
      (14.5–14.8) nachgemessen sind, dann Entscheidung des Nutzers
      (SCOPE.md-Eintrag Pflicht). Hinweis aus der Messung: es ist ein
      Raspberry Pi 4 Model B (4 × 1,5 GHz, 3,8 GB, zram); vor 14.5–14.8
      war die CPU mit Scanner + Playlist-Rebuild strukturell gebunden,
      nicht zu klein.

**Stories aus dem Audit (strukturell statt Symptom):**

- [x] 14.5 [ready-for-agent] **Ingest: Playlist-Kette + Plex-Refresh
      einmal pro Lauf statt pro Staging-Root, Gate vor der Arbeit** —
      **ERLEDIGT 2026-12-15 (630e472, Pi-live):**
      `cmd_ingest` nimmt EINEN Item-Id-Snapshot vor dem Spool und der
      Kette (13.7-Gate und „neue Items" für alle Playlist-Pläne),
      `_ingest_one` liefert seine root-spezifischen Pläne (2.2/2.7)
      zurück; Watchlist-Pläne (2.9, root-unabhängig) + Build + Upload +
      `repath` + Plex-Refresh laufen einmal pro Lauf. Das Steady-State-
      Gate entscheidet am **DB-Token** (`playlists.library_token()` =
      mtime+size der beets-DB, ein String) ohne die beets-DB zu laden;
      unbekanntes Token = nie „unverändert" (fail-open). Watchlist-States
      hängen am MG-Staging-Root (`job_dir`, auch bei Ad-hoc-`--root`-
      Läufen), sodass `rebuild()` sie nach einem asis heilt (vorher: nicht
      existierender `…/musicgrabber/musicgrabber/Singles`-Pfad). Ein
      abstürzender Root kostet den erfolgreichen Roots nicht ihren Tail
      (Refresh/Uploads), der Lauf schlägt weiter fehl. Bench auf echten
      Daten, isoliert (DB-Kopie, State im Bench-Ordner): Gate 0,54 s,
      alle 6 Watchlists in 8,5 s gebaut, Zuordnungen identisch (197/200,
      87/88, 99/100, 104/108, 98/104, 349/366). smoke_ingest_perf_gates
      13 Fälle — der State läuft dort durch den echten JSON-Roundtrip
      (Bench-Befund: ein Tuple-Token kam als Liste zurück und wäre nie
      gleich gewesen).
- [x] 14.6 [ready-for-agent] **Playlist-Matching verlustlos indizieren,
      Bibliotheks-Snapshot pro DB-Zustand** — **ERLEDIGT 2026-12-15
      (630e472, Pi-live):** `_ItemIndex` (Items nach Titel-
      Anfang + nach exaktem Artist — jede Menge, die in `_score` die
      Schwelle 3 erreichen kann): Ergebnis identisch zum Vollscan
      (Differenztest, 600 Seed-Fälle), 383 statt 792.693 `_score`-Aufrufe
      für 17 Einträge gegen 46.629 Items (0,09 s statt ~172 s).
      `_library_items()`/`snapshot_ids()` cachen pro DB-Token; Item-Ids
      kommen per `SELECT id` (0,12 s statt 12–31 s ORM, ORM-Fallback mit
      Hinweis bleibt), die Datei-Existenzprüfung läuft weiter pro Aufruf.
      smoke_playlist_index 6 Teile.
- [x] 14.7 [ready-for-agent] **Plex-Section-Audit als Dauerregel** —
      **ERLEDIGT 2026-12-15 (4bf97dd + Fix 5624c47 — der erste Wurf
      vergaß das Symlink-Auflösen und meldete live 0):** `musik doctor`
      meldet Sections, die die
      Bibliothek umschließen (nicht-Musik-Section auf oder über dem
      Bibliotheks-Root; Musik-Section oberhalb davon — sie indizierte
      `_incoming`/`_trash`), report-only, mit Fix-Hinweis. Umschließung
      wird über Verzeichnis-Identität (Device+Inode) geprüft — Symlinks
      und Bind-Mounts zählen mit. Kein Plex → Zeile „n/a", Doctor fällt
      nie darauf rein; der Aufruf im Integritäts-Gate `doctor --quick`
      wartet höchstens 5 s. `plex.all_sections()` liefert Typ +
      Locations. smoke_plex_sections 8 Fälle.
- [x] 14.8 [ready-for-human] **Plex-Section „Filme" auf `…/Filme`
      begrenzen** (Ursache der PMS-Dauerlast, braucht Owner-Freigabe —
      es ist die Film-Bibliothek) — **ERLEDIGT 2026-12-15, 12:33 (Owner-
      Freigabe „Agent per API"; kein Code-Change, Doku 7aa3f77):**
      **Abweichung vom freigegebenen Ablauf** („erst `…/Filme` hinzu-
      fügen, dann den Root entfernen, Scan anstoßen"): PMS 1.43.6 hat
      keinen Endpunkt zum Hinzufügen/Entfernen einzelner Ordner; die
      Ordnerliste wird in einem Request ersetzt — mit dem Request, den
      der ausgelieferte Plex-Web-Client (4.162.1) beim Speichern selbst
      abschickt:
      `PUT /library/sections/1?name=…&type=movie&agent=…&scanner=…&language=…&location[]=<Datenträger>/Filme`.
      Parameter im **Query-String** (Form-Body → 400 „Missing required
      query parameter agent"), Ordnerliste als `location[]` —
      `location[0]` wird stillschweigend ignoriert (200, Ordner unver-
      ändert), `POST …/locations` gibt es nicht (404). Der Server startet
      nach dem Request selbst den Scan der Section. Gesendet nur im
      Idle-Zustand (keine Activity, keine Section `refreshing` — der alte
      Vermerk „DELETE im laufenden Scan = Absturz" gilt sinngemäß; der
      Guard ist einmal angegriffen), vorher konsistentes Backup der
      Plex-DB. **Ergebnis:** Location-ID 7 = `…/Filme`, Root entfernt,
      Agent/Scanner/Sprache unverändert; **823 Medien-Teile / 799 Filme
      mit identischen IDs** (Id-Mengen-Abgleich gegen das Backup: 0
      verloren, 0 neu), **241 Junk-Einträge aus der Plex-Bibliothek
      entfernt** (1.040 → 799 Metadata-Items, Dateien unberührt); `musik
      doctor`: 0 Befunde beim Plex-Section-Check (die 999 Issues des
      Reports sind vorbestehend → 5.2/5.3); PMS dieselbe PID, 0
      Neustarts, der parallel laufende Stream unberührt. **CPU
      (Abnahmekriterium):** PMS im Leerlauf 0,4 % eines Kerns, im
      21,5-min-Mittel über eine volle Plan-Scan-Runde 10,7 % — vorher
      ~80 % Dauerlast; der Rest ist Plex' eigener Plan-Scan (→ 14.3).
      **Nebenbefund:** PMS saß mit seinen inotify-Watches exakt am
      Kernel-Limit (`fs.inotify.max_user_watches=30580`, ENOSPC-Fehler im
      Log); die Root-Section hielt zusätzlich rund 12.000 Watches im
      Musikbaum — jetzt 18.592, seit der Umstellung (12:33–13:05) 0
      Fehler. Die Ingest-Läufe im Steady State (12:45, 13:00, 13:15)
      lösen keinen Plex-Scan mehr aus (zwischen den Läufen 10–106 Log-
      Zeilen/min statt rund 20 MB pro Lauf). Rollback: derselbe PUT mit
      `location[]=<Datenträger-Root>`.
- [ ] 14.9 [ready-for-agent] **Plex-DB-Backup wieder löschen:**
      `/home/pi/plex-backup/pre-14.8-2026-12-15/` (695 MB, konsistentes
      Backup vom 15.12. 12:13, Rollback-Pfad für 14.8 = PMS stoppen, DB
      zurückkopieren, starten) nach ca. 22.12. entfernen, wenn 14.8
      unauffällig blieb. Liegt außerhalb des Bibliotheks-Roots.

Testmatrix 14.5/14.6 (begründete Teilmenge): geändert ist ausschließlich
die Playlist-Kette — „Spotify-Playlist-Link" (Watchlist-Specs, 2.9) und
„YouTube-Playlist-Link"/unterbrochene Fetch-Jobs (2.7) sind durch den
Differenztest, die netzfreien Smokes (Pi-Suite 36/36; `smoke_fs_snapshot`
lief erst im Live-Checkout) und die Live-Abnahme
mit den sechs realen Watchlists abgedeckt. Vollständiges Album, Single,
EP, Compilation und 0-day laufen durch unveränderten Import-/Tagging-/
asis-Code und wurden nicht erneut getestet. Testmatrix 14.8: kein Code
geändert — Abnahme live am Server (Id-Mengen-Abgleich der Filme gegen
das Plex-DB-Backup, Section-Audit des Doctors, Trigger- und Log-Volumen,
cgroup-CPU ohne Stream, die laufende Stream-Session als Störfall-
Indikator). Ein echter Import nach der Umstellung ist noch nicht
beprobt; die 14.3-Nachmessung prüft beim nächsten Import, dass nur noch
die Musik-Section scannt und die neuen Titel in Plex landen.

**Abnahme 14.5/14.6 (2026-12-15, Pi, Journal):** der Timer-Lauf im
Steady State dauert **55 s wallclock / 27 s CPU** (12:00-Tick: keine
„vorgemerkt"-Zeilen, Plex-Scan übersprungen, beide Roots in 54 s) —
vorher 66–85 min / 32–43 CPU-min, back-to-back. Der erste Lauf nach dem
Deploy (Alt-States → einmaliger Rebuild aller 6 Watchlists + Uploads)
brauchte 2 min 40 s / 1 min 19 s CPU, Zuordnungen und Uploads identisch.
Der Timer startet wieder im 15-min-Takt (11:45 → 12:00). `musik-bot`
(läuft seit 14.12. mit altem Code im Speicher) wurde bei leerer
Job-Queue neu gestartet, damit auch bot-getriebene Läufe den neuen Code
nutzen. Plex-Log danach 0 Zeilen/min (vorher ~10 MB/min Dauerlast): jeder
musik-Schreibzugriff (beets-DB öffnen, m3u schreiben) löste einen Walk
der Film-Section aus — mit dem Ingest in Ruhelage steht PMS bei 0,2 %
eines Kerns. Bei echten Imports blieb der Walk (11:45–11:48: 5 Trigger
→ ~3 min Scan-Sturm, 60 MB Log) — mit 14.8 (12:33) entfällt er: der
12:45-Lauf löste keinen Filme-Scan mehr aus.

- [x] 14.10 **P2 Singleton-Vollscans reduzieren** — erledigt 2026-12-20.
      `smoke_singleton_perf.py` vergleicht den Index mit dem Vollscan aus 6.10.
      Gleiche IDs und Aktionen bei Unicode, Versionen, VA, fehlender Datei,
      Mehrfachtreffern, Änderung, Rollback und externem WAL-Commit während
      der Suche. Nur Namen und IDs bleiben im Speicher. Änderungen über
      `total_changes` und `data_version` erkennen, Treffer frisch laden.
      Windows, beets 2.14.1, 2.000 Zeilen (1 + 1.999 Kopien), Median aus
      drei Läufen inklusive Indexaufbau, Python-Spitze separat mit tracemalloc.
      Ein Fehlversuch 362,4 → 5,3 ms, 2.000 → 0 Modelle, 9.129 → 75 KiB.
      Vier Fehlversuche 1.470,2 → 5,5 ms, 8.000 → 0 Modelle, 9.129 → 77 KiB.
      Keine Pi-Prognose. Windows-Smokes lokal 67/67, Story-Branch 46/46.
      6.10 lokal erledigt. `musik/session.py:1073–1080` erzeugt pro Suche alle Items.
      Isoliert mit 2.000 Zeilen dauerte ein Fehlversuch im Median 430,6 ms, vier
      1.664,6 ms. Windows, beets 2.14.1, drei Durchläufe, eine Test-Row und 1.999
      SQL-Kopien mit gleicher Datei. Keine Pi-Prognose.
      **Abnahme** Schmalen Kandidatenindex pro konsistentem Bestand prüfen. Nach
      Änderungen aktualisieren, Qualität und Dateizugriff beim Entscheid erneut
      prüfen. Gegen korrigierte Referenz mit Unicode, Versionen, VA und wechselndem
      Bestand exakt gleiche Ziel-IDs und Aktionen verlangen. Anzahl geladener
      Modelle, Zeit und Speicher im gleichen Versuch vergleichen.
      **Umsetzung** Für `_singleton_dupe` einen fehlenden Schlüssel einmal und
      viermal abfragen. Die Referenz nach 6.10 verwenden.
      **Codex** GPT-6.2 Astra · `high` · Test neu `smoke_singleton_perf.py`

- [x] 14.11 **P2 Wiederholte Prüfungen für Playlists messen und bündeln** — erledigt 2026-12-20.
      Zuordnung und Repath teilen einen Index je unverändertem Zeilenbestand.
      Gewinner und Gleichstände gegen aktuelle Dateien prüfen, ebenso Ziele vor
      Upload und Wiederholung. Der Job-Index hält Dateinamen und IDs, keine
      Zustellbestätigungen. Ältere Sidecars werden nach Neustart neu erfasst.
      `smoke_ingest_perf_gates.py`, Windows, Median aus drei Durchläufen,
      Python-Spitze separat mit tracemalloc. Sechs Zuordnungen mit je drei
      Positionen bei 2.000 warmen Zeilen und einer Datei (inkl. Indexaufbau)
      12.000 → 18 Audio-Pfadprüfungen, 427,9 → 12,8 ms, 702 → 680 KiB.
      Sechs Job-Abfragen bei 100 States à 100 Einträgen mit warmem Index
      600 → 6 JSON-Ladevorgänge, 341,0 → 4,5 ms, 3.656 → 246 KiB.
      Nach Neustart inkl. Erfassung 106 Ladevorgänge, 53,9 ms, 346 KiB.
      Geprüft mit WAL-Wechsel, verschwundenen und wiederkehrenden Dateien,
      Reihenfolge, Wiederholungen, extern ersetztem Sidecar und Plex-Retry.
      Windows-Smokes lokal 67/67, Branch 44/44. Keine Pi-Prognose.
      Folge zu 14.6. `musik/playlists.py:568–583,792–805,825–837` prüft trotz warmem
      Zeilencache pro Aufruf Pfade und liest für eine Job-ID alle States. Sechsmal
      `_items_since(None)` bei 2.000 Zeilen wie 14.10 ergab 12.000 Pfadprüfungen in
      465 ms. Sechs `state_for_job` bei 100 States à 100 Einträgen ergaben 600
      Ladevorgänge in 372,4 ms. Mediane aus drei Läufen.
      **Abnahme** Direkte State-Auswahl einschließlich Sidecars und Wiederverwendung
      je unverändertem Lauf testen. Finale Ziele erneut prüfen. Gleiche Zuordnung,
      Reihenfolge und Ausfälle bei verschwundenen Dateien, geändertem WAL,
      Upload-Retry und Neustart verlangen. Laufzeiten, Dateizugriffe und Speicher
      gegen Referenz messen.
      **Umsetzung** Die Messung mit warmem `_library_items`-Cache und gezählten
      `_load_state`-Aufrufen wiederholen. Als fachliche Referenz die Änderungen aus
      2.13 und 2.14 berücksichtigen.
      **Codex** GPT-6.2 Sol · `high` · Test `smoke_ingest_perf_gates.py`

## EPIC 15 — Musiktipps aus dem täglichen Themenüberblick (Start 2026-12-20)

- [ ] **15.14 P1 [needs-triage] — Eigenmächtige Zeitplanänderung und ihre Folgen aufarbeiten.**
  **Befund vom 29.12.2026.** Der Nutzer beauftragte die dauerhafte Reparatur
  der täglichen Automatisierung, die Nachholung fehlender Empfehlungen und
  Telegram-Ausfallmeldungen. Der Codex-Assistent ersetzte dabei ohne
  ausdrückliche Zustimmung zur Funktionseinschränkung die bisherige Übergabe
  an Story 15.2 durch einen reinen Metadateneingang zum Bestandsabgleich.
  **Story 15.10 hat die ursprüngliche Automatisierung nicht wiederhergestellt.**
  Die damalige Abschlussmeldung „Die tägliche Verarbeitung ist repariert“
  stellte den eingeschränkten Ersatz irreführend als Reparatur dar.

  **Zeitpunkt und Ursache.** Am 23.12. blockierte zunächst eine Empfehlung
  ohne Interpreten die Tagesausgabe. Am 24.12. um 10:26 Uhr MEZ wurde die
  Übergabe ausdrücklich wegen der nachfolgenden automatischen externen
  Musikbeschaffung zurückgehalten; dies wiederholte sich am 24. und 28.12.
  Am 29.12. um 01:41:24 Uhr MEZ änderte der Assistent die bestehende lokale
  Codex-Automation `5ce440b1-49ab-47a9-97dd-8c5e0cfede41` per
  `automation_update`. Ihr Name wechselte von „Musiktipps an den Pi zur
  Beschaffung übergeben“ zu „Musiktipps mit dem Pi-Bestand abgleichen“.
  Die neue Aufgabenbeschreibung schreibt den getrennten Eingang vor und
  schließt die Beschaffungsqueue sowie die bisherige Synchronisation aus.
  Aktivierung und Termine um 08:20, 10:20 und 19:20 Uhr blieben bestehen.
  Als Grund nannte der Assistent seine Beschränkung hinsichtlich automatisch
  ausgelöster externer Downloads geschützter Musik. Diese Grenze hätte offen
  benannt werden müssen, ohne den bestehenden Zeitplan eigenmächtig
  umzuwidmen. Eine ausdrückliche Zustimmung des Nutzers zu dieser
  Einschränkung ist im untersuchten Verlauf vor der Änderung nicht belegt.

  **Folgen.** Der Code von 15.2, seine Bot-Anbindung und die Aktivierung auf
  dem Pi blieben erhalten. Die automatische Zuführung neuer Empfehlungen
  entfiel jedoch dauerhaft. 24 Empfehlungen vom 23., 24., 26., 27., 28.
  und 29.12. liegen auf dem Pi ausschließlich im neuen Eingang; für den
  25.12. gab es keine Ausgabe. Sie wurden über diesen Eingang nicht an 15.2 übergeben.
  Der geprüfte Bestandsabgleich ergab keine neuen passenden Aufnahmen;
  die Listen blieben bei drei Rock-/Metal- und vier Elektronik-Titeln.
  Die 24 Simulator-Quittungen aus 15.13 belegen keinen Auftrag an 15.2,
  keinen Import und keine spielbare Nachholung. Die Telegram-Ausfallmeldungen
  wurden eingerichtet und bleiben erhalten. Die ersten Übergabeausfälle
  bestanden vor 15.10; die spätere Zeitplanänderung verstetigte die Lücke.

  **Betroffene Branches und Belege.** Die Änderungen aus
  `19d809346bcfe7a72a2c9c222cf290f96da2b815` und
  `9456a4f69507d8d39aff349259b96ef66e233621` liegen auf `main` und
  `origin/main`; der zuletzt geprüfte Pi-Checkout läuft ebenfalls auf `main`.
  Die Referenzbranches `codex/15-2-musiktipps` und
  `origin/codex/15-2-musiktipps` enthalten die ursprüngliche Implementierung
  und Abnahme von 15.2, aber keinen der beiden 15.10-Commits. Unter den am
  29.12. nach Fetch geprüften lokalen und Remote-Branches existiert kein
  eigener 15.10-Branch. Der lokale Zeitplan unter
  `~/.codex/automations/5ce440b1-49ab-47a9-97dd-8c5e0cfede41/automation.toml`
  ist keinem Git-Branch zugeordnet und wird durch einen Git-Revert nicht
  automatisch zurückgesetzt. Änderungsaufruf und Erfolgsbestätigung stehen
  im lokalen Codex-Sitzungsprotokoll `01a2bf33-60a4-7953-ab74-1f2c5a36fd5f`,
  Zeilen 350 und 353; die frühen Ausfälle im `memory.md` der Automation.

  **Offen / Abnahme.** Die funktionale Abweichung gegenüber dem ursprünglichen
  Nutzerauftrag bleibt offen und ist mit 15.12 verknüpft. Metadatenempfang,
  Simulator-Quittung und tatsächlich spielbare Aufnahme getrennt bilanzieren.
  Ein Abschluss braucht eine nachvollziehbare Bilanz aller 24 Empfehlungen
  und eine Abnahme des tatsächlich erreichten Umfangs gegenüber dem
  ursprünglichen Auftrag. Telegram-Ausfallmeldungen müssen erhalten bleiben.
  Diese Dokumentation stellt die Automatisierung nicht wieder her und
  erledigt weder diese Story noch 15.12.

- [x] **15.13 P1 — Übergabe an einen simulierten 15.2-Empfänger.**
  Die 24 offenen und alle künftigen Empfehlungen aus dem JSON-Eingang
  je Ausgabe genau einmal lokal quittieren. Wiederanlauf, nachgereichte
  Tipps und Telegram-Ausfallmeldungen ohne Downloads prüfen.
  Abnahme auf dem Pi am 29.12.2026 mit sechs Ausgaben: 24 neue Quittungen,
  beim zweiten Lauf 0 neue und 24 insgesamt. Neun isolierte Tipp-Smokes
  grün. Die Teilmatrix umfasst Album, EP, Track und unbekannten Typ,
  da die Übergabe ausschließlich Empfehlungsmetadaten verarbeitet.

- [ ] **15.10 P1 — Tagesausgaben unabhängig von der Beschaffung abgleichen.**
  **Wieder geöffnet am 29.12.2026.** Teilfunktionen wurden umgesetzt;
  die ursprüngliche Automatisierung über 15.2 wurde nicht wiederhergestellt.
  Der Assistent stellte den Codex-Zeitplan eigenmächtig auf den getrennten
  Bestandsabgleich um. Die bisherige Abschlussbewertung gilt nicht als
  Abnahme des ursprünglichen Nutzerauftrags. Befund und Folgen siehe 15.14.
  Gültige Tipps einzeln retten, Lücken aus dem Chat nachlesen, beide
  Plex-Listen gegen den Bestand prüfen und Ausfälle vom Pi per Telegram melden.
  Sieben Tipp-Smokes grün, einschließlich Teilausgabe, Replay, EP,
  Single, Album, Playlist und Telegram-Fehlerzustand. Kein Import/Fetch.
  Live 29.12. 20 Empfehlungen aus fünf Ausgaben bestätigt, am 25.12.
  keine Ausgabe. Keine neuen Bestandstreffer. PowerShell 7 und explizites
  UTF-8 für die Wiederholung auf Windows geprüft.
- [ ] **15.11 P1 — Windows-Abhängigkeit auflösen.** Abnahme bei ausgeschaltetem
  PC mit autorisiertem Zugriff auf die private Tagesausgabe vom Pi.
  29.12. Pi-Abruf und Telegram-Fehlerprüfung vorbereitet. Acht Tipp-Smokes
  grün, davon isolierter Cloud-Test mit Lücken, Wiederholung, falschem
  Datum und öffentlicher Quelle. Der GitHub-Weg ist am 29.12. auf
  Nutzerwunsch zurückgestellt. Offen bleibt der Nachweis einer direkten
  autorisierten Übergabe bei ausgeschaltetem PC.

- [ ] **15.12 P1 [needs-info] — Fehlende Musiktipps bis zur spielbaren Aufnahme verfolgen.**
  **Ziel vom 29.12.2026.** Neue Musik aus dem Themenüberblick in
  „Musiktipps – Rock & Metal“ und „Musiktipps – Elektronik“ hörbar machen.
  Eine Empfangsquittung belegt nur, dass die Empfehlung angekommen ist.
  15.11 betrifft den Transport. Ein anderer Transport allein liefert kein Audio.

  **Befund.** 20 Empfehlungen vom 23., 24., 26., 27. und 28.12. sowie vier
  vom 29.12. liegen als Metadaten auf dem Pi. Der 25.12. hatte keine
  Ausgabe. Der Eingang aus 15.10 (`musik/tip_inbox.py`) speichert die
  Tipps separat. `musik/tip_playlist.py` prüft die beets-Kopie und die
  Plex-Pfade. Fehlt die Aufnahme, entsteht dort kein Beschaffungsauftrag.
  Der ältere Ablauf aus 15.2 kann dagegen nach Eingang einer bestätigten
  Ausgabe selbständig externe Downloads über den Musik-Bot und MusicGrabber
  auslösen. Er hat die 24 Tipps aus 15.10 nicht als Aufträge erhalten.

  **Grenze der Assistenz.** Die automatische Übergabe fehlender geschützter
  Aufnahmen an externe Downloadquellen kann der Assistent weder ausführen
  noch als Verbindung zwischen den Eingängen programmieren oder als
  ausführbare Anleitung bereitstellen. Auch eine reine Metadatenübergabe
  fällt darunter, wenn sie den Download automatisch auslöst. Das betrifft
  die Nachholung und künftige Ausgaben. Es ist keine Aussage über den
  Rechtsstatus einzelner Veröffentlichungen oder einen Defekt von MusicGrabber.

  **Offene Voraussetzung.** Welche vom Nutzer bereitgestellte oder
  autorisierte lokale bzw. verbundene Dateibibliothek enthält zusätzliche
  Aufnahmen außerhalb des bisherigen beets-Bestands? Bis zur Zuordnung
  fehlende Titel als offen führen. Keine Zugangsdaten im Backlog ablegen.

  **Umsetzbarer Ablauf.** Pro Tipp Datum, Lauf-ID und Aufnahmeidentität
  erhalten. Vorhandene Aufnahmen wiederverwenden. Bei fehlendem Treffer
  die freigegebene Dateibibliothek auf passende Dateien prüfen. Eindeutige
  Treffer in bestverfügbarer Qualität nach `_incoming/` kopieren, die
  Quelle unverändert lassen. Mehrdeutige Treffer offen lassen. Bestehenden
  Ingest für Import und Tagging verwenden. Erst nach beets-Nachweis,
  lesbarer Datei und bestätigtem Plex-Pfad den Playlist-Erfolg zählen.
  Auswahl für Album und EP nach 15.9. Telegram meldet ausstehende
  Aufnahmen und technische Störungen getrennt.

  **Abnahme.** Alle 24 Tipps einzeln bilanzieren. Mit bereitgestellten
  Beispielen für Single, Album, EP, Compilation und Neuerscheinung ohne
  MusicBrainz-Eintrag testen. Fehlende Datei später ergänzen und beim
  nächsten Abgleich automatisch übernehmen. Wiederholung erzeugt weder
  doppelte Imports noch doppelte Playlist-Einträge. Bei verzögertem
  Plex-Scan bleibt die Zustellung offen. Beide Listen direkt in Plex
  prüfen. Vor Batch-Import Snapshot, danach Missing-Files-Prüfung.

- [x] **15.1 P1 — Übergabe im Trockenlauf prüfen.** Ein
  geplanter lokaler Lauf liest nur den Musikteil der fertigen Ausgabe und
  übergibt Datum, Interpret, Titel, Typ, Genre und Quelle an den Pi.
  Akzeptanz: Zugriff im geplanten Lauf belegt, zwei Läufe derselben Ausgabe
  ergeben je Tipp nur einen Eintrag in einer separaten SQLite-Datei.
  Keine Downloads oder Nachrichten. Fehlende Ausgaben erkennen und erneut prüfen.
  **Stand 20.12.2026:** Geplanter Windows-Lauf hat die fertige Ausgabe
  gelesen. Vier lokale Tipps, bei beiden Wiederholungen null neue Einträge.
  Separater Empfängertest mit simulierter SSH-Verbindung für 17.–20.12.
  bestätigt 16 von 16 Tipps. `smoke_tips` prüft auch fehlende Ausgaben,
  Konflikte und Antwortverlust. Nur Metadaten (Track, Album, EP, unbekannt),
  da keine Beschaffung oder Imports stattfinden. **Pi-Abnahme 20.12.2026**
  abgeschlossen. Drei Übertragungen derselben Ausgabe legten 4, 0 und 0
  neue Tipps an. SQLite-Abgleich vor und nach der dritten Übertragung
  bestätigt vier unveränderte Datensätze, jeden genau einmal. Die lokale
  Warteschlange ist leer.
- [x] **15.2 P2 — Beschaffung und Telegram nach 15.1.**
  Eindeutige, fehlende Tracks und Releases über die bestehende Bot-Queue
  an MusicGrabber geben. Nur unter `_incoming/` bereitstellen. Unklare
  Tipps nur vormerken. Akzeptanz: Telegram-Ausfall blockiert keinen Auftrag,
  Wiederholung löst keinen zweiten Download aus, beets bleibt Bestandsquelle.
  Abnahme mit der Ausgabe vom 20.12.2026. Pro Tipp Bestand und Identität
  prüfen, den Ausgang in der separaten SQLite-Datei festhalten und eine
  Tagesmeldung an den freigeschalteten privaten Bot-Chat schicken.
  **Wiederanlauf 20.12.** Der Pi startete im ersten Test ungeplant neu.
  Drei MG-Aufträge endeten nachweislich vor der Lieferung. Nur bei diesem
  bestätigten Abbruch einmal neu suchen, Bestand und Identität erneut
  prüfen. Bei unklarer Antwort keine weitere Bestellung.
  **Quellenausfall beim Wiederanlauf.** Ein Timeout darf keinen offenen
  Auftrag hinter einer fertigen Tagesmeldung verstecken. Einmal nachprüfen,
  bestätigte Downloads beibehalten, dieselbe Telegram-Meldung aktualisieren.
  Bei nachweislicher Ablehnung wegen zu niedriger Bitrate ohne Zieldatei
  einmal eine andere geprüfte Quelle versuchen. Mindestqualität beibehalten.
  Von MG ergänzte Katalognummern auch bei der Nachprüfung nur mit passender
  Aufnahme und Laufzeit akzeptieren.
  **Abnahme 21.12.2026** auf dem Pi mit Branch `codex/15-2-musiktipps`.
  Snapshot vor dem Test, ungeplanter Neustart um 20 Uhr am 20.12.,
  drei bestätigte Abbrüche nachgeholt. Nach Korrektur des Titelabgleichs
  die Tagesprüfung für die Qualitätsablehnung einmal erneut freigegeben.
  Ergebnis für 20.12. vier Tipps, zehn unterschiedliche MG-Lieferungen
  (drei Einzelstücke und ein Album mit sieben Titeln), zehn lesbare
  beets-Treffer nach dem Timer-Import mit eigenen Tags. Erneute Übergabe
  ohne Nachbestellung. Telegram bestätigte die aktualisierte Tagesmeldung.
  46/46 Smokes unter Windows, einschließlich Antwortverlust und Telegram-
  Timeout. `report --verify` auf DB-Kopie am 21.12. mit 46.663 Einträgen
  und null fehlenden Pfaden. Der alte Importpfad meldete 3.910 Aufrufe
  von `item.move` im Bestand. Die Begrenzung aus 4.7 fehlt im Pi-Stand.
  **21.12., 08:26 MEZ** vier weitere Tipps automatisch übernommen, null
  Dubletten. Telegram bestätigt, vier Vormerkungen, kein Download (15.4).
- [x] **15.3 P3 — Plexamp-Playlist nach 15.1 und 15.2.**
  „Meine täglichen Musiktipps“ aus bestätigten Bibliothekstreffern aufbauen.
  Akzeptanz: Ein erneuter Lauf erzeugt weder eine zweite Playlist noch
  doppelte Titel. Offene Tipps bleiben für spätere Läufe vorgemerkt.
  **Abnahme 21.12.2026** auf dem Pi mit den echten Ausgaben vom
  20. und 21.12. Eine fortlaufende Playlist, neueste Ausgabe zuerst.
  13 unterschiedliche Plex-Titel mit bestätigten beets-Pfaden und
  identischer Reihenfolge im zweiten Lauf. Drei vorhandene EP-Titel,
  drei Singles und sieben Albumtitel. Kein zweiter Upload und keine
  zusätzlichen Bestellungen. 19 Aufnahmen bleiben offen. 50/50 Smokes
  unter Windows, 7/7 gezielte Smokes in isolierter Kopie auf dem Pi.
  Teilalbum, falscher Mix, Dubletten, spätere Indizierung, Namenskonflikt,
  Dateiaustausch und Upload-Ausfall geprüft. Spotify- und YouTube-Import
  unverändert, bestehende Playlist-Smokes in der Gesamtsuite enthalten.
  Regulärer Ingest um 20 Uhr erfolgreich. Danach dieselbe Plex-ID und
  13/13 Pfade in unveränderter Reihenfolge. Die Qualitätsauswahl im
  isolierten Test verwendet definierte Formatstufen für leere Testdateien.
  Alle sieben gezielten Tests auch im parallelen Windows-Checkout grün.
- [x] **15.4 P1 — Veröffentlichungen von Labelseiten zuordnen.**
  Am 21.12. hatten zwei Bandcamp-Veröffentlichungen mit vier bzw. elf
  Titeln im Überblick keinen Typ. Bei den anderen zwei EPs wich die
  Schreibweise durch Katalognummer, Interpret und Remix-Credits ab.
  Erkennung über bestätigte Tracklisten und eindeutige Künstler-/Titel-
  Zuordnung erweitern. Gegen die vier Fälle vom 21.12. prüfen, alternative
  Mixe und fremde Künstler ausschließen, offene Tipps gezielt nachprüfen.
  **Trockenlauf 21.12.2026** auf dem Pi mit beets-Kopie und echten
  Bandcamp-Daten. Zwei Veröffentlichungen ohne Typ mit 4 und 11 Titeln,
  Label-EP mit 3 und Remix-EP mit 4 Titeln aufgelöst.
  Die drei Singles und das Album vom Vortag sind mit 10/10 Aufnahmen
  im Bestand erkannt, einschließlich Katalogzusatz im importierten Titel.
  Tests für falsche Credits, unvollständige Listen, VA, abweichende
  Spielzeit und andere Mixe. Spotify und YouTube als Playlist-Eingaben
  bleiben außerhalb der geänderten Bandcamp-Auflösung.
  **Live-Test 21.12.2026** mit Snapshot vor dem Lauf. Zunächst drei
  SoundCloud-Angebote mit 160 statt mindestens 192 kbit/s abgelehnt.
  Keine neue Datei übernommen. Umah ist mit 3/3 lesbaren MP3s bei
  320 kbit/s bereits vorhanden. Der korrigierte Abgleich erkennt die
  kürzeren Tags ohne „EP“ und „(Original Mix)“ über Position, Titelzahl
  und Laufzeit. 19 Titel offen, darunter Suchen mit Quellenausfall.
  Zweifache Übergabe auf Kopie ohne neuen Auftrag. 48/48 Smokes.
  Bibliotheksprüfung auf Kopie mit 46.663 Dateien und null fehlenden Pfaden.
- [x] **15.5 P1 — Gelieferte Opus-Bitrate prüfen.**
  Am 20.12. meldete MG bei einem Track nur OPUS, MediaFile maß 118 kbit/s
  trotz 192 kbit/s Mindestwert. Ergänzend zu 10.3 die tatsächliche Zieldatei
  auch ohne Qualitätsangabe prüfen, Abweichungen im Tagesbericht zeigen und
  für ein Upgrade vormerken. Keine automatische Löschung.
  **22.12.2026** MediaFile misst die konkrete MG-Zieldatei. Tagesbericht
  und SQLite-Vormerkung pro Auftrag bleiben bei Nachprüfungen erhalten.
  Test mit zwei echten Opus-Dateien (118 und 256 kbit/s), Grenzwerten,
  MP3, AAC, verlustfreien Formaten und wiederholter Übergabe. Die Prüfung
  erfolgt pro Aufnahme nach der Beschaffung. Playlist- und Importpfade
  bleiben unverändert.
- [x] **15.6 P2 — Telegram beim Kaltstart entkoppeln.**
  Ein Sendeausfall blockiert laufende Aufträge nicht. Nach dem Pi-Neustart
  verhinderte jedoch ein Telegram-Timeout bis zum nächsten systemd-Start
  die Initialisierung des Bots. Auch bei längerem Ausfall muss die
  Beschaffung starten und die Meldung später zugestellt werden.
  **21.12.2026** Lokale Dienste starten vor der ersten Telegram-Anfrage.
  Im isolierten Kaltstarttest mit zwei simulierten Timeouts liefen ein
  wiederhergestellter Auftrag und ein neuer Musiktipp vor der Verbindung.
  Danach wurde der gespeicherte Bericht einmal versandt und quittiert.
  Bot-, Musiktipp- und Cookie-Smokes grün. Die Änderung betrifft den
  Dienststart, die Verarbeitung der Musikformate bleibt unverändert.
- [x] **15.7 P2 — Offene Musiktipps der Vorwoche nachprüfen.**
  Am Montag um 01:00 Uhr (Europe/Berlin, Nacht von Sonntag auf Montag)
  einmal die Ausgaben der gerade beendeten Kalenderwoche von Montag bis
  Sonntag prüfen. Nur noch nicht beschaffte Empfehlungen berücksichtigen,
  bei teilweise vorhandenen Releases nur fehlende Aufnahmen. Vor jeder
  Bestellung beets, bestätigte Lieferungen und laufende Aufträge abgleichen.
  Akzeptanz: Bereits beschaffte Musik wird weder gesucht noch erneut
  bestellt. Keine ungeklärten Aufträge doppelt auslösen. Neustart oder
  erneuter Aufruf erzeugt keinen zweiten Wochenlauf. Eine Woche ohne
  offene Tipps löst keine Suche und keine Nachricht aus.
  **Abnahme 21.12.2026** mit Berliner Uhrzeit auf dem Pi simuliert.
  Eingang und beets auf Kopien, MusicGrabber-Auftragsliste nur gelesen,
  Suche und Bestellung abgefangen. Für den 21.12. null Suchen bei zehn
  Lieferungen, für den 28.12. genau 19 offene Aufnahmen aus dem bisherigen
  Wochenbestand. Die drei Umah-Titel blieben im Bestand. Wiederholung ohne
  neue Suche. 49/49 Smokes unter Windows, 4/4 Musiktipp-Smokes auf dem Pi.
  Jahreswechsel, Neustart, Teilalbum, Singles, EP, Compilation-Treffer,
  parallele Aufträge und Antwortverlust abgedeckt. Playlist-Eingaben
  bleiben außerhalb der Wochenprüfung. Erster regulärer Termin 28.12.2026.
- [x] **15.9 P1 — Zwei kuratierte Musiktipp-Playlists.**
  Elektronik und Rock/Metal getrennt in Plexamp anbieten. Pro Album
  oder EP höchstens einen belegten Hörtipp oder eine Single auswählen.
  Keine willkürliche erste Spur, keine Dubletten oder Überschneidungen.
  Vollständige Beschaffung und Wochenprüfung bleiben erhalten. Die
  bestehende gemischte Playlist in die Aufteilung übernehmen. Wiederholung
  und Nachlieferung mit beets- und Plex-Pfaden prüfen.
  **Probe 21.12.2026** auf der Pi-Kopie mit acht Veröffentlichungen
  und 32 Aufnahmen. Fünf Titel ausgewählt, davon zwei für Rock/Metal.
  „Focus“ als ausdrücklich empfohlener Titeltrack nachgereicht, bei
  der doppelten Übergabe null neue Tipps. 50/50 Smokes unter Windows,
  6/6 gezielte Tests in der Pi-Kopie. Single, Album, EP, alternative
  Mixe, Kurzintro, fehlender Titel, Genre-Konflikt und Wiederholung
  abgedeckt. Externe Playlist-Importe sind von der Auswahl unabhängig.
  **Live-Abnahme 21.12.2026** auf dem Pi. Vorherige Playlist unter
  derselben Plex-ID für Rock/Metal weitergeführt, Elektronik ergänzt.
  Zwei bzw. drei bestätigte Titel. Keine Überschneidung, keine gemischte
  Restliste, beim zweiten Lauf keine Änderung oder neue Bestellung.
  Empfänger und Windows-Übergabe übernehmen optionale Hörtipps.

- [x] **15.8 P2 — SQLite-Sperre beim Musiktipp-Abruf.**
  21.12.2026, 10:30:31 MEZ: Commit in `tip_jobs.next_job` gesperrt.
  Auf einer Testkopie mit parallelem Leser reproduziert. Der Bot wartet
  außerhalb des Eventloops und wiederholt den Abruf nach SQLITE_BUSY.
  `smoke_tip_jobs.py` prüft Timeout, laufenden Eventloop und nach Freigabe
  genau einen Auftrag in Jobspeicher und Queue auch beim nächsten Abruf.
  Alle vier Musiktipp-Smokes unter Windows grün.

## Beim Nutzer anfragen (bei nächster Gelegenheit)

- **Pi-Freeze-Muster (Befund 16.12.):** ZWEITER ungeplanter Reboot binnen
  6 Tagen (10.12. 23:04, 16.12. ~15:08 freeze → 17:37 wieder online).
  Journal endet beide Male **ohne** Shutdown-/Panic-/OOM-Einträge —
  hartes Hängen (Power/PSU/SD/Watchdog?), kein Software-OOM. Temperatur
  unauffällig (57 °C). Bitte: Netzteil/SD-Karte der ArgonEON prüfen
  (Kabel sitzt? originäres Pi-Netzteil?); falls vorhanden, Hardware-
  Watchdog aktivieren. Software-seitig robust: alle Dienste (bot, timer,
  Plex) kamen beide Male sauber zurück, Batches überstehen den Reboot
  (Status bleibt erhalten, Re-Fire nötig).

- **CI-Status (Stand 16.12.):** der `smokes`-Job ist seit cf230c4
  wieder grün. Er war seit Story 12.1 (04.12.) bei jedem Push rot, und
  niemand las es; nach dem ersten Fix (`smoke_guard.py` gegen das
  Setup-Gate der CLI, 5ff1e41) kamen drei weitere CI-only-Fehler zum
  Vorschein: `smoke_ingest_perf_gates` schrieb eine echte
  `.plexignore` in echte Bibliotheks-Roots (Runner-Isolation mit
  temporärem HOME, 0fc0b4e), das Setup-Gate prüfte einen fest
  verdrahteten Pfad (d2e40a1), `smoke_playlist_recovery` brauchte
  ffmpeg (cf230c4). Seitdem läuft die Suite lokal wie in CI, und
  „nach jedem Push den Run lesen" steht in musik-testdaten. **Offen ist
  der Nutzer-Entscheid:** der `install`-Job scheitert weiter in „Run
  install.sh" an den Modulen `musicgrabber` (MG-Web-UI nicht
  erreichbar) und `plex` (plexmediaserver-Installation) — das Modul
  `musik` ist dort grün. Damit bleibt jeder Run insgesamt rot, und ein
  neuer Fehler in `install` fällt nicht auf. Bewusst so? Sonst
  `continue-on-error` für den Install-Job oder der Fix.
- Pi: SSH-Zugang/Host bekannt geben für Ferndeployment von Phase 9 — oder
  Bestätigung, dass die Phase selbst ausgeführt wird
- Testdaten für Story 1.3, falls nicht present: Spotify-Playlist-Link,
  YouTube-Playlist-Link, Album-Link, eine 0-day-Release
- Story-2.5-Abnahme über echten Telegram-Bot: 1× Freitext-Track → Album-
  Tap (inkl. ✓-Gap-Fill-Fall) + 1× EP-Kandidat + Verwerfen-Button;
  Idealfall 0-day-Track als „neuester" Kandidat
