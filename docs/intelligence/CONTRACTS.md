# Verträge Kickbase Insights 4.0

Verbindlich ab Welle 16. Änderungen nur additiv; Felder und Codes werden nie umbenannt. Alle Endpunkte unter `/api`, Liga per Query `league` (Standard: bevorzugte Liga), nur Ligen des Nutzers (sonst 404). Geld in ganzen Euro, Zeiten ISO 8601 UTC, unbekannt = `null` (nie 0).

## Manager DNA (W16.02) – `core/manager_dna.py`, `sync/manager_dna.py`

```
Dna = { dna_version: 1, goal: "title"|"top"|"midfield"|"fun",
        risk, points_focus, capital_growth, squad_stability: int 0..100 }   # 50 = neutral
```

| Endpunkt | Antwort |
|---|---|
| `GET /manager-dna/schema` | Ziele, Merkmale mit `min/max/default/low/high/text`, Vorlagen (`safe`, `balanced`, `points`, `investor`), `mapped`, `not_mapped` |
| `GET /manager-dna` | `{version, stored, dna, label, conflicts[], history[]}`; ohne Speicherung `version 0`, Standard-DNA |
| `PUT /manager-dna` | Body `{dna, expected_version, created_by?: "editor"\|"preset", note?}` → neue Version. 409 bei veralteter Version, 422 mit `detail.errors[{path, message}]`, dann wird nichts gespeichert |

Je Nutzer und Liga getrennt, versioniert, append-only (Tabelle `managerprofile`, ohne Schema-Version). Die DNA ändert keinen Handel.

## Strategie-Mapping (W16.03)

`POST /manager-dna/mapping` Body `{dna?}` (ohne: gespeicherte DNA) →
`{base_version, config, valid, errors[], changes[{path, text, unit, before, after, trait, riskier, overrides_manual}], conflicts[{code, text, paths?}], not_mapped[]}`.

- Nur Vorschau. Übernahme ausschließlich über `POST /automation/trader/config/activate` mit `config` und `expected_version = base_version` (bestehender, versionierter Weg).
- Je Einstellung: 0 = Profil `conservative`, 50 = Standard, 100 = Profil `aggressive` (`core.trader.PROFILES`), Geld auf 10.000 € gerundet.
- Nie gemappt: Kredit, Kreditauslastung, Tageslimits, Sperren, Spieltagsregeln.
- Konflikt-Codes: `DNA_GROWTH_NEEDS_RISK`, `DNA_POINTS_VS_GROWTH`, `DNA_STABILITY_VS_GROWTH`, `RISK_INCREASE`, `OVERRIDES_MANUAL`.

## Recommendation (W16.04) – `core/recommendation.py`

```
Recommendation = {
  contract_version: 1, id,                 # id = Deduplizierungsschlüssel (gleiches Problem, gleiche id)
  scope: {user_id, league_id, season},
  kind: buy|sell|hold|wait|repay|lineup|check_data|review_settings|review_bids,
  reason_code,                             # GROSSBUCHSTABEN, stabil
  priority: 1|2|3,                         # dringend, wichtig, Hinweis
  title, reason,
  as_of, valid_until,                      # Datenstand, Gültigkeit; null = unbekannt
  evidence: confirmed|computed|estimated|unknown,
  expected_effect: {money, points} | null,
  uncertainty: string | null,
  alternatives: [{title, reason, target}],
  blocked_by: [reason_code],
  depends_on: [data_quality area key],
  config_version, dna_version,
  target: {route, params, label} | null    # Deep Link
}
```

- `GET /recommendations` → Liste je Liga, nach Priorität sortiert und dedupliziert.
- Datenqualität (W15.10): Ein nicht frischer Bereich in `depends_on` setzt `evidence = unknown` und ergänzt `DATA_BLOCKING` (sicherheitsrelevant) oder `DATA_STALE`.
- Codes Server: `BALANCE_NEGATIVE`, `BALANCE_UNKNOWN`, `BIDS_OVER_BALANCE`, `UNSETTLED_ACTIONS`, `DATA_BLOCKING`, `DATA_STALE`, `DNA_MISSING`, `DNA_CONFLICT`.
- Codes, die der Browser für seine W15.18-Quellen vergibt (bis W21 sie serverseitig erzeugt): `LINEUP_GAPS`, `BETTER_ELEVEN`, `LINEUP_CHECK`, `DEADLINE_SOON`, `SALES_NEEDED`, `TRADER_PAUSED`, `TRADER_BLOCKED`, `SYNC_FAILED`, `BID_ENDING`.

## Cockpit (W16.07)

`GET /cockpit` je Zeile zusätzlich `dna: {version, stored, label, goal, goal_label}` und `recommendations: {"1": n, "2": n, "3": n}`. Bestehende Felder unverändert.

## Squad Intelligence (W17.01–W17.04) – `core/squad_intel.py`

`GET /squad-intelligence` (je Liga, nur Analyse):

```
{
  assessment: {formation, eleven: [player_id], empty_slots, points,          # nächster Spieltag
    reliability: {mean_play_probability | null, unsure: [id], unknown: n},   # unknown = ohne Einsatzdaten, nie sicher
    coverage: [W15.21-Positionszeile],
    value: {squad, eleven, bench_share | null, points_per_million | null},
    certainty: hoch|mittel|niedrig|unbekannt, thin_data: [id]},
  weaknesses: [{code, severity: 1|2|3, text, position?, team_id?, players?}],  # schwerste zuerst
  forecast: [{matchdays: 1|3|5, points | null, per_matchday | null, missing_matches, complete}],
  targets: [{player_id, position, team_id, tier: 0..3, reasons: [code], points, gain, price, listed,
             priority, play_probability, gain_per_million}],                   # Markt + Watchlist
  development_plan: {horizon: 3, budget | null, steps: [{rank, code, position | null, reason, target_ids: [id],
                     estimated_gain | null, estimated_cost | null}], assumptions},          # W17.05, je Schwachstelle
  transfer_chains: {horizon: 1, blocked: [code], excluded_targets: [{player_id, reasons}],
                    scenarios: [{rank, buy_ids, sell_ids, total_cost, sale_proceeds, net_cost, expected_gain,
                                 budget_after, budget_status: within_budget|over_budget|unknown, feasible, blocked}],
                    assumptions},                                                         # W17.06, nur What-if
  rank_horizon: 3, assumptions: [text], names, teams, at
}
```

- Schwachstellen-Codes: `POSITION_GAP`, `NO_RESERVE`, `WEAK_POSITION`, `UNSURE_STARTERS`, `CLUB_DEPENDENCY`, `VALUE_CONCENTRATION`, `THIN_DATA`.
- Ziel-Codes: `FILLS_GAP` (tier 0), `ADDS_RESERVE` (1), `UPGRADES_WEAK_POSITION` (2), `UPGRADES_STARTER` (3); Zusätze `WISH_PLAYER`, `OVER_BUDGET`, `UNKNOWN_PRICE`, `UNKNOWN_FORM`, `ADDS_CLUB_DEPENDENCY`, `THIN_DATA`.
- Transferketten (W17.06) nutzen die Grenzen von W15.23 (`core/combinations.py`); geschützte Spieler (Spielerregeln `never_sell`, `rescue_only`) werden nie verkauft. Ziele ohne Preis, Form oder Verein stehen in `excluded_targets` (`UNKNOWN_PRICE`, `UNKNOWN_FORM`, `UNKNOWN_TEAM`); ein eigener Spieler ohne Verein blockiert alle Szenarien (`blocked: [UNKNOWN_TEAM]`).
- `gain` = Punkte in `rank_horizon` Spielen über dem schwächsten Stammspieler der Reihe; unbekannte Form (keine oder leere Spielserie, W17.10) → `gain: null`, Rang zuletzt in der Gruppe.
- Fehlen Spiele im Spielplan, ist der Horizont `complete: false`, `missing_matches` zählt sie; nichts wird aufgefüllt.

## Trading Intelligence (W18.01–W18.05)

`GET /trading-intelligence?league=<id>` liefert die Analyse für die gewählte Liga. Ohne `league` gilt die bevorzugte Liga. Das Response-Schema ist die Frontend-Basis für W18.07 und W18.08:

```
{
  contract_version: 1, league_id, as_of, stage: "shadow", shadow_only: true,
  names: { [player_id]: string },
  market_phase: {
    phase: between_matchdays|pre_matchday|matchday|post_matchday|unknown,
    evidence: computed|unknown, as_of, next_kickoff, hours_to_next_kickoff,
    matches_total, matches_started, matches_finished, matches_pending
  },
  portfolio_risk: {
    status: ready|unknown, market_value, holdings,
    player_concentration: Concentration, team_concentration: Concentration,
    position_concentration: Concentration,
    availability: { unlikely_play_threshold, low_probability_value_share,
                    unknown_probability_value_share, known_value_weighted_play_probability }
  },
  capital_allocation: {
    status: ready|unknown|reserve_unmet, budget, reserve, available, reserve_shortfall,
    allocated, remaining, risk_adjusted_points,
    selected: [{ player_id, cost, expected_points, play_probability, risk }]
  },
  capital_efficiency: {
    status: ready|unknown, risk_adjusted_points_per_million, capital_utilization, unallocated
  },
  trade_priorities: [{ priority, player_id, cost, risk_adjusted_points,
    risk_adjusted_points_per_million, team_hhi_after, position_hhi_after,
    concentration_delta, selected_for_shadow, shadow_only: true }],
  exit_optimization: {
    status: ready|unknown, shadow_only: true, mutually_exclusive: true,
    budget, reserve, sale_ratio, portfolio_risk_before,
    options: [{ player_id, replacement_id, reason_code, sale_proceeds, replacement_cost,
      budget_after, risk_adjusted_points_before, risk_adjusted_points_after,
      risk_adjusted_points_gain, efficiency_before, efficiency_after,
      portfolio_risk_after, selected, shadow_only: true }],
    skipped: [{ player_id, reason_code }]
  }
}
Concentration = { hhi: number|null, top_share: number|null, known_value_share: number|null,
                  unknown_value_share: number|null, groups: [{id, value, share}] }
```

All money values are whole euros; candidate costs are rounded up to the next 10,000 € bid step before simulation. Probabilities, shares and HHI values are in `[0, 1]`; expected points and efficiency are numeric. Unavailable inputs stay `null` and never become zero. `names` can omit unknown names; clients fall back to `player_id`. Exit options are mutually exclusive single-player scenarios; only one option is marked `selected`. `GET /trading-intelligence` is implemented in `api/intelligence.py` on the integration branch. It is read-only: it does not place, persist, or modify bids or sales, and the trader never consumes these priorities.

## W18.10 · Kaufplaner

`GET /api/planner/buys` ergänzt je Option `starter` (bool), `replaces` (Liste der Namen bisheriger Starter) und `formation` (neue Formation oder null). Vergleich jeweils einzeln gegen die beste verfügbare Elf. `pointsGain` enthält nur die erwartete Punktedifferenz ohne Platzbonus. Blockaden bleiben separat.

## W18.11 · Markt und Trader

- `/market` liefert je Angebot `marketCheckedAt` und `historyPending`. Die Zeit bezieht sich auf den Markt, andere Daten können älter sein.
- `/automation/trader` ergänzt `awaitingResult` bei abgelaufenen offenen Geboten mit bekanntem Auktionsende.
- `/automation/trader/dashboard` ergänzt `stats.trading_result` und `stats.squad_result` für bekannte Verkaufsergebnisse. Kandidaten enthalten optional `expires_at`, `chain` und `shadow_estimate`. Die Vergleichsprognose verwendet mindestens 30 Beobachtungen je Liga, Preisklasse, Richtung und Horizont aus den letzten 30 Marktwerttagen. Sie steuert keine Gebote.
- Risikocodes für gekoppelte Aktionen sind TARGET_MISSING, TARGET_BLOCKED und SALE_BLOCKED. CHAIN_COST bezeichnet eine unzureichende Marge nach Wechselkosten.

## W18.12–14 · Betrieb

- GET /api/health gibt bei laufender HTTP-API 200 zurück. GET /api/ready prüft, ob die Datenbank die erwartete Schemaversion liefert (200 oder 503). Keine externen Aufrufe, keine Anmeldung.
- GET /api/monitoring?league=ID verlangt eine gültige Sitzung und Mitgliedschaft. Ohne ID gilt die bevorzugte Liga. sync und trader liefern at und status (fresh, missing, stale). Der Sync gilt nach zwölf Stunden als veraltet, die Trader-Runde nach drei Intervallen. Bei deaktiviertem Trader oder inaktiver Mitgliedschaft gilt disabled. live_configured beschreibt die Einstellung. Ein frischer Zeitstempel belegt eine protokollierte Runde, keinen erfolgreichen Handel.
- database enthält pro Prozess seit Start aggregierte Zähler sqlite_locks, touch_deferred, slow_writes und trade_write_retries. Es werden keine Benutzerkennungen oder Handelsdaten veröffentlicht. Bei nicht prüfbarer Sitzung antwortet die API mit 503.
- Mit `python tools/deployment_smoke.py 8011` am Host beide öffentlichen Endpunkte prüfen. Nach 90 Sekunden ohne Erfolg schlägt die Prüfung fehl.
