# Welle 15 – Manager Intelligence & UX (Arbeitsliste)

Basis `8b35ebb` (Branch `codex/autotrader-3-audit-w14`) · Arbeitsbranch `claude/kickbase-insights-w15-y6bq0y` (Vorgabe der Sitzung statt `codex/manager-intelligence-w15`) · kein Push ohne Freigabe.

Status: `done` · `partial` (Teil umgesetzt, Rest offen) · `open` · `blocked` (Ursache in Spalte Blocker).

| ID | Prio | Status | Abh. | Commit | Tests | Blocker / Notiz |
|---|---|---|---|---|---|---|
| W15.01 Baseline/Release | P0 | done | – | s. Git-Log | Backend 40/40, Shadow 19, Migration, Frontend 6, PG lokal 34 | Abbruch = UI-Audit-Timeout (s. u.) |
| W15.02 Liga-State | P0 | done | 01 |  | scope.test (2), tsc, Build | Seite wird je Nutzer+Liga neu aufgebaut; Prüfung/Simulation tragen ihren Scope |
| W15.03 Speicher-Races | P0 | done | 02 |  | check_w15_settings 12 (SQLite) + 12 (PG), saveQueue.test (2), Smoke, Migration | Revision je Nutzer/Liga + serielle Speicherwarteschlange; 409 bei Konflikt |
| W15.04 Auktionsidentität | P1 | done | 01 |  | check_w15_auctions 9, Trader/Safety/Resolver/Audit/Smoke | Gebot speichert Verkäufer, Listungszeit, Ende; Altdaten unverändert |
| W15.05 Notfallmatrix | P0 | done | 04 |  | check_w15_emergency 12 (+PG-Lease), Audit, Smoke, Leader, Locks, Safety; Benchmark p95 166 ms | Handelssperre je Nutzer/Liga prozessübergreifend; PG-Lease-Verlust erkannt |
| W15.06 Limits | P1 | done | 01 |  | check_w15_limits 12, Finance/Stress/Rotation/W14-Finance (Fixture), Safety, Smoke | Risk Engine nur min(persönlich, hart); CLUB_UNKNOWN neu |
| W15.07 Evidenzmodell | P1 | done | 04 |  | check_w15_evidence 11, evidence.test, Shadow-Unittests, Pipeline, Smoke, learning_data-Tool | 4 Klassen in API, Export, UI; autonom nur bestätigt |
| W15.08 Verspätete Transfers | P1 | done | 07 |  | check_w15_late_transfers 4, Shadow-Unittests, Evidenz, Lernen, Smoke, Migration | Migration leagueseason.transfers_synced_at; ShadowDaily nicht korrigiert |
| W15.09 Lernstichprobe | P1 | done | – |  | check_w15_sample 10 (SQLite) / 11 (PG), Pipeline, W14-Learning, Adaptive | deterministisch, geschichtet nach Tag × Preisklasse × Entscheidung |
| W15.10 Datenqualität | P1 | done | – |  | check_w15_data_quality 22, Smoke, alle Backend-Suites | DATA_STALE neu (S18); /api/data-quality; UI folgt W15.16/18 |
| W15.11 Lernvalidierung | P1 | partial | 09 |  | check_learning_data 29 (13 neu) | Werkzeug fertig; reale Validierung datenabhängig, nicht ausgeführt |
| W15.12 Navigation | P2 | done | 02 | | navigation.test (4), tsc, Build, UI-Regressionen 30/0 lokal | 5 Bereiche, URLs unverändert, Live-Punkt sichtbar |
| W15.13 Trader Control Center | P2 | done | 12 | | traderTabs.test (3), Smoke, UI-Regressionen 38/0 lokal (+1 Reiter-Regression) | 5 Reiter mit URL; Steuerzentrale oben; Push bei Handel |
| W15.14 Strategie-UX | P2 | done | 13 | | strategyImpact.test (2), tsc, UI-Regressionen 38/0 | Einheit + Risikorichtung je Wert, Konflikte vor Übernahme |
| W15.15 Mobile Aufstellung | P2 | done | 12 | | UI-Regression Spielfeld 9 Größen (hoch/quer), Regressionen 38/0 | quer: 693 → 390 px hoch, keine Überlappung |
| W15.16 UI-Zustände | P2 | done | 12 | | uiState.test (3), UI-Regression Veraltet-Zustände, Regressionen 38/0 | fehlgeschlagener Refetch markiert; Ligadaten-Hinweis global |
| W15.17 Interaktion/A11y | P2 | done | 12–16 | | UI-Regressionen 38 Screens / 8 Regressionen / 0 Fehler (lokal, Chromium) | Pfeiltasten in Reitern, 24-px-Ziele, keine Einblendanimation in Live/Trader |
| W15.18 Daily Action Center | P2 | done | 10, 16 | | actions.test (4), UI-Regressionen 38/0 | priorisiert, dedupliziert, mit Grund/Stand/Link; keine Ausführung |
| W15.19 Spieltagsbereitschaft | P2 | done | 18 | | check_w15_readiness 12, Smoke, UI-Regressionen 38/0 | harte Risiken getrennt, kein Score bei hartem Risiko |
| W15.20 Spielerbewertung | P2 | done | 10 | | check_w15_player_rating 10, Smoke, alle Backend-Suites, UI-Regressionen 38/0 | analytisch; fehlende Daten benannt, nie geschätzt |
| W15.21 Transferziele/Kaderplanung | P2 | done | 20 | | check_w15_squad_plan 14, Smoke (+6), squadPlan.test (2), Migration, PG-Settings 24, UI-Regressionen 38/0 | neue Tabelle transfertarget; nur Analyse, nichts an Kickbase |
| W15.22 Multi-Liga-Cockpit | P2 | done | 02 | | check_w15_cockpit 16, Smoke, cockpit.test (2), UI-Regressionen 38/0 | nur Lesen; Modus je Liga, Server-Kill-Switch gewinnt; inaktive markiert |
| W15.23 Transferkombinationen | P2 | done | 07 | | check_w15_combinations 14, Smoke (+3), whatIf.test (2), alle Backend-Suites, Migration, UI-Regressionen 38/0 | Flag `transfer_combinations` (off); nur Anzeige, Trader liest es nie |
| W15.24 Kapitaleffizienz | P2 | done | 07 | | check_w15_capital 13, Smoke (+3), whatIf.test (3), alle Backend-Suites, UI-Regressionen 38/0 | Flag `capital_efficiency` (off); nur Anzeige |
| W15.25 Rollen/Ausstiege | P2 | done | 07 | | check_w15_exits 14, Smoke (+3), alle Backend-Suites inkl. Trader/Safety/Audit, Migration, UI-Regressionen 38/0 | Flag `exit_strategies` (off); Schwellen = `exit_reason` |
| W15.26 Strategie-Gesundheit | P2 | done | 07 | | check_w15_health 14, Smoke (+3), UI-Regressionen 38/0 | Flag `strategy_health` (off); nur Befunde, lockert nie eine Grenze |
| W15.27 API-/Frontend-Performance | P1 | done | – | | check_w15_perf 8, whatIf.test (4), Smoke, alle Backend-Suites, UI-Regressionen 38/0, perf.mjs vorher/nachher | versteckter Tab pollt nicht (gemessen); Experten 10 → 7 Requests; Watchlist 2 → 1 Kickbase-Aufruf |
| W15.28 DB-/Langzeittests | P1 | done | 22–27 | | check_w15_longrun 76 (SQLite) + 76 (PG 16 lokal), check_w15_capital 14, alle Backend-Suites, Migration | Fehler in W15.24 gefunden und behoben (Gewinnposition in der Elf fehlte) |
| W15.29 Fehler-/Recovery-Tests | P1 | done | – | | check_w15_recovery 32, alle Backend-Suites | Fehler gefunden und behoben: Kickbase-429 kam als „400 Error“ an |
| W15.30 Abschluss | P1 | done | alle | | Abschlusslauf s. `RELEASE_W15.md` §8; check_w15_recovery 33 | Rollback-Fehler gefunden und behoben (`settings_revision` ohne DB-Default); Bericht `RELEASE_W15.md` |

## W15.01 – Baseline und Release-Verifikation

- **Commit:** `8b35ebb00a381411b945228f707f3291a83a5fc6` liegt auf `codex/autotrader-3-audit-w14`, nicht auf `main`.
- **Image:** Run 46757177742, Job `image` grün:
  - `ghcr.io/icebrezzer/kickbase-insights:sha-8b35ebb` und `:codex-autotrader-3-audit-w14`;
  - Manifest-Liste `sha256:61a8578b33091f0f654b9e3a59e1581f727f334adcdf8a7ae05bdb03ed6a6ed7`;
  - Label und Annotation `org.opencontainers.image.revision=8b35ebb00a381411b945228f707f3291a83a5fc6`.
  - **Zuordnung bestätigt** über das Build-Log. Ein Pull des Images war aus der Sitzung nicht möglich (Registry-API nicht freigegeben).
- **Warum „cancelled“:**
  - `backend`, `frontend`, `postgres` und `image` liefen grün.
  - `ui-audit` hing 23 Minuten in `npx playwright install --with-deps` (apt) und lief in das Job-Limit von 25 Minuten.
  - Danach schlug „Publish“ mit `cd: ui-audit: No such file or directory` fehl. Das ist ein Infrastruktur-Hänger, kein Produktfehler.
  - **Fix:** eigener Installationsschritt mit 8 Minuten Limit, Screenshots 12 Minuten, „Publish“ nur, wenn Dateien vorhanden sind.
- **Baseline lokal (Python 3.13.18, Node 22.23.5):**
  - alle 40 CI-Backend-Schritte grün, inklusive Ruff, Smoke-Test, Benchmarks und Werkzeugen;
  - Trader-Runde p95 181 ms; Catch-up unter Last p95 367 ms, Maximum 614 ms (Ziel ≤ 500 ms bzw. ≤ 1,5 s);
  - Shadow-Unittests 19/19;
  - Migration gegen `ebf50d3` grün;
  - Frontend: `npm ci`, Build und 6 Tests grün;
  - `check_db_paths` gegen lokales PostgreSQL 16: 34/34.
- **Nicht ausgeführt:** UI-Audit (Playwright-Screenshots) lokal, Dependency-Audit gegen das Live-Advisory-Netz.
- **Bestehende Fehler:** keine im Baseline-Lauf.

## W15.02 – Ligaübergreifender UI-State

- **Befund (reproduziert per Code-Analyse):**
  - `ConfigSection` hielt Entwurf, Prüfergebnis (`base_version`) und Was-wäre-wenn im lokalen State. Der Seitencontainer wurde nur je Pfad neu aufgebaut, nicht je Liga.
  - Nach einem Wechsel A → B mit gleicher Versionsnummer blieb „Übernehmen“ aktiv. Der Entwurf aus A wäre mit `expected_version` = 3 an Liga B gegangen, und der Server hätte ihn angenommen.
  - Dasselbe galt für offene Dialoge und Formularzustände anderer Seiten.
- **Lösung:**
  - `LeagueContext` liefert einen `scope` aus Nutzer und Liga (`lib/scope.ts`).
  - `AppShell` baut die Seite je Pfad **und** Scope neu auf.
  - Prüfergebnis und Simulation merken ihren Scope und gelten nur dort. Das schützt zusätzlich, falls ein Ergebnis nach dem Wechsel eintrifft.
  - TanStack ruft die Callbacks je `mutate` nach dem Unmount nicht mehr auf. Queries waren bereits nach `leagueId` getrennt.
- **Tests:** `tests/scope.test.mjs` prüft zwei Ligen mit gleicher Version, ein verspätetes Ergebnis und einen anderen Nutzer in derselben Liga.
- **Nicht ausgeführt:** Browser-Test des Wechsels während eines laufenden Requests. Folgt in W15.17.

## W15.03 – Race Conditions beim Speichern

- **Befunde:**
  1. `PUT /automation/settings` schrieb die ganze Zeile per `merge`.
     - Ein paralleles Speichern von Flags oder Spielerregeln ging dabei verloren.
     - Ein zweiter Tab überschrieb neuere Einstellungen ohne Hinweis.
  2. Der Client schickte jede Änderung sofort. Kamen die Antworten vertauscht an, setzte die ältere Antwort Cache und Formular zurück. Auch auf dem Server konnte die ältere Anfrage zuletzt gewinnen.
  3. Ein Fehler zeigte nur „Fehler“. Das Formular behielt dabei den nicht gespeicherten Stand und sah gespeichert aus.
  4. Das Feld für die Scout-Schwelle folgte keinem späteren Serverstand.
- **Lösung:**
  - **Spalte `userautomation.settings_revision`.** Das ist die einzige Migration dieses Pakets: additiv, Standard 0.
  - **`AutomationService.update_settings`:**
    - schreibt nur die Felder der Seite;
    - prüft `expected_revision` per Compare-and-set in der Datenbank, auch über Prozesse hinweg;
    - folgt der Strategie-Konfiguration in der Reihenfolge der Speicherungen.
  - **Weitere Schreiber zählen mit:** Aktivieren einer Version und Import erhöhen die Revision ebenfalls.
  - **API:** `expectedRevision` ist optional. Alte Clients und die CI-Skripte bleiben kompatibel. Ein Konflikt antwortet mit 409.
  - **Client (`SaveQueue`):**
    - höchstens eine Anfrage gleichzeitig; danach nur der neueste Stand, mit der frischen Revision;
    - bei Fehler oder Konflikt Rücksprung auf den gespeicherten Stand mit sichtbarem Hinweis „nicht gespeichert“;
    - nach einem Konflikt wird der Serverstand neu geladen.
- **Tests:**
  - `check_w15_settings` auf SQLite und PostgreSQL: Konflikt, zweiter Prozess, Alt-Client, Flags erhalten, Ligatrennung, 12 parallele Speicherungen mit genau einem Gewinner, Reihenfolge der Konfiguration.
  - `saveQueue.test`: Doppeländerung, vertauschte Reihenfolge, zweiter Tab, Serverfehler.
  - Smoke-Test, Strategy Store und Migration grün.
- **Rollback:** Code zurücksetzen. Die Spalte bleibt und stört ältere Versionen nicht.

## W15.04 – Einheitliche Auktionsidentität

- **Befund:** Eigene Gebote (`TradeLog`) kannten nur Spieler und Gebotszeit. Daraus folgten vier Fehler:
  1. **Relisting:** Ein neues Angebot desselben Spielers ohne eigenes Gebot galt als „von Hand zurückgezogen“ (`expired`), obwohl die eigene Auktion verloren oder gewonnen war. Das Gleiche galt beim Abgleich unklarer Aufrufe.
  2. **Transfersuche:** Der Resolver suchte im Fenster Gebot −1 h bis +4 Tage über alle Verkäufer. War der erste Transfer noch nicht synchronisiert, konnte der Transfer eines späteren Angebots zugeordnet werden.
  3. **Manuelle Erhöhung:** Wurde das Gebot von Hand erhöht, lernte der Trader Sieg oder Niederlage trotzdem mit seinem eigenen Gebotsbetrag.
  4. **Ablauf:** Er wurde ab der Gebotszeit gezählt, nicht ab dem Auktionsende.
- **Lösung:**
  - `Action.listing` überträgt Verkäufer, Listungszeit und Ende in `TradeLog.details.auction`. Das gilt für `pending` und `planned`.
  - `_same_listing` erkennt eine neue Listung, `_auction_of` gibt dem Resolver Ende und Verkäufer.
  - Ein abweichendes eigenes Gebot wird als `manual_bid` vermerkt; aus dem Ausgang wird dann nicht gelernt.
  - Bei zwei passenden Transfers wird nichts geraten: nach 1 Tag `expired` mit `resolution: ambiguous`.
  - Der Ablauf zählt ab dem Auktionsende.
  - Ohne gespeicherte Listung, also bei Altdaten, gilt das bisherige Verhalten.
  - Keine Migration; die Angaben stehen im vorhandenen JSON.
- **Sicherheitsregeln:**
  - S5: Unklare Aufrufe werden weiterhin nur auf Beleg geschlossen.
  - S7: Manuelle Gebote werden nicht angefasst.
  - Die Planung ist unverändert (Smoke-Test identisch).
- **Tests:** `check_w15_auctions` mit 9 Fällen: Relisting, Rückzug, manuelles Gebot, mehrdeutige Transfers, mehrere Auktionen, verspäteter Transfer, Altdaten, unklarer Aufruf nach Relisting, anderer Verkäufer.

## W15.05 – Transaktions- und Notfallmatrix

Geprüft wurden nur Kombinationen ohne bisherigen Test. Vorhanden und weiter grün sind:
- unklarer Aufruf ohne Wiederholung (S5, `UNCONFIRMED_ACTION` sperrt alle Käufe);
- Abgleich nach Neustart über `TradeLog`;
- Revalidierung bei geändertem Plan und Konfigurationswechsel;
- manuelles Gebot wartet auf die Runde (prozessintern);
- kein Rückzug manuell geänderter Gebote.

| Kombination | Befund vorher | Jetzt |
|---|---|---|
| Manuelles Gebot/Verkauf in Prozess B, Trader-Aktion in Prozess A (zwei Container/Worker) | **Lücke (S8):** nur `asyncio.Lock` im Prozess. Zwischen Revalidierung und Senden konnte ein Trader-Gebot ein gerade manuell gesetztes Gebot überschreiben (S7) | Prozessübergreifende Handelssperre je Nutzer/Liga (`db.hold`, `trade_lock_name`). Manuell: nach 30 s 409. Trader: Runde endet ohne Senden, mit Ereignis |
| Leader-Wechsel auf PostgreSQL (DB-Neustart, Verbindungsabbruch) | **Lücke:** Die Advisory-Lock-Lease wurde nie geprüft. Nach Verbindungsverlust konnten zwei Prozesse handeln | `Lease.alive()` prüft `pg_locks`. `_leader()` gibt eine verlorene Lease ab; `still_leader()` wird direkt vor jedem Senden geprüft |
| Kill-Switch während des Wartens auf die Sperre / während der Revalidierung | ungetestet | Prüfung unter der Sperre, nichts gesendet (Test) |
| Konfigurations- oder manuelle Änderung während der Runde | Revalidierung getestet, Kombination mit Sperre nicht | getestet |
| Timeout → `unknown` | getestet | zusätzlich: Runde endet, kein zweites Senden |
| Absturz des Leaders | Lease frei, Übernahme | getestet (Datei-Lock) |

- **Nicht abgeschwächt:** Alle bisherigen Prüfungen bleiben in gleicher Reihenfolge:
  1. Schalter;
  2. Revalidierung;
  3. Schalter erneut;
  4. neu: Leader;
  5. Senden.
- **Tests:** `check_w15_emergency` (12, davon 1 nur mit PostgreSQL; lokal gegen PG 16 grün). Angepasst wurde nur die Test-Fixture in `check_audit_regressions` (Engine für die Sperre). Smoke-Test, Leader-, Lock- und Safety-Suite grün. Trader-Runde p95 166 ms (vorher 181 ms).
- **Rollback:** Code zurücksetzen. Keine Migration; die Lock-Dateien liegen neben der SQLite-Datei.

## W15.06 – Analyse- und Handelslimits

- **Befund (P0, S1):** Der Trader übergab `analysis_limits` (persönlich, bis 100 erlaubt) als `max_squad`/`max_club` an die Risk Engine. Eine persönliche Einstellung „Vereinslimit 5“ hätte einen vierten Spieler eines Vereins freigegeben. Zusätzlich übersprang die Risk Engine das Vereinslimit, wenn der Verein des Spielers unbekannt war (fail-open, S18).
- **Lösung:**
  - `trade_limits()` = min(persönlich, hart).
    - Hart sind das Kaderlimit des Servers und Kickbases Vereinsregel (3).
    - Ist das harte Kaderlimit unbekannt, erlaubt der Trader keinen Kauf.
  - Analyse und Anzeige nutzen weiter die persönlichen Werte.
  - Neuer Reason Code `CLUB_UNKNOWN`, ergänzt, nichts umbenannt; UI-Text „Verein unbekannt“.
  - Ohne persönliche Werte über dem harten Limit ist das Verhalten bit-identisch.
- **Kickbase-Sonderregeln:** Kickbase liefert keine ligaspezifischen Limits. Ein geändertes Vereinslimit einer Liga kann nur über die persönlichen Werte strenger werden, nie lockerer. Das ist als offene Frage in `MASTERPLAN.md` §7 Punkt 2 vermerkt.
- **Tests:**
  - `check_w15_limits` mit 12 Prüfungen: persönlich lockerer oder strenger, geändertes Serverlimit, unbekanntes Limit, offene Gebote, mehrere gleichzeitige Zuschläge, vierter Vereinsspieler, unbekannter Verein.
  - In vier Finanz-Fixtures füllt `club_of` die Listungen jetzt wie der echte Trader. An den Erwartungen der Tests hat sich nichts geändert.

## W15.09 – Deterministische Lernstichprobe

- **Befund:** `observations()` las Snapshots mit `.limit(5000)` ohne Sortierung. Bei mehr als 5.000 analysierten Auktionen entschied die Datenbank, welche Auktionen in Lernvorschläge eingingen. Das Ergebnis hing von SQLite oder PostgreSQL und von der Einfügereihenfolge ab. Außerdem fehlte die Abdeckung der Papier-Trades für nicht gelesene Auktionen, sodass diese doppelt zählen konnten.
- **Lösung:**
  - Erst die Schlüssel aller analysierten Auktionen lesen. Daraus entsteht die Abdeckung der Papier-Trades, unabhängig von der Stichprobe.
  - `sample_keys()` wählt reproduzierbar höchstens 5.000 aus.
    - Die Schichten sind Marktwerttag × Preisklasse × Entscheidung (`reason`).
    - Sie werden reihum bedient, innerhalb einer Schicht nach stabilem CRC32-Hash der Auktion.
    - Ruhige Tage bleiben so vollständig erhalten; die Auswahl sind weder einfach die neuesten noch die ältesten Auktionen.
  - Volle Zeilen werden sortiert und gestreamt gelesen (`yield_per`). Papier-Trades sind sortiert.
  - Unterhalb des Limits ändert sich nichts außer der Reihenfolge.
- **Tests:** `check_w15_sample` mit 6.200 Auktionen über 30 Tage:
  - gleiche Auswahl bei umgekehrter und zufälliger Einfügereihenfolge;
  - alle Tage, Preisklassen und Entscheidungen bleiben erhalten;
  - identisch auf SQLite und PostgreSQL 16 (lokal ausgeführt).

## W15.07 – Auktions-Evidenzmodell

- **Befund:** Bestätigte Transfers, bestätigte Angebote ohne Käufer, abgeleitete Ausgänge (W14.30 `no_buyer_inferred`) und unbekannte Ausgänge waren nur über verstreute Felder unterscheidbar.
  - Die Lernvorschläge zählten abgeleitete Ausgänge wie bestätigte, auch für den **autonomen** Lernschritt (E10.05).
  - Export und UI wiesen die Herkunft nicht aus.
- **Lösung:**
  - **Klassen:** `core.shadow_intelligence.evidence_class()` liefert `confirmed_transfer`, `confirmed_no_buyer`, `inferred` oder `unknown`. Sie gilt auch für ältere Zeilen ohne gespeichertes Feld.
  - **Speicherung:** Die Abrechnung (`shadow_analysis`) schreibt `result.evidence`.
  - **Weitergabe:**
    - Jede Lernbeobachtung trägt `evidence`.
    - `adaptive.evidence` zählt die Klassen je Ursache.
    - `shadow_report.evidence`, `auction-stats.sources.evidence` und `learning_data.snapshots[].analysis.evidence` im Export enthalten sie ebenfalls.
  - **Autonomes Lernen:** `_step` rechnet mit `autonomous=True`. Abgeleitete Ausgänge sind dort ausgeschlossen; eine separate Validierung gibt es noch nicht.
  - **Vorschläge für Menschen:** Sie zeigen abgeleitete Ausgänge weiter, aber gekennzeichnet.
  - **UI:** Shadow Intelligence, Lernen (Datengrundlage je Ursache) und Auktionsstatistik zeigen die Klassen in Worten, nicht nur als Farbe.
- **Tests:** `check_w15_evidence` (11: Klassen, Altdaten, Beobachtungen, Ausschluss im autonomen Pfad, Bericht) und `evidence.test.mjs`. Bestehende Shadow-, Pipeline- und Lern-Suites grün.

## W15.08 – Verspätete Transferdaten

- **Befund:**
  - Die Ableitung „kein Käufer“ (W14.30) prüfte `league.synced_at`. Das wird auch gesetzt, wenn die Transferliste unvollständig blieb (API-Ausfall) – dann wurden Auktionen fälschlich als „ohne Käufer“ abgeschlossen.
  - Ein Transfer, der erst nach dem Abschluss ankam, korrigierte eine abgeschlossene Analyse nie (nur `unmatched` wurde wieder geöffnet).
  - Nach Abschalten des Ableitungs-Flags blieben abgeleitete Ausgänge stehen.
- **Lösung:**
  - Migration (additiv): `leagueseason.transfers_synced_at`, nur gesetzt, wenn der Transfer-Sync vollständig war. Die Ableitung nutzt diesen Zeitpunkt.
  - `shadow_analysis.reopen_with_new_evidence`: Analysen mit Evidenz `inferred`/`unknown` (Ende ≤ 21 Tage) werden wieder geöffnet, wenn ein passender Transfer eingetroffen ist (`late_transfer`) oder das Flag aus ist (`flag_off`). `result.correction {at, from, why}` dokumentiert das; bleibt bei der Neuabrechnung erhalten.
  - Bestätigte Ausgänge werden nie wieder geöffnet; ohne neue Evidenz keine Änderung (keine Schleife).
- **Grenzen:** Archivierte Tagesaggregate (`ShadowDaily`) werden nicht nachträglich korrigiert. Der geänderte Sync-Pfad (`sync/service.py`) ist per Review geprüft, nicht gegen die echte API.
- **Tests:** `check_w15_late_transfers` (4: API-Ausfall ohne Ableitung, späte Korrektur genau einmal, Flag aus, keine Wiederöffnung ohne Evidenz); `check_shadow_storage` angepasst (Version-1-Zeile wird korrigiert); Shadow-Unittests, Evidenz, Lernen, Smoke, Migration grün.

## W15.10 – Datenqualitätsmodell

- **Befund:**
  - Es gab keine strukturierte Auskunft über Aktualität, Herkunft und Vollständigkeit der Daten; nur einzelne Zeitstempel (`league.synced_at`, `budget_updated_at`, …).
  - Die Deadline (Handelsphase, Kredit) kommt aus dem Spielplan des letzten Liga-Syncs. Fiel der Sync länger aus, rechnete der Trader mit einem womöglich verschobenen Spieltag weiter – inklusive Profitgeboten mit Kredit. Kader, Kontostand und Markt liest der Trader dagegen vor jeder Aktion live.
- **Lösung:**
  - `core/data_quality.py`: sechs Bereiche (Kader, Kontostand, Transfermarkt, Transferverlauf, Prognosen, Deadline) mit Quelle, Zeitpunkt, Alter, Höchstalter, Vollständigkeit und Status `fresh`/`stale`/`incomplete`/`missing`. Ohne Zeitstempel = `missing` (nie 0, nie frisch). `blocking` nennt sicherheitsrelevante Bereiche, die nicht frisch sind.
  - API `GET /api/data-quality` je Liga und Nutzer; Kontostand nur des Betrachters. Transferverlauf `incomplete`, wenn der letzte Liga-Sync die Transfers nicht vollständig las (W15.08).
  - Risk Engine (S18, kein Flag – reine Verschärfung): Spielplan älter als 12 h (zwei verpasste Syncs) oder nie synchronisiert → neuer Reason Code `DATA_STALE` für Profitgebote und kein Kredit für jedes Gebot. Aufstellungsgebote aus eigenem Geld und Verkäufe (auch Rettung) bleiben möglich. UI-Text „Spielplan veraltet“. Mit aktuellem Spielplan bit-identisch.
- **Grenzen:** UI-Anzeige der Bereiche folgt mit W15.16/W15.18.
- **Tests:** `check_w15_data_quality` (22: Modell, Risk Engine, Ligasicht mit SQLite); Smoke (veralteter Spielplan → nur Aufstellungskäufe; Endpunkt); alle Backend-Suites grün.

## W15.11 – Lernvalidierung (Offline-Tool)

- **Befund:** `tools/autotrader/learning_data.py` hatte nur einen einzigen 50/50-Split ohne Abstand. Ergebnisse (Erlös nach zwei Marktwert-Updates) der letzten Trainingstage überlappten den Testzeitraum (Look-ahead). Evidenzklassen und Auktionsende wurden nicht geprüft.
- **Lösung (Erweiterung, nichts ersetzt):** Neuer Berichtsteil `validation`:
  - Walk-forward: wachsendes Trainingsfenster ab der Hälfte der Tage, Testblöcke à 3 Tage, **Embargo 2 Tage**.
  - Look-ahead: Snapshots, die erst nach Auktionsende gesehen wurden, werden ausgeschlossen und gezählt.
  - Evidenz (W15.07): bestätigt 1, abgeleitet 0,5, unbekannt 0 → evidenzgewichtete Stichprobe; ältere Exporte ohne Evidenz werden als „nicht im Export“ ausgewiesen.
  - Champion-Challenger: Ligastrategie gegen die je Trainingsfenster gewählte. Ein Herausforderer wird nur genannt, wenn er in der Mehrheit der Folds besser ist – auf allen **und** nur auf bestätigten Ausgängen – und das Mindestmaß des Backtests (100 Ausgänge, 14 Tage, 3 Folds) erreicht ist. Keine Übernahme durch das Tool.
- **Status `partial`:** Werkzeug fertig und synthetisch getestet. Die **reale Validierung ist datenabhängig** und nicht ausgeführt (kein realer Export in der Sitzung; reale Exporte werden nicht ins Repo gelegt). Ausführen: `python -I tools/autotrader/learning_data.py export.json`.
- **Tests:** `check_learning_data` 29 (13 neu: Folds/Embargo, Herausforderer, Reproduzierbarkeit, Vorteil nur auf abgeleiteten Ausgängen, unbekannt zählt nicht, Ligastrategie bleibt, Look-ahead, zu wenig Daten, Altexport).

## W15.12 – Navigationsstruktur

- **Befund:**
  - Mobile Leiste: Heute, Markt, Mein Team, Finanzen, Liga – der Trader war nur über „Mehr“ erreichbar.
  - Der Live-Indikator hing am Eintrag `/live`, der weder in der mobilen Leiste noch in der Sidebar stand. Er war praktisch nie sichtbar.
  - Bereichszuordnung (`GROUPS`) und aktive Markierung waren doppelt und unvollständig gepflegt; Deep Links wie `/liga/manager/:id` markierten mobil keinen Bereich.
- **Lösung:**
  - `lib/navigation.ts`: fünf Bereiche – **Heute, Team, Markt, Trader, Liga** – mit ihren Seiten; `areaOf()` für alle URLs inklusive Deep Links.
  - Mobile Leiste und Desktop-Sidebar zeigen dieselben fünf Bereiche. Der Bereich bleibt auf jeder seiner Seiten markiert (`aria-current`). Unterseiten stehen als Reiter über der Seite.
  - Finanzen: Desktop eigener Eintrag, mobil erster Eintrag unter „Mehr“ und Reiter im Bereich Markt.
  - Live-Punkt am Bereich Team (mit Screenreader-Text) und am Reiter „Live“.
  - Alle Routen und URLs unverändert.
- **Tests:** `navigation.test.mjs` (4: Reihenfolge, jede Route genau einmal erreichbar, Deep Links, Live-Punkt an erreichbarem Eintrag); tsc und Build. UI-Regressionen (`tools/ui-audit/regressions.mjs`) lokal gegen die Demo: 30 Screens, 0 Fehler. Sichtprüfung 390 px und 1440 px.

## W15.13 – Trader Control Center

- **Befund:** `/automatik` war eine lange Kartenfolge: Push-Einstellungen ganz oben, Live-Status, Pause und nächste Runde nur verstreut oder gar nicht sichtbar. Pause (Stop-Loss) stand nur in den Schutzregeln, die nächste Runde nirgends.
- **Lösung (schrittweise, ohne Komponenten umzubauen):**
  - **Reiter:** Übersicht · Handel · Strategie · Lernen · Experten, mit eigener URL (`/automatik?bereich=lernen`, `lib/traderTabs.ts`). `/automatik` öffnet die Übersicht; ein Neuladen behält den Reiter.
  - **Steuerzentrale** über allen Reitern (nur lesend):
    - Modus (Aus/Probelauf/Live, Serverschalter);
    - Gewinnhandel aktiv/pausiert;
    - Risiko & Daten: veraltete sicherheitsrelevante Daten (W15.10), drohendes Minus zum Anpfiff, blockierte Aktionen;
    - nächste Runde und offene Gebote mit schlimmstem Fall.
    - Schalter bleiben im Reiter Handel (ein Formular, keine konkurrierenden Speicherungen, W15.03).
  - **Zuordnung:**
    - Übersicht: Dashboard und Protokoll.
    - Handel: Schalter, Trades, Push-Gerät – neben den Alarm-Schaltern, die es nutzen.
    - Strategie: Studio.
    - Lernen: Lernstand und Prognose.
    - Experten: Shadow Intelligence.
  - **Backend:** Das Dashboard liefert `paused` (Stop-Loss oder unzuverlässige Prognose) und `next_round` (letzte Runde + Intervall).
- **Tests:** `traderTabs.test.mjs` (3), Smoke (`paused`, `next_round`), UI-Regressionen lokal: 38 Screens inklusive aller Reiter, 0 Fehler; neue Regression „Reiter-URL bleibt nach Neuladen“. `audit.mjs` fotografiert die Reiter mit. Sichtprüfung 390 px und 1440 px.

## W15.14 – Strategie-UX

- **Befund:** Der Profilwähler zeigte nur „alt → neu“ als nackte Zahlen. Einheiten standen teils im Label, der Kreditmodus als 0/1/2. Es gab keine Aussage, ob ein Profil riskanter wird, und keine Warnung vor wirkungslosen oder schutzaufhebenden Kombinationen.
  - Beispiel: Gewinnhandel aus, aber Profilwerte für Rendite und Stop-Loss.
  - Beispiel: Kredit für Gewinnhandel ohne Stop-Loss.
- **Lösung:** `lib/strategyImpact.ts`.
  - **Je Wert:** Einheit (€, %, Min., Tage, /Tag), Kreditmodus in Worten und Risikorichtung als Text („mehr Risiko“/„weniger Risiko“/„neutral“), nicht nur Farbe.
  - **Gesamturteil:** „insgesamt riskanter/vorsichtiger“; dazu ein Satz je Profil (konservativ, ausgewogen, offensiv).
  - **Konflikte vor der Übernahme** (`role=alert`); Übernahme trotz Konflikt nur nach Bestätigung:
    - Gewinnhandel aus mit Gewinnwerten;
    - Gewinnhandel an mit 0 % Budget;
    - Kredit bei Auslastung 0 %;
    - Kredit für Gewinnhandel ohne Stop-Loss;
    - 0 Gebote/Tag;
    - Live ohne Reserve mit Kredit für Gewinnhandel.
  - **Unverändert:** Schalter (Schatten, Notfallregel, Live) und Sicherheitsprüfungen. Versionsvorschau, Validierung und Was-wäre-wenn im Strategy Studio bleiben wie gehabt. Flags zeigen dort weiter gespeicherte und wirksame Stufe („wirkt als …“).
- **Tests:** `strategyImpact.test.mjs` (Einheiten, Richtung, Urteil, Konflikte), tsc, UI-Regressionen lokal 38/0, Sichtprüfung 390 px (Profil „Offensiv“).

## W15.15 – Mobile Aufstellungsansicht

- **Messung vorher:**
  - **Hochformat:** 360/390/430/768/1024/1440 px ohne Befund – nichts außerhalb, keine Überlappung, keine abgeschnittenen Namen, kein horizontaler Überlauf.
  - **Querformat** (740×360, 844×390, 932×430): Das Spielfeld war 512×693 px groß, bei 238–308 px nutzbarer Höhe; zusätzlich deckten der fixierte Kopf (56 px) und die Leiste (64 px) es ab.
- **Lösung:**
  - **Spielfeld** (`Pitch`, gilt auch für die Managerseite): Die Breite folgt der dynamischen Viewport-Höhe (`100dvh`), aber nie unter 18rem. Schmaler überlappen Werte und Avatare benachbarter Reihen und Namen werden abgeschnitten (gemessen bei 208–253 px).
  - **Flaches Querformat** (Höhe ≤ 500 px): Der Kopf scrollt mit, die untere Leiste ist einzeilig (48 statt 64 px). Safe Areas (`pb-safe`, `viewport-fit=cover`) und der Abstand unter dem Inhalt bleiben.
- **Ergebnis quer:** Spielfeld 288×390 px; bei 844×390 und 932×430 fast und bei 740×360 mit 30 px Scrollen sichtbar. Keine Überlappung, nichts abgeschnitten.
- **Tests:** neue Regression in `tools/ui-audit/regressions.mjs` über 9 Größen (hoch und quer):
  - Spielfeld innerhalb des Bildschirms, keine überlappenden Plätze, keine abgeschnittenen Namen;
  - quer höchstens 400 px hoch.
  - Lokal grün (38 Screens, 6 Regressionen, 0 Fehler). WebKit/iOS-Safe-Area nur über CI-`audit.mjs` (iPhone-Profile), lokal nicht ausgeführt.

## W15.16 – Konsistente UI-Zustände

- **Bestand:** Laden, Leer und Fehler laufen schon einheitlich über `QueryState`, `EmptyState` und `ErrorState`. Geld, Zahlen und Datum formatiert zentral `lib/format.ts`; „–“ steht für unbekannt.
- **Befunde:**
  - **Veraltete Daten als aktuell:** Schlug eine Aktualisierung fehl (z. B. nach einem Sync), zeigte `QueryState` den alten Stand ohne jeden Hinweis.
  - **Veraltete Ligadaten:** Sie waren nur auf der Statusseite erkennbar (Sync-Zeit), obwohl der Trader seit W15.10 dann nicht auf Gewinn bietet.
  - **Nur Farbe:** Mobil war der Sync-Status nur ein farbiger Punkt; der Text war versteckt und nur als `title` vorhanden.
- **Lösung:**
  - `lib/uiState.ts`: ein Vokabular für Laden, Leer, Fehler, Veraltet, Pausiert, Unbekannt und Demo; `staleNotice()` formuliert den Ligadaten-Hinweis.
  - `StateNote` (`ui.tsx`): Zustand immer als Wort plus Symbol, Farbe nur zusätzlich; `role=status` für Fehler und Veraltet.
  - `QueryState`: Hat ein Refetch einen Fehler, aber es gibt Daten, erscheint „Veraltet: Aktualisierung fehlgeschlagen …“ mit „Erneut versuchen“ über dem letzten Stand.
  - **AppShell:** Ist Kader, Transfermarkt oder Deadline laut `/api/data-quality` (W15.10) nicht frisch, steht über jeder Seite ein Hinweis mit Alter und Folge für den Trader.
  - **Sync-Status:** mobil als Screenreader-Text (`sr-only`), nicht nur als Punkt.
- **Tests:** `uiState.test.mjs` (3). Neue UI-Regression: Ein gemockter 404 beim Refetch zeigt den Hinweis und lässt die Daten stehen; eine veraltete Deadline zeigt den Hinweis auf einer beliebigen Seite. Regressionen lokal 38 Screens, 7 Regressionen, 0 Fehler.

## W15.17 – Interaktions- und Accessibility-Tests

- **Befunde (gemessen, 390 px):**
  - **Zu kleine Ziele (WCAG 2.5.8, unter 24 px):** Sortierknöpfe der Tabellen (16 px), `<summary>`-Zeilen (20 px), Manager- und „Alle“/„Live“-Links auf „Heute“ (20 px).
  - **Reiter ohne Pfeiltasten:** Die Reiterleisten (`Segmented`, `role=tablist`) reagierten nicht auf Pfeiltasten, jeder Reiter war ein eigener Tab-Stopp.
  - **Einblendanimation:** Sie lief auch in Live- und Trader-Ansicht.
- **Lösung:**
  - `Segmented` folgt dem ARIA-Tab-Muster: Pfeiltasten, Home und End; nur der gewählte Reiter ist im Tab-Fluss.
  - Mindesthöhe 24 px für Tabellenkopf-Knöpfe, `summary` und die Links; keine Einblendanimation unter `/live` und im Trader-Bereich. `prefers-reduced-motion` gilt weiter global.
- **Tests:** neue Interaktions-Regression in `tools/ui-audit/regressions.mjs`, Desktop und Mobil:
  - **Tastatur:** Pfeil und End wechseln Reiter samt URL; der Fokus ist sichtbar.
  - **Speichern:** Ein Schalter bleibt nach Neuladen gespeichert. Ein 409 zeigt „Nicht gespeichert“ und ändert nichts; danach wird zurückgestellt.
  - **Menü-Dialog:** Der Fokus geht hinein, Escape schließt, der Fokus kehrt zum Auslöser zurück; Finanzen steht oben.
  - **Ligawechsel:** Der Kopf zeigt die andere Liga; danach wird zurückgewechselt.
  - **Ziele:** keine unter 24 px auf 9 Seiten; Links im Fließtext und visuell versteckte Eingaben sind ausgenommen.
- **Lokal ausgeführt (Chromium):** 38 Screens, 8 Regressionen, 0 Fehler. `audit.mjs` (WebKit/iPhone/iPad) lokal **nicht ausgeführt**, nur in CI.

## W15.18 – Daily Action Center

- **Befund:** „Heute“ zeigte Kennzahlen und Listen, aber keine Handlungsliste. Prüfungen (Coach), Trader-Warnungen (Deckungslücke, Pause, Blockaden), Datenqualität und auslaufende eigene Gebote standen auf verschiedenen Seiten. Teils meldeten sie dasselbe Problem doppelt, z. B. Minus aus Coach-Prüfung und Trader-Prognose.
- **Lösung:** `lib/actions.ts` sammelt aus vorhandenen Antworten – keine neue Backend-Logik – und dedupliziert nach Problem-ID: Die dringendste Meldung gewinnt, beide Gründe bleiben erhalten. Dazu `ActionCenter` oben auf „Heute“.
  - **Quellen:** Coach (fehlende Elf, Minus, bessere Elf, Ausfälle, Deadline < 24 h); Trader (`deadline_forecast` short/needs_sales, Pause, Blockaden); Datenqualität (sicherheitsrelevant veraltet); letzter Sync fehlgeschlagen; eigene Gebote, die innerhalb einer Stunde enden.
  - **Jede Empfehlung:** Priorität als Wort (Dringend/Wichtig/Hinweis), Grund, Datenstand (Uhrzeit), Deep Link. Es gibt keinen Ausführen-Knopf.
- **Grenzen:** Der Coach fragt Kickbase live (bisher nur auf „Mein Team“); die Startseite ruft ihn jetzt auch auf, Cache 60 s. Messung folgt in W15.27.
- **Tests:** `actions.test.mjs` (4: leer, Reihenfolge und Pflichtfelder, Deduplizierung über zwei Quellen, Daten und Gebote). UI-Regressionen lokal 38/0; Sichtprüfung 1440 px mit Demo-Daten (5 Einträge).

## W15.19 – Spieltagsbereitschaft

- **Befund:** Die Coach-Prüfungen waren eine flache Textliste (ok/warn/error) ohne Gesamtbewertung. Offene Gebote, die vor der Deadline enden, fehlten ganz. In der Demo hätten Zuschläge zu −24 Mio. € geführt, während „Budget ausgeglichen“ angezeigt wurde. Ein veralteter Spielplan und eine nicht lesbare Elf flossen nicht ein.
- **Lösung:** `core/readiness.py` (deterministisch, rein).
  - **Harte Risiken** → Zustand `critical`, **kein Score**:
    - Elf unvollständig;
    - Startelfspieler fällt aus;
    - Kontostand negativ oder unbekannt;
    - Kontostand nach allen Geboten vor der Deadline negativ.
  - **Einschränkungen** (−15 Punkte je Fall, Zustand `limited`):
    - Einsatz fraglich;
    - offene Gebote nicht lesbar (unbekannt ≠ 0);
    - Elf aus der Rangliste;
    - Spielplan veraltet (W15.10);
    - bessere Elf möglich.
  - **Anbindung:** `coach_view` liest dafür zusätzlich den Markt (eigene Gebote, Ende ≤ Deadline; unbekanntes Ende zählt mit) und liefert `readiness` in `/api/coach`. „Mein Team“ zeigt die Karte mit harten Risiken getrennt, Symbol und Text.
- **Kosten:** ein zusätzlicher Kickbase-Request (Markt) je Coach-Aufruf; fällt er aus, wird die Bewertung „eingeschränkt“.
- **Tests:** `check_w15_readiness` (12: jedes harte Risiko einzeln ohne Score, Einschränkungen, unbekannte Gebote, Deterministik, Text mit Euro-Betrag) und Smoke (`/api/coach` liefert `readiness`, Score nur ohne hartes Risiko); UI-Regressionen 38/0; Sichtprüfung 390 px.

## W15.20 – Persönliche Spielerbewertung

- **Befund:** Der Markt zeigte Wert- und Punkteprognosen nur allgemein. Ob ein Spieler die *eigene* Elf verbessert, wie sicher die Datenbasis ist und welche Angaben fehlen, war nicht zu sehen.
- **Lösung:** `core/player_rating.py` (rein, deterministisch), angebunden in `Insights.market()`. Jeder Marktspieler erhält `rating`:
  - **Kaderfit:** erwartete Punkte im nächsten Spiel minus schwächster Spieler der eigenen besten Elf auf dieser Position (`coach.best_eleven`, gleiches Punktemodell);
  - **Mehrspieltag:** Mittel der nächsten 3 Spiele (`expectation_ahead`, vorhanden);
  - **Preis/Leistung:** Punkte je Mio. € (Mehrspieltag, sonst nächstes Spiel);
  - **Einsatzquote:** nur die vorhandene Modellangabe, nichts erfunden;
  - **Unsicherheit:** hoch/mittel/niedrig aus Einsätzen der letzten 5 Spiele, Einsatzquote, Spielplan;
  - **Fehlende Daten** (Kader, Einsatzquote, Spielplan) bleiben `null` und werden benannt; Vereinslimit als Hinweis.
- **UI:** eine Zeile „Für dein Team“ in der Marktkarte, Hinweise als Tooltip. Keine Handelslogik, kein Flag nötig.
- **Kosten:** eine zusätzliche DB-Abfrage (eigene Spieler) je Marktaufruf; Kontext lädt eigene Spieler mit.
- **Tests:** `check_w15_player_rating` (10: Fit, fehlender Kader/Einsatz/Spielplan, Unsicherheitsstufen, Preis 0, Vereinslimit, Deterministik), Smoke (`rating` an jedem Marktspieler), UI-Regressionen 38/0, Sichtprüfung 390 px.

## W15.21 – Transferziele und Kaderplanung

- **Befund:** Watchlist (Kickbase), Auto-Scouting und Planer gab es bereits. Es fehlten aber:
  - persönliche Prioritäten;
  - eine Ableitung, welche Positionen Bedarf haben;
  - was die Wunschspieler zusammen kosten, gemessen am Kontostand;
  - wer einen Ausfall ersetzt.
- **Lösung:** `core/squad_plan.py` (rein, deterministisch) und `Insights.squad_plan()`. Neu sind `GET /api/squad-plan` und `PUT /api/squad-plan/targets/{id}` (Priorität 1–3).
  - **Wunschspieler** = Kickbase-Watchlist, keine zweite Liste. Die Priorität (Muss/Wunsch/Vielleicht, ohne Eintrag „Wunsch“) wird je Nutzer und Liga in der neuen Tabelle `transfertarget` gespeichert (einzige Migration, über `create_all`). Beim Entfernen von der Watchlist wird sie gelöscht.
  - **Zielpositionen:** Eine Position hat eine Lücke, wenn weniger fitte Spieler da sind als die kleinste Reihe aller Formationen; sie ist dünn ohne Reservisten. Zusätzlich zählt jede Position, auf der ein Wunschspieler die Elf verbessert (Fit wie W15.20).
  - **Mehrspieltag:** Mittel der nächsten 3 Spiele je Ziel (`ahead`).
  - **Kapitalbedarf:** kumuliert je Priorität. Unbekannte Preise werden gezählt, nicht als 0 gerechnet; ohne Kontostand ist die Lücke „unbekannt“. Eigene Watchlist-Spieler zählen nicht als Kauf.
  - **Ersatz:** für jeden nicht einsetzbaren Kaderspieler der beste fitte Bankspieler und der beste verfügbare Wunschspieler seiner Position.
- **UI:** Karte „Kaderplanung“ auf der Watchlist-Seite (wird nur dort geladen) mit Prioritätsauswahl. Keine Handelslogik, kein Flag.
- **Kosten:** ein zusätzlicher Kickbase-Request (Watchlist) beim Öffnen der Watchlist-Seite → Kandidat für W15.27.
- **Tests:**
  - `check_w15_squad_plan` (14): Lücke/dünn, Reihenfolge, Fit, Kapital mit unbekanntem Preis/Kontostand, Ersatz, Deterministik;
  - Smoke: Endpunkt, Priorität nur 1–3, Speicherung je Nutzer/Liga, Löschen beim Entfernen;
  - `squadPlan.test`, Migration alter Release, PG-Settings, UI-Regressionen 38/0, Sichtprüfung 390 px.

## W15.22 – Multi-Liga-Cockpit

- **Befund:** Pro Liga gab es Ligawechsel und „inaktiv“-Markierung (Nutzer/Liga). Ob in einer anderen Liga Handlungsbedarf besteht, war nur durch Umschalten zu sehen: Probelauf oder live, unbestätigte Aktionen, Daten, Kontostand. Der Live-Schalter liegt bereits je Nutzer und Liga (`UserAutomation`-PK); einen gemeinsamen Schalter gibt es nicht und gibt es auch weiterhin nicht.
- **Lösung:** `core/cockpit.py` (rein) und `GET /api/cockpit`. Eine Zeile je Liga des Viewers (`viewer.league_ids`); jeder Wert wird mit `user_id` **und** `league_id` gelesen:
  - Modus (aus/Probelauf/live; der Server-Kill-Switch gewinnt);
  - Kontostand (unbekannt bleibt unbekannt);
  - eigene Gebote und Summe;
  - unbestätigte Aktionen (`UNSETTLED`);
  - Datenqualität (W15.10);
  - nächste Deadline.
  - Hinweise: unbestätigte Aktionen, blockierende Daten, Kontostand unbekannt/negativ, Gebote über dem Kontostand. Inaktive Ligen werden gelistet und markiert, melden aber nichts.
- **UI:** Karte „Deine Ligen“ auf „Heute“, nur bei ≥ 2 Ligen (sonst keine Abfrage). Ein Tipp öffnet die Liga; es wird nichts geschaltet. Query-Key enthält die Nutzer-ID.
- **Tests:**
  - `check_w15_cockpit` (16): zwei Nutzer × drei Ligen, fremde Liga unsichtbar, Gebote/Konto/unbestätigte Aktionen je Nutzer und Liga, Modus je Liga, Kill-Switch, inaktive Liga;
  - Smoke, `cockpit.test`, UI-Regressionen 38/0, Sichtprüfung 390 px (Demo hat 2 Ligen).

## W15.23 – Transferkombinationen (What-if)

- **Befund:** `/planner/buys` bewertete nur Einzelkäufe. Ein Kauf, der an vollem Kader, Vereinslimit oder Kontostand scheitert, galt als „blockiert“, auch wenn er zusammen mit einem Verkauf machbar wäre. `upgrade_financing` und `capital_rotation` decken je einen Spezialfall im Trader ab, aber keine freie Kombination.
- **Lösung:** `core/combinations.py` (rein) sucht bis zu 2 Käufe mit bis zu 2 Verkäufen.
  - **Suchraum:** die 8 besten Angebote nach Einzelgewinn und die 6 schwächsten verkaufbaren Spieler, also höchstens 36 × 22 Bewertungen.
  - **Bewertung:** jede Kombination mit `coach.best_eleven`. Verkäufe zum Marktwert (Sofortverkauf); Spielerregeln (nie verkaufen / nur Rettung) sperren den Verkauf.
  - **Prüfungen:** Kadergröße, Vereinslimit (nur Vereine der Käufe), Kontostand. Ein unbekannter Kontostand ist nie „machbar“.
  - **Auswahl:** je Kaufmenge die beste Variante: machbar, wenige Verkäufe, mehr Punkte, schwächste Verkäufe, geringere Nettokosten. Ausgabe der Top 10.
  - **Flag `transfer_combinations`** (Standard `off`: nichts wird berechnet). Jede andere Stufe zeigt nur an. `sync/` und `core/trader.py` importieren das Modul nicht (im Test geprüft).
- **Endpunkt:** `GET /api/automation/trader/combinations`. Die UI-Karte im Experten-Reiter erscheint nur bei aktivem Flag.
- **Grenzen:** Betrachtet wird nur das nächste Spiel mit aktuellem Status. Ein verletzter Leistungsträger kann so als Verkauf vorgeschlagen werden; der Marktwertverlauf wird nicht bewertet.
- **Tests:**
  - `check_w15_combinations` (14): Einzelkauf, voller Kader, Budget durch Verkauf, unbekanntes Budget, Spielerregeln, Vereinslimit, zwei Käufe, kein Vorschlag ohne Gewinn, Deterministik, Flag Standard off, Trader liest nicht;
  - Smoke: off berechnet nichts, shadow zeigt, Trader unverändert;
  - `whatIf.test`, UI-Regressionen 38/0, Sichtprüfung 390 px.

## W15.24 – Kapitaleffizienz (What-if)

- **Befund:** Rückblickend gab es nur die realisierte Rendite je Euro und Tag (`_stats`). Wo das Kapital *jetzt* gebunden ist, war nicht zu sehen: Elf, nötige Reserve, Überhang auf der Bank, offene Gewinnpositionen, offene Gebote, freies Geld. Ebenso fehlte, ob eine offene Gewinnposition langsamer arbeitet als bisher realisiert.
- **Lösung:** `core/capital.py` (rein).
  - **Töpfe:** Startelf (`best_eleven`); Reserve, das heißt Bankspieler bis zur Soll-Tiefe aus W15.21 (`MIN_ROW` + 1); Überhang; Gewinnpositionen (letzter gewonnener Profit-Kauf ohne folgenden Verkauf); offene Gebote; frei = Kontostand − Gebote. Jeweils mit Anteil; ein unbekannter Kontostand bleibt unbekannt.
  - **Gewinnpositionen:** unrealisiert, Haltetage, Rendite je Euro und Tag. „Langsam“ heißt unter der realisierten Rendite, ohne Vergleichswert nur bei Verlust.
  - **Flag `capital_efficiency`** (Standard `off`: nichts berechnet), Endpunkt `GET /api/automation/trader/capital`, Karte im Experten-Reiter. Der Trader liest das Modul nicht.
- **Grenzen:** Der Überhang folgt den erwarteten Punkten des nächsten Spiels. Ein verletzter Stammspieler erscheint daher als Überhang, nicht als Reserve.
- **Tests:** `check_w15_capital` (13: jeder Spieler in genau einem Topf, Reserve/Überhang, Gebote/frei, Anteile, schnelle/langsame Position, unbekanntes Budget, Deterministik, Flag, Trader liest nicht), Smoke (+3), `whatIf.test`, UI-Regressionen 38/0, Sichtprüfung 390 px.

## W15.25 – Rollen und Ausstiegsstrategien (What-if)

- **Befund:** Rollen (E05.01, `t.roles`) und die Ausstiegsregeln für Gewinnpositionen (`t.exit_reason`) gab es bereits. Sichtbar war aber nur das Urteil der letzten Runde („halten“/Code). Wo Positionsstopp und Trailing-Stop greifen würden und wie viele Tage bis zum Zeitlimit bleiben, war nicht zu sehen. Für Nicht-Gewinnrollen gab es keinen Ausstiegsplan.
- **Lösung:** `core/exit_plan.py` (rein) dreht die Schwellen aus `exit_reason` um:
  - **Stop:** Marktwert ≤ Kosten × (1 − Stop %) / Verkaufsquote;
  - **Trailing:** Höchststand × (1 − Trail %), nur wenn der Höchststand im Gewinn lag;
  - **Rundung:** jeweils auf 10.000 € *abgerundet*, damit der Ausstieg beim angezeigten Wert sicher greift;
  - **Zeitlimit:** verbleibende Tage;
  - **Rollen:** Strategie je Rolle (Stamm, Startelf, Verstärkung, Wachstum, Absicherung, Liquidation, Sicherheit für Gebot); Schutz (gesperrt, Gewinnposition in der Elf) wird benannt.
  - **Daten:** `Trader.exit_plans` liest die letzte Runde (`TraderDebug`: Rollen, Positionen, Verkaufsquote), den Kaufzeitpunkt (`TradeLog`) und den Höchststand seit Kauf (Werthistorie, wie in der Runde) sowie die aktiven Optionen.
  - **Flag `exit_strategies`** (Standard `off`), Endpunkt `GET /api/automation/trader/exits`, Karte im Experten-Reiter.
- **Sicherheit:** Die Runden entscheiden weiter mit `exit_reason`. Der Test prüft, dass `exit_plan` in `sync/trader.py` nur innerhalb der What-if-Methode vorkommt.
- **Tests:**
  - `check_w15_exits` (14): **Gegenprobe gegen `exit_reason`**: beim angezeigten Stop-/Trailing-Wert feuert der Trader, 10.000 € darüber nicht; dazu Restlaufzeit, kein Trailing ohne Gewinnhoch, Rollen, Schutz, Flag;
  - Smoke (+3), alle Backend-Suites inkl. Trader/Safety/Audit, Migration, Sichtprüfung (Demo ohne Trader-Runde: Hinweis).

## W15.26 – Strategie-Gesundheitscheck (What-if)

- **Befund:** Das Dashboard zeigte die Statistiken (Gewinnquote, Aufschlag, Ergebnis, Datenvollständigkeit, gestoppte Ideen, gefährdete Spieltage, Haltedauer, Rendite). Eine Einordnung, was davon zusammen nicht passt, fehlte.
- **Lösung:** `core/strategy_health.py` (rein) liest `_stats` und liefert Befunde mit Schwere (Hinweis/Prüfen) und einer **Prüfrichtung**, aber keinen Einstellwert.
  - **Befunde:** zu wenig Daten (unter 10 Auktionen oder 5 Verkäufen; dann kein Urteil aus Quoten); niedrige Gewinnquote; Überzahlen; negatives Ergebnis; unbekannte Ergebnisse; drohendes Minus; häufig gestoppt; langsames Kapital.
  - **Sicherheit:** Bei Grenzen (Reserve, Stops, Risk Engine) sagt der Befund ausdrücklich „nicht lockern/aufweichen/senken“ (S1). Automatisch geändert wird nichts.
  - **Flag `strategy_health`** (Standard `off`), Endpunkt `GET /api/automation/trader/health`, Karte im Experten-Reiter.
- **Tests:** `check_w15_health` (14: gesund ohne Befund, wenig Daten ohne Urteil, jeder Befund einzeln, fehlende Statistik ohne erfundenen Befund, nur Befunde ohne Einstellwert, kein Vorschlag zum Lockern einer Sicherheitsgrenze, Flag, Trader liest nicht), Smoke (+3, Einstellungen unverändert), Sichtprüfung.

### Gemeinsam für W15.23–W15.26

Alle vier Analysen sind standardmäßig aus und werden dann nicht berechnet; jede Stufe ≠ off zeigt nur an. Die Planungsrunden lesen keines der Module (je Test geprüft). Ein Flag-Wechsel aktualisiert die Karten (gemeinsamer Query-Präfix `trader-whatif`).

## W15.27 – API- und Frontend-Performance

- **Messwerkzeug:** `tools/ui-audit/perf.mjs`. Gegen den lokalen Demo-Server, 390 px, je Seite ein frischer Tab:
  - API-Requests, doppelte Requests, API-/JS-Kilobyte, Zeit bis `networkidle`;
  - Polling über je 70 s sichtbar und versteckt auf `/` und `/automatik`.
- **Befunde (gemessen, Stand W15.26):**
  - Kein doppelter Request auf 12 Seiten.
  - **Versteckter Tab: 0 Requests** (TanStack pausiert `refetchInterval` im Hintergrund). Sichtbar: Status alle 30 s, Trader-Dashboard und Ereignisse alle 60 s.
  - Seiten laden bereits lazy (`React.lazy` je Route). Größte Antwort: `/api/players` mit 27 KB.
  - Experten-Reiter: vier What-if-Requests, obwohl alle Flags aus sind.
  - Watchlist-Seite: zwei parallele Kickbase-Abfragen der Watchlist (Liste und Kaderplanung, W15.21).
- **Lösung:**
  - **What-if lazy:** Das Panel liest die Flags einmal (gemeinsamer Query-Key mit dem Strategie-Reiter). Karte und Abfrage existieren nur bei aktivem Flag.
  - **Geteilte Watchlist-Abfrage:** `scouted_list` hält die Kickbase-Antwort je (Nutzer, Liga) 30 s und führt gleichzeitige Anfragen zusammen. Abgeschirmt: Bricht eine Anfrage ab, bricht die andere nicht mit ab. Fehler werden nie gehalten.
  - **Invalidierung:** vor und nach jedem eigenen Hinzufügen/Entfernen sowie nach jedem Scouting-Lauf. Die Hintergrund-Scouting-Runde kann die Liste höchstens 30 s veraltet erscheinen lassen.

| Seite | Requests vorher → nachher | API-KB | Bemerkung |
|---|---|---|---|
| `/automatik?bereich=experten` | 10 → 7 | 3 → 5 | Flags-Antwort ersetzt vier kleine „off“-Antworten |
| `/merkliste` | 7 → 7 | 4 → 4 | Kickbase-Aufrufe der Watchlist 2 → 1 (im Test gezählt) |
| übrige 10 Seiten | unverändert | ±1 | – |

- **Ladezeiten:** lokal 0,7–1,2 s bis `networkidle` (Demo, SQLite). Der Nachher-Lauf lief parallel zu den Backend-Tests; die Zeitunterschiede sind Messrauschen, **keine belegte Verbesserung**.
- **Tests:** `check_w15_perf` (8: ein Aufruf für zwei gleichzeitige Anfragen, TTL, Trennung je Nutzer und Liga, Invalidierung, Ablauf, Fehler nicht gehalten, Abbruch einer Anfrage), `whatIf.test` (nur aktive Analysen), Smoke (Watchlist und Scouting), alle Backend-Suites, UI-Regressionen 38/0.

## W15.28 – DB- und Langzeittests

- **Test:** `check_w15_longrun`, 3 Nutzer in 3 Ligen, je Liga 2 Nutzer.
  - **Überlappung mit Absicht:** Ein Nutzer besitzt dieselben Spieler-IDs in zwei Ligen, offene Gewinnpositionen aber je Liga auf anderen Spielern.
  - **Synthetische Daten, 90 Tage:** Werthistorie (Random Walk, 448 Spieler); fast täglich abgeschlossene Profit-Zyklen, verlorene Auktionen und 10 % Verkäufe ohne bekanntes Ergebnis; offene Positionen; eigene Gebote; je Nutzer und Liga 90 gespeicherte Trader-Runden; je Nutzer andere Stop-, Trailing- und Zeitgrenzen.
  - **Unabhängig nachgerechnet und verglichen:**
    - Statistik `_stats` (Ergebnis, Verkäufe, unbekannte Ergebnisse, Auktionen, Haltedauer);
    - Kapital (W15.24): offene Positionen genau dieser Liga, Preis, eigene Gebote;
    - Ausstiegspläne (W15.25): neueste Runde, Trailing-Stop aus dem echten Höchststand und der Grenze *dieses* Nutzers, Zeitlimit exakt;
    - Cockpit (W15.22): genau die eigenen Ligen und Gebote.
  - **Zeitbudget:** höchstens 3 s je Aufruf. Gemessen (min/max ms) SQLite: Statistik 3/9, Kapital 3/19, Ausstiege 6/14, Cockpit 10/84; PostgreSQL 16: 6/12, 8/15, 12/17, 15/63.
- **Gefundener Fehler (W15.24):** Eine Gewinnposition, die in die beste Elf gerückt war, fehlte in der Effizienzliste, obwohl ihr Kapital weiter gebunden ist. Jetzt wird jede offene Position gelistet, mit „in der Startelf“. Ihr Wert bleibt im Topf Startelf, die Töpfe bleiben disjunkt. Neuer Test in `check_w15_capital`.
- **Nicht ausgeführt:** Lasttest mit gleichzeitigen Nutzern über mehrere Prozesse (dafür gibt es `benchmark_audit.py`, in dieser Welle nicht erneut gelaufen). Kein Test mit realen Exporten.

## W15.29 – Fehler- und Recovery-Tests

- **Test:** `check_w15_recovery` (32 Prüfungen, alles über `httpx.MockTransport`, keine echten Aufrufe).
  - **Geldaktionen** (Gebot, Rückzug, Verkauf an Kickbase) nach 429, 503 und Verbindungsabbruch: genau ein HTTP-Aufruf, danach ein Fehler. Nie eine Wiederholung (S5).
  - **Lesezugriffe:**
    - 429 wartet laut `Retry-After`, höchstens 30 s;
    - 5xx: 1 + 3 Versuche, danach ein Fehler mit Status, keine leeren Daten;
    - ein Verbindungsabbruch wird wiederholt.
  - **Fehlende Felder:**
    - Markt ohne Spielerliste: Fehler;
    - fehlende Spielerfelder: neutrale Standardwerte;
    - unlesbarer Saisonstart: unbekannt;
    - ohne Preis und Marktwert: kein Gebot;
    - nie synchronisiert: Spielplan gilt als veraltet.
  - **Zeitumstellung:**
    - 4000 Zufallszeitpunkte um den 29.03. und 25.10.2026, verglichen mit einer Zählung von Hand: Anzahl der 22-Uhr-Updates bis zur Frist und gültiger Marktwerttag;
    - beide Umstellungsabende einzeln;
    - Frische in UTC über die Umstellungsnacht.
  - **Saisonwechsel:**
    - Neuer Start: Alle Transferlisten werden ab dem neuen Start neu gelesen, nichts gilt als bekannt.
    - Gleiche Saison, vollständig: Bekanntes wird übersprungen.
    - Kein Start: nichts gelesen.
    - Bilanzen zählen ab dem Start (inklusive).
- **Gefundener Fehler:** Ein 429 von Kickbase (Rate-Limit nach allen Wiederholungen bzw. sofort bei Geldaktionen) wurde den Seiten als `400 Error: …` gemeldet. Das Frontend wiederholt 4xx nie, eine Leseseite blieb also auf dem Fehler stehen, und die Meldung klang nach Ablehnung.
  - **Jetzt:** HTTP 502 mit „Kickbase begrenzt gerade die Anfragen. Bitte gleich noch einmal versuchen.“ (`api/routes.py`, `ask_kickbase`).
  - **Abfragen** wiederholen wie bei einem Ausfall höchstens zweimal.
  - **Geldaktionen** (Mutationen, `retry: false`) werden weiterhin nie automatisch wiederholt. Keine Sicherheitsregel ist berührt.
- **Rollback:** Commit zurücknehmen. Keine Daten und kein Schema betroffen.
- **Nicht ausgeführt:** Verhalten bei echtem Kickbase-Rate-Limit (nur simuliert).

## W15.30 – Abschluss-Audit und Release-Doku

- **Bericht:** `RELEASE_W15.md` mit folgendem Inhalt:
  - behobene Fehler;
  - Verhaltensänderungen ohne Flag (nur strenger);
  - neue Flags;
  - Datenbank;
  - Performance vorher/nachher;
  - offene Risiken;
  - nicht ausgeführte Tests;
  - TrueNAS-Upgrade;
  - Validierung mit echten Daten.
- **Gefundener Fehler (W15.03):**
  - `userautomation.settings_revision` hatte in einer **neu angelegten** Datenbank keinen DB-Default.
  - Nach einem Rollback auf die Vorversion schlug dort jedes Anlegen einer Automatik-Zeile fehl (`NOT NULL constraint failed`), z. B. für eine neue Liga.
  - Beim Upgrade einer bestehenden Datenbank war es harmlos, weil `ALTER … DEFAULT 0` greift.
  - **Jetzt:** `server_default 0` im Modell.
  - **Geprüft:**
    - frisch angelegt → Vorversion schreibt;
    - Basis → W15 → Vorversion schreibt;
    - erneutes `init_db`.
  - **Regressionstest** in `check_w15_recovery`; er schlägt ohne den Fix fehl.
- **Performance:**
  - Basis und W15 abwechselnd gemessen, mit Profil der Trader-Runde. Es gibt keine Regression der Runde.
  - Der Markt-Request ist rund 4 ms langsamer (Spielerbewertung).
  - Die Benchmark-Ziele liegen auf diesem Container für **beide** Stände an der Grenze. Zahlen in `RELEASE_W15.md` §6.
- **CI:** `check_w15_longrun` läuft jetzt auch im PostgreSQL-Job.
- **Abschlusslauf lokal (03.12.2026), alles grün:**
  - Ruff, 54 Backend-Skripte, 19 Shadow-Unittests, Migration gegen `ebf50d3`, Export- und Lern-Werkzeug, `benchmark_audit`;
  - PostgreSQL 16: `check_db_paths` 34, `check_w15_settings` 24, `check_w15_emergency`, `check_w15_sample` 11, `check_w15_longrun` 152;
  - Frontend: `tsc`, 35 Tests, Build;
  - UI-Regressionen 38 Screens / 8 Regressionen / 0 Fehler.
- **Bekannte Grenze:** Die Benchmark-Grenzen der Schattenportfolio-Aufholung lagen in Einzelläufen knapp darüber, bei Basis und W15 gleichermaßen (`RELEASE_W15.md` §6/§7).
- **Rollback:**
  - Commit zurücknehmen.
  - Ein bereits angelegtes `server_default` bleibt nur in neu erstellten Datenbanken und stört nicht.
