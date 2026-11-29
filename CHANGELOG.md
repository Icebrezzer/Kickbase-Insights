# Changelog

Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/). Auto-Trader-3.0-Einträge nennen die Paket-ID (`docs/autotrader/workpackages/`). Frühere Stände: `AUTOTRADER_RELEASE.md` (Auto-Trader 2.0) und `AUDIT-2026-11-25.md`.

## [Unveröffentlicht] – Auto-Trader 3.0

### Behoben
- Welle 14A/14B (Audit, Branch `codex/autotrader-3-audit-w14`): Die Risk Engine hält das Kickbase-Maximalgebot unabhängig ein. Bedingte Sicherheiten unterliegen Kreditmodus, Phase und Kreditauslastung, finanzieren nur ihr eigenes Gebot und werden nie zugleich für den Kredit verkauft; jede braucht einen Verkauf vor der Tilgungsphase. Ausgeführt wird die zuletzt validierte Aktion. Ein Lern-Rollback setzt nur den gelernten Parameter zurück, nie über eine manuelle Änderung, und ist neustartfest. Details: `docs/autotrader/AUDIT_W14.md`.

### Hinzugefügt
- Oberfläche Teil 2 (E02.09, E04.11, E09.07, E10.08): Im Strategy Studio lässt sich die Konfiguration jetzt als Formular, als Regelliste mit Vorlagen oder als JSON bearbeiten; dazu kommt ein Versionsvergleich. Neue Bereiche: Finanzen, Schattenportfolios, Lernen sowie Gegner und Auktionszeitpunkte.
- Welle 13 (E07.03–E07.05, E11): Gegnerprofile und Auswertung der Auktionszeitpunkte in den Auktionsstatistiken, Gebot ohne unnötigen Aufschlag (Flag `marginal_bid`). Qualitätssicherung: Stresstests der Finanzszenarien, Fuzzing aller Importe, SQLite-Backup/Restore, Upgrade-Test und PostgreSQL in CI; `AUTOTRADER.md` auf 3.0.
- Welle 12 (E10.01–E10.07, E06.01): **Adaptives Lernen**. Konfidenz je gelerntem Wert (Flag `learning_confidence`), Vorschläge mit Daten und Vorschau, Annehmen als neue Version „learning“, begrenzt autonome Schritte mit Referenzportfolio und automatischer Rücknahme (Flag `bounded_learning`, nur live), Versionen der Lernzustände, Walk-Forward-Prüfung der Erwartungsgewichte (Server-Schalter) und **variable Haltedauer** (Flag `variable_hold`).
- Welle 11 (E09.01–E09.06): **Schattenportfolios** hinter dem Flag `shadow_portfolios`. Bis zu drei virtuelle Konten je Liga starten als Kopie von Kader und Kontostand. Sie planen mit derselben Planung und Risk Engine, aber mit eigener Strategie (Vorlagen konservativ, ausgewogen, maximal kontrolliert, Rotation) und handeln nur auf dem Papier. Kennzahlen und Vergleich mit dem echten Konto (Bootstrap-Intervall, Urteil erst ab 14 Tagen) über `GET /api/automation/trader/portfolios`. Kein Kickbase-Aufruf, keine echten Handelsdaten.
- Welle 10 (E06.03, E05.01, E05.05): **Kapitalrotation** hinter dem Flag `capital_rotation`. Eine schwächere Gewinnposition finanziert ein besseres Gewinngebot und wird erst nach dem Zuschlag verkauft (Ausstiegsgrund `ROTATE`); geht die Auktion verloren, bleibt sie. Dazu **Spielerrollen** je Runde im Debug und Export sowie das Ereignis „Rollenwechsel“, wenn ein Gewinnspieler in die Startelf rückt (Flag `player_roles`).
- Welle 9 (E08.01–E08.03, E04.07 Teil 2): **Regelwerk** in der Strategie-Konfiguration („wenn Kennzahl, dann Einstellung oder Hinweis“) hinter dem Flag `strategy_rules`, streng geprüft, ohne Code. Vorlagen für Saisonphase, Teamwert, Kredit kurz vor der Deadline und Diagnose ohne Gebote (`GET /api/automation/trader/rule-templates`). Was-wäre-wenn plant mit den vorgeschlagenen Regeln.
- Welle 8 (E02.09 Teil 1, E04.11 Teil 1): Automatik-Seite mit neuem **Strategy Studio** (Feature Flags je Liga, Spieler schützen, Konfiguration prüfen, Was-wäre-wenn, übernehmen, Rollback) und dem Kontostand zum Anpfiff in der Diagnosekarte.
- Welle 6 übernommen: Die Gebotsvarianten der Schattenanalyse spannen jetzt die Aufschläge, die Gewinner der Liga zahlten (Quartile), statt ±10.000 €.
- E06.02: Opportunitätskosten im Debug-Protokoll: Rendite je gebundenem Euro und Update für gehaltene Gewinnpositionen und für den besten Kandidaten, mit der Lücke dazwischen (Grundlage für die Kapitalrotation).
- E07.01/E07.02: Auktionsstatistiken der Liga (`GET /api/automation/trader/auction-stats`) und ein zeitgewichtetes Zuschlagsmodell hinter dem Flag `auction_model_v2`. Es wird nur genutzt, wenn es die späteren Auktionen der Liga nachweislich besser vorhersagt als 2.0.
- E05.03: Schutzregeln je Spieler (`never_sell`, `rescue_only`) per API `/api/automation/trader/player-rules`. Die Risk Engine erzwingt sie mit dem neuen Code `USER_PROTECTED`.
- E01.06: Was-wäre-wenn-Analyse (`POST /api/automation/trader/whatif`): Die letzte Runde wird mit einer anderen Konfiguration neu geplant und mit der aktiven verglichen (Aktionen, Gründe, Budget). Ohne Kickbase-Aufruf und ohne zu speichern.
- E02.06/E02.07: Zwei Konfigurationsversionen vergleichen (`GET …/config/diff`) und zu einer älteren Version zurückkehren (`POST …/config/rollback`, als neue Version, streng geprüft).
- E04.07 (Teil 1): Liga-Option „Höchstens so viel des freigegebenen Kredits nutzen (%)“ (Standard 100). Die Kürzung erscheint im Budgetvergleich als `UTILIZATION`.
- E04.09 (Teil 1): Flag `early_repayment`: Ein bestätigtes Minus wird schon ab 24 Std. vor dem Spieltag zurückverkauft, nicht erst ab dem letzten Marktwert-Update.
- E04.08: Prognose des Kontostands zum Anpfiff (Worst Case, erwartet, pessimistisch nach möglichen Verkäufen) im Dashboard-API, dazu die Push-Warnung „Spieltag gefährdet“, wenn selbst alle Verkäufe bis zur Tilgungsphase nicht reichen.
- E03.03–09: Stratifizierte Entscheidungs-Snapshots, alternative Gebote und Verkaufsregeln, gewichtete Auswertung, tägliche Archive und Shadow Intelligence auf der Automatikseite. Alle Simulationen verwenden lokale Daten. Details in `docs/autotrader/WAVE6_HANDOVER.md`.
- E04.01/03/04/05/06/10: Finanzierung (`core/finance.py`) hinter Flags, alle Standard aus.
  - Verkaufserlöse in drei Szenarien; mit `scenario_credit` gilt der Kredit nur auf dem pessimistischen Erlös.
  - Mit `conditional_repayment` sichert ein Gewinnziel sein Gebot selbst ab.
  - Mit `upgrade_financing` sichert der verdrängte Starter ein Startelf-Gebot ab.
  - Jeder Spieler sichert höchstens ein Gebot ab, auch über Runden hinweg. Die Risk Engine rechnet jede Sicherheit selbst nach (`FINANCE_COLLATERAL_TAKEN`, `FINANCE_PLAN_INVALID`).
- E05.02: Konfigurierbare Ersatzbank (Option „Ersatzbank“: volle Absicherung, minimal oder keine Bank zwischen den Spieltagen) hinter dem Flag `flexible_bench`. Mit „keine Bank“ steigt der Kredit in den beiden ausgewerteten Ligen von 14,4 auf 34,5 Mio. bzw. von 0 auf 20,7 Mio. Ab 24 Std. vor dem Spieltag gilt wieder volle Absicherung.
- E03.01/E03.02: Entscheidungs-Snapshots hinter dem Flag `decision_snapshots` (Standard aus). Bei eingeschaltetem Flag hält jede Runde für jede Auktion fest, was der Trader wusste und warum er (nicht) geboten hat, einmal je Auktion und ohne Kickbase-Aufruf. Grundlage für das Lernen aus verpassten Chancen.
- E02.05: Strategie-Konfiguration per API mit Vorschau importieren: `GET /api/automation/trader/config`, `POST …/config/preview` (strenge Prüfung und alle Änderungen, schreibt nichts) und `POST …/config/activate` (nur gültig und nur auf der geprüften Version, protokolliert).
- E02.03/E02.04: Die Trader-Einstellungen jeder Liga werden versioniert gespeichert (Tabelle `strategyconfig`, Version 1 aus den bisherigen Einstellungen). Jede Änderung über die Seite oder den Import ist eine neue Version. Eine Runde plant mit genau einer Version, die in Debug-Protokoll, Aktionen, Handelsprotokoll und Export steht.
- E01.05: Automatik-Seite, Karte „Autotrader jetzt“: neuer Bereich „Warum kauft der Trader – oder nicht?“ mit Maximalgebot und freigegebenem Geld samt benannten Abzügen, den häufigsten Ablehnungsgründen der letzten 7 Tage und der Prognosegüte.
- E02.08: Feature Flags je Liga für neue Handelsfunktionen (`off`, `shadow`, `dry_run`, `live`; Standard `off`), API `GET`/`PUT /api/automation/trader/flags`. `live` nur mit Bestätigung und bei eingeschaltetem Live-Handel; jede Änderung wird protokolliert.
- E02.02: Strenge Validierung von Strategie-Konfigurationen (`strategy_config.validate`). Unbekannte oder ungültige Werte werden mit Pfad und Grund abgelehnt, nichts wird teilweise übernommen; alte 2.0-Optionen werden erkannt.
- E02.01: Versioniertes Strategie-Konfigurationsschema v1 (`core/strategy_config.py`, `GET /api/automation/trader/schema`): alle Liga-Optionen und die festen Regeln mit Pfad, Typ, Einheit, Grenzen, Standardwert und Erklärung.
- E01.03: Statistik der abgelehnten Kandidaten über 1, 7 und 21 Tage (`rejections` im Dashboard-API): geprüfte Spieler, Spieler mit Gebot und häufigste Haupt- und Nebengründe, je Spieler und Tag einmal gezählt.
- E10.00: Prognosegüte auf allen beobachteten Spielern. Je Liga und Marktwert-Tag wird die Prognose jedes Kader- und Marktspielers gespeichert und später mit dem echten Wert verglichen. Trefferquote, Kalibrierung und Fehlerverteilung stehen im Dashboard-API und im Export (`forecast_quality`). Neue Tabelle `forecastobservation`, ohne Änderung der Schema-Version.
- E01.02: Einheitliche Ablehnungscodes (`core/reasons.py`): Jeder Marktspieler einer Runde trägt im Debug-Protokoll und im Export einen primären und optional sekundäre Codes. Aus „Marge oder Budget“ werden die einzelnen Ursachen, etwa `MARGIN_BELOW_MIN` + `BUDGET` + `CREDIT_MODE`.
- E06.00: Neue Liga-Option **Sofortverkauf bringt (% des Marktwerts)** (`sell_ratio`, 50–100, Standard 90 wie bisher). Kickbase zahlt den vollen Marktwert; mit 100 rechnen Gewinnhandel, Kredit, Rettung, Schatten und Backtest mit dem echten Erlös.
- E05.08: Neue Liga-Option **Formationswechsel nach Punkten bewerten** (`upgrade_cross_position`, Standard aus). Ein Neuzugang, der die Formation ändert und einen Spieler anderer Position verdrängt, wird nach erwarteten Punkten (nächster Spieltag und nächste 3 Spiele) bewertet.
- E01.04: Jede Trader-Runde vergleicht das Kickbase-Maximalgebot mit dem intern freigegebenen Geld je Zweck. Jede Differenz wird mit Grund benannt (`RESERVE`, `DEBT`, `LIQUIDATION`, `CREDIT_MODE`, `PHASE`, `PROFIT_ROOM`): Feld `money_check` im Debug-Protokoll, im Export und im Dashboard-API.
- E00: Projektstruktur für Auto-Trader 3.0 – `AGENTS.md`, `docs/autotrader/` (Masterplan, Architektur, Projektstatus, Entscheidungen, Konfigurationsschema-Entwurf, Sicherheitsregeln, Testmatrix, Release-Checkliste, bekannte Probleme, Arbeitspakete E00–E11).
- E00.08: `tools/autotrader/analyze_export.py` – Offline-Analyse eines Trader-Exports (Maximalgebot vs. freigegebenes Budget, Ablehnungsgründe als provisorische Codes, Schalter, gelernte Werte), mit Prüfskript `check_analyze_export.py` in der CI.

### Behoben
- E01.00: Das Debug-Feld `liquidation` zeigte den Liquidationswert des ganzen Tageslimits, der Kredit rechnete aber mit den heute noch möglichen Verkäufen. Jetzt steht dort der tatsächlich verwendete Wert; der Tageswert steht zusätzlich in `liquidation_full_day`.
- E00.03: `backend/tests/smoke_manager_tools.py` prüfte die Rettung vor dem Spieltag zu einer festen Zeit („Deadline − 2 h“), die je nach Uhrzeit der Demo-Deadline noch in der Phase `prepare` lag; der Test schlug dann fehl. Er nutzt jetzt den Beginn der Tilgungsphase.

### Verhalten
- Ohne Änderung der Einstellungen handelt der Trader wie bisher. Beide neuen Optionen wirken erst, wenn du sie je Liga einschaltest.

## [3.1.0] – 25.11.2026
- Auto-Trader 2.0 und Audit, siehe `AUTOTRADER_RELEASE.md` und `AUDIT-2026-11-25.md`.
