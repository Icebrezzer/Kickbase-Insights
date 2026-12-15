# Stand Kickbase Insights 4.0

**Aktualisiert:** 07.12.2026 · **Welle:** 18 · **Integrator:** G · **Integrationsbranch:** `codex/intelligence-4` · **M17-Release-Kandidat:** `965c352` (CI grün, nicht deployed)

## W18.12–14 · 15.12.2026 · Produktionshotfix

Die Stände ec630ae (Healthcheck), e0305e0 (SQLite und Handelsjournal) und f69f068 (Monitoring) bauen aufeinander auf. Keine Migration. Vor dem Update einen konsistenten Datenstand samt Schlüssel sichern. Nur eine Instanz betreiben. Bei Problemen nach Handelsabgleich auf den vorherigen SHA-Tag mit unverändertem Datenvolume zurückgehen. Keine Prüfung auf dem produktiven N100.

## W18.11 · 14.12.2026 · lokal im Review

`3c53e5c` koppelt Platzverkäufe mit dem Folgegebot. Die Risikoprüfung verwirft bei Ablehnung beide Schritte und prüft nachfolgende Aktionen erneut. Nach einem bestätigten Verkauf wird nur das verknüpfte Gebot unter neuer Sperre und mit frischen Daten erneut geprüft. Ein Zuschlag ist weiterhin ungewiss.

Marktbeobachtung und Trader übernehmen neue Angebote vor dem Vollsync. Vergleichsprognosen bleiben rein informativ. Das Reserve-Szenario unter Auto-Trader → Strategie → Konfiguration verändert keine aktiven Werte. Keine Migration und kein Deployment.

## W18.10 · 14.12.2026 · lokal im Review

`9d6a45d` ergänzt Positionsbedarf, Kaufgründe und Navigation. Demo-Markt vollständig (18/18 IDs), Live-Abgleich wegen HTTP 429 offen. Keine Änderung der Handelsausführung. Kein Deployment.

## Welle 17 – Squad Intelligence

| Paket | Zuständig | Status | Notiz |
|---|---|---|---|
| W17.01 Kaderbewertung | C für G | done | `core/squad_intel.py` `assess`, `GET /squad-intelligence` |
| W17.02 Schwachstellen | C für G | done | `weaknesses`, stabile Codes |
| W17.03 Mehrspieltag-Prognose | C für G | done | `forecast`, `MatchContext.expectation_series` |
| W17.04 Transferziel-Ranking | C für G | done | `rank_targets`, Markt und Watchlist |
| W17.05 Kaderentwicklungsplan | G | done | `development_plan` (`f7ad716`) |
| W17.06 Transferketten | G | done | `transfer_chains` über W15.23 (`622a935`) |
| W17.07 Squad-Cockpit | C | done | `components/SquadCockpitCard.tsx`; CI-Lauf 47132191886 auf `90880c3` grün (frontend, ui-audit) |
| W17.08 Kaderplaner | C | done | `components/SquadPlannerCard.tsx`; CI-Lauf 47313207689 auf `965c352` grün |
| W17.09 Abnahme M17 | I (C) | done | Gate M17 bereit, Release-Kandidat `965c352`, nicht deployt |
| W17.10 Review-Finding leere Spielserie | C | done | aus G-Review W17.04 |

## Welle 18 – Trading Intelligence 4.0

| Paket | Zuständig | Status | Notiz |
|---|---|---|---|
| W18.01 Kapitalallokation | G | done | `core/capital_allocation.py`, risiko-adjustierte 0/1-Allokation, nur Vorschau (`5a39a0f`, integriert `f8946d3`) |
| W18.02 Kapitaleffizienz | G | done | `core/capital.py`: Rendite pro Mio. € und Kapitalnutzung (`57d6b23`, integriert `5c3b3f2`) |
| W18.03 Marktphasen | G | done | `core/market_phase.py`: schedule-based phases; missing timestamps remain unknown (`df1f2c6`, integriert `0466e98`) |
| W18.04 Portfolio-Risiko | G | done | `core/portfolio_risk.py`: Team-/Positionskonzentration und bekannte/unbekannte Einsatzwahrscheinlichkeit (`b4cf90d`, integriert `9024037`) |
| W18.05 Handelsprioritäten (Shadow) | G | done | `core/trade_priorities.py`: Rendite-Ranking mit Budget-, Marktphasen- und Konzentrationskontext; nur Analyse (`398b347`, integriert `e9ed6c7`) |
| W18.06 Exit-Optimierung | G | done | `core/exit_optimizer.py`: sichere, gegenseitig ausschließende Ersatzszenarien im Shadow-Modus (`be39389`, integriert `a6d2d70`) |
| W18.07 Opportunity Scanner | C | done | `OpportunityScannerCard` auf der Marktseite; integriert inkl. Ruff-Fix in `3435eb5`; GitHub Actions Lauf `47338389030` grün |
| W18.08 Marktbarometer | C | done | `MarketBarometerCard` auf der Marktseite; CI #80 (`47812287079`) grün nach UI-Nachbesserung |
| W18.09 Abnahme M18 | I (G) | done | Backend-Smoke-Test für `/trading-intelligence` und Gebotsschritt-Rundung grün in CI #81 (`47817368529`); M18 release-ready auf `c968cb9`, nicht deployed |

Verbindliche Details und Dateizuständigkeiten stehen in `coordination/tasks/W18.*.json`.

## Welle 16 – Manager Intelligence Foundation

| Paket | Zuständig | Status | Notiz |
|---|---|---|---|
| W16.01 Architektur und Bestand | C für G | done | Bestand unten, Verträge in `CONTRACTS.md` |
| W16.02 Manager DNA | C für G | done | `core/manager_dna.py`, `sync/manager_dna.py`, Tabelle `managerprofile` |
| W16.03 Strategie-Mapping | C für G | done | `POST /manager-dna/mapping`, nur Vorschau |
| W16.04 Recommendation Contract | C für G | done | `core/recommendation.py`, `GET /recommendations` |
| W16.05 Manager-DNA-Editor | C | done | `components/ManagerDnaCard.tsx` |
| W16.06 Action Center | C | done | `lib/actions.ts`, `pages/Dashboard.tsx` |
| W16.07 Mehr-Ligen-Übersicht | C | done | `components/CockpitCard.tsx`, `/api/cockpit` |
| W16.08 Integration und Abnahme | I (C) | done | CI-Lauf 47116767188 auf `0a18323` grün (backend, postgres, frontend, ui-audit, image) |

## E00-P – Koordination der Agenten

P00.01–P00.07 `done` (`7ea3e2f`); P00.08 gemeinsame Inbox und Status in `.git/agents/` (alle Worktrees sofort, kein Merge nötig). Paketstatus maschinenlesbar: `python tools/agents.py status`; Protokoll: `coordination/README.md`; Regeln: `AGENTS.md` §7. Diese Tabelle ist die Kurzfassung, verbindlich sind die Paketdateien.

## Bestand (W16.01): gemeinsame Komponenten des Masterplans

| Komponente | Vorhanden in | Stand |
|---|---|---|
| ManagerProfile | `core/manager_dna.py`, Tabelle `managerprofile` | neu W16.02 |
| LeagueContext | `api/routes.py` `league_overview`, `LeagueIdDep`; Trennung je `user_id`/`league_id` | W15.02/W15.22 |
| DataQuality | `core/data_quality.py`, `GET /data-quality` | W15.10 |
| PlayerAssessment | `core/player_rating.py`, `core/coach.py` | W15.20 |
| Recommendation | `core/recommendation.py` | neu W16.04 |
| ScenarioResult | What-if (`/automation/trader/whatif`), `core/combinations.py` | W15.23 |
| DecisionSnapshot | Tabelle `decisionsnapshot`, `core/shadow_intelligence.py` | E03 |
| StrategyVersion | `sync/strategy.py`, Tabelle `strategyconfig` | E02.03 |
| EvidenceLevel | Auktionen: `lib/evidence.ts` (W15.07); Empfehlungen: `recommendation.EVIDENCE_LEVELS` | W15.07/W16.04 |

## Gate M16 – Manager Core

`release-ready --gate M16`: bereit. Release-Kandidat `0a18323`, nicht deployt. Handelsverhalten ohne Freigabe unverändert (DNA und Mapping ändern nichts, Übernahme nur bestätigt). Nächste Welle: 17 (ungerade, Integrator claude).

## Blocker

- W15.11 bleibt `partial` (realer Export fehlt), betrifft M18 nicht.
- G-Integration auf `codex/intelligence-4` gepusht (`c968cb9`); M18 nicht deployed.
