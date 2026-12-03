# Entscheidungen Kickbase Insights 4.0

Architekturentscheidungen ab Welle 16. Frühere: `docs/autotrader/DECISIONS.md` (ADR-001 ff.).

## ID-01 – Basis von 4.0 ist W15 final (`4ffc0c7`), nicht `8b35ebb` (03.12.2026)

Der Plan nannte `8b35ebb`. Welle 15 liegt aber vollständig auf `claude/kickbase-insights-w15-y6bq0y` (31 Commits weiter, 3.1.0, CI grün). Integrationsbranch `codex/intelligence-4` beginnt dort.

## ID-02 – Agent C übernimmt in Welle 16 G-Pakete und die Integration (03.12.2026)

G hatte keinen Stand und keine Übergabe hinterlegt; alle C-Pakete hingen an W16.02/W16.04. Auf die Rückfrage hat der Auftraggeber mit „Mach weiter“ geantwortet. Sobald G einsteigt, gilt wieder die Aufteilung des Masterplans; G prüft W16.01–04 in seiner ersten Sitzung.

## ID-03 – Manager DNA als eigene versionierte Tabelle, ohne Schema-Version

`managerprofile` ist append-only wie `strategyconfig` (ADR-010: eine neue Tabelle braucht keine Migration). Ein älteres Release ignoriert die Tabelle; ein Rollback braucht deshalb keine Datenbankwiederherstellung.

## ID-04 – Mapping durch Interpolation der bestehenden Profile

Statt neuer Konstanten: 0/50/100 entsprechen `conservative`/Standard/`aggressive` aus `core.trader.PROFILES`. Damit bleibt jeder Wert in den Grenzen des Schemas, und eine neutrale DNA schlägt genau den Standard vor. Kredit, Limits und Sperren werden nie gemappt (keine autonome Erhöhung von Kreditgrenzen, Sperren bleiben beim Nutzer). Die Übernahme ist ein eigener, bestätigter Schritt über den bestehenden Strategie-Store.

## ID-05 – Recommendations: Server und Browser, ein Vertrag

Der Server erzeugt in W16 nur Empfehlungen aus Daten, die er schon hat (Datenqualität, Kontostand, Gebote, Abgleich, DNA). Die W15.18-Quellen im Browser (Coach-Prüfungen, Trader-Prognose, Marktgebote) bekommen dieselben Reason Codes und werden mit den Server-Empfehlungen über die `id` dedupliziert. W21 (Decision Engine) zieht sie auf den Server.
