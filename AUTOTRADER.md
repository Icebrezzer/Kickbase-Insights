# Autotrader – komplette Logik

Stand: 29.11.2026, Branch `codex/autotrader-3`: Auto-Trader 2.0 (Meilensteine 1–6) und darauf Auto-Trader 3.0 (Wellen 1–13, §13). Prüfbericht 2.0: [AUTOTRADER_RELEASE.md](AUTOTRADER_RELEASE.md); Stand, Regeln und Pakete von 3.0: `docs/autotrader/`.

Code:
- `backend/core/trader.py`: reine Entscheidungen (Bewertung, Preis, Netto-Gewinn, Kredit, Phasen, Lernen).
- `backend/core/risk.py`: Risk Engine, prüft jede geplante Aktion unabhängig von der Strategie.
- `backend/sync/trader.py`: Ablauf, Kickbase-Aufrufe, Transaktionsstatus, Lernen, Protokoll.
- Aufruf aus `backend/sync/automation.py`.

Alle Geldbeträge sind in Euro.

Leitlinie: **Sicherheit vor Rendite. Bestätigte Daten vor Annahmen. Nettoertrag vor Marktwertgewinn.**

---

## 0. Überblick

```
alle 5 Min. (KBI_AUTOMATION__INTERVAL_MINUTES) je Nutzer und Liga, unter einer Sperre je Nutzer/Liga
└─ Runde
   ├─ [1] Schalter prüfen (Server, Liga)
   ├─ [2] Daten holen (Kader, Kontostand, Markt, gespeicherte Aufstellung)
   ├─ [3] Abrechnen: unklare Aufrufe mit Kickbase abgleichen, offene Gebote → gewonnen/verloren
   ├─ [4] Schattentransfers abrechnen (lernt nur, wenn Schattentransfers an)
   ├─ [5] Planen (Strategie)
   │    ├─ Phase bestimmen (normal / prepare / repay / final)
   │    ├─ repay/final: Kontostand zum Spieltag sichern (Gebote zurückziehen, Rettungsverkäufe)
   │    ├─ Gewinnpositionen: halten oder verkaufen (Ausstiegssystem, 5.10)
   │    ├─ unnötige eigene Gebote zurückziehen
   │    ├─ Geld, Kredit, Gewinnhandels-Rahmen
   │    ├─ Kandidaten, Reihenfolge, Preise
   │    └─ höchstens ein Verkauf für Platz
   ├─ [6] Risk Engine: jede Aktion prüfen, unzulässige blockieren (Reason-Code)
   ├─ [7] Debug-Protokoll (nur bei Änderung)
   ├─ [8] Ausführen (Live) – nach jedem Verkauf und jedem unbestätigten Schritt endet die Runde
   │      oder protokollieren (Probelauf / automatische Pause)
   ├─ [9] Schattenverkäufe nur zu bestätigten Verkäufen
   └─ [10] Push-Nachrichten (Fehler beim Push ändern nie ein Handelsergebnis)
danach: automatische Aufstellung
```

---

## 1. Schalter

| Schalter | Wo | Wirkung |
|---|---|---|
| `KBI_AUTOMATION__TRADER` | Server | `false` = Autotrader für alle aus |
| Autotrader | Automatik-Seite, je Liga | Standard aus |
| Live handeln | je Liga | Standard aus. Aus = Probelauf: nichts geht an Kickbase. Einschalten nur mit Rückfrage |
| Gewinnhandel | je Liga | Käufe nur wegen Marktwertgewinn |
| Schattentransfers | Option `shadow` | aus: keine neuen Schatten, offene werden nur noch statistisch abgeschlossen, nichts gelernt |
| Notfallregel | Option `rescue_override` | Standard aus. An: Rettungsverkäufe dürfen gesperrte Spieler verkaufen (Rückfrage) |
| `KBI_AUTOMATION__TRADER_ADMINS` | Server | wer gelernte Werte (alle Ligen) importieren darf. **Leer = niemand** |

- Vor **jeder** Live-Aktion werden Server-, Liga- und Live-Schalter neu gelesen. Wer mitten in der Runde ausschaltet, stoppt alle weiteren Aktionen.
- **Automatische Pause:** Bei 3 fehlgeschlagenen Kickbase-Aufrufen innerhalb einer Stunde läuft der Trader bis zum Abklingen nur als Probelauf. Das wird protokolliert, per Push gemeldet und auf der Seite angezeigt.

---

## 2. Daten

- **Live von Kickbase:** Kader, Kontostand, Transfermarkt inkl. eigener Gebote, gespeicherte Aufstellung.
- **Gespeicherte Aufstellung nicht lesbar:** Es wird nicht die rechnerisch beste Elf angenommen. Während der Startelf-Sperre gilt jeder fitte Spieler als gesperrt.
- **Aus der Datenbank:** Spielplan und Deadline, Marktwertverläufe, erwartete Punkte, Form, Einsatzquote, Bieter-Modell, Kader- und Vereinslimit, Trade-Historie (60 Tage), gelernter Zustand.
- **Verkaufsquote:** `min(gelernt, sell_ratio)`, je Liga einstellbar (Option `sell_ratio`, Standard 90 %). Kickbase zahlt beim Verkauf an Kickbase den vollen Marktwert (Angabe des Nutzers, 27.11.2026) → für echte Werte `sell_ratio = 100` setzen. Eine gelernte Quote senkt nur, erhöht nie.

---

## 3. Abrechnen (`_settle`)

### 3.1 Unklare Aufrufe (`pending`, `unknown`)

| Befund bei Kickbase | Ergebnis |
|---|---|
| Gebot: eigenes Gebot sichtbar oder Spieler im Kader | `open` (danach normal abgerechnet) |
| Verkauf: Spieler nicht mehr im Kader | `sold`, Erlös **unbekannt** (`received_known = false`), kein Gewinn |
| Gebot: Angebot weg, Transfer bekannt | `open`, danach aus dem Transfer abgerechnet (gewonnen oder verloren) |
| Gebot: Angebot weg, kein Transfer | bleibt unklar und sperrt; nach 2 Tagen `expired` |
| nach 10 Min. nur bei **positivem Beleg**: Angebot noch da ohne eigenes Gebot, Spieler noch im Kader | `failed` |

Ein Spieler mit unklarem Aufruf ist für neue Aktionen gesperrt (`BLOCKED`). Nichts wird blind wiederholt.

### 3.2 Offene Gebote

| Befund | Status | Lernen |
|---|---|---|
| Spieler noch auf dem Markt, kein eigenes Gebot mehr | `expired` | – |
| Spieler im Kader | `won`, `paid` = Kaufpreis | `after_auction(gewonnen)` |
| Transfer an anderen Manager | `lost` + Gewinnerpreis | `after_auction(verloren)` |
| weg ohne Transfer, > 1 Tag | `expired` | – |

---

## 4. Schattentransfers (`_settle_shadows`)

Erledigte Schatten werden nach 120 Tagen gelöscht.

**Auswahl:** bis zu 5 je Runde, zuerst der beste Kandidat **jeder Preisklasse**, dann die nächstbesten. So lernt der Trader nicht nur aus teuren Spitzenkandidaten. Abgelehnte Kandidaten werden als `near` mitbeobachtet.

**Nutzertrennung:**
- Jeder Schattentransfer gehört dem Nutzer, dessen Trader ihn angelegt hat (`user_id`). Nur dieser sieht ihn in Ansicht und Export.
- Pro Auktion gibt es ligaweit höchstens einen offenen Schatten. Dieselbe Auktion wird also nie doppelt gelernt.
- Schatten aus der Zeit vor dieser Version haben keinen Besitzer. Sie werden noch ausgewertet, aber niemandem angezeigt.

**Papier-Kauf:**
- Ist ein Transfer bekannt: gewonnen, wenn der Gewinnerpreis **kleiner** als das Papiergebot war. Gelernt wird mit halbem Gewicht, im globalen Modell und in der Liga.
- **Gleichstand:** gilt als verloren, ohne Lerneffekt (wer den Zuschlag bekommt, ist unbekannt).
- **Ohne Transfer verschwunden** (kein Käufer, zurückgezogen, neu eingestellt): nach 2 Tagen `expired`, **kein** Lerneffekt, kein angenommener Sieg.
- Nach 2 Marktwert-Updates: Ergebnis = Wert × konservative Quote − Papierpreis.
- Gelernt wird `after_forecast` mit halbem Gewicht. Nur Zweck `profit` lernt zusätzlich `after_sale`.

**Papier-Verkauf:**
- Entsteht nur zu einem **bestätigten** echten Verkauf (nicht im Probelauf, nicht bei Fehlschlag).
- Nach 3 Updates: Was Halten netto mehr gebracht hätte = (Wert danach − Wert beim Verkauf) × Quote → `after_regret`.
- **Rettungsverkäufe lernen nichts:** Ein erzwungener Verkauf sagt nichts über die Tausch-Schwelle.

---

## 5. Planung

### 5.1 Bewertung (`Candidate`)

| Feld | Bedeutung |
|---|---|
| `expected` | erwartete Punkte am nächsten Spieltag |
| `average` | Saisonschnitt |
| `form` | Form aus den letzten bis zu 5 Einsätzen |
| `play` | Einsatzquote der letzten 5 Vereinsspiele, `None` = unbekannt |
| `fit` | einsatzfähig |
| `today` | Marktwertänderung am letzten Update |
| `forecast` | Prognose für das nächste Update |
| `gain` | Prognose über 2 Updates × Prognose-Vertrauen (konservativ, höchstens 1,0) |
| `ahead` | Ø erwartete Punkte der nächsten 3 Vereinsspiele, mit demselben Modell gerechnet: Quoten für den nächsten Spieltag, sonst Tabelle und Heim/Auswärts. `None` ohne Spielplan |
| `samples` | gespielte Spiele der letzten 5 Vereinsspiele (Datenmenge hinter Form und Einsatzquote) |
| `value`, `price`, `bid_low`, `bid_high`, `expires_at` | Marktwert, Preis, Gebotsspanne, Auktionsende |

Qualität: `0,6 × Saisonschnitt + 0,4 × Form`. Ist nur einer der Werte bekannt, gilt dieser. Ohne beide Werte gilt die Qualität als unbekannt. Die Gewichtung ist noch nicht durch ein Backtesting kalibriert (Meilenstein 4).

Nicht verfügbar und deshalb **nicht** verwendet:
- Startelf-Wahrscheinlichkeit getrennt von der Einsatzquote.
- Spielminuten.
- Konkurrenz auf der Position.
- Dauer von Verletzungen.

- Kaderspieler ohne Einsatzdaten gelten als Stammspieler. Niemand wird wegen fehlender Zahlen verkauft.
- Marktziele ohne Daten gelten **nicht** als Stammspieler.

### 5.2 Sperren (`locked`)

- **Startelf:** von `starter_lock` Min. (Std. 60) vor dem ersten Anpfiff bis 5 Min. danach. Ohne automatische Aufstellung und außerhalb des Spieltags immer.
- **Frische Trader-Käufe:** 20 Std. gesperrt, außer verletzt.

### 5.3 Phasen (`phase`, zustandslos aus Uhr und Deadline – auch nach einem Neustart)

| Phase | Zeitraum | Regeln |
|---|---|---|
| `normal` | sonst | Kredit nach `credit_mode` |
| `prepare` | ≤ 24 Std. vor Deadline | kein Kredit für Gewinnhandel |
| `repay` | ab letztem Marktwert-Update vor der Deadline (22:15 Berlin), spätestens 1 Std. vorher | Kontostand sichern (5.4). Kein Kredit für Auktionen, die vor der Deadline enden. Gewinn-Gebote nur auf Auktionen, die nach der Deadline enden |
| `final` | letzte 60 Min. | keine neuen Gewinn-Gebote, kein Kredit |

### 5.4 Kontostand zum Spieltag sichern (`repay`/`final`)

1. **Worst Case** = Kontostand − alle offenen Gebote (auch manuelle), deren Auktion vor der Deadline endet (oder Ende unbekannt).
2. Worst Case < 0: Die **eigenen Trader-Gebote** werden zurückgezogen, zuerst Gewinnhandel, dann Ersatz, dann Startelf, bis der Worst Case ≥ 0 ist. Manuelle Gebote bleiben stehen.
3. Kontostand < 0: Rettungsverkäufe planen (`coach.rescue_sales`, geringster Punktverlust je Euro, unnötige Verkäufe werden zurückgenommen). Gesperrte fitte Spieler sind geschützt, außer bei aktiver Notfallregel.
4. Lässt sich das nicht vollständig ausgleichen: Push „Minus nicht ganz ausgleichbar“ (einmal je Spieltag).
5. Pro Runde wird **ein** Verkauf ausgeführt. Die nächste Runde plant mit dem von Kickbase bestätigten Kontostand neu und hört auf, sobald er ≥ 0 ist.

### 5.5 Offene Gebote, Kaderzustände

- **Bestätigter Kader** (`own`): Grundlage für Verkäufe, Ersatzabsicherung und Kredit.
- **Prognostizierter Kader** (`planned`): bestätigter Kader + offene Gebote. Dient nur der Bedarfsermittlung, damit eine Position nicht doppelt gekauft wird.
- Trader-Gebote ohne Bedarf werden zurückgezogen (Startelf vor Ersatz vor Gewinnhandel behalten). Manuelle Gebote werden nie angefasst (`MANUAL_BID`).

### 5.6 Geld, Kredit, Gewinnhandels-Rahmen

```
free       = Kontostand − Reserve − alle offenen Gebote          (geplante Verkäufe zählen NICHT)
max_bid    = Kontostand + 33 % × Mannschaftswert    [wie BaseXI „Max. Invest“; passt zur Kickbase-Ablehnung ohne Kader]
liquidation = simulierter Verkauf Spieler für Spieler in Verkaufsreihenfolge:
              nie gesperrt, nie beste Elf, nie letzter fitter Ersatz einer Position,
              höchstens daily_sales Verkäufe, Wert = (Marktwert + fallende Prognose) × konservative Quote
credit     = max(0, min(max_bid − max(Kontostand, 0), liquidation − max(0, −Kontostand)))
Kredit je Gebot: credit_mode 0 = nie, 1 = Startelf/Ersatz (Standard), 2 = auch Gewinnhandel; plus Phasenregeln
profit_room = profit_share % × (Mannschaftswert + Kontostand) − Gewinnbestände − offene Gewinn-Gebote
```

### 5.7 Kandidaten und Reihenfolge

Ausgeschlossen werden:
- Spieler mit eigenem Gebot oder unklarem Aufruf.
- Eigene Angebote.
- Spieler, die in den letzten 7 Tagen verkauft wurden.
- Spieler aus einem Verein, dessen Limit voll ist.
- Abgelaufene Auktionen.
- Spieler ohne Marktdaten.

| Zweck | Bedingungen | Bewertung innerhalb der Stufe |
|---|---|---|
| Lücke füllen | fit, Einsatzquote bekannt und ≥ `min_play`. Kein Mindestgewinn. Preis je Punkt aus echten Punkten | Punkte |
| Elf verbessern | zusätzlich: Gewinn ≥ `min_gain` (×1,5 bei weniger als 3 der letzten 5 Spiele). Qualität > Verdrängter × (1 + `min_avg_edge`). Ziel ohne Schnitt und Form = kein Tausch. Über die nächsten 3 Spiele nicht schlechter als der Verdrängte | Punkte |
| Gewinnhandel | kein Upgrade, Gewinnhandel an, kein Stop-Loss, fit, Prognose > 0, Auktionsende bekannt, nicht `final` | **Netto-Rendite je Euro und Update** beim Mindestgebot |
| Ersatz | fehlender fitter Ersatz einer Position, billigster zuerst, Preis ≤ `cover_max_price` | niedrigerer Preis |

**Dynamische Prioritäten** (`priority`), höchste Stufe zuerst:

| Phase | Reihenfolge |
|---|---|
| `normal` | Lücke → Verbesserung → Gewinnhandel → Ersatz |
| `prepare`, `repay`, `final` | Lücke → Ersatz → Verbesserung → Gewinnhandel |

- Solange die Elf (prognostiziert) Lücken hat, gibt es keine Gewinn- und keine Ersatz-Gebote.
- Ein Gewinn-Gebot lässt je fehlender Ersatzposition `cover_max_price` übrig. So verdrängt der Gewinnhandel die Ersatzbank nie dauerhaft.
- **Gemeinsame Planung:** Die Gebote werden in Prioritätsreihenfolge mit laufendem Budget, Kaderplätzen und Bedarf vergeben. Jedes Gebot verändert den prognostizierten Kader für die nächsten.
  - Gewinnhandel: Die Reihenfolge nach Rendite je Euro ist die gierige Lösung des Rucksackproblems. Sie ist bei teilbarem Budget optimal und bei wenigen Plätzen nahe am Optimum.
  - Startelf: Die Lücken-Reserve verteilt das Budget auf alle Lücken.
  - Auf einen Ganzzahl-Löser wurde bewusst verzichtet. Bei 6 Geboten pro Tag und ≤ 18 Plätzen brächte er laut Überschlag kaum Nutzen. Ein Backtest (Meilenstein 4) soll das bestätigen.
- **Stop-Loss:** Der Gewinnhandel pausiert, wenn eine der beiden Grenzen erreicht ist:
  - realisierter Wochenverlust der Gewinnpositionen ≥ `stop_loss`,
  - realisierter Verlust + Buchverlust der offenen Gewinnpositionen (Wert × Quote − Kaufpreis) ≥ `stop_loss`.

  Weitere Regeln:
  - Sporttransfers und Rettungsverkäufe zählen nicht. Probeläufe und unbekannte Erlöse ebenfalls nicht.
  - `0` = aus.
  - Woche = ISO-Woche in Berlin-Zeit. Wiederaufnahme mit der neuen Woche oder sobald der Buchverlust kleiner wird.
  - Die Rettung vor dem Spieltag läuft immer, auch bei aktivem Stop-Loss.

### 5.8 Netto-Gewinn und Preis

```
expected_proceeds = (Marktwert + gain) × konservative Verkaufsquote
expected_profit   = expected_proceeds − Gebot                     (Kickbase kennt keine Gebühr)
roi               = expected_profit / Gebot
max_profit_bid    = min(proceeds − min_margin, proceeds / (1 + min_roi)), abgerundet auf 10.000 €
Gewinnkauf nur wenn: fit, Prognose > 0, heute ≥ 0, profit ≥ min_margin (gelernt) UND profit ≥ Gebot × min_roi
```

Beispiel aus dem Auftrag:
- Annahmen: Marktwert 10 Mio., Prognose +800.000, Gebot 10,2 Mio., Quote 90 %.
- Erlös: 9,72 Mio.
- Ergebnis: **−480.000 €**, also kein Kauf. Auch die Risk Engine blockiert ihn (`PROFIT_NEGATIVE`).

**Gebot nach Erwartungswert (`best_bid`):** Das ist der Standard, sobald die Liga genug Auktionen hat.
- **Gewinnchance:** `P(win | Gebot)` = Anteil der gewonnenen Kickbase-Auktionen anderer Manager in der Liga (letzte 45 Tage, sonst alle), deren Gewinner **weniger** Aufschlag auf den Marktwert gezahlt hat.
  - Zuerst gilt die eigene Preisklasse, ab 8 Auktionen; sonst die ganze Liga.
  - Unter 8 Auktionen gibt es kein Modell.
  - Gleichstand gilt als verloren.
  - Auktionen ohne Gebote fehlen in den Daten. Die Schätzung ist dadurch eher vorsichtig.
- **Wert des Zuschlags (`worth`):**

  | Zweck | Wert |
  |---|---|
  | Gewinnhandel | Netto-Verkaufserlös |
  | Startelf | Verdrängter × Quote + `max_cost_per_point` × Punktgewinn (dein Preis je Punkt als Bewertung) |
  | Ersatz | `cover_max_price` |

- **Wahl:** Das Gebot zwischen Mindestgebot und Obergrenze mit dem höchsten `P(win) × (worth − Gebot)`, geprüft in bis zu 40 Schritten. Ziel ist nicht die höchste Gewinnquote, sondern der beste Erwartungswert.
- **Ohne Modell** (unter 8 Auktionen) und beim Gebot nach einem Platz-Verkauf (dort zählt eine hohe Chance): die gelernte Höhe `extra` zwischen `bid_low` und `bid_high` (siehe unten).

**Preis je Punkt (Startelf):**
- Formel: (Gebot − Marktwert des Verdrängten × konservative Quote) / Punktgewinn ≤ `max_cost_per_point`. Das ist die faire Transferdifferenz. Der Verdrängte wird dadurch **nicht** verkauft.
- Das zusätzlich gebundene Kapital ist das ganze Gebot. Es steht in der Begründung („bindet X Mio.“).

**Gebot** (`bid_for`):
- Mindestgebot `low` = max(`bid_low`, Preis, Marktwert).
- Gebot = `low` + `extra` × (`high` − `low`), aufgerundet auf 10.000 €.
- Liegt das Gebot über der kleinsten Obergrenze, wird es auf diese abgerundet. Liegt auch die Obergrenze unter dem Mindestgebot, gibt es kein Gebot. Ohne gültigen Preis ebenfalls kein Gebot.
- Obergrenzen:
  - Geld × Anteil.
  - Ersatz: `cover_max_price`.
  - Gewinnhandel: `profit_room` und `max_profit_bid`.
  - Startelf: Marktwert des Verdrängten + `max_cost_per_point` × Punkte.
- Lücken-Reserve: Je weitere Lücke bleiben `cover_max_price` zurück.

### 5.9 Verkauf für einen Platz

- Nur wenn kein Geld oder kein Platz da ist, die Auktion in ≤ `sell_window` Min. endet und das Tageslimit es erlaubt.
- `pick_sale` sieht **nur den bestätigten Kader**: Das Ziel zählt weder als Ersatz noch als Starter, die Auktion kann verloren gehen.
- Nie ein fitter Spieler der besten Elf (auch nicht der Verdrängte), nie der letzte fitte Ersatz, nie eine neue Lücke in der Elf.
- Erlaubt sind nur: verletzte Spieler, Nicht-Stammspieler, Bankspieler, deren Ziel um ≥ `swap_edge` mehr steigen soll.
- Direkt vor dem Verkauf wird geprüft, ob die Ziel-Auktion noch läuft (> 1 Min.).
- Der Verkauf bringt in dieser Runde kein Geld (`OVER_BUDGET` für das abhängige Gebot). Das Gebot folgt frühestens in der nächsten Runde mit bestätigtem Kontostand. Geht die Auktion verloren, bleibt die Mannschaft trotzdem abgesichert.

### 5.10 Ausstiegssystem für Gewinnpositionen (`exit_reason`)

Für jeden vom Trader gekauften Gewinnspieler, der noch im Kader ist, prüft der Trader jede Runde: halten oder verkaufen. Der Preis ist bis 22 Uhr ganztägig gleich.
- **Verkaufen** bringt sofort: Wert × Quote.
- **Halten** bringt später: `gain` × Quote, mit Risiko.

Der Kaufpreis kommt aus dem gewonnenen Gebot, sonst von Kickbase. Ist er unbekannt, wird nicht bewertet.

| Code | Grund | Bedingung |
|---|---|---|
| `SPORT` | sportlicher Ausfall | nicht fit |
| `STOP` | Positions-Stop-Loss | Netto-Verlust ≥ `position_stop` % des Kaufpreises und Prognose ≤ 0 |
| `TRAIL` | Trailing-Stop | Höchststand seit Kauf lag netto im Gewinn, Wert ≤ Höchststand × (1 − `trailing_stop` %), Prognose ≤ 0 |
| `TURN` | Prognosewechsel | Prognose < 0 **und** (heute gefallen oder Prognose ≤ −0,5 % des Werts). Ein einzelnes kleines Minus ist Rauschen |
| `TAKE` | Take-Profit | netto im Gewinn und Halten bringt weniger als die Mindestmarge |
| `TIME` | Zeitlimit | ≥ `max_hold_days` gehalten und Halten bringt weniger als die Mindestmarge |

- Pro Runde höchstens ein Ausstieg, der dringendste in der Reihenfolge der Tabelle.
- Nie ein gesperrter Spieler, nie einer der besten Elf, nie der letzte Ersatz. Das Urteil wird dann mit „geschützt“ protokolliert.
- Tageslimit `daily_sales` gilt.
- Das Urteil jeder Position steht im Debug-Protokoll (`positions`).
- Kapitalrotation, also Verkauf zugunsten eines besser rentierenden Ziels, läuft weiter über den Platz-Verkauf (5.9) mit der gelernten `swap_edge`.
- Sportliche Ausfälle von Nicht-Gewinnspielern werden nicht automatisch verkauft. Sie werden aber als erste für einen Platz abgegeben (5.9).

---

## 6. Risk Engine (`core/risk.py`)

Sie prüft alle Aktionen der Planung der Reihe nach mit laufenden Summen. So bleibt der Plan als Ganzes zulässig, auch wenn **jede** offene Auktion gewonnen wird. Dieselbe Prüfung gilt im Probelauf und live.

| Code | Bedeutung |
|---|---|
| `KILL_SWITCH` | Server-, Liga- oder Trader-Schalter aus |
| `BID_INVALID` | Gebot ≤ 0, unter dem Mindestgebot oder nicht auf 10.000 € gerundet |
| `AUCTION_EXPIRED` / `AUCTION_UNKNOWN` | Auktion abgelaufen / Ende unbekannt (Gewinnhandel) |
| `NOT_LISTED` | nicht auf dem Markt |
| `OVER_BUDGET` | Kontostand − alle offenen und neuen Gebote − Gebot < Reserve − zulässiger Kredit |
| `SQUAD_FULL` / `CLUB_FULL` | Kader- bzw. Vereinslimit inkl. aller offenen und neuen Gebote |
| `DAILY_BIDS` / `DAILY_SALES` | Tageslimits (Rettung ohne Verkaufslimit) |
| `BLOCKED` | Rückkaufsperre oder unklarer Aufruf |
| `PROFIT_NEGATIVE` | Netto-Gewinn unter Mindestmarge oder Mindestrendite |
| `PHASE` | Gewinn-Gebot in `final` oder vor der Deadline in `repay` |
| `NOT_OWNED` / `LOCKED` / `STARTER` / `BREAKS_COVER` / `NEW_GAP` | Verkaufsschutz |
| `MANUAL_BID` / `NOT_OPEN` | Zurückziehen nur eigener, offener Trader-Gebote |

Blockierte Aktionen erscheinen im Debug-Protokoll (`risk_blocked`) und in der Begründung des Spielers.

---

## 7. Ausführung und Transaktionsstatus

```
planned (Probelauf) │ pending ─► open (Gebot) / sold (Verkauf)
                    │         ├► failed (Kickbase lehnt ab: HTTP 4xx)
                    │         └► unknown (keine Antwort, Timeout, HTTP ≥ 500) ─► Abgleich (3.1)
```

- **Absicht vorher speichern:** `pending`, bevor Kickbase aufgerufen wird. Auch ein Absturz hinterlässt einen abgleichbaren Eintrag.
- **Verkauf:**
  - Vorher: Kontostand lesen. Bei Platz-Verkauf zusätzlich die Ziel-Auktion prüfen.
  - Nachher: Kontostand erneut lesen. Erlös = Differenz, sonst **unbekannt**.
  - Kaufpreis: aus dem gewonnenen Gebot dieser Besitzperiode, sonst aus dem Kader vor dem Verkauf.
  - Gewinn nur aus bekannten Zahlen.
  - Gelernt (Verkaufsquote, Marge) wird nur mit gebuchtem Erlös.
- **Gebot zurückziehen:** Angebots-ID frisch vom Markt holen, nur eigene Trader-Gebote. Ist das Gebot schon weg, wird übersprungen.
- **Ende der Runde:** nach jedem Verkauf und jedem nicht bestätigten Schritt. Die nächste Runde plant mit bestätigten Daten neu.
- **Probelauf:** Einträge `planned` zählen nicht für Tageslimits, Rückkaufsperre, Stop-Loss oder Gewinn.

---

## 8. Lernen

**Drei Ebenen:**

| Ebene | Speicher | Inhalt |
|---|---|---|
| Global (Basismodell) | `ModelState "trader"` | Prognose-Kalibrierung (`gain_ratio`, Richtung, Pause), `min_margin`, `swap_edge`, globale Gebotshöhen |
| Liga | `ModelState "trader:<liga>"` | eigene Gebotshöhen `extra` und Auktionszahlen (Bieterverhalten der Liga). Dazu kommt die Gewinnchance aus den Liga-Transfers (oben) |
| Nutzer/Liga | Einstellungen (`Options`) | Risikobereitschaft, Kapitalanteile, Schutzregeln |

- **Mischung (`blend`):** Gebotshöhe = w × Liga + (1 − w) × global, mit w = n / (n + 10). Dabei ist n die Zahl der Liga-Auktionen (Schatten zählen halb). Eine neue Liga startet also mit der globalen Erfahrung.
- **Jede Auktion lernt doppelt:** im globalen Modell und in ihrer Liga.
- **Bestehende Werte** bleiben als globales Basismodell erhalten (Migration ohne Datenverlust).

| Wert | Start | Grenzen | Regel |
|---|---|---|---|
| `extra[Klasse]` | 0,3 | 0–1 | gewonnen −0,05·w, an höheres Gebot verloren +0,15·w (w = 1 echt, 0,5 Schatten). Nur noch Rückfall, wenn das Gewinnchance-Modell fehlt |
| `min_margin` | 150.000 | 50.000–1,5 Mio. | Netto-Verlust × (1 + 0,05·w·(1 + Größe)) = +5…20 %; Netto-Gewinn × (1 − 0,01·w·(1 + Größe)) = −1…3 %. Größe = Ergebnis / Marge, höchstens 3. Ein kleiner Gewinn gleicht keinen großen Verlust aus |
| `gain_ratio` | 1,0 | −1…2 | EMA mit α = 0,1·w über (tatsächlich / Prognose) im selben Horizont (2 Updates); gespeichert wird die **unskalierte** Prognose |
| Prognose-Vertrauen | 1,0 | 0,3–1,0 | ab 10 Verläufen |
| `direction_hits` | 0 | ≥ 0 | Prognosen, deren Richtung stimmte; Trefferquote ab 10 Verläufen |
| `forecast_pause` | 0 | 0/1 | **Prognose-Pause:** Ab 10 Verläufen setzt `gain_ratio` < 0,3 den Gewinnhandel aus. Wieder an erst über 0,45 (Hysterese). Schattentransfers lernen weiter, so kann er zurückkehren |
| `swap_edge` | 100.000 | 50.000–1 Mio. | Halten hätte netto > 100.000 mehr gebracht → ×1,1, sonst ×0,97 (ohne Rettungsverkäufe) |

**Sicherheit des Lernens:**
- **Parallele Runden:** Lesen, Lernen und Schreiben laufen unter einer Sperre, sowohl im Prozess (Thread-Sperre) als auch über Prozesse hinweg auf derselben Datenbank (`db.exclusive`: Dateisperre bei SQLite, Advisory-Lock bei PostgreSQL). Kein Update geht verloren; der Smoke-Test prüft das mit zwei Threads.
- **Versionierung:** Gespeicherte Zustände tragen `version: 2`. Ältere Zustände laden mit Standardwerten für neue Felder.
- **Laden und Import:** NaN, Infinity und falsche Typen werden verworfen, alle Werte begrenzt.
- **Zurücksetzen:** `POST /api/automation/trader/reset?scope=global|league` (nur Admins). Die alten Werte stehen im Ereignis `trader-import` und lassen sich zurückimportieren.

---

## 9. Einstellungen je Liga

| Schlüssel | Standard | Grenzen | Bedeutung |
|---|---|---|---|
| `min_gain` | 2,0 | 0–100 | Mindest-Punktgewinn bei Verbesserung |
| `max_cost_per_point` | 300.000 | 0–50 Mio. | Aufpreis je Punkt |
| `min_avg_edge` | 10 % | 0–200 | Schnitt über dem Verdrängten |
| `min_play` | 60 % | 0–100 | Einsatzquote |
| `lineup_share` | 100 % | 10–100 | Geldanteil je Startelf-/Ersatz-Gebot |
| `profit_share` | 60 % | 10–100 | **kumuliert**: Anteil von Mannschaftswert + Kontostand für alle Gewinnpositionen |
| `min_roi` | 2,0 % | 0–100 | Mindestrendite netto |
| `credit_mode` | 1 | 0–2 | 0 nie, 1 Startelf/Ersatz, 2 auch Gewinnhandel |
| `position_stop` | 10 % | 0–100 | Positions-Stop-Loss (0 = aus) |
| `trailing_stop` | 5 % | 0–50 | Trailing-Stop unter dem Höchststand (0 = aus) |
| `max_hold_days` | 7 | 0–60 | Zeitlimit für Gewinnpositionen (0 = aus) |
| `reserve` | 0 | 0–500 Mio. | nie ausgegeben |
| `cover_max_price` | 3 Mio. | 0–50 Mio. | Ersatz höchstens, Reserve je Lücke |
| `daily_bids` / `daily_sales` | 6 / 3 | 0–30 | Tageslimits (Berlin-Zeit) |
| `stop_loss` | 3 Mio. | 0–100 Mio. | Wochenverlust, ab dem Gewinnhandel pausiert (0 = aus) |
| `sell_window` | 20 Min. | 5–180 | Verkauf für Platz |
| `starter_lock` | 60 Min. | 0–1440 | Startelf-Sperre |
| `shadow` | an | true/false | Schattentransfers |
| `rescue_override` | aus | true/false | Notfallregel |
| `sell_ratio` | 90 | 50–100 | Sofortverkauf in % des Marktwerts (Kickbase: 100). Gilt für Gewinn, Kredit, Rettung, Schatten, Backtest |
| `upgrade_cross_position` | aus | true/false | Upgrade mit Formationswechsel nach Punkten bewerten statt am Punkteschnitt des Verdrängten anderer Position (E05.08) |

Booleans akzeptieren nur `true/false`, `1/0` und die gleichnamigen Texte. `"false"` ist also falsch.

**Feste Regeln:**
- Haltedauer der Prognose: 2 Updates.
- Rückkaufsperre: 7 Tage. Mindesthaltezeit: 20 Std.
- Startelf wieder verkäuflich: 5 Min. nach dem Anpfiff.
- `ROOM_EXTRA`: 0,6. Lernschwelle: 10 Verläufe. Schatten-Gewicht: 0,5.
- Preisklassen: < 5 Mio., 5–15 Mio., ≥ 15 Mio.
- Gebotsschritt: 10.000 €. Verkaufsquote: Option `sell_ratio`.
- Abgleich unklarer Aufrufe: nach 10 Min. Pause: ab 3 Fehlern pro Stunde.
- Phasen: 24 Std. / letztes Update / 60 Min.
- Qualität: 0,6 × Schnitt + 0,4 × Form. Wenig Daten: unter 3 Einsätzen ×1,5 Mindestgewinn.
- Vorschau: 3 Spiele. Prognosewechsel: 0,5 %.
- Gewinnchance-Modell ab 8 Auktionen, 40 Gebotsschritte.
- Liga-Gewicht: n / (n + 10).
- Prognose-Pause unter 0,3, wieder an über 0,45.

---

## 10. Export, Import, Debug

- **Export** (`GET /api/automation/trader/export?days=1–60`): Erklärtext, Schalter, Einstellungen, gelernte Werte, feste Regeln, Trades, Schatten, Ereignisse, Debug-Runden. Keine Tokens oder Zugangsdaten.
- **Import** (`POST /api/automation/trader/import`):
  - `options` gilt für die eigene Liga, `learned` nur für Admins (`403` sonst).
  - Die Werte **vorher** landen im Ereignis `trader-import`. Wer sie zurückimportiert, stellt den alten Stand wieder her.
- **Debug-Runde** (`TraderDebug`, 21 Tage, nur bei Änderung):
  - Phase, aktive Prioritäten, Kontostand, Worst Case, `cash_free`, Kredit, `credit_mode`, Liquidationswert, `profit_room`.
  - Wochenergebnis und Buchverlust (Stop-Loss), jede Gewinnposition mit Kaufpreis, Netto jetzt und Urteil.
  - Je Marktspieler zusätzlich `ahead`, `samples`, `quality` und `p_win_at_low` (Gewinnchance beim Mindestgebot).
  - Je Runde: `league_auctions` (Datenbasis des Gewinnchance-Modells), `forecast_paused` und die verwendeten gelernten Werte.
  - Export: `learned` (global), `learned_league`, `learned_effective`.
  - Offene Gebote, Limits, Pause, Startelf-Sperre, ob die Aufstellung lesbar war.
  - Kader, offene Gebote, Marktspieler mit `net_at_low`, Geld und Begründung.
  - `risk_blocked` mit Code, freigegebene Aktionen.

---

## 10c. Dashboard, Statistik, Benachrichtigungen

**Dashboard** (`GET /api/automation/trader/dashboard`; auf der Automatik-Seite die Karte „Autotrader jetzt“). Die Daten stammen aus der letzten Runde; diese wird im Speicher gehalten und nach einem Neustart aus dem Debug-Protokoll gelesen.
- **Status:** Live oder Probelauf, Phase, Stand, Spieltag.
- **Geld:** Kontostand, offene Gebote, frei verfügbar, Kreditrahmen je nach `credit_mode`, schlimmster Fall (alle offenen Gebote gewonnen).
- **Startelf-Lücken:** bestätigt und mit allen offenen Geboten.
- **Gewinnpositionen:** Netto jetzt und Urteil (halten oder Ausstiegsgrund).
- **Aktive Schutzregeln.**
- **Diese Runde:** geplante Aktionen und von der Risikoprüfung blockierte Aktionen mit Klartext-Grund.
- **Marktspieler:** bis zu 15 mit Entscheidung, Netto beim Mindestgebot, Zuschlagschance, erwarteten Punkten (auch über die nächsten 3 Spiele) und Datenmenge.
- **Laufzeit der Runde.**

**Statistik** (seit Beginn):
- Realisierter Netto-Gewinn. Verkäufe mit unbekanntem Gewinn werden getrennt gezählt und **nie** als 0 € gebucht; das gilt auch für die Wochentabelle (`unknown`).
- Gewinn je Verkaufszweck, Datenvollständigkeit.
- Auktionen gewonnen/verloren, Zuschlagsquote, Ø Aufschlag.
- Ø Haltedauer, Rendite je gebundenem Euro und Tag.
- Diese Woche blockierte riskante Aktionen (je Spieler und Grund einmal gezählt).
- Gefährdete Spieltage (Minus-Warnungen) und gerettete Spieltage (Tage mit Rettungsverkäufen).

**Benachrichtigungen** (Push, Schlüssel gegen Wiederholung):

| Anlass | Häufigkeit |
|---|---|
| Gebot, Verkauf, Gebot zurückgezogen | je Aktion |
| Status unklar (wird abgeglichen) | je Aktion |
| Minus nicht ausgleichbar | einmal je Spieltag |
| Startelf unvollständig, ab 24 Std. vor dem Spieltag | einmal je Spieltag |
| Wochen-Stop-Loss aktiv | einmal je Woche |
| Prognose unzuverlässig (Gewinnhandel pausiert) | einmal je Tag |
| Live-Handel automatisch pausiert (API-Fehler) | einmal je Stunde |
| Sitzung läuft ab | wie bisher (Automatik) |

Ein fehlgeschlagener Push ändert nie ein Handelsergebnis und löst keine Aktion erneut aus.

**Bedienung:**
- Einstellungen sind gruppiert (Startelf, Gewinnhandel, Sicherheit), Profile werden mit Vorschau übernommen.
- Riskante Schalter brauchen eine Bestätigung: Live handeln, Notfallregel, Kredit für Gewinnhandel.
- Alles ist auf 375 px Breite ohne seitliches Scrollen geprüft.

**Performance:**
- Eine Runde dauert in der Demo (18 Marktspieler, 15 Kaderspieler) rund 0,1–0,15 s.
- Das Debug-Protokoll speichert nur geänderte Runden (21 Tage), Schattentransfers bleiben 120 Tage.
- Der Backtest läuft nur auf Anfrage und getrennt von den Runden, in der Demo in 0,2 s.

## 10a. Strategieprofile

`GET /api/automation/trader/profiles`. Auf der Automatik-Seite stehen sie unter Feineinstellungen → „Strategieprofil als Ausgangspunkt“: Die Seite zeigt jede Änderung (alt → neu), übernommen wird erst per Klick. Schattentransfers und Notfallregel bleiben, wie sie sind. Die Profile setzen nur Einstellungen; die harten Grenzen der Risk Engine gelten für alle.

| Einstellung | Konservativ | Ausgewogen (= Standard) | Offensiv |
|---|---|---|---|
| Mindest-Punktgewinn | 5 | 2 | 1,5 |
| € je Punkt | 250.000 | 300.000 | 400.000 |
| Schnitt besser | 15 % | 10 % | 5 % |
| Einsatzquote | 70 % | 60 % | 50 % |
| Gewinnhandel gesamt | 30 % | 60 % | 80 % |
| Reserve | 2 Mio. | 0 | 0 |
| Mindestrendite netto | 2 % | 2 % | 1 % |
| Kredit | Startelf/Ersatz | Startelf/Ersatz | auch Gewinnhandel |
| Gebote / Verkäufe pro Tag | 6 / 3 | 6 / 3 | 10 / 5 |
| Wochen-Stop-Loss | 1,5 Mio. | 3 Mio. | 5 Mio. |
| Trailing / Positions-Stop / Halten | 4 % / 6 % / 5 Tage | 5 % / 10 % / 7 Tage | 8 % / 15 % / 10 Tage |

Bestehende Einstellungen werden **nicht** automatisch umgestellt. Die Werte sind Vorschläge und noch nicht kalibriert (siehe 10b).

## 10b. Backtest (`core/backtest.py`)

`GET /api/automation/trader/backtest?capital=&folds=`. Auf der Automatik-Seite heißt der Bereich „Strategien im Rückblick vergleichen“.

**Was nachgespielt wird:** der Gewinnhandel auf den **echten** Kickbase-Auktionen der Liga, jeweils mit dem tatsächlichen Gewinnerpreis.
- **Wissen von damals:** Am Auktionstag entscheidet die Strategie nur mit den Marktwerten bis zu diesem Tag.
- **Prognosemodell:** Je Testzeitraum wird es nur mit den Tagen davor trainiert (Walk-Forward, 3 aufeinanderfolgende Zeiträume, je mindestens 21 Tage Vorlauf).
- **Gewinnchance:** Sie kommt nur aus früheren Auktionen.
- **Zuschlag:** Ein Gebot gewinnt nur, wenn es **über** dem echten Gewinnerpreis lag. Gleichstand gilt als verloren.
- **Halten und Verkaufen:** Gehalten wird mit denselben Ausstiegsregeln wie live, verkauft zum Tageswert × konservativer Quote. Am Ende eines Zeitraums wird alles verkauft.
- **Kapital:** Jeder Zeitraum startet mit demselben Kapital. Es gelten Reserve, Gewinnhandels-Anteil, höchstens 5 Positionen, Gebote pro Tag und Wochen-Stop-Loss.

**Verglichen werden:**
1. Kein Handel.
2. Die **alte Regel** vor dem Sicherheits-Patch, unverändert nachgebaut: Bruttomarge ohne Verkaufsquote, Gebotshöhe zwischen Median und 75 % der Aufschläge, Verkauf nur bei negativer Prognose.
3. Konservativ, 4. Ausgewogen, 5. Offensiv (jeweils die aktuelle Logik).

**Kennzahlen:** Nettoergebnis, Rendite, realisierter Gewinn, maximaler Rückgang (Drawdown), Gebote, gewonnen/verloren, Trades, Verlusttrades, Ø Haltedauer, Rendite je gebundenem Euro und Tag, Ausstiegsgründe.

**Geprüft** (`tests/check_trader_backtest.py`):
- Die alte Regel kauft einen brutto positiven, netto negativen Spieler und verliert Geld. Die neue Regel lässt ihn aus.
- Ein stark steigender Spieler wird gekauft und mit Gewinn verkauft.
- Unter dem Gewinnerpreis wird nicht gewonnen.
- Eine andere Zukunft ändert die Kaufentscheidung nicht (kein Look-ahead), wohl aber das Ergebnis.
- Gleichstand gilt als verloren, die Zeiträume sind korrekt getrennt.

**Nicht nachspielbar, weil die Daten fehlen** (nichts wird erfunden):
- welche anderen Spieler auf dem Markt standen,
- die Fitness am Auktionstag (angenommen: fit),
- Startelf und Punkte, Spieltage und Deadlines,
- wie die Mitspieler auf einen anderen Gewinner reagiert hätten,
- Verkäufe zwischen Managern.

Er vergleicht also **Gewinnhandels-Strategien**, nicht den ganzen Trader. Ergebnisse sind kein Versprechen.

**Demo-Daten:** Keine Strategie bietet. Der prognostizierte Gewinn aller Demo-Auktionen lag unter der Mindestmarge von 150.000 € (geprüft an 64 Auktionen); die Demo-Marktwerte schwanken dafür zu wenig. Das ist richtiges Verhalten. Erst eine echte Liga liefert eine aussagekräftige Kalibrierung.

---

## 11. Nicht verifizierte Kickbase-Annahmen (Fail-Closed)

Gegen die echte Kickbase-API lässt sich das ohne Live-Zugang nicht prüfen. Die API-Dokumentation (kevinskyba/kickbase-api-doc) beschreibt die betreffenden Antworten nicht.

| Annahme | Wenn sie falsch ist | Absicherung |
|---|---|---|
| Max-Gebot = Kontostand + 33 % des Mannschaftswerts, offene Gebote zählen mit | Kredit zu groß oder zu klein | **Abgeglichen (25.11.)** mit BaseXI („Max. Invest = Kontostand + 33 % Teamwert“: −3.641.743 € + 33 % von ~251,9 Mio. = 79.491.091 €) und mit Kickbases Ablehnung in einer Liga ohne Kader. Die frühere Formel (33 % von Teamwert + Kontostand) war bei positivem Kontostand zu niedrig und ist ersetzt. Der Kredit bleibt durch die Liquidation begrenzt; `credit_mode 0` schaltet ihn ganz ab |
| Offene Gebote sind im Kontostand **nicht** abgezogen | doppelt abgezogen → zu vorsichtig | konservative Richtung |
| Gewonnene Auktion wird erst beim Zuschlag abgebucht, mehrere Zuschläge zugleich möglich | – | Worst Case nimmt alle Zuschläge an |
| Sofortverkauf = 100 % des Marktwerts | Erlös anders | **Vom Nutzer bestätigt (27.11.2026).** Einstellbar je Liga (`sell_ratio`, Standard weiter 90), gelernt nur nach unten. Erlös wird nach dem Verkauf gemessen |
| Kein Abruf des Verkaufspreises vorab | – | Schätzung, danach Messung |
| 0 Punkte nur bei negativem Kontostand **zum Anpfiff** | anderer Prüfzeitpunkt | Rückzahlung ab Vorabend, Push-Warnung |
| Verkauf eines Starters 5 Min. nach Anpfiff behält seine Punkte | Punktverlust | Angabe des Nutzers. Sperre einstellbar (`starter_lock`) |
| Gebote zurückziehen per `DELETE …/offers/{offerId}` | Zurückziehen scheitert | **Echte Rohdaten (25.11.)**: Ein offenes Gebot steht als `"uoid": <Nutzer-ID>, "uop": <Preis>` am Marktspieler und in `ofs` als `{"u", "unm", "uoid", "uop", "st", "uim"}`, **ohne eigene Angebots-ID**. Ohne Gebot fehlen die Felder, `ofc` ist 0. Als `offerId` sendet die App deshalb `uoid` = deine Nutzer-ID (ein Gebot je Manager und Spieler). **Bestätigt (25.11., v3.1.0-mgr.18):** Zurückziehen funktioniert so. Die App prüft danach trotzdem den Markt und meldet einen Fehler, wenn das Gebot noch steht. Steht es bei Kickbase schon nicht mehr, gleicht sie nur ihre Daten ab |
| 33-%-Regel | Kickbase lehnt mit `ThirtyThreePercentRuleExceeded` ab | **Beobachtet (25.11.)** in einer Liga ohne Kaderspieler, als ein Testgebot nicht zurückgezogen werden konnte. Spricht dafür, dass offene Gebote auf das Maximalgebot angerechnet werden; der Trader rechnet sie ohnehin als ausgegeben. Die App zeigt den Fehler jetzt in Klartext |
| Antwort der gespeicherten Aufstellung (`lo`-Plätze) | Aufstellung unbekannt | Dann gilt jeder fitte Spieler als gesperrt |
| Gleichstand, Ändern von Geboten | unbekannt | nicht genutzt |

---

## 12. Bekannte Grenzen

- Pro Lücke wird nur einmal geboten. Ein verlorenes Gebot wird frühestens in der nächsten Runde ersetzt.
- Das Lernen der Prognose, der Marge und der Tausch-Schwelle ist für alle Nutzer gemeinsam. Gebotshöhen sind je Liga getrennt, die Gewinnchance kommt aus den Liga-Transfers.
- **Höhere Startelf-Gebote:** Das Gebot nach Erwartungswert nutzt bei Startelf-Käufen deinen Preis je Punkt als Bewertung. Ist `max_cost_per_point` großzügig, fällt das Gebot höher aus als früher, weil es die Gewinnchance stärker gewichtet. In der Demo stieg ein Gebot so von 8,74 auf 9,81 Mio.
- Gebotsgleichstände und Auktionen ohne Gebote sind in den Daten nicht sichtbar. Beide Lücken wirken vorsichtig.
- Läuft der Server vom Vorabend bis zur Deadline durchgehend nicht, bleibt ein Minus stehen.
- Rettungsverkäufe nutzen eine gierige Auswahl, kein kombinatorisches Optimum.
- Der Backtest deckt nur den Gewinnhandel ab (10b). Die Gewichte und Schwellen von Meilenstein 2 und die Profilwerte sind begründete Startwerte. Kalibriert werden können sie erst mit dem Backtest einer echten Liga:
  - Qualität 0,6 / 0,4,
  - Faktor 1,5 bei wenig Daten,
  - Trailing-Stop 5 %, Positions-Stop 10 %, Zeitlimit 7 Tage.
- Die Vorschau über 3 Spiele nimmt den heutigen Status als dauerhaft an und kennt keine Rotation.
- Mehrere Backend-Instanzen: Seit Audit Nr. 33/34 führt nur ein Prozess je Datenbank die Automatik aus (Leader-Lease `automation-leader`: Dateisperre bei SQLite, Advisory Lock bei PostgreSQL); das Lernen ist zusätzlich prozessübergreifend gesperrt. Mehrere Replikate sind trotzdem nicht freigegeben (KI-25); Standard bleibt ein Container.

## 13. Auto-Trader 3.0 (Wellen 1–13)

Alles Neue steht hinter Feature Flags je Liga (`off`, `shadow`, `dry_run`, `live`; Standard `off`) oder ist eine Option, die nur vorsichtiger macht. Ohne Änderung handelt der Trader wie 2.0; geprüft je Welle mit einem Vergleich der geplanten Aktionen zum selben Zeitpunkt. Die Risk Engine prüft jede Aktion unabhängig, auch die virtuellen. Einzelheiten: `docs/autotrader/` (PROJECT_STATE, MASTERPLAN, SAFETY_RULES, Arbeitspakete).

| Bereich | Was | Flag / Option |
|---|---|---|
| Diagnose | Gründe als stabile Codes, Maximalgebot gegen freigegebenes Geld, Prognosegüte, Was-wäre-wenn | – |
| Konfiguration | versioniertes Schema v1, strenge Prüfung, Vorschau, Versionen, Rollback, Regelwerk („wenn Kennzahl, dann Einstellung“) | `strategy_rules` |
| Verkaufsquote | Liga-Option statt fest 90 % (Kickbase zahlt beim Sofortverkauf 100 %) | Option `sell_ratio` |
| Schatten-Intelligenz | Entscheidungs-Snapshots, alternative Gebote, gewichtete Auswertung, Kickbase-Angebote ohne Käufer als Lerndaten | `decision_snapshots`, `inferred_no_buyer` |
| Finanzierung | Szenarien, Kredit auf pessimistischen Erlösen, bedingte Finanzierung, Kreditauslastung, Kontostand zum Anpfiff, frühere Tilgung | `scenario_credit`, `conditional_repayment`, `upgrade_financing`, `early_repayment`, Option `credit_utilization` |
| Kader | flexible Ersatzbank, Schutzregeln je Spieler, Rollen, Rollenwechsel | `flexible_bench`, `player_roles`, Spielerregeln |
| Trading | Opportunitätskosten, Kapitalrotation, variable Haltedauer | `capital_rotation`, `variable_hold` |
| Auktionen | Liga-Statistik, kalibrierte Zuschlagschance, Gegnerprofile, Auktionszeitpunkte, Gebot ohne unnötigen Aufschlag | `auction_model_v2`, `marginal_bid` |
| Schattenportfolios | bis zu 3 virtuelle Konten je Liga, Champion-Challenger mit Bootstrap-Intervall | `shadow_portfolios` |
| Lernen | Konfidenz und Gate, Vorschläge, Annehmen als Version, begrenzte autonome Schritte mit Referenz und Rücknahme, Versionen der Lernzustände, Walk-Forward-Prüfung | `learning_confidence`, `bounded_learning`, Server-Schalter `KBI_AUTOMATION__LEARNING_WALK_FORWARD` |
| Qualität | Stresstests, Fuzzing, Backup/Restore, Upgrade-Test und PostgreSQL in CI | – |

Bedienung: Automatik-Seite, Karte **Strategy Studio** (Flags, Spielerschutz, Konfiguration als Formular oder JSON, Regeln, Versionsvergleich, Finanzen, Schattenportfolios, Lernen).
