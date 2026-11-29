# E06 – Trading Intelligence · E07 – Auction Intelligence · E08 – Strategy Intelligence

## E06 – Trading Intelligence

### E06.00 – Verkaufsquote als Liga-Option (neu, aus E01.01)
- **Priorität:** P1 · **Status:** done · **Aufwand:** S · **Flag:** Option `sell_ratio` (Standard 90 = altes Verhalten)
- **Ergebnis:**
  - `core/trader.py::sell_ratio(opts, learned)` ersetzt die feste Kappung `SAFE_SELL_RATIO = 0,9`. Eine gelernte Quote senkt nur.
  - Verwendet in Planung, Risk Engine, Liquidation/Kredit, Rettung, Ausstieg, Schattenabrechnung (Quote des Schatten-Besitzers) und Backtest.
  - API-Schema, Typen und Automatik-Seite ergänzt; Profile ändern die Quote nicht.
  - Nachrechnung beider Exporte: Mit 100 % bestehen 8 (A) bzw. 4 (B) Gewinnkandidaten Marge und Rendite, mit 90 % keiner.
  - In Liga A bleibt der Gewinnhandel trotzdem ohne Geld, solange Reserve > Kontostand und `credit_mode` 1 gelten (`money_check` zeigt es).
- **Rollback:** Option auf 90.

### E06.04 – Tatsächliche Verkaufsquoten auswerten (zuerst in E06)
- **Priorität:** P1 · **Abhängig von:** E00 · **Aufwand:** S · **Flag:** – (nur Auswertung)
- **Ausgangssituation:** Quote = Median aller Sofortverkäufe aller Nutzer/Ligen, ohne Mindeststichprobe, gekappt bei 0,9 (KI-12).
- **Ziel:** Auswertung je Liga und global: n, Median, 10.-/25.-Perzentil, Abhängigkeit von Preisklasse und Tageszeit; drei Quoten `expected`, `conservative`, `pessimistic` mit Mindeststichprobe (Vorschlag 10), sonst 0,9 / 0,9 / 0,85.
- **Abnahmekriterien:** 1. Keine Erhöhung der genutzten Quote in diesem Paket (nur berechnen, anzeigen, im Debug). 2. Liga-Trennung getestet. 3. Datengrundlage im Dashboard sichtbar.
- **Folgepaket:** Nutzung der Quoten in E04.03 (pessimistisch) und für die Rendite (erwartet) – nur mit empirischer Grundlage (Übergabe §12.3).

### E06.01 – Variable Prognose- und Haltedauer
- **Priorität:** P2 · **Abhängig von:** E03.05, E02.01 · **Aufwand:** M · **Flag:** `variable_hold`
- **Ziel:** `hold_updates` je Kandidat aus Prognoseverlauf (1–5 Updates) wählen, begrenzt durch Deadline und Kapitalbedarf; Grundlage sind die Schattenergebnisse aus E03.05.

### E06.02 – Opportunitätskosten
- **Priorität:** P2 · **Status:** done (Welle 7, Diagnose) · **Abhängig von:** – (E06.01 nicht nötig) · **Aufwand:** S
- **Ergebnis:**
  - `t.hold_rank` bewertet Halten auf derselben Skala wie `t.profit_rank` für Kandidaten: Netto je gebundenem Euro und Marktwert-Update. Gebunden ist, was ein Verkauf jetzt bringt; Halten bringt die Prognose, beides mit der Verkaufsquote.
  - `t.opportunity` schreibt je Runde ins Debug-Protokoll (`opportunity`): die Rate jeder Gewinnposition, den besten Kandidaten, die schwächste Position und die Lücke dazwischen.
  - Nur Diagnose, die Entscheidungen bleiben gleich. Die Rotation selbst (E06.03) muss zusätzlich Zuschlagschance, Kaderplatz und Finanzierung abwägen und kommt hinter ein Flag.
  - Tests: 4 Checks in `check_trader_safety.py`, Smoke.
- **Ziel:** Kennzahl „Netto je gebundenem Euro und Update“ für gehaltene Positionen und Kandidaten auf derselben Skala (`profit_rank` erweitert), inkl. Kaderplatz als knappe Ressource.

### E06.03 – Intelligente Kapitalrotation
- **Priorität:** P2 · **Abhängig von:** E06.02, E04.06 · **Aufwand:** M · **Flag:** `capital_rotation`
- **Ziel:** Neuer Ausstiegsgrund `ROTATE`: Verkauf, wenn realistisch besserer Kandidat existiert **und** dessen Zuschlag finanziert ist **auch wenn die Auktion verloren geht** (Rotation darf nicht im leeren Kapital enden). Unsicherheit des Zuschlags fließt als P(win) ein.

### E06.05 – Flexible Ausstiegsstrategien
- **Priorität:** P3 · **Abhängig von:** E03.05 · **Aufwand:** S
- **Ziel:** Exit-Parameter (Trailing, Positions-Stop, Zeitlimit, `TURN_SHARE`) aus Schema; Auswahl der Ausstiegsregel je Rolle.

### E06.06 – Rendite pro Kapital und Zeit
- **Priorität:** P3 · **Abhängig von:** E06.02 · **Aufwand:** S
- **Ziel:** Statistik je Position und Strategie: Rendite je Euro, je Tag, je Update (Dashboard, Export).

### E06.07 – Portfolioübergreifende Transferpriorisierung
- **Priorität:** P3 · **Abhängig von:** E06.03, E05.01 · **Aufwand:** M
- **Ziel:** Gemeinsame Rangfolge sportlicher und finanzieller Ziele über eine Nutzenfunktion mit Saisonphasengewichten (E08.02); ersetzt die feste Tier-Reihenfolge nur bei aktivem Flag.

## E07 – Auction Intelligence

### E07.01 – Ligaspezifische Auktionsstatistiken
- **Priorität:** P2 · **Status:** done (Welle 7) · **Abhängig von:** E00 · **Aufwand:** S
- **Ergebnis:**
  - `core/auctions.py::stats` liefert die Aufschläge, die Gewinner in der Liga gezahlt haben: Median, p25/p75/p90 und den Anteil „zum Marktwert“. Aufgeteilt wird nach Preisklasse, Position, Wochentag und Tageszeit (Berlin), jüngste 45 Tage gegenüber davor, jede Zelle mit n, dünne Zellen unter 8 markiert.
  - Daten: alle Kickbase-Käufe anderer Manager (`Insights.winning_auctions`). Verlorene Gebote und Auktionen ohne Gebot sind nicht in den Daten, nichts davon wird angenommen.
  - `GET /api/automation/trader/auction-stats`.
  - Demo: 55 Auktionen.
- **Ziel:** Je Liga: Aufschläge je Preisklasse/Position/Wochentag/Tageszeit, n je Zelle, Anteil Auktionen ohne bekannten Gewinner; Anzeige im Dashboard.

### E07.02 – Erweiterte Zuschlagswahrscheinlichkeit
- **Priorität:** P2 · **Status:** done (Welle 7) · **Abhängig von:** E07.01 (E03.04 nicht nötig) · **Aufwand:** M · **Flag:** `auction_model_v2`
- **Ergebnis:**
  - Modell v2: zeitgewichtet (Halbwertszeit 30 Tage), die Preisklasse mit der Liga gemischt nach ihrem Gewicht (w / (w + 10)) statt „ab 8 Auktionen nur die Klasse“. v1 ist exakt 2.0 (Test).
  - `auctions.evaluate`: Beide Modelle lernen aus den älteren 70 % und sagen die neueren 30 % vorher. Bewertet wird mit dem Brier-Score über Aufschläge von 0–30 %; unter 8 Trainings- bzw. 5 Testauktionen gibt es kein Urteil.
  - Nur mit dem Flag **und** nur wenn v2 auf dieser Liga besser ist, nutzt `best_bid` v2 (neuer optionaler Parameter, ohne ihn exakt wie 2.0). Die Prüfung läuft einmal je Liga und Tag.
  - Debug `auction_model` zeigt das genutzte Modell und die Prüfung.
  - Demo: Brier v1 0,185, v2 0,169, also wird v2 mit Flag genutzt.
  - Tests: `check_trader_auctions.py` (33 Checks, in CI) und Smoke (Flag aus: v1; `shadow`: v1 und gleiche Entscheidungen; `live`: v2 nur wenn besser). Pläne ohne Flag identisch (Vergleichslauf zum selben Zeitpunkt).
- **Ziel:** `win_probability` mit Glättung über benachbarte Preisklassen und Zeitgewichtung; Kalibrierungsprüfung (vorhergesagte vs. beobachtete Quote, zeitlich getrennt).
- **Abnahmekriterien:** Kalibrierungsfehler auf Holdout nicht schlechter als das 2.0-Modell, sonst bleibt 2.0.

### E07.03 – Gegnerprofile
- **Priorität:** P3 · **Abhängig von:** E07.01 · **Aufwand:** M
- **Ziel:** Je Manager beobachtbare Kennzahlen (Kaufhäufigkeit, typischer Aufschlag) **nur** aus Transfers und `AuctionLog`; keine erfundenen Kontostände/Absichten. Mindeststichprobe je Profil.

### E07.04 – Dynamische Gebotsaufschläge
- **Priorität:** P3 · **Abhängig von:** E07.02 · **Aufwand:** S
- **Ziel:** Wert des Zuschlags (`worth`) nach sportlicher/finanzieller Bedeutung, Vermeidung unnötiger Aufschläge (Grenznutzen-Prüfung im Gebotsraster).

### E07.05 – Auktionszeitpunkte bewerten
- **Priorität:** P3 · **Abhängig von:** E07.01 · **Aufwand:** S
- **Ziel:** Einfluss von Restlaufzeit und Tageszeit auf Aufschlag messen; Gebotszeitpunkt-Empfehlung nur, wenn statistisch belastbar.

## E08 – Strategy Intelligence

### E08.01 – Deklaratives Regelwerk
- **Priorität:** P2 · **Status:** done (Welle 9) · **Abhängig von:** E02.04 · **Aufwand:** M · **Flag:** `strategy_rules`
- **Ergebnis:**
  - `core/rules.py`: Regeln stehen in der versionierten Konfiguration unter `rules` (höchstens 20). Eine Regel hat `id`, `when` (alle Bedingungen müssen gelten), `then` und optional `enabled`.
  - Kennzahlen (feste Liste): `hours_to_deadline`, `balance`, `team_value`, `matchday`, `season_progress`, `phase`, `forecast_hit_rate` (erst ab 30 Richtungsprüfungen, sonst unbekannt), `hours_since_last_bid`, `unfit_players`. Operatoren `>= <= > < ==`; `phase` nur mit `==`.
  - Aktionen: `{set, value}` auf eine editierbare Schema-Einstellung innerhalb ihrer Grenzen oder `{notify}` (Push, je Regel einmal am Tag). Geschützt und nie Ziel: Verkaufsquote, Rettungsregel, Lern-Buchhaltung (`rules.PROTECTED`).
  - Eine unbekannte Kennzahl in der Runde (keine Deadline, zu wenig Prognosedaten) macht die Bedingung falsch. Spätere Regeln gewinnen.
  - Planung: Die Runde pinnt Konfiguration **und** Regeln. Mit Flag `live` (oder `dry_run` im Probelauf) ändern die Regeln die Optionen dieser Runde; `shadow` protokolliert nur (`debug.rules`: Kennzahlen, greifende Regeln). Die Risk Engine prüft danach unverändert.
  - Was-wäre-wenn plant mit den vorgeschlagenen Regeln. Eine Konfiguration ohne `rules` behält die aktiven Regeln; `"rules": []` entfernt sie. Die Vorschau zeigt geänderte Regeln.
  - API `GET /api/automation/trader/rule-templates`: Kennzahlen, Ziele, Operatoren, Vorlagen.
- **Sicherheit:** S13 – kein `eval`, keine Ausdrücke, unbekannte Schlüssel lehnen die ganze Konfiguration ab. `apply` überspringt geschützte Ziele auch bei ungeprüften Daten.
- **Tests:** `check_trader_rules.py` (59: Prüfung, Bedingungen, Anwenden, Vorlagen, Konfiguration); Smoke: Flag aus = gleicher Plan, `shadow` nur Protokoll, `live` nimmt per Regel die Tagesgebote weg, Push einmal, Was-wäre-wenn, Entfernen. Planvergleich vor/nach Welle 9 identisch.
- **Rollback:** Flag `strategy_rules` auf `off` (sofort) oder `"rules": []` als neue Version.

### E08.02 – Saisonabhängige Strategie
- **Priorität:** P3 · **Status:** done (Vorlagen, Welle 9) · **Abhängig von:** E08.01 · **Aufwand:** S
- **Ergebnis:** Vorlagen `season_start` (Saisonfortschritt ≤ 15 %: Gewinnanteil 70 %, Startelf-Mindestgewinn 4), `season_middle` (40 %) und `season_end` (> 85 %: 10 %, Mindestgewinn 1). Die Gewichtstabelle der Übergabe wird so über Gewinnanteil und Startelf-Anspruch abgebildet. Vorlagen wirken nie von selbst; der Nutzer kopiert sie in die Konfiguration.
- **Offen:** eine echte Nutzenfunktion mit Gewichten gehört zu E06.07/E08.04.

### E08.03 – Mannschaftswertabhängige Strategie
- **Priorität:** P3 · **Status:** done (Vorlage, Welle 9) · **Abhängig von:** E08.01 · **Aufwand:** S
- **Ergebnis:** Vorlage `low_team_value` (Teamwert < 100 Mio.: Gewinnanteil 70 %), dazu `injuries` (≥ 2 nicht fitte Spieler: teurere Ersatzbank erlaubt), `forecast_weak` (Trefferquote < 60 %: Mindestrendite 5 %) und `no_bids_48h` (Push-Diagnose).

### E08.04 – Dynamische Zielgewichtung
- **Priorität:** P3 · **Abhängig von:** E08.02, E06.07 · **Aufwand:** M

### E08.05 – Automatische Strategieprofile
- **Priorität:** P3 · **Abhängig von:** E10.03 · **Aufwand:** S
- **Ziel:** Profilvorschlag je Liga aus Ligamerkmalen und Champion-Challenger-Ergebnissen; nur Vorschlag (S14).
