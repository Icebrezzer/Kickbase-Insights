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
