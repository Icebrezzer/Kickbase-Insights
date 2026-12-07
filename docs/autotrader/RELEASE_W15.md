# Welle 15 – Abschlussbericht und Release-Notiz

Stand 03.12.2026 · Basis `8b35ebb` · Branch `claude/kickbase-insights-w15-y6bq0y` · **gepusht am 03.12.2026 nach Freigabe, nicht deployt** (Deployment freigabepflichtig).
Einzelheiten je Paket stehen in `WAVE15.md`.

## 1. Ergebnis in Kürze

- **Umfang:** 30 Pakete, davon 29 `done` und 1 `partial` (W15.11, datenabhängig). Jedes Paket hat einen eigenen Commit.
- **Ohne geänderte Einstellungen:**
  - Der Trader handelt wie vorher, nur in den unten genannten Fällen **strenger**. Kein Fall ist lockerer.
  - Die vier neuen Funktionsflags stehen auf `off`.
  - Keine Sicherheitsregel wurde abgeschwächt.
- **Tests:**
  - Neu sind 19 Backend-Testskripte (`check_w15_*`) und 11 Frontend-Testdateien (Frontend-Tests 6 → 35).
  - Neu ist auch das Messwerkzeug `tools/ui-audit/perf.mjs`; `regressions.mjs` wurde erweitert.
  - Alle stehen in der CI (`build.yml`). Der CI-Lauf für `4ffc0c7` ist grün ([Lauf 47060226770](https://github.com/Icebrezzer/Kickbase-Insights/actions/runs/47060226770)): backend, frontend, postgres, ui-audit und image.

## 2. Behobene Fehler

| Paket | Fehler | Schwere |
|---|---|---|
| W15.01 | CI-Lauf „cancelled“: UI-Audit hing in der Playwright-Installation bis zum Job-Limit | Infrastruktur |
| W15.02 | Ein Strategie-Entwurf aus Liga A konnte nach dem Ligawechsel in Liga B übernommen werden (gleiche Versionsnummer) | hoch |
| W15.03 | Paralleles Speichern verlor Flags/Spielerregeln; ein zweiter Tab überschrieb Neueres; vertauschte Antworten setzten das Formular zurück; ein Fehler sah wie gespeichert aus | hoch |
| W15.04 | Relisting galt als Rückzug; ein Transfer konnte einer späteren Auktion zugeordnet werden; manuell erhöhte Gebote wurden gelernt; Ablauf ab Gebots- statt Auktionsende | hoch |
| W15.05 | Manuelles Gebot in Prozess B und Trader-Aktion in Prozess A waren nicht gegenseitig gesperrt (S8); Verlust der PostgreSQL-Leader-Lease blieb unbemerkt | hoch |
| W15.06 | Persönliche Analyse-Limits (bis 100) wirkten als Handelslimits; ein vierter Spieler eines Vereins war möglich. Unbekannter Verein übersprang das Vereinslimit (fail-open) | **P0 (S1, S18)** |
| W15.07 | Abgeleitete Auktionsausgänge flossen in das autonome Lernen ein | mittel |
| W15.08 | Bei unvollständigem Transfer-Sync wurden Auktionen als „ohne Käufer“ abgeschlossen; späte Transfers korrigierten nie; nach Flag-Abschaltung blieben Ableitungen stehen | mittel |
| W15.09 | Lernstichprobe per `LIMIT 5000` ohne Sortierung (datenbankabhängig); Papier-Trades konnten doppelt zählen | mittel |
| W15.10 | Mit veraltetem Spielplan wurde weiter auf Gewinn mit Kredit geboten | hoch (S18) |
| W15.11 | Lern-Werkzeug: Look-ahead zwischen Trainings- und Testzeitraum | mittel (offline) |
| W15.16 | Fehlgeschlagene Aktualisierung zeigte alte Daten als aktuell; Sync-Status mobil nur als Farbe | mittel |
| W15.17 | Ziele unter 24 px; Reiterleisten ohne Pfeiltasten | niedrig (A11y) |
| W15.19 | Offene Gebote, die vor der Deadline enden, fehlten in den Prüfungen (Demo: −24 Mio. € bei „Budget ausgeglichen“) | hoch |
| W15.27 | Watchlist zweimal bei Kickbase abgefragt; What-if-Anfragen trotz ausgeschalteter Flags | niedrig |
| W15.28 | Kapitaleffizienz: Gewinnposition in der Startelf fehlte in der Liste | niedrig |
| W15.29 | Ein Kickbase-429 kam als „400 Error“ an; Leseseiten blieben ohne Wiederholung auf dem Fehler stehen | mittel |
| W15.30 | Rollback: Eine von W15 **neu angelegte** Datenbank konnte die Vorversion nicht mehr um Automatik-Zeilen ergänzen (`settings_revision` ohne DB-Default). Jetzt `server_default 0`, Test in `check_w15_recovery` | mittel (nur Rollback) |

## 3. Verhaltensänderungen ohne Flag (nur strenger)

- **Handelslimits (W15.06):**
  - Es gilt das Minimum aus persönlichem und hartem Limit.
  - Unbekanntes Kaderlimit: kein Kauf.
  - Neuer Reason Code `CLUB_UNKNOWN`.
- **Veralteter Spielplan (W15.10):**
  - Spielplan älter als 12 h oder nie synchronisiert: kein Gewinngebot und kein Kredit.
  - Neuer Reason Code `DATA_STALE`.
  - Aufstellungskäufe aus eigenem Geld und Verkäufe bleiben möglich.
- **Handelssperre je Nutzer und Liga (W15.05):**
  - Gilt über Prozesse hinweg.
  - Ein manuelles Gebot wartet höchstens 30 s auf eine laufende Trader-Aktion und bekommt dann HTTP 409; nichts wird gesendet.
  - Nach verlorener Leader-Lease sendet der Trader nicht.
- **Auktionsabrechnung (W15.04):**
  - Gilt für neue Gebote mit gespeicherter Listung; Altdaten wie bisher.
  - Mehrdeutig heißt `expired` mit `resolution: ambiguous`.
- **Lernen (W15.07/08/09):**
  - Autonomes Lernen nur aus bestätigten Ausgängen.
  - Ableitung „kein Käufer“ nur nach vollständigem Transfer-Sync.
  - Die Stichprobe ist deterministisch.
- **Einstellungen (W15.03):** Ein veralteter Tab bekommt 409 statt zu überschreiben. Alte Clients ohne Revision bleiben kompatibel.
- **Rate-Limit (W15.29):** HTTP 502 mit eigenem Text statt 400. Geldaktionen werden weiterhin nie wiederholt.

## 4. Neue Flags (alle Standard `off`, nur Anzeige)

| Flag | Paket | Wirkung |
|---|---|---|
| `transfer_combinations` | W15.23 | bis zu 2 Käufe mit bis zu 2 Verkäufen bewerten |
| `capital_efficiency` | W15.24 | Kapitalbindung und langsame Gewinnpositionen |
| `exit_strategies` | W15.25 | Rolle und Ausstiegsplan je Spieler |
| `strategy_health` | W15.26 | Befunde aus den Statistiken, lockert nie eine Grenze |

- Der Trader liest keine dieser Analysen; jeder zugehörige Test prüft das.
- Bei Flag `off` wird die Analyse weder angefragt (W15.27) noch angezeigt.
- Neu ohne Flag, ebenfalls nur lesend und anzeigend:
  - Datenqualität (`/api/data-quality`);
  - Cockpit (`/api/cockpit`);
  - Kaderplanung (`/api/squad-plan`), die nur lokale Prioritäten speichert;
  - Spielerbewertung;
  - Spieltagsbereitschaft;
  - Daily Action Center;
  - Navigation und Trader Control Center.

## 5. Datenbank

- **Schema-Version unverändert.** Alles ist additiv und wird beim Start von `init_db` angelegt:
  - Spalte `userautomation.settings_revision` (INTEGER, Default 0);
  - Spalte `leagueseason.transfers_synced_at` (TIMESTAMP, NULL);
  - Tabelle `transfertarget`.
- **Lock-Dateien (W15.05):**
  - Bei SQLite liegen sie neben der Datenbankdatei.
  - Mehrere Container müssen sich das Datenverzeichnis teilen. Das ist bei einer TrueNAS-App mit einem Volume der Fall.
  - Bei PostgreSQL dienen Advisory Locks als Sperre.
- **Getestet:**
  - Upgrade vom Stand vor Auto-Trader 3.0 (`check_trader_migration` gegen `ebf50d3`);
  - Basis → W15 → Rollback auf die Basis mit Schreiben (lokal geprüft);
  - frisch angelegt → Rollback (Test);
  - PostgreSQL 16 lokal: Einstellungen, Langlauf, Stichprobe, Notfall-Lease.

## 6. Performance vorher/nachher

Lokal im selben Container gemessen, Basis `8b35ebb` und W15 abwechselnd, Demo-Server gestoppt.

| Messung | Basis | W15 | Bewertung |
|---|---|---|---|
| Trader-Runde unter Portfolio-Last, Median (6 Läufe je Stand) | Ø 99 ms (91–121) | Ø 113 ms (97–126) | Streuung überlappt. Unter dem Profiler ist die Runde gleich teuer (40 Runden: 9,39 s Basis gegen 9,14 s W15); kein neuer Hotspot |
| dasselbe, p95 | Ø 257 ms | Ø 266 ms | Rauschen; der Container ist heute langsamer als bei der Baseline (W15.01: 181 ms) |
| Markt-Request, Median | 88 ms | 93 ms | +4 ms durch die Spielerbewertung (W15.20, belegt per Profil) |
| Schattenportfolio-Aufholung, realistisch, p95 (3 Läufe je Stand) | 227 / 256 / 235 ms | 230 / 240 / 275 ms | Beide Stände reißen das Ziel ≤ 250 ms in je einem Lauf, ein Container-Effekt. **CI-Risiko**, siehe 7 |
| dasselbe unter Druck, p95 | 499 ms | 512 ms | Ziel ≤ 500 ms, beide an der Grenze |
| Frontend, Experten-Reiter | 10 Requests | 7 Requests | What-if nur bei aktivem Flag |
| Frontend, Watchlist | 2 Kickbase-Aufrufe | 1 | geteilte Abfrage, 30 s |
| Frontend, versteckter Tab | 0 Requests | 0 | unverändert, gemessen |
| W15-Ansichten bei 90 Tagen, 3 Nutzern, 3 Ligen | – | max. 84 ms (SQLite), 63 ms (PG) | Budget 3 s je Aufruf |

## 7. Offene Risiken

1. **CI grün, aber nur einmal gelaufen.** [Lauf 47060226770](https://github.com/Icebrezzer/Kickbase-Insights/actions/runs/47060226770) für `4ffc0c7`: alle fünf Jobs erfolgreich, einschließlich der Benchmarks. Wegen der knappen Benchmark-Grenzen (Punkt 2) beweist ein einzelner grüner Lauf keine stabile Einhaltung.
2. **Benchmark-Grenzen:** Aufholung p95 ≤ 250/500 ms und Trader-Runde liegen auf diesem Container an der Grenze, **auch für die Basis**. Ein roter CI-Lauf dort ist zuerst als Messrauschen zu prüfen (Basis-Commit gegenmessen), nicht durch Lockern der Ziele zu beheben.
3. **Keine Validierung mit echten Daten:** keine W15-Ansicht, kein W15-Lernpfad und kein Kickbase-Verhalten bei echtem Rate-Limit wurde mit echten Daten geprüft (Regel: keine echten Transaktionen, keine realen Exporte im Repo).
4. **W15.11 `partial`:** Die reale Lernvalidierung ist datenabhängig und nicht ausgeführt.
5. **W15.08:**
   - Archivierte `ShadowDaily`-Aggregate werden nicht nachträglich korrigiert.
   - Der geänderte Sync-Pfad ist nur gegen Mocks getestet; in W15.29 ist der Saisonwechsel ergänzt.
6. **W15.06:** Kickbase liefert keine ligaspezifischen Limits. Eine Liga mit abweichendem Vereinslimit wird nur über persönliche Werte strenger, nie lockerer (MASTERPLAN §7).
7. **W15.27:** Nach einem Hintergrund-Scouting kann die Watchlist bis zu 30 s veraltet erscheinen.
8. **Versionsnummer:** Der Auftraggeber hat am 03.12.2026 **3.1.0** festgelegt (ADR-009). Sie bleibt unverändert; `core/version.py`, `pyproject.toml` und `build.yml` tragen sie bereits.
9. **Mehrere Prozesse:** Die Sperre ist mit zwei Prozessen getestet (W15.05). Ein Lasttest mit vielen gleichzeitigen Nutzern über mehrere Prozesse fehlt.
10. **Weiter offen aus früheren Wellen:** KI-28 (`paid` > Gebot), ≥ 14 Tage Schattenbetrieb vor Kalibrierung.

## 8. Nicht ausgeführte Tests

| Test | Grund |
|---|---|
| echte Kickbase-API (Rate-Limit, Ausfälle, Saisonwechsel, Zeitumstellung live) | verboten (keine Live-Transaktionen); alles über `MockTransport`/Demo |
| Auswertung realer Exporte (W15.07–W15.11, W15.20–W15.26) | kein realer Export in der Sitzung |
| Lasttest mit vielen Nutzern über mehrere Prozesse | nicht vorhanden; nur Zwei-Prozess-Tests |
| Windows-Lauf | Linux-Container |

## 9. TrueNAS-Upgrade

**Nur nach ausdrücklicher Freigabe von Push und Deployment.**

1. **Freigabe und Image:**
   - Push des Branches erzeugt `ghcr.io/icebrezzer/kickbase-insights:sha-<kurz>` und einen Branch-Tag; Schrägstriche werden dabei zu Bindestrichen.
   - Abwarten, bis alle Jobs grün sind.
   - `latest` entsteht nur bei einem Merge nach `main`.
2. **Backup:**
   - Bei SQLite den Container stoppen und `kickbase.db` aus dem Datenverzeichnis kopieren.
   - Bei PostgreSQL `pg_dump` ausführen.
3. **Vorschau-Instanz:**
   - Zuerst eine **separate** App mit einer Kopie der Datenbank auf `sha-<kurz>` starten.
   - Den Trader dort im Probelauf lassen (`RELEASE_CHECKLIST.md` §1).
4. **Start prüfen:**
   - Im Log stehen `Database ready` und kein Fehler; neue Spalten und Tabelle legt `init_db` selbst an.
   - `/api/health` meldet ok.
   - Die Datenqualität zeigt Kader, Markt und Deadline als frisch an. Steht die Deadline auf veraltet, bietet der Trader nicht auf Gewinn; das ist gewollt.
5. **Fachlich prüfen:**
   - Trader-Schalter und Live-Modus je Liga sind unverändert.
   - Die vier neuen Flags stehen auf `off`.
   - Das Cockpit zeigt jede Liga mit ihrem Modus.
   - Eine Runde abwarten: keine unerwarteten Aktionen, Debug-Protokoll vollständig.
6. **Produktivinstanz:** auf denselben `sha-`Tag pinnen, nicht `latest`.
7. **Rollback:**
   - Den vorherigen `sha-`Tag eintragen. Ein Backup-Restore ist nicht nötig, weil die Schema-Version unverändert bleibt.
   - Die neuen Spalten und die Tabelle bleiben liegen und werden ignoriert.
   - Transferziel-Prioritäten (W15.21) sind dann unsichtbar und kehren mit dem nächsten Upgrade zurück.
   - Nach erneutem Upgrade ist `transfers_synced_at` womöglich älter. Die Ableitung „kein Käufer“ wartet dann bis zum nächsten vollständigen Sync; das ist strenger, nicht lockerer.
8. **Notfall:** Server-Schalter `KBI_AUTOMATION__TRADER=false` oder Liga-Schalter „Autotrader“ aus.

## 10. Validierung mit echten Daten (nach dem Deployment, ohne Code)

1. **Nach dem ersten Sync:**
   - Datenqualität: Alle sechs Bereiche haben Zeitstempel.
   - Transferverlauf nicht `incomplete`. Ein `incomplete` deutet auf einen Ausfall beim Transfer-Sync hin; im Log nachsehen.
2. **Spieltagsbereitschaft und Daily Action Center** mit der Kickbase-App vergleichen: Kontostand, offene Gebote vor der Deadline, Elf.
3. **Cockpit:** Modus und offene Gebote je Liga stimmen mit der Automatik-Seite der Liga überein.
4. **What-if, nur Vorschau-Instanz:** `capital_efficiency`, `exit_strategies` und `strategy_health` auf `shadow` stellen, nicht auf `dry_run` oder `live`; die Ansichten haben ohnehin keinen Handelspfad.
   - Ausstiegsplan: Stop- und Trailing-Werte gegen die Liga-Optionen prüfen.
   - Kapital: Summen gegen den Teamwert.
5. **Nach ≥ 2 Spieltagen:**
   - Export ziehen und **außerhalb des Repos** ablegen.
   - `python -I tools/autotrader/analyze_export.py export.json` und `python -I tools/autotrader/learning_data.py export.json` ausführen. Die Evidenzklassen sind im Export, die Walk-forward-Validierung von W15.11 läuft damit.
   - Ergebnis in `WAVE15.md` W15.11 eintragen. Erst danach wird über Lernparameter entschieden.
6. **Abweichungen** werden mit Paket-ID in `KNOWN_ISSUES.md` eingetragen, nicht im Code „korrigiert“, bevor ein Paket existiert.
