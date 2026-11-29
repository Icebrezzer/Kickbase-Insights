# Welle 14 – Audit-Befunde und Stabilisierung

Branch `codex/autotrader-3-audit-w14`, abgezweigt von `b14766c`. Dieser Stand entspricht dem auditierten Commit `a66e862` plus einem reinen Doku-Commit.

Den vollständigen Auditbericht vom 29.11.2026 habe ich nicht vorliegen. Die Befund-IDs stammen aus dem Auftrag „Welle 14“. Für die P2-Befunde, die dort nur über ihr Arbeitspaket beschrieben sind, habe ich den Inhalt aus der Paketbeschreibung abgeleitet.

## 1. Ausgangsbasis (W14.00)

- **Tests auf `b14766c`:**
  - Die volle lokale Suite ist grün (31/31; Windows, Python 3.12).
  - Die CI ist grün für `a66e862`: Backend, Frontend, ui-audit, PostgreSQL und Image (Run 46253043918).
  - Bekannt vorher: KI-29, ein seltener Start-Wettlauf im Smoke-Test.
- **Benchmark `benchmark_audit.py`:**

  | Stand | Planung (Median) | SQL-Abfragen | Anfragen/s | p95 | Fehler |
  |---|---|---|---|---|---|
  | vor W14 (29.11.) | 106 ms | 53 | 177 | 54 ms | 0 |
  | nach 14A/14B | 106 ms | 53 | 168 | 66 ms | 0 |

  Die Planung ist unverändert. Die Anfrage-Zahlen schwanken zwischen den Läufen auf demselben Rechner.
- **Reproduktion:** Jeder bestätigte P0-Befund wurde zuerst am alten Code gezeigt, mit den Szenarien R1–R7 in `tests/check_w14_finance.py`. Am alten Code wurden alle diese Gebote fälschlich freigegeben.
- **Ressourcen:** Speicherverbrauch und Datenbankgröße wurden in 14A noch nicht gemessen. Das folgt mit W14.19/W14.20 (Welle 14E).

## 2. Befunde

| ID | Paket | Status | Kurzbefund | Nachweis |
|---|---|---|---|---|
| P0.01 | W14.01 | **bestätigt, behoben** | Eine bedingte Sicherheit gab Geld frei, auch bei Kreditmodus 0/1 (Gewinnkauf), in der letzten Stunde und über dem Kickbase-Maximalgebot. `credit_utilization` galt nur für den Kredit. | R1–R4 in `check_w14_finance.py` |
| P0.02 | W14.02 | **bestätigt, behoben** | Ein Bankspieler konnte im Kredit (Liquidation) **und** als Rotations-Sicherheit zählen. Spieler, die offene Gebote früherer Runden absichern, wurden für den Kredit erneut verkauft. | R5, Register-Eigenschaftstest, Smoke |
| P0.03 | W14.03 | **bestätigt, behoben** | Der Überschuss einer Sicherheit finanzierte ein anderes Gebot. Ging die eigene Auktion verloren, blieb das andere Gebot unfinanziert (Minus zum Anpfiff). Die Zahl der nötigen Verkäufe vor der Tilgungsphase wurde nicht geprüft. | R6, R7, Prüfung aller Gewinn/Verlust-Kombinationen (2.000 Zufallsfälle) |
| P0.04 | W14.04 | **bestätigt, behoben** | Die Rücknahme aktivierte die ganze alte Version, manuelle Änderungen gingen verloren. Ein fehlgeschlagener Rollback wurde als erfolgreich gemeldet. Ein Absturz zwischen den Schreibschritten hinterließ verwaiste Referenzen. | `check_w14_learning.py` (11 Szenarien) |
| P1.08 | W14.05 | **bestätigt, behoben** | Die Revalidierung verglich nur Art, Zweck, Spieler und Preis und führte dann die ursprüngliche Aktion mit veralteter Finanzierung aus. Optionen und Regeln wurden getrennt geladen. | `check_audit_regressions.py` |
| P1.03 | W14.07 | bestätigt (Code gelesen), offen | Offene virtuelle Gebote zählen nur, solange die Listung sichtbar ist. | – |
| P1.05 | W14.08 | bestätigt (Code gelesen), offen | Die Lernvorschläge nutzen nur `ShadowTrade`. | – |
| P1.02 | W14.10 | bestätigt (Code gelesen), offen | `profit_rank`, Snapshots und Portfolios rechnen mit `PROFIT_HOLD`. | – |
| P1.01 | W14.09 | plausibel, offen | `blend` übernimmt Mindestmarge, Prognosevertrauen und Tauschschwelle global. | – |
| P1.04 | W14.06 | plausibel, offen | `_transfer_after` nimmt den ersten Transfer ab „Gebot − 1 h“, auch einen aus einer späteren Listung. | – |
| P1.06/P1.07 | W14.11 | teilweise behoben | Die Referenz übernahm die Flags beim Lauf. Sie friert jetzt die Flags des Starts ein (W14.04). Spielerregeln, Modellzustand und erweiterte Kennzahlen sind offen. | – |
| P2.01–P2.12 | W14.12–W14.22 | offen | siehe Arbeitspakete | – |

**Zusätzlich gefunden (W14.04):** Ohne vergleichbare Tage urteilte `adaptive.judge` „bleibt“. Fehlende Daten zählten also als Erfolg. Jetzt lautet das Urteil „nicht bewertbar“, und weitere Lernschritte ruhen, bis der Nutzer sie freigibt.

## 3. Lösungen

### W14.01 – Maximalgebot (`core/risk.py`, `sync/trader.py`)

- **Harte Grenze in der Risk Engine:** Ein Gebot darf höchstens Kontostand + 33 % Teamwert minus alle offenen Gebote (auch manuelle) minus die neuen Gebote der Runde betragen (`MAX_BID_EXCEEDED`). Ist der Teamwert unbekannt, zählt nur der Kontostand.
- **Sicherheiten:** Eine Sicherheit zählt nur für ihr eigenes Gebot und nur, soweit Kreditmodus und Phase für diesen Zweck überhaupt Kredit erlauben. Davon zählt nur der Anteil `credit_utilization`, abgerundet auf den Gebotsschritt (`risk.conditional_credit`).
- **Planung:** Sie rechnet mit denselben Grenzen (`max_bid_left`, `backed`) und plant deshalb nichts, was die Risk Engine dann blocken müsste.

### W14.02 – Sicherheitenregister

- `t.liquidation_ids` liefert genau die Spieler, die die Kredit-Liquidation verkauft (Eigenschaftstest gegen `liquidation_value`).
- Diese Spieler sind keine Sicherheit (`FINANCE_DOUBLE_COUNTED`).
- Spieler, die offene Gebote früherer Runden absichern, verkauft die Liquidation nicht.
- `debug.register` zeigt für jeden Spieler, wofür sein Verkauf gezählt wird: Liquidation, reserviert oder Sicherheit eines Gebots.

### W14.03 – Jeder Auktionsausgang

Jede Sicherheit ist ein Verkauf, der nur nach dem Zuschlag ihrer **eigenen** Auktion stattfindet. Spätere Gebote sehen ein Gebot deshalb nur mit seinen Nettokosten (Preis minus eigene Sicherheit).

Für jede Teilmenge gewonnener Auktionen gilt damit: Kontostand + Kredit − Σ Nettokosten ≥ Reserve. Die Bedingung ist für alle 2ⁿ Kombinationen erfüllt, sobald sie für die ungünstigste gilt. Diese lässt sich in O(n) prüfen, ohne exponentielle Laufzeit.

Jede Sicherheit braucht außerdem einen Verkauf vor der Tilgungsphase (`COLLATERAL_NO_SALES`). Ist die Verkaufskapazität unbekannt, gibt es keine bedingte Finanzierung.

**Grenze:** Eine Sicherheit, die erst durch eine **andere** gewonnene Auktion verkaufbar würde, wird nicht modelliert. Sie wird daher nie angerechnet (konservativ).

### W14.05 – Revalidierung

- `_revalidate` gibt die frisch geprüfte Aktion zurück, und genau diese wird ausgeführt und protokolliert.
- Abgebrochen wird, wenn sich die Finanzierung geändert hat oder eine andere Konfigurationsversion aktiv geworden ist.
- Optionen und Regeln werden in einem einzigen Lesezugriff geladen.

### W14.04 – Lern-Rollback (`sync/learning_assist.py`)

- Zurückgesetzt wird nur der gelernte Parameter, und nur auf der gesehenen Version (Compare-and-Swap).
- Hat der Nutzer genau diesen Parameter manuell geändert, wird die Rücknahme blockiert und gemeldet.
- Ein Konflikt oder ein Schreibfehler zählt nie als Erfolg; das System versucht es am nächsten Tag erneut.
- Jeder Schritt hat eine Markierung in der Versionsnotiz. Nach einem Neustart wird so erkannt, ob eine Aktivierung oder Rücknahme bereits erfolgt ist, und verwaiste Referenzen werden gestoppt.
- Wird der Lernmodus ausgeschaltet, endet ein laufendes Experiment ohne Urteil und ohne Rücknahme.
- „Nicht bewertbar“ (Referenz fehlt oder gestoppt, zu wenig vergleichbare Tage) setzt eine Sperre für weitere Lernschritte. Freigabe: `POST /api/automation/trader/learning/release-hold`.

## 4. Tests

| Test | Prüfungen | Ergebnis |
|---|---|---|
| `check_w14_finance.py` (neu) | 6.920 | grün |
| `check_w14_learning.py` (neu) | 19 | grün |
| bestehende Suite | 33 Skripte | grün |
| Smoke: Register und Maximalgebot mit allen Finanzierungs-Flags live, 4 Kontostände | – | grün |
| Planvergleich vor/nach W14 (alle Flags aus) | 6 Planzeilen | identisch |

- **Geänderte Erwartungen in bestehenden Tests:** Die Testkontexte der Risk Engine geben jetzt Teamwert und Verkaufskapazität an; ohne sie gilt seit W14 fail closed. Gewinnkäufe mit Sicherheit nutzen in den Tests Kreditmodus 2, denn ein Gewinnkauf bekommt nur dort Kredit.
- **Nicht ausgeführt:**
  - Frontend-Build, weil lokal kein Node vorhanden ist; das Frontend ist in 14A/14B ohnehin unverändert.
  - PostgreSQL läuft nur in der CI.
  - Die CI für diesen Branch läuft erst nach einem Push.

## 5. Rollback

- Jedes Paket ist ein eigener Commit (`7600357`, `94786ff`, `7ea1411`).
- Die Finanzierungsfunktionen bleiben hinter ihren Flags. Mit allen Flags aus ist der Plan bit-identisch zu vorher.
- Die Risk Engine ist durch W14.01 strenger geworden. Sie gibt nichts frei, was vorher verboten war.
- Zurück geht es mit `git revert` des jeweiligen Commits oder mit dem Image `sha-b14766c`.

## 6. Empfohlene Flag-Einstellung

`conditional_repayment`, `upgrade_financing`, `capital_rotation` und `bounded_learning` sollten bis zu einer grünen CI auf diesem Branch und bis zu einem Image mit 14A/14B nicht über `shadow` hinaus geschaltet werden.
