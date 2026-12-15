# Changelog

Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/). Auto-Trader-3.0-Einträge nennen die Paket-ID (`docs/autotrader/workpackages/`). Frühere Stände: `AUTOTRADER_RELEASE.md` (Auto-Trader 2.0) und `AUDIT-2026-11-25.md`.

## 15.12.2026 · W18.21 · Mixtape Live

- Vollbild mit Plattentellern, Spielminute, Vereinsnamen, Pegelanzeige und animierten Ereignissen. Die Bedienelemente haben eine eigene Leiste. Reduzierte Bewegung zeigt Punktänderungen sofort nach der eingestellten TV-Verzögerung.
- Die Live-Seite zeigt die eigene Platzierung, den Rückstand und anstehende Einsätze. Gleichstände teilen den Rang. Laufende Spiele erscheinen zuerst.
- Nachspielzeit, Karten ohne Netto-Punkteänderung, mehrfache Aufstellungseinträge, fehlende Aufstellungen und Spieltagswechsel berücksichtigt. Bankspieler ohne Einsatz zählen nicht als gespielt.
- Der Server prüft bestätigte Endstände beim nächsten Abruf ab 30 Minuten nach der ersten Abschlussmeldung erneut. Die Spielersuche verwendet vorhandene Live-Daten. Neue Tests für die Live-Berechnung und die Zwischenspeicherung.

## 15.12.2026 · W18.20 · Berechnungen, Gebote und Sync

- Gebote und Renditegrenzen behandeln glatte Beträge konsistent. Die Risikoprüfung lehnt Sicherheiten für fremde Auktionen ab.
- Die beste Elf bevorzugt vollständige Formationen. Der Verkaufsplan zeigt die erwarteten Punkte ohne interne Strafwerte. Marktwertserien enden bei Datenlücken.
- Tilgungspläne berücksichtigen die genaue Sicherheitsfrist und zeigen die Restschuld in Verkaufsreihenfolge. Dashboard und Push unterscheiden Minus, fehlende Reserve und unbekannte Verkaufserlöse.
- Eigene Gebote werden gesammelt abgeglichen. Wiederholte Angebote nutzen den vorhandenen Verlaufseintrag. Keine Schemaänderung.

## 15.12.2026 · W18.19 · Spielerbilder

- Aktuelle Kickbase-Quellen, zwei Bildpools und zuvor geprüfte URLs werden berücksichtigt. Verfügbarkeit wird beim Sync nach sieben Tagen, bei fehlenden Bildern nach drei Tagen und bei Vereinswechsel neu geprüft. Prüfmetadaten bleiben im Arbeitsspeicher. Kein automatischer Download von Drittanbieterbildern.
- Status → Spielerbilder listet fehlende und ältere Dateien sowie Ersatzbilder auf. Das Datum des Servers kann vom tatsächlichen Aufnahmezeitpunkt abweichen. Bei fehlenden Fotos erscheint eine Mixtape-Silhouette mit Wappen und Rückennummer oder Position.
- Optional eigene freigegebene WebP-Dateien unter `/data/portraits/<Spieler-ID>-<Vereins-ID>-<Vorname> <Nachname>.webp` ablegen. Beispiel mit fiktiven Daten `123-9-Max Beispiel.webp`. Exakte Schreibweise wie im Spielerprofil, idealerweise quadratisch 160 × 160 Pixel. Höchstens 32 KiB pro Datei und 10 MiB insgesamt je Wettbewerb werden eingebunden. Überschüssige Dateien bleiben auf dem Datenträger und werden ignoriert. Keine Migration.

## 15.12.2026 · W18.18 · Animationen

- Kurzer Plattenanlauf, Ticket und Barcode sowie Rückmeldung bei Navigation und Aufgaben. Die neuen Animationen respektieren die Systemeinstellung für reduzierte Bewegung.

## 15.12.2026 · W18.17 · Mixtape

- Schwarz und Gold im Dunkelmodus, Papierweiß, Aubergine und Rotorange im hellen Design. Lokale Schrift Anton und eigene SVG-Symbole.
- Dashboard mit Vinylmotiv und Teamticket. Gemeinsame Gestaltung für Tabellen, Diagramme, Dialoge und mobile Navigation. Ein direkter Schalter im mobilen Kopfbereich wechselt das Design.
- Mixtape Gold ist die neue Voreinstellung für das Live-Board. Gespeicherte Farbwünsche bleiben bestehen. Keine Änderungen an Handel und Datenbank.

## 15.12.2026 · W18.16 · Übersicht und Navigation

- Heute bündelt Startelfwarnungen, stellt die wichtigste Aufgabe heraus und zeigt alle dringenden Aufgaben direkt. Das Dashboard übernimmt die Handelsbilanz aus Finanzen.
- In der Handelsbilanz führt die Auswahl eines Managers direkt zu seinen Geschäften. Zur Übersicht hebt den Filter auf.

## 15.12.2026 · W18.15 · Managerentscheidungen

- Heute zu tun nennt Wechsel, Budgetrettung, Positionsbedarf und eine finanzierbare Startelfoption vor der Deadline. Hinweise lösen keine Transfers aus.
- Handelsgewinn zeigt je Manager abgeschlossene Käufe und Verkäufe seit Ligastart bzw. letztem Reset. Schätzwerte sind nur auf Wunsch in den Details enthalten. Fehlende Historie und nicht zugeordnete Verkäufe werden gekennzeichnet.

## 15.12.2026 · P2 · Betriebsüberwachung

- Docker prüft weiter die API über `/api/health`. `/api/ready` prüft zusätzlich die Lesbarkeit der Schemaversion. `/api/monitoring` zeigt nach Anmeldung die Aktualität des Liga-Syncs und der Trader-Runden sowie Zähler für Datenbankprobleme.
- Der Docker-Test misst die Zeit bis zur Betriebsbereitschaft. Der SQLite-Test prüft 200 Anfragen mit acht parallelen Clients unter Schreiblast und meldet das 95. Perzentil. Keine Migration.

## 14.12.2026 · P1 · SQLite und Handelsjournal

- Session-Zeitstempel werden nach fünf Minuten separat aktualisiert. Bei SQLite wartet dieser optionale Schreibversuch maximal 50 ms auf die Sperre. Sessions werden nach dem Versuch erneut geprüft. Bei Lesefehlern gibt die API 503 zurück.
- Einheitliche Sperrreihenfolge und weniger Schreibvorgänge für das Lernmodell. Bei gesperrter Datenbank wird nur der lokale Abschluss einer bestätigten Aktion einmal wiederholt. Ein offener Journaleintrag verhindert ein zweites automatisches Gebot. Keine Schemaänderung.
- Der Demo-Test prüft Doppelgebote und HTTP 429 mit getrennten Angeboten.

## 14.12.2026 · P0 · Docker-Healthcheck

- Der lokale HTTP-Test verwendet nur die Python-Standardbibliothek und zwei Sekunden Verbindungs- und Lesetimeout. Docker lässt fünf Sekunden und 60 Sekunden Anlaufzeit zu. CI prüft das Image im isolierten Demo-Modus vor dem Push. Keine Datenbankänderung.

## [Unveröffentlicht] – Kickbase Insights 4.0

### Welle 18 – Trading Intelligence (Details: `docs/intelligence/`)

#### Hinzugefügt
- W18.07: Opportunity Scanner auf der Marktseite: Marktchancen nach risikobereinigten Punkten je Million, Schatten-Budgetplan, Effizienz und sich ausschließende Tauschideen. Nur Analyse (`/api/trading-intelligence`).
- W18.08: Marktbarometer auf der Marktseite: Marktphase nach Spielplan, Kaderwert, Einsatzchance und Konzentration nach Spielern, Vereinen und Positionen. Nur Beschreibung, keine Empfehlung.

### Welle 17 – Squad Intelligence (Details: `docs/intelligence/`)

#### Hinzugefügt
- W17.01–W17.03: Kaderbewertung, Schwachstellen mit stabilen Codes und Punkteprognose über 1, 3 und 5 Spieltage (`/api/squad-intelligence`); fehlende Spiele werden gezählt, nicht aufgefüllt.
- W17.04: Transferziele aus Markt und Watchlist, geordnet nach der Schwachstelle, die sie schließen, mit Begründungscodes. Nur Analyse.
- W17.07: Squad-Cockpit auf der Watchlist-Seite.
- W17.08: Kaderplaner auf der Watchlist-Seite: Entwicklungsplan Schritt für Schritt und Transferketten mit Kosten, Erlös und Kontostand danach.
- W17.05/W17.06: Kaderentwicklungsplan je Schwachstelle und Transferketten (Verkauf finanziert Kauf) als What-if im selben Endpunkt; geschützte Spieler werden nie vorgeschlagen.

#### Behoben
- W17.10: Ein Transferziel ohne bekannte Spiele gilt als „Form unbekannt“, nicht als 0 Punkte.

### Welle 16 – Manager Intelligence Foundation (Details: `docs/intelligence/`)

#### Hinzugefügt
- W16.02: Manager DNA je Liga (Saisonziel, Risiko, Punkteorientierung, Kapitalwachstum, Kaderstabilität), versioniert, Tabelle `managerprofile`. Ändert keinen Handel.
- W16.03: Vorschau, was die DNA in der Strategie ändern würde, mit riskanteren Werten und Konflikten. Übernahme nur bestätigt über den Strategie-Store; Kredit, Limits und Sperren werden nie verändert.
- W16.04: Recommendation-Vertrag (`/api/recommendations`) mit Datenstand, Evidenz, Wirkung, Alternativen und Blockierungsgründen.
- W16.05–W16.07: DNA-Editor im Reiter „Strategie“, Action Center mit Server-Empfehlungen, Cockpit mit DNA und offenen Empfehlungen je Liga.

## [Unveröffentlicht] – Auto-Trader 3.0

### Welle 15 – Manager Intelligence & UX (Details: `docs/autotrader/RELEASE_W15.md`)

#### Hinzugefügt
- W15.10: Datenqualität je Bereich (`/api/data-quality`), Hinweis über jeder Seite, wenn Kader, Markt oder Deadline nicht frisch sind (W15.16).
- W15.12/W15.13: Navigation in fünf Bereichen; Trader Control Center mit fünf Reitern und Zusammenfassung (Modus, Pause, Risiko, nächste Runde, offene Gebote).
- W15.14: Strategieprofile mit Einheiten, Risikorichtung und Konflikten vor dem Übernehmen.
- W15.18/W15.19: Daily Action Center auf „Heute“; Spieltagsbereitschaft mit getrennten harten Risiken, offene Gebote vor der Deadline zählen mit.
- W15.20/W15.21: persönliche Spielerbewertung am Markt; Transferziele mit Priorität und Kaderplanung (Tabelle `transfertarget`, nichts an Kickbase).
- W15.22: Multi-Liga-Cockpit (`/api/cockpit`), nur lesend.
- W15.23–W15.26: What-if-Ansichten hinter Flags (alle Standard off, nur Anzeige, der Trader liest sie nie): `transfer_combinations`, `capital_efficiency`, `exit_strategies`, `strategy_health`.
- W15.11: Walk-forward-Validierung mit Embargo, Look-ahead-Prüfung und Evidenzgewichten im Lern-Werkzeug.
- W15.27–W15.29: Messwerkzeug `tools/ui-audit/perf.mjs`; 90-Tage-Mehrnutzer-Test; Fehler- und Recovery-Tests (Rate-Limit, Ausfall, fehlende Felder, Zeitumstellung, Saisonwechsel).

#### Geändert (nur strenger, ohne Flag)
- W15.06: Handelslimits = min(persönlich, hart); unbekannter Verein blockiert (`CLUB_UNKNOWN`).
- W15.10: Spielplan älter als 12 h: kein Gewinngebot, kein Kredit (`DATA_STALE`).
- W15.05: Handelssperre je Nutzer und Liga über Prozesse; manuelles Gebot bekommt nach 30 s 409; verlorene PostgreSQL-Lease stoppt das Senden.
- W15.07–W15.09: autonomes Lernen nur aus bestätigten Ausgängen; Ableitung „kein Käufer“ nur nach vollständigem Transfer-Sync; deterministische Lernstichprobe.
- W15.03: Einstellungen mit Revision; ein veralteter Tab bekommt 409 statt zu überschreiben.

#### Behoben
- W15.02: Strategie-Entwurf einer Liga konnte in einer anderen übernommen werden.
- W15.03: Verlorene oder vertauschte Speicherungen der Einstellungen.
- W15.04: Relisting, Transferzuordnung, manuelle Gebotserhöhung und Ablauf in der Auktionsabrechnung.
- W15.06: Persönliche Analyse-Limits wirkten als Handelslimits (vierter Vereinsspieler möglich).
- W15.08: Ableitung „kein Käufer“ bei unvollständigem Transfer-Sync; späte Transfers korrigieren jetzt.
- W15.16/W15.17: Veraltete Daten wirkten aktuell; zu kleine Ziele, Reiter ohne Pfeiltasten.
- W15.19: Offene Gebote vor der Deadline fehlten in den Spieltagsprüfungen.
- W15.27: Doppelte Watchlist-Abfrage bei Kickbase; What-if-Anfragen bei ausgeschalteten Flags.
- W15.28: Gewinnposition in der Startelf fehlte in der Kapitaleffizienz.
- W15.29: Kickbase-Rate-Limit (429) kam als „400 Error“ an; jetzt vorübergehender Fehler (502). Geldaktionen werden weiter nie wiederholt.
- W15.30: Rollback auf die Vorversion konnte in einer neu angelegten Datenbank keine Automatik-Zeilen anlegen (`settings_revision` ohne DB-Default).
- W15.01: CI-UI-Audit hing in der Playwright-Installation bis zum Job-Limit.

### Hinzugefügt
- W14.30: Flag `inferred_no_buyer` (Standard off). Kickbase-Angebote, für die bis 2 Tage nach dem Ende kein Transfer kam, zählen in der Shadow Intelligence als Angebote ohne Käufer; jedes Gebot gilt dann als gewonnen. So werden aus bisher unbekannten Auktionen Lerndaten. Nur Lern- und Analysedaten, kein Handel.
- W14-Nachtrag: Der Trader-Export enthält `learning_data` (Snapshots mit Analyse, Lernversionen, Prognose-Beobachtungen). Das Offline-Werkzeug `tools/autotrader/learning_data.py` prüft die Datenabdeckung, kalibriert die Altersgewichtung (Walk-Forward) und spielt ganze Strategien auf Snapshots nach (E11.01). Dazu kommt ein Langzeit-Benchmark der Schattenportfolios über simulierte Tage mit Ausfallpause.

### Behoben
- W14.25-Folge: `react-router` 7.18.4 → 7.18.5 (GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj, beide High); das Dependency Gate hatte den Frontend-Build gestoppt.
- W14.29: Shadow Intelligence 2.0 rechnet Entscheidungs-Snapshots wieder ab. Der Transfer wurde bisher nur innerhalb von 1 Sekunde um das berechnete Auktionsende gesucht und nie gefunden; jetzt gilt eine Toleranz von 10 Minuten bei unveränderten Verkäufer- und Überlappungsprüfungen. Bisher ohne Beleg abgeschlossene Snapshots werden einmal neu abgerechnet.
- W14-Audit-Nachtrag: CI blockiert jetzt nicht ausgenommene High/Critical CVE-Funde (mit ablaufender, paketgenauer Allowlist). Schattenportfolio-Simulationen werden mit Tick-Budget und zwei Worker-Slots asynchron vertagt. Lernmodelle und Papierbeobachtungen sind je Nutzer und Liga isoliert. W14.16 konfiguriert nur Platzaufschlag und Prognoseschwelle hinter einem ausgeschalteten Flag; altersgewichtetes effektives n wird zunächst nur als Shadow-Bericht ausgegeben. CI und Backend-Runtime-Abnahme für diese Folgecommits stehen noch aus.
- Welle 14F (Audit): Die Oberfläche zeigt die neuen Daten: Maximalgebot neben dem internen Kredit, Tilgungsplan, unbekannte Auktionsausgänge, Lernsperre mit Freigabe und Datengrundlage. Das Abschluss-Review behebt drei weitere Fehler: Verkaufskapazität doppelt gezählt, Cache nicht threadsicher, Portfolio-Grenze bei parallelen Anfragen. Abschlussbericht in `docs/autotrader/AUDIT_W14.md`.
- Welle 14E (Audit): Eine Planungsrunde ist im Median etwa 40 % schneller (106 → 65 ms), das Zuschlagsmodell v2 je Runde rund 450-mal, bei gleichen Ergebnissen. Fehlende Datenbankindizes werden beim Start angelegt. Gestoppte Portfolios werden nach 90 Tagen archiviert. Das Image installiert festgelegte Versionen auf festgelegten Basis-Images und trägt seinen Commit.
- Welle 14B-Rest und 14D (Audit): Der Strategievergleich wertet neben dem Vermögen auch Minus-Risiko und Punkte, berücksichtigt abhängige Tage und manuelle Transfers. Lernkonfidenz gilt je Preisklasse, widersprüchliche Vorschläge werden nie automatisch umgesetzt. Stressabschläge kommen aus den Prognosefehlern der Liga (nie milder als bisher). Ein Minus bekommt einen Tagesplan zur Tilgung mit früher Warnung. Die Auktionsstatistik weist ihre Quellen aus.
- Welle 14C (Audit): Ein zentraler Auction Resolver ersetzt das Zuordnen „erster Transfer nach dem Gebot“; mehrdeutige oder unvollständige Transfers lehren nichts mehr. Offene virtuelle Gebote der Schattenportfolios bleiben reserviert, bis sie aufgelöst sind. Die Haltedauer läuft durchgängig durch Rangfolge und Rotation. Lernvorschläge stützen sich auf Shadow Intelligence 2.0, je Auktion einmal. Ein ligaeigenes Lernmodell steht hinter dem Flag `league_learning`. KI-29 (Start-Wettlauf beim Anlegen des Nutzers) ist behoben.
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
