# Projektstatus Auto-Trader 3.0

**Zuletzt aktualisiert:** 03.12.2026 · **Branch:** `claude/kickbase-insights-w15-y6bq0y` (Welle 15, Basis `8b35ebb` aus `codex/autotrader-3-audit-w14`, gepusht am 03.12.2026 nach Freigabe) · **Audit-Basis W14:** `7c4ba5ce2c2aa3d5aeb1ed3f9e918bb76e502267` · **validierter Quellstand W14:** `917213e`

## Kurzfassung

- Wellen 1–13 sind umgesetzt, dazu die Audit-Welle 14 und Welle 15 (Manager Intelligence & UX), siehe unten. Welle 6 (ChatGPT/Codex, E03.03–E03.09) ist seit `5eaf06b` in diesem Branch zusammengeführt und mit `c39f4fc` abgeschlossen.
- **Ohne geänderte Einstellungen handelt der Trader wie 2.0.**
  - Jede neue Handelslogik steht hinter einem Feature Flag (Standard `off`) oder ist eine Option, die nur vorsichtiger macht.
  - Geprüft wurde das je Welle mit einem Vergleich der geplanten Aktionen zum selben Zeitpunkt, zuletzt vor und nach dem Merge von Welle 6.
- **Vorschau-Image:** `ghcr.io/icebrezzer/kickbase-insights:codex-autotrader-3` (Branch-Tag, nicht `latest`). Für TrueNAS: eigene Instanz mit Datenbankkopie (`RELEASE_CHECKLIST.md`).
- **Empfohlene Freigabe je Liga:**
  1. Flags auf `shadow`: `decision_snapshots`, `flexible_bench`, `scenario_credit`, `conditional_repayment`, `upgrade_financing`, `auction_model_v2`, `early_repayment`, `strategy_rules` (nur mit eingetragenen Regeln sinnvoll), `capital_rotation`, `player_roles`, `shadow_portfolios` (dann Portfolios über die API anlegen).
  2. Nach ≥ 2 Spieltagen einen neuen Export ziehen und auswerten.
  3. Dann `dry_run`, dann `live` in **einer** Liga.

## Welle 15 (Manager Intelligence & UX, Branch `claude/kickbase-insights-w15-y6bq0y`)

- **Stand:** 29 von 30 Paketen `done`, W15.11 `partial` (die reale Lernvalidierung braucht einen Export).
  - Arbeitsliste: `WAVE15.md`.
  - Abschlussbericht mit Fehlerliste, Risiken, Performance, TrueNAS-Upgrade und Validierung mit echten Daten: `RELEASE_W15.md`.
- **Gepusht am 03.12.2026 nach Freigabe; CI grün ([Lauf 47060226770](https://github.com/Icebrezzer/Kickbase-Insights/actions/runs/47060226770), Commit `4ffc0c7`, Image `sha-4ffc0c7`); nicht deployt.** Das Deployment ist weiter freigabepflichtig.
  - Lokal grün: alle Backend-Suites, Shadow-Unittests, Migration, PostgreSQL 16, Frontend (35 Tests, Build) und UI-Regressionen in Chromium.
- **Trader ohne geänderte Einstellungen:** Er handelt wie vorher, nur strenger. Die Gründe:
  - Handelslimits sind min(persönlich, hart), `CLUB_UNKNOWN`;
  - veralteter Spielplan bedeutet keinen Gewinnkauf und keinen Kredit (`DATA_STALE`);
  - prozessübergreifende Handelssperre;
  - PostgreSQL-Lease wird geprüft;
  - genauere Auktionsabrechnung.
- **Neue Flags, alle `off` und nur Anzeige:** `transfer_combinations`, `capital_efficiency`, `exit_strategies`, `strategy_health`.
- **Datenbank:** additiv, Schema-Version unverändert:
  - `userautomation.settings_revision`;
  - `leagueseason.transfers_synced_at`;
  - Tabelle `transfertarget`.
- **Nächste Schritte:**
  1. Freigabe für das Deployment einholen.
  2. Vorschau-Instanz auf TrueNAS (`RELEASE_W15.md` §9).
  3. Nach ≥ 2 Spieltagen Export auswerten und W15.11 abschließen.
  4. Versionsnummer: 3.1.0 (vom Auftraggeber am 03.12.2026 festgelegt).

## Welle 14 (Audit-Stabilisierung, Branch `codex/autotrader-3-audit-w14`)

- Der W14-Stand bei `7c4ba5c` wurde auditiert; der letzte belegbare Commit davor war `fb6ece9`. Auf diesem Branch kamen das blockierende Dependency Gate, der begrenzte Scheduler, Standardisolation der Modelle, altersgewichtete Shadow-Berichte und zwei nutzerrelevante Strategieparameter hinzu. Die Werte sind über API und Einstellungsseite speicherbar; Schema v2 und Versionsvorschau bleiben erhalten.
- CI für Quellstand `917213e`: Backend, Frontend, PostgreSQL, UI-Audit und Image-Build grün; [Workflow-Lauf](https://github.com/Icebrezzer/Kickbase-Insights/actions/runs/46289136121). Der UI-Bericht enthält 117 Ansichten, darunter echte Phone-, iPad- und Desktop-Viewports für den Planer; null Overflow, herausragende Elemente oder Browserfehler.
- Vollständige Demo-Trader-Runde unter zwei blockierten Portfolio-Worker-Slots: 40 Messungen, Median 85,88 ms, p95 196,69 ms, Maximum 219,91 ms. Drei aufgeschobene Portfolios wurden in Folgerunden ohne doppelte Ausführung nachgeholt. Das ist eine Demo-Lastmessung; ein verbindliches p95-Ziel ist noch nicht festgelegt.
- Nachtrag datenabhängige Punkte (`AUDIT_W14.md` Abschnitt 8): Der Export trägt jetzt `learning_data`. `tools/autotrader/learning_data.py` prüft die Abdeckung, kalibriert die Altersgewichtung und spielt ganze Strategien auf Snapshots nach (E11.01). Die realen Exporte reichen nicht (7 bzw. 4 Ausgänge über ~1 Tag, keine Snapshots), deshalb ist nichts aktiviert. Langzeit-Aufholung über 36 h mit Pause: 0 Duplikate, p95 114 ms realistisch und 317 ms unter Last. Das p95-Ziel ist verbindlich (realistisch ≤ 250 ms bei max. 1 s, unter Last ≤ 500 ms bei max. 1,5 s) und wird in der CI geprüft.
- W14.29 (Exporte 01.12.): Shadow Intelligence 2.0 hatte keinen einzigen Snapshot abgerechnet, weil die Transfer-Zuordnung nur 1 s Toleranz hatte. Jetzt sind es 10 Minuten, und alte Zeilen werden einmal neu abgerechnet. Die abgelehnten Fast-Kandidaten lagen in beiden Ligen auf dem Papier im Minus (−9,8 bzw. −13,2 Mio), deshalb keine Lockerung der Mindestrendite.
- W14.30: Ein Kickbase-Angebot ohne Transfer bis 2 Tage nach dem Ende kann als Angebot ohne Käufer zählen; jedes Gebot gilt dann als gewonnen (Flag `inferred_no_buyer`, Standard off, nur Lerndaten). Empfehlung: zuerst `shadow`, nach einem Export prüfen, dann `dry_run`.
- Offen bleiben weiter ≥ 14 Tage Schattenbetrieb mit Snapshots, danach Kalibrierung und Backtest mit echten Daten. Die Planner-Spielerkreise zeigten in den aktuellen Viewports keinen klaren Defekt; die mobile Navigation liegt im ungescrollten Phone-/iPad-Bild über einem Teil des Spielfelds. Es gab keinen Layout-Fix.
- Bis zu einem Image mit 14A/14B sollten `conditional_repayment`, `upgrade_financing`, `capital_rotation` und `bounded_learning` nicht über `shadow` hinaus geschaltet werden.

## Umgesetzte Pakete

| Welle | Pakete | Flags / Optionen | CI |
|---|---|---|---|
| E00 | Projektvorbereitung, Export-Analyse | – | ✅ |
| 1 | E01.00, E01.01, E01.02, E01.04, E05.08, E06.00, E10.00 | `sell_ratio`, `upgrade_cross_position` | ✅ `6250f20` |
| 2 | E01.03, E01.05, E02.01, E02.02, E02.08 | Flag-System | ✅ `d4066f0`, `cedcdab` |
| 3 | E02.03, E02.04, E02.05, E03.01, E03.02 | `decision_snapshots` | ✅ `4709dae` |
| 4 | E05.02, E04.01, E04.03, E04.04, E04.05, E04.06, E04.10 | `flexible_bench`, `scenario_credit`, `conditional_repayment`, `upgrade_financing`, Option `bench_strategy` | ✅ `0ca9a46` |
| 5 | E04.08, E04.09 (Teil 1), E04.07 (Teil 1), E02.06, E02.07, E01.06 | `early_repayment`, Option `credit_utilization` | ✅ `bd247a1` |
| 6 | E03.03–E03.09 (ChatGPT/Codex), zusammengeführt und abgeschlossen von Claude | `decision_snapshots`, Optionen `snapshot_days`, `snapshot_limit` | ✅ `2b9b11d` |
| 7 | E05.03, E07.01, E07.02, E06.02 | `auction_model_v2`, Spielerregeln | ✅ `9727de6` |
| 8 | E02.09 (Teil 1) Strategy Studio, E04.11 (Teil 1) Finanzübersicht | – (Oberfläche) | ✅ `efb33ca` |
| 9 | E08.01 Regelwerk, E08.02/E08.03 Vorlagen, E04.07 Teil 2 (über Regeln) | `strategy_rules` | ✅ `6dc560a` |
| 10 | E06.03 Kapitalrotation, E05.01 Spielerrollen, E05.05 Rollenwechsel; E06.01 auf Welle 12 verschoben | `capital_rotation`, `player_roles` | ✅ `35052ff` |
| 11 | E09.01–E09.06 Schattenportfolios und Champion-Challenger | `shadow_portfolios` | ✅ `35052ff` |
| 12 | E10.01–E10.07 adaptives Lernen, E06.01 variable Haltedauer | `learning_confidence`, `bounded_learning`, `variable_hold`; Server-Schalter Walk-Forward | ✅ `a66e862` |
| 13 | E07.03–E07.05 Auktionen, E11.02–E11.08 Qualitätssicherung (E11.01 teilweise) | `marginal_bid` | ✅ `a66e862` (PostgreSQL-Job grün) |
| UI 2 | E02.09 Teil 2, E04.11 Teil 2, E09.07, E10.08 | – (Oberfläche) | ✅ `a66e862` (Build, Tests, ui-audit) |
| 15 | W15.01–W15.30 (W15.11 teilweise), Details `WAVE15.md`, `RELEASE_W15.md` | `transfer_combinations`, `capital_efficiency`, `exit_strategies`, `strategy_health` (nur Anzeige) | ✅ `4ffc0c7`, `84514ff` |

**Welle 6, Abschluss durch Claude (29.11.2026):**
- Merge der vollständigen Commitfolge (`5eaf06b`).
- Konflikte in `sync/trader.py`, `Automation.tsx` und `CHANGELOG.md` gelöst, beide Seiten erhalten.
- Tests unter Windows lauffähig gemacht.
- Was-wäre-wenn prüft auch `shadowanalysis`/`shadowdaily` auf null neue Zeilen.
- **Gebotsvarianten aus den Aufschlags-Quartilen der Liga** statt ±10.000 € um das Standardgebot (`c39f4fc`). In der Demo spannen sie bis 12,3 Mio. €; ohne 8 Liga-Auktionen gilt das alte Verhalten.
- Details: `WAVE6_HANDOVER.md` (Bericht von ChatGPT, Stand vor dem Merge) und `workpackages/E03-shadow-intelligence.md`.

## Testlage (Basisstand vs. Folgeprüfung, lokal Windows 29.11.2026)

- Volle Suite 27/27 grün (neu: `check_trader_rules` 59, `check_trader_rotation` 56, `check_trader_portfolios` 35 Prüfungen; Planvergleich vor/nach Welle 9, 10 und 11 identisch):
  - Ruff;
  - alle CI-Skripte, darunter `check_trader_safety` (2.121), `check_trader_finance` (636), `check_trader_auctions` (33), `check_strategy_config`, `check_strategy_store`, `check_feature_flags`, `check_trader_reasons`, `check_trader_forecast_quality` und der Smoke-Test;
  - die 13 Welle-6-Tests (`unittest discover -p check_shadow*.py`) und der Aufbewahrungs-Benchmark (100.000 Zeilen, Batch in 61 ms);
  - der Migrationstest gegen `ebf50d3` und die Export-Analyse.
- Lokal nach UI/API-Ergänzung: TypeScript-Check, Vite-Produktionsbuild, 6 Frontend-Tests, `compileall` und `git diff --check` grün. Python-3.10-Installation erfüllt die Backend-Voraussetzung nicht; Backend-/Ruff-/PostgreSQL-Prüfungen liefen daher in CI mit Python 3.13.
- CI für `917213e`: Ruff, Dependency-Policy, Backend-Suite, vollständiger Trader-Runden-Benchmark unter blockierter Demo-Portfolio-Last, Frontend, PostgreSQL, UI-Audit und Image-Build grün. Der Benchmark maß bei 40 Runden ein p95 von 196,69 ms und ein Maximum von 219,91 ms; drei fällige Demo-Portfolios holten ohne Duplikate auf. Ein p95-Ziel oder ein Mehr-Ligen-Dauerbenchmark ist noch offen.
- W14E-Hot-Path-Performance: 1.307 Checks grün; `p_win_v2` (500 Auktionen/1.000 Gebote) 570,4 → 1,6 ms, Best-Elf (18 Spieler/200 Aufrufe) 8,8 → 0,5 ms.
- Der UI-Audit von `917213e` umfasst 117 Ansichten und fünf zusätzliche Planner-Viewport-Screenshots (Phone, iPad, Desktop); Bericht ohne Overflow, herausragende Elemente oder Browserfehler. Die mobilen Navigationsleisten liegen in ungescrollten Screens über dem Spielfeld; das README-Planner-Kreisproblem war im Screenshot nicht eindeutig reproduzierbar.

## Was noch offen ist

| Bereich | Offene Pakete | Kern |
|---|---|---|
| Oberfläche | – (Teil 2 umgesetzt, Abnahme über CI und ui-audit) | Formular, Regeln, Versionsvergleich, Finanzen, Schattenportfolios, Lernen, Gegner und Zeitpunkte |
| Finanzierung, Rest | E04.02 (P2, laut Daten derzeit ohne Nutzen), E04.09 Teil 2 | E04.07 Teil 2 ist seit Welle 9 über Regeln abgedeckt |
| Kader | E05.04, E05.06, E05.07 | E05.04 Upgrade-Ziele mit Finanzierungsplan: W15.21 zeigt Transferziele mit Priorität und Kapitalbedarf, der Finanzierungsplan fehlt. E05.06 adaptive Ersatzbank: offen. E05.07 Gewichte aus dem Schema mit Kalibrierung: offen; W15.20 ist nur eine Anzeige-Bewertung (Rollen seit Welle 10) |
| Trading | E06.04–E06.07 | E06.04 echte Verkaufsquoten auswerten: offen. E06.05 Ausstiegsparameter aus dem Schema je Rolle: offen; W15.25 zeigt die Ausstiegspläne nur an (Flag `exit_strategies`). E06.06 Rendite je Kapital und Zeit: teilweise, W15.24 zeigt sie je offener Position (Flag `capital_efficiency`), je Strategie und im Export fehlt sie. E06.07 portfolioübergreifende Priorisierung: offen (Rotation seit Welle 10) |
| Qualität | E11.01 (Snapshot-Backtest ganzer Strategien), W15.11 (reale Lernvalidierung) | beide brauchen gesammelte Snapshots bzw. einen realen Export |
| Strategie | E08.04, E08.05, E02.10 | E08.04 hängt an E06.07, E08.05 an E10.03; E02.10 (feste Regeln einzeln konfigurierbar) ist `todo`. Regelwerk, Vorlagen und Regel-Editor stehen (Welle 9, Oberfläche Teil 2) |
| Trading, Haltedauer | – | variable Haltedauer seit Welle 12; aus Schattendaten erst, wenn Snapshots gesammelt sind |
| Abschluss-QS | KI-25 | Keine Freigabe für unbeaufsichtigten Live-Betrieb und mehrere Replikate. Der PostgreSQL-Job ist noch informativ (`continue-on-error`), lief aber in beiden W15-Läufen grün; ihn blockierend zu schalten, ist eine eigene Entscheidung. KI-29 ist behoben (W14.21 `434ebb4`) |

## Offene Entscheidungen beim Auftraggeber

MASTERPLAN §7: Risikobereitschaft, Release-Rhythmus und Tag-Pinning, SQLite oder PostgreSQL. Lerndaten bleiben bis zu einer ausdrücklichen, späteren Zustimmung je Nutzer und Liga isoliert.

## Für die nächste KI

1. `AGENTS.md`, dann dieses Dokument, dann `MASTERPLAN.md` (§5 Wellen, §9 Datenbefunde).
2. Lokal: `py -3.12 -m venv`, `pip install ./backend ruff`, Tests wie in `AGENTS.md` §4, zusätzlich `python -m unittest discover -s tests -p "check_shadow*.py"` aus `backend/`.
3. Nur auf ausdrückliche Anweisung pushen (jeder Push baut ein Image). Arbeitsbranch laut Auftrag; Welle 15 liegt auf `claude/kickbase-insights-w15-y6bq0y`.
4. Nach jedem Paket: Eintrag im Paket, diese Datei, `CHANGELOG.md`.
5. Welle 15 zuerst über `RELEASE_W15.md` lesen; offene Punkte dort in §7 und §8.
