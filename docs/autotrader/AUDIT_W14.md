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
| P1.03 | W14.07 | **bestätigt, behoben** | Offene virtuelle Gebote zählten nur, solange die Listung sichtbar war. | Smoke: dieselbe Planung mit reserviertem Gebot plant kein Gebot mehr |
| P1.05 | W14.08 | **bestätigt, behoben** | Die Lernvorschläge nutzten nur `ShadowTrade`. | `check_w14_pipeline.py` |
| P1.02 | W14.10 | **bestätigt, behoben** | `profit_rank`, `hold_rank` (und damit die Rotation) teilten durch `PROFIT_HOLD`; der Zeitraum bis zur Tilgung zählte ab jetzt statt ab dem Auktionsende. | `check_trader_adaptive.py`, Smoke |
| P1.01 | W14.09 | **bestätigt, behoben (hinter Flag)** | Nur die Gebotshöhen wurden je Liga gelernt; das Liga-Modell bekam die anderen Werte nicht einmal zu sehen. | `check_trader_adaptive.py`, Smoke |
| P1.04 | W14.06 | **bestätigt, behoben** | `_transfer_after` nahm den ersten Transfer ab „Gebot − 1 h“, auch einen aus einer späteren Listung oder ohne Käufer. | `check_w14_resolver.py` |
| P1.06/P1.07, P2.06/P2.07 | W14.11 | **bestätigt, behoben** | Der Vergleich wertete nur das Vermögen, nahm Tage als unabhängig an und übernahm Flags und Spielerregeln beim Lauf. | `check_trader_portfolios.py` |
| P2.11 | W14.21 | **bestätigt, behoben** | KI-29: Login und Sync legten denselben Nutzer gleichzeitig an („lesen, sonst einfügen“). In dieser Welle zweimal im Smoke-Test aufgetreten. | `check_db_paths.py`: 8 gleichzeitige Anlagen, in der CI auch auf PostgreSQL |
| P2.02/P2.03 | W14.12 | **bestätigt, behoben** | Die Konfidenz der Gebotshöhen galt für alle Preisklassen gemeinsam; widersprüchliche Vorschläge wurden nicht erkannt. | `check_trader_adaptive.py` |
| P2.01 | W14.13 | **bestätigt, behoben** | Feste Stressabschläge von 2 % und 4 % je Update. | `check_w14_finance.py` |
| P2.04/P2.09 | W14.14 | **teilweise bestätigt, behoben** | Die Kalibrierung (Brier-Score auf zeitlicher Trennung) gab es seit E07.02. Auktionen ohne Käufer und unklare Ausgänge wurden aber nicht getrennt ausgewiesen. | Smoke |
| P2.05 | W14.15 | **bestätigt, behoben** | Getilgt wurde nur als Gesamtkapazität, ohne Tagesplan. | `check_w14_finance.py`, Smoke |
| P2.08 | W14.16 | Inventar erstellt, Umsetzung offen | Strategische Konstanten sind fest eingebaut. | Abschnitt „W14.16“ unten |
| – | W14.17/W14.18 | **gemessen, behoben** | ~75 % einer Planungsrunde gingen in das Neuaufbauen der Liga-Käufe; `p_win_v2` gewichtete je Gebotsstufe alle Auktionen neu. | `check_w14_perf.py`, Benchmark |
| P2.10 | W14.19/W14.20 | **bestätigt, behoben** | Später hinzugefügte Indizes fehlten in bestehenden Datenbanken; gestoppte Portfolios wuchsen unbegrenzt. | `check_db_paths.py`, Retention-Benchmark 1 Mio. |
| P2.12 | W14.22 | **bestätigt, behoben** | Nur Mindestversionen, Basis-Images ohne Digest, Commit nicht im Image. | CI-Image-Job (nach Push) |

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

### W14.07 – Verpflichtungen der Schattenportfolios

- Gebote, deren Listung verschwunden ist, bleiben bis zur Auflösung reserviert: Sie gelten als ausgegeben und belegen einen Kader- und einen Vereinsplatz.
- Die Planung bekommt sie als `reserved_bids` und zieht sie nie zurück.
- Ein Gleichstand gilt als „unbekannt“.
- Ein Verkauf hat einen eigenen Zeitpunkt (`sold_at`) und überschreibt nicht mehr den Kaufzeitpunkt. Ein Gebot speichert seine Sicherheit.
- Fehlende Spielerdaten werden je Tag gezählt.
- Ein Portfolio plant mit seinen eigenen, eingefrorenen Regeln.
- Die neuen Spalten sind additiv; das Upgrade einer Datenbank aus Welle 11 ist geprüft.

### W14.06 – Auction Resolver (`core/resolver.py`)

Es gibt jetzt eine Auktionsidentität: Spieler, Verkäufer (soweit gespeichert) und Auktionsende oder Gebotsfenster. Dazu gehören neun Ergebnisse: gewonnen, verloren, Gleichstand, kein Käufer, abgelaufen, zurückgezogen, mehrdeutig, Daten fehlen, offen.

- Echte Gebote, Papier-Trades und Portfolios nutzen ihn.
- Zwei passende Transfers bedeuten „mehrdeutig“. Ein Transfer ohne Käufer oder positiven Preis bedeutet „Daten fehlen“. Aus beidem wird nichts gelernt, und kein Gewinnerpreis wird erfunden.
- Eindeutige Fälle werden wie bisher aufgelöst.
- Shadow Intelligence 2.0 nutzte diese Regeln (exaktes Ende ±1 s, Verkäufer, Käufer, Preis) schon. Sie behält ihren eigenen Abgleich, weil sie zusätzlich auf Überschneidungen prüft.
- **Grenze:** Die Toleranz von ±1 s beim bekannten Auktionsende stammt aus Welle 6. An echten Daten ist sie noch nicht gemessen; bei Abweichungen bleibt eine Auktion „offen“ und wird danach „abgelaufen“ (konservativ).

### W14.10 – Haltedauer

- Jeder Kandidat trägt seine Haltedauer. `profit_rank` und `hold_rank` (damit auch die Rotation) rechnen je Update mit ihr.
- Der Zeitraum bis zur Tilgung zählt ab dem Auktionsende.
- Debug und Snapshots zeigen die Haltedauer.
- Papier-Trades und Prognose-Beobachtungen behalten den festen Horizont, gegen den sie abgerechnet werden.

### W14.08 – Lern-Pipeline

- Je Auktion gibt es genau eine Beobachtung.
  - Vorrang hat Shadow Intelligence 2.0 (analysierter Snapshot).
  - Ein alter Papier-Trade zählt nur, wenn kein analysierter Snapshot denselben Spieler und dieselbe Listung abdeckt.
- Echte Ausgänge zählen 1, hypothetische 0,5.
- Nur finanzierbare Chancen zählen; unbekannte Ausgänge nie. Andere Ligen werden nicht vermischt.
- Die Vorschläge nennen ihre Datengrundlage je Ursache: Anzahl, effektive Anzahl und Quellen. Sie sagen ausdrücklich, dass es sich um einen Zusammenhang handelt, nicht um eine Ursache.
- Neu ist ein Kredit-Hinweis bei vielen am Geld gescheiterten Kandidaten. Er wird nie automatisch umgesetzt.

### W14.09 – Lernmodell je Liga (Flag `league_learning`)

- Das Liga-Modell lernt jetzt alles, was das globale lernt.
- Mit Flag mischt die Planung Mindestmarge, Prognosevertrauen und Tauschschwelle nach der eigenen Stichprobe der Liga ein. Bei genügend eigenen Prognosen folgt die Prognosepause der Liga.
- Eine neue Liga startet global.
- **Offen:** eine Zustimmung zur globalen Nutzung von Lerndaten. Bisher lernt das globale Modell aus allen Ligen des Servers.

### W14.11 – Champion-Challenger

- Das Intervall kommt jetzt aus einem Block-Bootstrap über 3 Tage, weil benachbarte Tage voneinander abhängen.
- „Besser als echt“ gilt nur, wenn der Challenger zusätzlich nicht mehr Tage mit Minus-Risiko hat und seine Elf höchstens 3 % weniger Punkte erwartet. Sonst lautet das Urteil „mehr Vermögen, aber …“.
- Manuelle Transfers des echten Kontos im Zeitraum machen den Vergleich „nicht vergleichbar“. Er wird dann nie gewertet, und ein Lernschritt gilt als nicht bewertbar.
- Ein Portfolio friert die Spielerregeln seines Starts ein.
- Das gelernte Modell ist für beide Seiten dasselbe. Ein Lernexperiment misst damit genau seinen einen Parameter.
- **Grenze:** Spieltagsprämien erscheinen im echten Konto, im virtuellen nicht. Sie verzerren den Vergleich zugunsten des echten Kontos, also konservativ.

### W14.12 – Lernkonfidenz

- Auktionen werden je Preisklasse gezählt (`class_n`, Papier-Auktionen zur Hälfte). Das Konfidenz-Gate setzt jede Klasse ohne eigene Stichprobe auf den Start-Aufschlag zurück.
- Vorschläge, die eine Einstellung in entgegengesetzte Richtungen ziehen, werden als Widerspruch markiert und nie automatisch umgesetzt.
- **Offen:** eine Altersgewichtung der Lernwerte. Der Lernzustand speichert keine Zeitpunkte.

### W14.13 – Empirische Stressabschläge

- Ab 100 Prognosefehlern je Richtung legt die Liga den Abschlag selbst fest: aus dem 5-%-Quantil über ein und zwei Updates.
- Er liegt nie unter dem Startwert und höchstens bei 25 %.
- Die Risk Engine prüft Sicherheiten weiter mit den Startwerten. Diese sind immer mindestens so großzügig wie die Planung und blockieren nichts zu Unrecht.

### W14.15 – Tilgungsplan

- Ein Minus im schlimmsten Fall bekommt einen Tagesplan bis zur Tilgungsphase, innerhalb der Verkaufslimits:
  - fallende Spieler zuerst, steigende so spät wie sicher;
  - je Verkauf frühester, empfohlener und spätester sicherer Tag;
  - pessimistischer und erwarteter Erlös, Restschuld.
- Deckt der Plan das Minus nicht, kommt die Push-Warnung „Spieltag gefährdet“ schon aus dem Plan.
- **Nicht ausgeführt:** Ob der Plan in echten Ligen nützt, lässt sich erst mit gesammelten Daten bewerten.

### W14.16 – Inventar fest eingebauter Parameter

- **Bleiben fest (Sicherheit oder Kickbase):**
  - `MIN_HOLD` und `KICKOFF_GRACE` (Kickbase-Regeln);
  - `SAFETY_MARGIN` und `BUFFER_UPDATES` (Zeitpuffer der Tilgung);
  - `RECONCILE_AFTER` und `UNSETTLED_GIVE_UP` (Transaktionsabgleich);
  - `resolver.END_TOLERANCE` und `GRACE`;
  - die Untergrenzen `STRESS_RISING/FALLING`;
  - `STEP_SHARE`, `COOLDOWN_DAYS`, `WATCH_DAYS` und `MIN_DAYS` (Schutz des Lernens);
  - `MAX_PORTFOLIOS` (Ressourcen);
  - die Maximalgebotsregel.
- **Kandidaten für die Konfiguration:**
  - `TURN_SHARE` (Ausstieg);
  - `ROOM_EXTRA` (Aufschlag beim Platz-Verkauf);
  - `AVERAGE_WEIGHT`, `THIN_SAMPLES` und `THIN_FACTOR` (sportliche Bewertung);
  - `MARGINAL_TOLERANCE` (E07.04);
  - `LEAGUE_PRIOR` und `SHADOW_WEIGHT` (Lerngewichte);
  - `RUN_EVERY_MINUTES` und `HISTORY_DAYS` (Simulationsintensität und Aufbewahrung);
  - `HALF_LIFE_DAYS` (Auktionsalter);
  - nur strenger einstellbar: `POINTS_TOLERANCE` und `MIN_SAMPLES`.
- **Offen:** Jede Option braucht Schema, Grenzen, Prüfung, Import, Vorschau, Historie und Oberfläche. Das wird ein eigenes Paket. Bis dahin bleiben die Werte im Code, sind dokumentiert und lassen sich über `constants` im Debug einsehen.

### W14.17/W14.18 – Performance (gemessen, dann optimiert)

- **Messung zuerst:** Das Profil der Planung zeigte, wo die Zeit hingeht.
  - Etwa drei Viertel einer Runde gingen in `Insights.market()`. Darin baute `_purchases` die Käufe der Liga aus allen Transfers jedes Mal neu auf, und `balances` folgte.
  - `best_of` und die Prognose fielen absolut kaum ins Gewicht.
- **Änderungen:**
  - Die Käufe werden rundenübergreifend geteilt, und zwar nur bei unverändertem Datenstand: Anzahl und letzter Transfer, letzte Marktwert-Synchronisierung, Saison. Höchstens 16 Einträge.
  - `p_win_v2` arbeitet mit einmal je Runde vorbereiteten, sortierten Aufschlägen, kumulierten Gewichten und binärer Suche.
  - `best_of` hat einen begrenzten Cache auf seine vier Eingabewerte je Spieler.
- **Ergebnis** (`benchmark_audit`, gleicher Rechner):
  - Planung im Median von 106–111 ms auf **65 ms**; SQL-Abfragen unverändert 53.
  - `p_win_v2` mit 500 Auktionen und 1.000 Geboten: **874 ms → 2 ms**. Das wirkt nur mit dem Flag `auction_model_v2`.
  - Ein wiederholter Kader in `best_of`: 10,9 ms → 0,6 ms je 200 Aufrufe.
- **Gleiche Ergebnisse belegt:** Die Wahrscheinlichkeiten stimmen auf 1e-12 überein, die Elfen sind identisch, und die Käufe werden bei neuem Transfer oder neuer Synchronisierung neu berechnet (`check_w14_perf.py`). Die Pläne bleiben ohne Flags identisch.
- **Nicht gemessen:** CPU- und RAM-Verbrauch des Containers über Stunden sowie der Dauerbetrieb mit mehreren Ligen. Das braucht das TrueNAS.

### W14.19/W14.20 – Portfolios und Datenbank

- Schattenportfolios profitieren von den geteilten Käufen, weil jede Portfolio-Runde dieselbe Planung nutzt. Jede Runde schreibt ihre Laufzeit (`runtime_ms`) in den Tagesverlauf.
- Fehlende Indizes der Modelle werden beim Start angelegt, in SQLite und PostgreSQL. Neu ist der Index `tradelog(user_id, league_id, at)` für die Abfrage jeder Runde.
- Portfolios, die seit 90 Tagen gestoppt sind, behalten Verlauf und Endkennzahlen; ihre Positionen werden archiviert. Aktive Portfolios und laufende Lernreferenzen bleiben unberührt.
- **Aufbewahrung, gemessen:** ein Batch gegen 1.000.000 abgelaufene Snapshots in 33 ms (100.000: 27 ms). Eine solche Datenbank hat 371 MB, etwa 370 Byte je Snapshot mit Analyse.
- **Bestehende Begrenzungen:** Snapshots 120 Tage (Welle 6), Prognose-Beobachtungen 120 Tage, Lernversionen 200 je Schlüssel, Portfolio-Verlauf 180 Tage, Debug nach `DEBUG_KEEP`.

### W14.22 – Docker

- Die getesteten Versionen stehen in `backend/constraints.txt`; Image und CI installieren damit.
- Das Image schreibt jede installierte Version nach `/app/requirements.lock`.
- Beide Basis-Images sind per Digest festgelegt.
- Der Commit steht in `KBI_REVISION` und im OCI-Label `org.opencontainers.image.revision`, zusätzlich zum Tag `sha-<kurz>`.
- `pip-audit` und `npm audit` laufen in der CI und melden bekannte Schwachstellen, blockieren aber nicht.
- Nicht-Root-Nutzer und Healthcheck gab es schon.
- **Rückkehr zu einer Version:** In TrueNAS das Tag `sha-<commit>` statt des Branch-Tags eintragen und vorher die Datenbank sichern.

### W14.21 – KI-29

Nutzer, Ligen und Mitgliedschaften werden atomar angelegt (`ON CONFLICT DO NOTHING`, SQLite und PostgreSQL), bevor die Sitzung sie füllt.

## 4. Tests

| Test | Prüfungen | Ergebnis |
|---|---|---|
| `check_w14_finance.py` (neu) | 6.920 | grün |
| `check_w14_learning.py` (neu) | 19 | grün |
| `check_w14_resolver.py` (neu) | 23 | grün |
| `check_w14_pipeline.py` (neu) | 16 | grün |
| `check_w14_perf.py` (neu) | 1.307 | grün |
| `check_w14_finance.py` (erweitert um W14.13/W14.15) | 6.936 | grün |
| `check_trader_portfolios.py` (erweitert um W14.11) | 41 | grün |
| `check_trader_adaptive.py` (erweitert um W14.09/W14.10/W14.12) | 262 | grün |
| `check_db_paths.py` (Nebenläufigkeit, Indizes, Archiv) | 16 | grün; PostgreSQL nur in CI |
| bestehende Suite | 35 Skripte | grün (zweimal hintereinander ohne KI-29) |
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

## 7. Abschlussbericht Welle 14 (29.11.2026)

1. **Commits:** Ausgangscommit `b14766c` (= auditierter Stand `a66e862` plus Doku). Branch `codex/autotrader-3-audit-w14`, Stand `fb6ece9` plus dieser Bericht.
2. **Bearbeitet:** W14.00–W14.15 und W14.17–W14.23. W14.16 ist nur inventarisiert, W14.24 lief begleitend und zum Abschluss.
3. **Bestätigte Befunde (alle behoben):** P0.01–P0.04, P1.01–P1.08, P2.01–P2.03, P2.05–P2.07, P2.10–P2.12.
4. **Widerlegt bzw. teilweise widerlegt:**
   - P2.04/P2.09: Die zeitlich getrennte Kalibrierung mit Brier-Score gab es seit E07.02. Behoben wurde nur der getrennte Ausweis der Quellen.
   - Ganz widerlegt wurde kein Befund.
5. **Behobene Fehler:** siehe die Tabelle in Abschnitt 2.
6. **Zusätzlich gefunden:**
   - Ohne vergleichbare Tage zählte ein Lernschritt als Erfolg (W14.04).
   - Der Rollback meldete Erfolg, auch wenn er nicht lief (W14.04).
   - Rotations-Sicherheiten waren in der Oberfläche falsch beschriftet.
   - Im Review: Die Verkaufskapazität für Sicherheiten zählte den Ausstiegsverkauf der Runde doppelt.
   - Im Review: Der geteilte Käufe-Cache war nicht threadsicher.
   - Im Review: Die Portfolio-Grenze ließ sich mit parallelen Anfragen umgehen.
7. **Optimierungen:**
   - Planung im Median 106–111 ms → 65 ms.
   - `p_win_v2` rund 450-mal schneller.
   - Fehlende Indizes werden beim Start angelegt.
   - Archiv für gestoppte Portfolios.
   - Reproduzierbares Image.
8. **Geänderte Dateien (Kern):**
   - `core/`: `risk.py`, `finance.py`, `trader.py`, `adaptive.py`, `portfolios.py`, `auctions.py`, `learning.py`, `resolver.py` (neu);
   - `sync/`: `trader.py`, `learning_assist.py`, `shadow_portfolios.py`, `learning.py`;
   - `api/insights.py`, `api/coach_routes.py`, `auth/accounts.py`;
   - `db/models.py`, `db/__init__.py`;
   - Frontend: `StrategyPanels.tsx`, `strategy.ts`, `hooks.ts`;
   - `Dockerfile`, `backend/constraints.txt`, CI.
9. **Tests:**
   - Neu: `check_w14_finance` (6.938 Prüfungen), `check_w14_learning` (19), `check_w14_resolver` (23), `check_w14_pipeline` (16), `check_w14_perf` (1.307), `check_db_paths` (17).
   - Erweitert: Smoke-Test, Portfolio-, Lern- und Stresstests.
   - Die lokale Suite ist zweimal hintereinander grün (36/36). Die Pläne ohne Flags sind nach jedem Paket identisch mit dem Stand vor W14.
10. **Nicht ausgeführt:**
    - Frontend-Build und -Typen lokal, weil kein Node vorhanden ist; das prüft die CI.
    - PostgreSQL lokal; das läuft nur im CI-Job.
    - CPU/RAM im Dauerbetrieb über Stunden und mit mehreren Ligen gleichzeitig.
    - Ein Replay historischer Snapshots für ganze Strategien (E11.01).
    - Schattenbetrieb auf echten Daten.
11. **Performance:** siehe Abschnitt W14.17/W14.18 sowie die Aufbewahrung mit 1 Mio. Snapshots: 33 ms je Batch, 371 MB.
12. **Datenbank:** alles additiv, ohne Erhöhung von `SCHEMA_VERSION`:
    - Spalten `shadowposition.sold_at` und `details`;
    - Tabelle `modelstateversion`;
    - Index `ix_tradelog_user_league_at`;
    - Lernzustand mit `sales` und `class_n`.
    - Das Upgrade aus `ebf50d3` läuft in der CI, das aus Welle 11 ist lokal geprüft.
13. **Sicherheitsbewertung:**
    - Die Risk Engine ist strenger geworden: Maximalgebot, Sicherheiten nur im Kreditrahmen, keine Doppelanrechnung, jeder Auktionsausgang abgesichert.
    - Kein Sicherheitsmechanismus wurde abgeschwächt.
    - Schattenfunktionen haben weiter keinen Kickbase-Client (Signaturtest).
14. **Verbleibende Risiken:**
    - Die Toleranz von ±1 s beim Auktionsende ist an echten Daten ungeprüft.
    - Spieltagsprämien verzerren den Portfoliovergleich zugunsten des echten Kontos.
    - Eine Zustimmung, ob Lerndaten einer Liga ins globale Modell einfließen dürfen, fehlt noch.
    - Lernwerte haben keine Altersgewichtung.
    - Der Betrieb mit mehreren Replikaten ist nicht freigegeben (KI-25).
15. **Offene Pakete:**
    - W14.16: Umsetzung der konfigurierbaren Parameter;
    - W14.19: Lastbegrenzung der Portfolios bei hoher Systemlast;
    - E11.01;
    - aus Welle 13: E05.04, E05.06, E05.07, E06.04–E06.07, E08.04/E08.05, E02.10.
16. **Commits:** siehe `workpackages/W14-stabilization.md`.
17. **Empfohlene Flags:**
    - Alle neuen Flags zuerst auf `shadow`, besonders `conditional_repayment`, `upgrade_financing`, `capital_rotation`, `shadow_portfolios`, `variable_hold`, `league_learning`, `learning_confidence`.
    - `bounded_learning` erst nach ≥ 14 Tagen Daten und nach einem Schattenportfolio-Vergleich.
    - `dry_run`/`live` nur in **einer** Liga.
18. **TrueNAS:**
    - Image `ghcr.io/icebrezzer/kickbase-insights:codex-autotrader-3-audit-w14`, oder fest das Tag `sha-<commit>`.
    - Vorher die Datenbank sichern.
    - Eine eigene Instanz mit einer Kopie der Datenbank ist für den ersten Test empfohlen (`RELEASE_CHECKLIST.md`).
19. **Rollback:**
    - Ein Flag auf `off` wirkt sofort.
    - Ein einzelnes Paket lässt sich per `git revert <commit>` zurücknehmen.
    - Komplett: das vorherige Image `codex-autotrader-3` (Stand `b14766c`) oder `sha-<alter commit>`. Ältere Images starten auf der neuen Datenbank, weil alle Änderungen additiv sind.

## 8. Nachtrag zur Folgeprüfung (Branch `codex/autotrader-3-audit-w14`)

- **Prüfbasis:** exakter Branch-Stand vor Umsetzung `7c4ba5ce2c2aa3d5aeb1ed3f9e918bb76e502267`; letzter belegbarer Code-Commit `fb6ece9d9c75dd8d2002d871556299e20a07d3a4`. Der bestehende CI-Lauf und sein `ui-audit`-Artifact gehören zum vorherigen Stand und belegen nicht die Änderungen dieses Nachtrags.
- **W14.25 CI:** `pip-audit` und `npm audit` liefern JSON an einen blockierenden Policy-Check. High/Critical-Funde brauchen eine exakte CVE-Ausnahme mit Paket, Ökosystem, Grund, Owner und Ablaufdatum; abgelaufene/fehlerhafte Ausnahmen schlagen fehl. Allowlist ist derzeit leer. Die drei Policy-Fälle (nicht erlaubt, gültige Ausnahme, abgelaufene Ausnahme) bestehen lokal.
- **W14.19 Scheduler:** Pro realer Runde werden höchstens zwei fällige Simulationen in höchstens zwei Worker-Slots eingeplant; Dispatch endet nach 25 ms. Belegte Slots und In-Flight-Arbeit werden vertagt; älteste Fälligkeit kommt zuerst. Ein langsamer-Portfolio-Repro prüft Parallelitätslimit 2, Rückkehr ohne Warten, keine Duplikate und Aufholen von fünf Fälligkeiten. Dieser Test ist ergänzt, aber in dieser Umgebung nicht ausführbar. Die bestehenden 54-ms-p95 beziehen sich auf die alte Planungs-Benchmark; ein echtes Trader-Runden-p95 nach dieser Änderung bleibt ungemessen.
- **W14.27 Datenisolation:** Entscheidung mangels Einwilligung: strikt pro Nutzer und Liga; gemeinsame globale und ligaweite Lernzustände werden nicht mehr geladen. Nicht zuordenbare ältere Zustände bleiben als historische DB-Zeilen erhalten, werden aber nicht übernommen. Reset-„global“ ist als API-Kompatibilitätsalias nur noch ein Reset des eigenen Nutzer-Liga-Modells. Isolationstest ergänzt, noch nicht ausgeführt.
- **W14.28 Lernalter:** Die Versionen des Lernzustands liefern im API einen Shadow-Vergleich mit 30-Tage-Halbwertszeit und Mindeststichprobe 10. Der Bericht zählt nur zwischen gespeicherten Snapshots beobachtete Zuwächse; wegen begrenzter Historie wird die erste kumulative Basis konservativ nicht gezählt. Er beeinflusst weder Konfidenz-Gate noch Handelsentscheidungen. Kein echter Shadow-Zeitraum wurde abgewartet.
- **W14.16 selektiv:** Schema v2 macht nur `auction.room_bid_extra` (0–1, Standard 0,6) und `exit.turn_share_pct` (0–5 %, Standard 0,5 %) editierbar. Vorschau und Konfigurationsversionen bleiben die bestehenden Mechanismen. Flag `strategy_parameters` startet `off`; `off` und `shadow` verwenden unverändert die Konstanten. Die Risk-/Zeit-/Ressourcen-Limits bleiben fest. Backend-Test ergänzt, wegen lokaler Laufzeit nicht ausgeführt.
- **UI:** Der Phone/Tablet/Desktop-Artifact `903e3722645ed89a24ad22c96507f9bc5518af08` wurde gelesen. Ein breiter heller Streifen ist im Tablet-Planner-Screenshot sichtbar; daraus allein ist kein Quellfehler belegt. Der README-Punkt „Fix player circles“ wurde nicht verändert, weil für die aktuelle Branch-Basis kein neuer Screenshot-Repro vorliegt.
- **Prüfungen dieser Umsetzung:** Dependency-Policy-Tests bestanden; Frontend-Typecheck/Build und 6 API-Tests bestanden; Python-`compileall` und `git diff --check` bestanden. Backend-Tests, Ruff, PostgreSQL und aktualisierter UI-Audit nicht ausgeführt: lokal ist Python 3.10 ohne `sqlmodel` installiert (Projekt verlangt ≥3.12), `npm`-CLI fehlt; Frontend wurde mit dem vorhandenen `node_modules` direkt gebaut. Der npm-Audit selbst wurde lokal nicht ausgeführt. Keine echten Kickbase-Schreibzugriffe. Keine CI für die neuen Commits verifiziert.
- **Offen:** Backend/CI-Lauf inkl. SQLite-/PostgreSQL- und Scheduler-Repro; reales Trader-p95 mit Last, tatsächliches Aufholen in Shadow-Daten; Altersmodell über einen echten Shadow-Zeitraum beurteilen; Tablet-Streifen und Planner-Kreisfehler erst nach reproduzierbarem Screenshot gezielt beheben; E11.01.
20. **Release-Empfehlung:**
    - **Implementiert und lokal getestet:** alle oben als behoben genannten Pakete.
    - **CI-verifiziert:** 14A bis 14D sowie 14E bis `184f739`. Der Rest kommt nach dem Push.
    - **Im Schattenbetrieb validiert:** noch nichts; das braucht echte Ligen.
    - **Für kontrollierten Live-Betrieb freigabefähig:** erst nach ≥ 2 Spieltagen im Schattenbetrieb mit ausgewertetem Export. Bis dahin bleiben alle neuen Flags auf `shadow`.
