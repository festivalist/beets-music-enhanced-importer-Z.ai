---
name: musik-dev-prinzipien
description: "Kernprinzipien für alle Entwicklungsarbeit am musik-Projekt (MusicBrainz-automated). Nutze dieses Skill bei JEDEM Feature, Fix, Refactoring oder Konfig-Change in diesem Repo — auch wenn der Nutzer nur \"mach das mal\" sagt. Kern: konsistente Musik-Datenbank zuerst, Anwender automatisiert entlasten, Regeln global statt für Einzelfälle."
---

# musik — Entwicklungsprinzipien

## Nordstern — Zielcheck vor jeder Aktion

Projektziel (in AGENTS.md verankert, beschlossen 2026-10-08): effizient und mit
möglichst wenig Nutzerinteraktion qualitativ hochwertige Musik beschaffen
(bevorzugt lossless, sonst bestverfügbare lossy Qualität), konsistent nach
config.yaml organisieren und über Plexamp bereitstellen.

Vor jeder geplanten Änderung prüfen: **Dient sie direkt diesem Ziel — oder
behebt sie nur ein Symptom?** Symptom-Fixes nur, wenn sie den Weg freimachen;
strukturelle Lösungen vorziehen und als datierten Scope-Change in SCOPE.md
dokumentieren. Beschaffungs-Engines schreiben nur ins Staging; beets bleibt die
einzige schreibende Instanz der Bibliothek.

## Rangfolge: konsistente Datenbank zuerst

Ziel des Projekts ist eine korrekt getaggte, konsistent abgelegte Bibliothek
(Pfade, Naming, Metadaten exakt nach `config.yaml`). Jede Entscheidung wird an
zwei Fragen gemessen:

1. Trägt das zur Konsistenz der Datenbank bei?
2. Wie viel Arbeit nimmt es dem Anwender?

**Anwender entlasten heißt: Automatik vor Interaktion.** Interaktives Review
(`import-here.bat`, beets-Review) ist die Ausnahme, nicht der Standard. Kleine
Abweichungen (Jahr ±1, Remaster/Release-Varianten, falsche Quelle-Tags) werden
automatisch akzeptiert statt in die Review-Queue zu stellen; widersprechen
ALLE Top-Kandidaten der erwarteten Identität, wird as-is importiert. Neue
Features müssen diesen Kurs halten — niemals zusätzliche manuelle
Entscheidungspunkte einführen, ohne dass der Nutzer es ausdrücklich verlangt.

## Global statt Einzelfall

Das System ist ein Katalogisierungswerkzeug für ~1000+ Alben, kein Editor für
einzelne Fälle. Explizit NICHT auf Einzelfallentscheidungen optimieren:

- Keine Heuristik, die nur den gerade betrachteten Album-/Track-Fall trifft
  (hardgecodete Titel, MB-IDs, Pfade, Sonderregeln für einen Artist).
- Eine Beobachtung aus einem Einzelfall wird verallgemeinert: als allgemeine
  Regel (z. B. Distanz-Penalty, Format-Erkennung, Ordner-Signale wie .nfo
  auswerten), die für die ganze Bibliothek gilt — oder sie wird verworfen.
- Vor dem Umsetzen prüfen: "Was macht dieser Fix bei 1000 anderen Alben?"
  Ist er dort wirkungslos, falsch oder unangebracht → andere Regel suchen.
- Lässt sich ein Sonderfall nicht verallgemeinern, gehört er als dokumentierte
  Fallklasse in README.md ("How decisions are made" / "Mixed batches"), nicht
  als Code-Zweig für einen konkreten Release.

## Lösch- und Snapshot-Grenzen (Vorfall 7.7, 2026-12-03)

Im Bibliotheks-Root (`/mnt/music`) ist direktes Löschen (`rm -rf`, `rmtree`,
`unlink`) durch Agents außerhalb `_incoming/` und `_trash/` VERBOTEN. Vor
jedem Entfernen: `musik guard <pfad>` (Exit 1 = VETO) bzw. `musik cleanup`
oder Quarantäne-Move. Das Leeren der Quarantäne selbst läuft nur über
`musik trash --empty --snapshot <Name>` (Ingest-Lock, beets-DB-Check gegen
`_trash`, `manifest.csv` bleibt) — nie per Hand mit `rm -rf`, auch nicht
innerhalb von `_trash`. Vor Massen-Eingriffen: `sudo musik-fs-snapshot
pre-import`. Nach jedem Batch: Integritäts-Check (`doctor --quick` /
`report --verify`), bei der ersten toten Row sofort stoppen. Details:
PI-SETUP.md „Datenverlust-Wiederherstellung & Batch-Sicherheitsregeln".

## Pi-Deploy: gezogener Code und laufender Bot (2026-12-16)

Der Bot (`musik-bot`) importiert viele Module erst bei Gebrauch. Nach
jedem Pull auf dem Pi, der `musik/*.py` ändert, den Bot neu starten,
sobald kein Job läuft (`/api/status`: `running: 0`) — nicht aufschieben,
auch nicht weil Jobs queued sind (sie überleben den Neustart, ein
laufender Job nicht). Sonst lädt der alte Prozess beim nächsten Job die
neuen Module in den alten Stand: 16.12. starb Batch b012 an
`ImportError: cannot import name 'ensure_plexignore'` nach vier Pulls
ohne Neustart. Rückfallebene seit Story 5.9 (2026-12-16, umgesetzt):
der Bot vergleicht vor jedem Job einen Code-Fingerprint gegen den
Stand bei Prozessstart und startet bei Abweichung geordnet neu
(Exit 75 → systemd-Restart, Job bleibt queued und wird wieder
eingereiht) — der manuelle Restart bleibt erste Wahl, weil er sofort
greift statt erst beim nächsten Job. Vor jedem Commit `git fetch`
(parallele Sessions teilen den Checkout); laufende Batches und
Skripte anderer Sitzungen nicht anfassen.

## Scope

Der gültige Scope steht in SCOPE.md. Erweiterungen werden — wie 2026-09-17,
2026-09-19, 2026-09-21 — als datierter Scope-Change dort eingetragen, nicht
still in Code und Doku eingeschmuggelt.
