# Welle 15 – Manager Intelligence & UX (Arbeitsliste)

Basis `8b35ebb` (Branch `codex/autotrader-3-audit-w14`) · Arbeitsbranch `claude/kickbase-insights-w15-y6bq0y` (Vorgabe der Sitzung statt `codex/manager-intelligence-w15`) · kein Push ohne Freigabe.

Status: `done` · `partial` (Teil umgesetzt, Rest offen) · `open` · `blocked` (Ursache in Spalte Blocker).

| ID | Prio | Status | Abh. | Commit | Tests | Blocker / Notiz |
|---|---|---|---|---|---|---|
| W15.01 Baseline/Release | P0 | done | – | s. Git-Log | Backend 40/40, Shadow 19, Migration, Frontend 6, PG lokal 34 | Abbruch = UI-Audit-Timeout (s. u.) |
| W15.02 Liga-State | P0 | done | 01 |  | scope.test (2), tsc, Build | Seite wird je Nutzer+Liga neu aufgebaut; Prüfung/Simulation tragen ihren Scope |
| W15.03 Speicher-Races | P0 | open | 02 | | | |
| W15.04 Auktionsidentität | P1 | open | 01 | | | |
| W15.05 Notfallmatrix | P0 | open | 04 | | | |
| W15.06 Limits | P1 | open | 01 | | | |
| W15.07 Evidenzmodell | P1 | open | 04 | | | |
| W15.08 Verspätete Transfers | P1 | open | 07 | | | |
| W15.09 Lernstichprobe | P1 | open | – | | | |
| W15.10 Datenqualität | P1 | open | – | | | |
| W15.11 Lernvalidierung | P1 | open | 09 | | | reale Validierung datenabhängig |
| W15.12–W15.17 UI | P2 | open | 02, 03 | | | |
| W15.18–W15.22 Manager | P2 | open | 10 | | | |
| W15.23–W15.26 Trading | P2 | open | 07 | | | nur What-if/Shadow |
| W15.27–W15.29 Perf/Betrieb | P1/P2 | open | – | | | |
| W15.30 Abschluss | P1 | open | alle | | | |

## W15.01 – Baseline und Release-Verifikation

- **Commit:** `8b35ebb00a381411b945228f707f3291a83a5fc6` liegt auf `codex/autotrader-3-audit-w14`, nicht auf `main`.
- **Image:** Run 46757177742, Job `image` grün:
  - `ghcr.io/icebrezzer/kickbase-insights:sha-8b35ebb` und `:codex-autotrader-3-audit-w14`;
  - Manifest-Liste `sha256:61a8578b33091f0f654b9e3a59e1581f727f334adcdf8a7ae05bdb03ed6a6ed7`;
  - Label und Annotation `org.opencontainers.image.revision=8b35ebb00a381411b945228f707f3291a83a5fc6`.
  - **Zuordnung bestätigt** über das Build-Log. Ein Pull des Images war aus der Sitzung nicht möglich (Registry-API nicht freigegeben).
- **Warum „cancelled“:**
  - `backend`, `frontend`, `postgres` und `image` liefen grün.
  - `ui-audit` hing 23 Minuten in `npx playwright install --with-deps` (apt) und lief in das Job-Limit von 25 Minuten.
  - Danach schlug „Publish“ mit `cd: ui-audit: No such file or directory` fehl. Das ist ein Infrastruktur-Hänger, kein Produktfehler.
  - **Fix:** eigener Installationsschritt mit 8 Minuten Limit, Screenshots 12 Minuten, „Publish“ nur, wenn Dateien vorhanden sind.
- **Baseline lokal (Python 3.13.18, Node 22.23.5):**
  - alle 40 CI-Backend-Schritte grün, inklusive Ruff, Smoke-Test, Benchmarks und Werkzeugen;
  - Trader-Runde p95 181 ms; Catch-up unter Last p95 367 ms, Maximum 614 ms (Ziel ≤ 500 ms bzw. ≤ 1,5 s);
  - Shadow-Unittests 19/19;
  - Migration gegen `ebf50d3` grün;
  - Frontend: `npm ci`, Build und 6 Tests grün;
  - `check_db_paths` gegen lokales PostgreSQL 16: 34/34.
- **Nicht ausgeführt:** UI-Audit (Playwright-Screenshots) lokal, Dependency-Audit gegen das Live-Advisory-Netz.
- **Bestehende Fehler:** keine im Baseline-Lauf.

## W15.02 – Ligaübergreifender UI-State

- **Befund (reproduziert per Code-Analyse):**
  - `ConfigSection` hielt Entwurf, Prüfergebnis (`base_version`) und Was-wäre-wenn im lokalen State. Der Seitencontainer wurde nur je Pfad neu aufgebaut, nicht je Liga.
  - Nach einem Wechsel A → B mit gleicher Versionsnummer blieb „Übernehmen“ aktiv. Der Entwurf aus A wäre mit `expected_version` = 3 an Liga B gegangen, und der Server hätte ihn angenommen.
  - Dasselbe galt für offene Dialoge und Formularzustände anderer Seiten.
- **Lösung:**
  - `LeagueContext` liefert einen `scope` aus Nutzer und Liga (`lib/scope.ts`).
  - `AppShell` baut die Seite je Pfad **und** Scope neu auf.
  - Prüfergebnis und Simulation merken ihren Scope und gelten nur dort. Das schützt zusätzlich, falls ein Ergebnis nach dem Wechsel eintrifft.
  - TanStack ruft die Callbacks je `mutate` nach dem Unmount nicht mehr auf. Queries waren bereits nach `leagueId` getrennt.
- **Tests:** `tests/scope.test.mjs` prüft zwei Ligen mit gleicher Version, ein verspätetes Ergebnis und einen anderen Nutzer in derselben Liga.
- **Nicht ausgeführt:** Browser-Test des Wechsels während eines laufenden Requests. Folgt in W15.17.
