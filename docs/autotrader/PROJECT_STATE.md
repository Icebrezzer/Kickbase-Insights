# Projektstatus Auto-Trader 3.0

**Zuletzt aktualisiert:** 29.11.2026 · **Branch:** `codex/autotrader-3` · **Basis:** `4b85715` (`codex/autotrader-2-audit`)

## Kurzfassung

- Wellen 1–13 sind umgesetzt. Welle 6 (ChatGPT/Codex, E03.03–E03.09) ist seit `5eaf06b` in diesem Branch zusammengeführt und mit `c39f4fc` abgeschlossen.
- **Ohne geänderte Einstellungen handelt der Trader wie 2.0.**
  - Jede neue Handelslogik steht hinter einem Feature Flag (Standard `off`) oder ist eine Option, die nur vorsichtiger macht.
  - Geprüft wurde das je Welle mit einem Vergleich der geplanten Aktionen zum selben Zeitpunkt, zuletzt vor und nach dem Merge von Welle 6.
- **Vorschau-Image:** `ghcr.io/icebrezzer/kickbase-insights:codex-autotrader-3` (Branch-Tag, nicht `latest`). Für TrueNAS: eigene Instanz mit Datenbankkopie (`RELEASE_CHECKLIST.md`).
- **Empfohlene Freigabe je Liga:**
  1. Flags auf `shadow`: `decision_snapshots`, `flexible_bench`, `scenario_credit`, `conditional_repayment`, `upgrade_financing`, `auction_model_v2`, `early_repayment`, `strategy_rules` (nur mit eingetragenen Regeln sinnvoll), `capital_rotation`, `player_roles`, `shadow_portfolios` (dann Portfolios über die API anlegen).
  2. Nach ≥ 2 Spieltagen einen neuen Export ziehen und auswerten.
  3. Dann `dry_run`, dann `live` in **einer** Liga.

## Welle 14 (Audit-Stabilisierung, Branch `codex/autotrader-3-audit-w14`)

- 14A (Finanzsicherheit) und W14.04 (Lern-Rollback) umgesetzt und gepusht, CI grün (`6446933`). 14C (W14.06–W14.10) und W14.21 (KI-29) gepusht. Rest von 14B und 14D gepusht. 14E gepusht. 14F (UI, Review, Abschlussregression, Bericht) lokal fertig, Suite 36/36 zweimal grün. Offen: W14.16-Umsetzung, Lastbegrenzung der Portfolios, E11.01. Abschlussbericht: `AUDIT_W14.md` Abschnitt 7. Befunde und Nachweise: `AUDIT_W14.md`; Pakete: `workpackages/W14-stabilization.md`.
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

**Welle 6, Abschluss durch Claude (29.11.2026):**
- Merge der vollständigen Commitfolge (`5eaf06b`).
- Konflikte in `sync/trader.py`, `Automation.tsx` und `CHANGELOG.md` gelöst, beide Seiten erhalten.
- Tests unter Windows lauffähig gemacht.
- Was-wäre-wenn prüft auch `shadowanalysis`/`shadowdaily` auf null neue Zeilen.
- **Gebotsvarianten aus den Aufschlags-Quartilen der Liga** statt ±10.000 € um das Standardgebot (`c39f4fc`). In der Demo spannen sie bis 12,3 Mio. €; ohne 8 Liga-Auktionen gilt das alte Verhalten.
- Details: `WAVE6_HANDOVER.md` (Bericht von ChatGPT, Stand vor dem Merge) und `workpackages/E03-shadow-intelligence.md`.

## Testlage (29.11.2026, lokal Windows/Python 3.12)

- Volle Suite 27/27 grün (neu: `check_trader_rules` 59, `check_trader_rotation` 56, `check_trader_portfolios` 35 Prüfungen; Planvergleich vor/nach Welle 9, 10 und 11 identisch):
  - Ruff;
  - alle CI-Skripte, darunter `check_trader_safety` (2.121), `check_trader_finance` (636), `check_trader_auctions` (33), `check_strategy_config`, `check_strategy_store`, `check_feature_flags`, `check_trader_reasons`, `check_trader_forecast_quality` und der Smoke-Test;
  - die 13 Welle-6-Tests (`unittest discover -p check_shadow*.py`) und der Aufbewahrungs-Benchmark (100.000 Zeilen, Batch in 61 ms);
  - der Migrationstest gegen `ebf50d3` und die Export-Analyse.
- Frontend lokal **nicht** gebaut (kein Node); das übernimmt die CI.
- Bekannt: KI-29, ein seltener Start-Wettlauf im Smoke-Test (Login und Sync legen gleichzeitig den Nutzer an).

## Was noch offen ist

| Bereich | Offene Pakete | Kern |
|---|---|---|
| Oberfläche | – (Teil 2 umgesetzt, Abnahme über CI und ui-audit) | Formular, Regeln, Versionsvergleich, Finanzen, Schattenportfolios, Lernen, Gegner und Zeitpunkte |
| Finanzierung, Rest | E04.02 (P2, laut Daten derzeit ohne Nutzen), E04.09 Teil 2 | E04.07 Teil 2 ist seit Welle 9 über Regeln abgedeckt |
| Kader | E05.04, E05.06, E05.07 | Upgrade-Watchlist, adaptive Ersatzbank, erweiterte Bewertung (Rollen seit Welle 10) |
| Trading | E06.04–E06.07 | Haltedauer aus Schattendaten, Ausstiegsstrategien, Rendite je Kapital und Zeit (Rotation seit Welle 10) |
| Qualität | E11.01 (Snapshot-Backtest ganzer Strategien) | braucht gesammelte Snapshots |
| Strategie | E08.04, E08.05, E02.10 | Regelwerk, Vorlagen und Regel-Editor stehen (Welle 9, Oberfläche Teil 2) |
| Trading, Haltedauer | – | variable Haltedauer seit Welle 12; aus Schattendaten erst, wenn Snapshots gesammelt sind |
| Abschluss-QS | KI-29 | seltener Start-Wettlauf im Smoke-Test; PostgreSQL-Job informativ bis mehrmals grün |

## Offene Entscheidungen beim Auftraggeber

MASTERPLAN §7: Risikobereitschaft, globales Lernen, Release-Rhythmus und Tag-Pinning, SQLite oder PostgreSQL.

## Für die nächste KI

1. `AGENTS.md`, dann dieses Dokument, dann `MASTERPLAN.md` (§5 Wellen, §9 Datenbefunde).
2. Lokal: `py -3.12 -m venv`, `pip install ./backend ruff`, Tests wie in `AGENTS.md` §4, zusätzlich `python -m unittest discover -s tests -p "check_shadow*.py"` aus `backend/`.
3. Nur auf ausdrückliche Anweisung pushen (jeder Push baut ein Image). Nur ein Branch für die Arbeit: `codex/autotrader-3`.
4. Nach jedem Paket: Eintrag im Paket, diese Datei, `CHANGELOG.md`.
