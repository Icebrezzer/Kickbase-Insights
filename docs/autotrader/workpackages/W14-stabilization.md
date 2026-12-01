# W14 – Senior Code Audit, Stabilisierung und Performance

Befunde, Ursachen, Lösungen und Nachweise: `../AUDIT_W14.md`. Branch `codex/autotrader-3-audit-w14`.

| Paket | Teilrelease | Priorität | Status | Commit |
|---|---|---|---|---|
| W14.00 Baseline und Reproduktion | 14A | P0 | done (Speicher/DB-Größe mit 14E) | – |
| W14.01 Maximalgebot | 14A | P0 | done | `7600357` |
| W14.02 Sicherheitenregister | 14A | P0 | done | `7600357` |
| W14.03 Finanzierung je Auktionsausgang | 14A | P0 | done | `7600357` |
| W14.05 Revalidierung | 14A | P1 | done | `94786ff` |
| W14.04 Lern-Rollback | 14B | P0 | done | `7ea1411` |
| W14.11 Champion-Challenger | 14B | P1 | done | `7ea1411`, `4e2add5` |
| W14.12 Lernkonfidenz | 14B | P2 | done (Altersgewichtung offen) | `9648cf1` |
| W14.06 Auction Resolver | 14C | P1 | done | `97b97b1` |
| W14.07 Verpflichtungsregister Portfolios | 14C | P1 | done | `82ab9c3` |
| W14.08 Lern-Pipeline mit ShadowAnalysis | 14C | P1 | done | `ea06413` |
| W14.09 Liga-Lernmodell | 14C | P1 | done; globales Lernen später standardmäßig isoliert (W14.27) | `12285dd` |
| W14.10 Haltedauer durchgängig | 14C | P1 | done | `ea4510f` |
| W14.13 Empirische Stressabschläge | 14D | P2 | done | `97c55d0` |
| W14.14 Auktionsmodell, Quellen | 14D | P2 | done (Ausweis der Quellen; Kalibrierung seit E07.02) | `0a25086` |
| W14.15 Tilgungsplan | 14D | P2 | done (Nutzen an echten Daten offen) | `97c55d0` |
| W14.16 Configuration Engine | 14D | P2 | zwei Werte über API/UI konfigurierbar; Schema-v2-Versionierung, Vorschau, Bounds, Flag-off-Parität und Settings-Roundtrip in CI bestanden | `3940db3`, `ba88f46`, `41ef2b6`, `a122ea0` |
| W14.21 KI-29 | 14E | P2 | done | `434ebb4` |
| W14.17 Auktionsmodell-Performance | 14E | P2 | done | `61c7e68` |
| W14.18 Planungs-Performance | 14E | P2 | done | `61c7e68` |
| W14.19 Portfolio-Performance | 14E | P2 | fällige Portfolios, Tickbudget, max. Parallelität 2, verzögerte Arbeit und Duplikatschutz; langsamer Catch-up-Repro in CI bestanden; Langzeit-Aufholung 36 h mit Pause: 0 Duplikate, p95 114 ms (realistisch) / 317 ms (Last); verbindliches Ziel festgelegt (≤ 250 ms bzw. ≤ 500 ms, max. 1 s bzw. 1,5 s) und in der CI geprüft | `2ed9382`, `9462201`, `ff1b493`, `4bc8b08` |
| W14.20 Datenbank und Aufbewahrung | 14E | P2 | done | `e225250` |
| W14.22 Docker und Abhängigkeiten | 14E | P2 | done (Image-Build nach Push in CI) | `52f1bee` |
| W14.21 Portfolio-Grenze parallel | 14F-Review | P2 | done | `fb6ece9` |
| W14.23 UI/UX-Audit | 14F | P2 | CI-Build und 112 Phone/Tablet/Desktop-Ansichten ohne Overflow-/Browserfehler; Tablet-Planer zeigt im Full-Page-Bild die fixe Navigation über dem Feld | `fb6ece9`, UI-Artifact `ba88f46` |
| W14.24 Abschlussregression | 14F | P0 | done: Suite 36/36 zweimal, Pläne identisch, Benchmark | – |
| Abschlussbericht | 14F | – | `AUDIT_W14.md` Abschnitt 7 | – |
| W14.25 Dependency Gate | Audit-Nachtrag | P1 | High/Critical blockierend; CVE-Allowlist mit Ablauf, Owner und Grund | `2d7e98d`, `b1a8ed5`, `69ce061` |
| W14.27 Lernisolation | Audit-Nachtrag | P1 | strikt je Nutzer und Liga; Legacy-Modelle werden ignoriert; Isolationstest in CI bestanden | `2894963`, `d35f3d2`, `7f15dc3`, `a122ea0` |
| W14.28 Altersgewichtung | Audit-Nachtrag | P2 | Halbwertszeit 30 Tage, Mindest-n 10, Shadow-only; Kalibrierwerkzeug `learning_data.py` fertig, reale Daten reichen nicht (7 bzw. 4 Ausgänge über ~1 Tag), nicht aktiviert | `205314c`, `85207f1`, `a122ea0` |
| W14.29 Snapshot-Abrechnung | Datenanalyse 01.12. | P1 | done: Toleranz 10 min statt 1 s, einmalige Neuabrechnung; am Server bestätigt (3 von 3 Transfers zugeordnet) | – |
| W14.30 Angebote ohne Käufer | Datenanalyse 01.12. | P2 | done hinter Flag `inferred_no_buyer` (Standard off) | – |

Der begrenzte Lernmodus (`bounded_learning`) ist nach 14C technisch freigabefähig. Er sollte aber erst nach ≥ 14 Tagen gesammelter Daten auf `live` gehen.

| E11.01 Strategie-Backtest | Nachtrag | P3 | Backtest auf Snapshots fertig (Hälften-Split, fester Seed, Mindestabdeckung); Export liefert die Daten; reale Snapshots fehlen noch (0 im Export) | – |
