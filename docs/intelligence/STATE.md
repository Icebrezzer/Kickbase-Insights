# Stand Kickbase Insights 4.0

**Aktualisiert:** 03.12.2026 · **Welle:** 17 abgeschlossen (M17 bereit), nächste 18 mit Integrator G · **Integrator:** C (Übernahme, `DECISIONS.md` ID-02) · **Integrationsbranch:** `codex/intelligence-4` (gepusht 03.12.2026 nach Freigabe) · **Basis:** `4ffc0c7` (M15)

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

- W15.11 bleibt `partial` (realer Export fehlt), betrifft W16 nicht.
- gpt hat W16.01–04 gegengelesen (`540c5b0`, `HANDOVER_GPT.md`); beide Findings (DNA-Ziel falschen Typs → 500, Codes mit Leerzeichen) sind behoben. W17.01–04 von C übernommen, Review angefragt.
