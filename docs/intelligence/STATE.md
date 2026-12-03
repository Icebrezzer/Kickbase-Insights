# Stand Kickbase Insights 4.0

**Aktualisiert:** 03.12.2026 · **Welle:** 16 · **Integrator:** C (Übernahme, `DECISIONS.md` ID-02) · **Integrationsbranch:** `codex/intelligence-4` (lokal, nicht gepusht) · **Basis:** `4ffc0c7` (M15)

## Welle 16 – Manager Intelligence Foundation

| Paket | Zuständig | Status | Notiz |
|---|---|---|---|
| W16.01 Architektur und Bestand | C für G | done | Bestand unten, Verträge in `CONTRACTS.md` |
| W16.02 Manager DNA | C für G | done | `core/manager_dna.py`, `sync/manager_dna.py`, Tabelle `managerprofile` |
| W16.03 Strategie-Mapping | C für G | done | `POST /manager-dna/mapping`, nur Vorschau |
| W16.04 Recommendation Contract | C für G | done | `core/recommendation.py`, `GET /recommendations` |
| W16.05 Manager-DNA-Editor | C | review | `components/ManagerDnaCard.tsx`; Frontend-Build und -Tests **nicht ausgeführt** (kein Node lokal) |
| W16.06 Action Center | C | review | `lib/actions.ts`, `pages/Dashboard.tsx`; wie W16.05 |
| W16.07 Mehr-Ligen-Übersicht | C | review | Backend getestet; Frontend wie W16.05 |
| W16.08 Integration und Abnahme | I (C) | blocked | Backend vollständig grün; offen: Frontend-Build, `npm test`, UI-Audit (CI) |

## E00-P – Koordination der Agenten

P00.01–P00.07 `done` (`7ea3e2f`). Paketstatus maschinenlesbar: `python tools/agents.py status`; Protokoll: `coordination/README.md`; Regeln: `AGENTS.md` §7. Diese Tabelle ist die Kurzfassung, verbindlich sind die Paketdateien.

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

## Blocker

- Frontend-Build, `npm test` und UI-Regressionen wurden nicht ausgeführt: lokal ist kein Node installiert. Erst danach W16.05–07 auf `done` und Gate M16.
- W15.11 bleibt `partial` (realer Export fehlt), betrifft W16 nicht.
