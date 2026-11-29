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
- **Status:** done (Welle 12) · **Flag:** `variable_hold`
- **Ergebnis:** Die Prognose wird bis 5 Updates weit gerechnet. Je Kandidat gilt die Haltedauer mit dem besten Gewinn je Update, höchstens bis zur Tilgungsphase des nächsten Spieltags (`adaptive.choose_hold`). Bei `shadow` werden die Haltedauern nur protokolliert (`debug.hold`), bei `live`/`dry_run` bestimmen sie den erwarteten Gewinn. Die Prognose-Beobachtungen (E10.00) bleiben bei 1 und 2 Updates.
- **Grenze:** Die Wahl folgt der Prognose, noch nicht den abgerechneten Schatten-Snapshots. Das kommt, sobald `decision_snapshots` genug gesammelt hat (E10.03 kann dann einen Vorschlag zur Haltedauer machen). `profit_rank` teilt weiter durch die feste Haltedauer.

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
- **Status:** done (Welle 10)
- **Ergebnis:**
  - Die Rotation ist eine bedingte Finanzierung wie E04.04/E04.05: Eine schwächere gehaltene Gewinnposition sichert das Gebot auf einen besseren Kandidaten (`finance.rotation_collateral`, Art `rotate`). **Verkauft wird erst nach gewonnener Auktion**; geht sie verloren, bleibt die Position. So endet keine Rotation im leeren Kapital.
  - Nur wenn Geld oder Gewinnrahmen das Gebot sonst blockieren. Die Rotation gibt dabei den Rahmen der Position frei.
  - Auswahl (`t.rotation_pick`): Der Kandidat bringt je Euro und Update mehr als die Position (`profit_rank` > `hold_rank`), und sein Nettogewinn mal Zuschlagschance übertrifft, was Halten noch bringt, um die Mindestmarge. Ohne bekannte Zuschlagschance keine Rotation (fail closed).
  - Nie gesperrte Spieler, Spieler der besten Elf, der letzte Ersatz oder Spieler mit Schutzregel; jede Position sichert höchstens ein Gebot (E04.06). Der Verkauf muss vor der Tilgungsphase möglich sein.
  - Nach dem Zuschlag ist die Position fällig: Ausstiegsgrund `ROTATE` direkt nach `SPORT`. Die Schutzregeln (gesperrt, Startelf, letzter Ersatz) gehen weiterhin vor.
  - Die Risk Engine baut jede Rotations-Sicherheit selbst nach (`FINANCE_PLAN_INVALID`, `FINANCE_COLLATERAL_TAKEN`).
  - Debug `rotation`: Flag, mögliche Rotationen mit Vorteil und Chance, fällige Verkäufe.
- **Flag:** `capital_rotation` (`shadow` protokolliert nur, ändert keine Entscheidung).
- **Tests:** `check_trader_rotation.py` (Auswahl, Sicherheit, Risk Engine); Smoke: Flag aus und `shadow` ohne Wirkung, `live` macht die Position fällig, Schutz geht vor. Planvergleich vor/nach Welle 10 identisch.
- **Nicht im Smoke abgedeckt:** ein vollständiger Ablauf Gebot → Zuschlag → Verkauf in einer Demo-Runde. Im Demo-Kader war die Position geschützt bzw. das Verkaufslimit erreicht. Der Verkauf selbst läuft über den bestehenden Ausstiegsweg.
- **Rollback:** Flag auf `off`. Offene Rotationsgebote bleiben gewöhnliche Gebote; ein späteres Minus deckt die Rettung wie bisher.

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
- **Status:** done (Welle 13) – `auctions.profiles`: je Manager Käufe, Anteil, letzte 30 Tage, letzter Kauf; ab 5 Käufen Median und oberes Quartil des Aufschlags und Preisklassen. Keine Kontostände, keine Absichten. In `GET …/auction-stats` (`opponents`), nur Anzeige.

### E07.04 – Dynamische Gebotsaufschläge
- **Priorität:** P3 · **Abhängig von:** E07.02 · **Aufwand:** S
- **Ziel:** Wert des Zuschlags (`worth`) nach sportlicher/finanzieller Bedeutung, Vermeidung unnötiger Aufschläge (Grenznutzen-Prüfung im Gebotsraster).
- **Status:** done (Welle 13) · **Flag:** `marginal_bid` – im Gebotsraster gilt das niedrigste Gebot, dessen Erwartungswert höchstens 2 % unter dem besten liegt. Nie ein höheres Gebot als 2.0 (Zufallstest). Der Wert des Zuschlags (`worth`) war schon nach Zweck getrennt (Netto-Erlös, Preis je Punkt, Ersatzpreis).

### E07.05 – Auktionszeitpunkte bewerten
- **Priorität:** P3 · **Abhängig von:** E07.01 · **Aufwand:** S
- **Ziel:** Einfluss von Restlaufzeit und Tageszeit auf Aufschlag messen; Gebotszeitpunkt-Empfehlung nur, wenn statistisch belastbar.
- **Status:** done (Welle 13) – `auctions.timing`: Median-Aufschlag je Tageszeit und Wochentag gegen den Rest, Bootstrap-Intervall 95 %. Eine Empfehlung gibt es nur, wenn das Intervall die Null ausschließt und beide Seiten mindestens 8 Auktionen haben. Die Restlaufzeit beim Bieten anderer zeigen die Transfers nicht; sie wird ausdrücklich nicht bewertet.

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
