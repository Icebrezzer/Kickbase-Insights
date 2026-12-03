# Masterplan Kickbase Insights 4.0 (Kurzfassung)

Ziel: vom Analyse- und Autotrader-Tool zur erklärbaren, kontrolliert selbstlernenden Manager Intelligence Platform. Primärziel ist der sportliche Ligaerfolg bei kontrolliertem Risiko; Vermögen ist Mittel zum Zweck. Kein Rewrite, keine Pflicht-KI.

Regeln: `AGENTS.md` und `docs/autotrader/SAFETY_RULES.md` gehen vor. Neue Handelslogik nur hinter Flags (Standard `off`). Agenten: **G** (Backend, Algorithmen, Risk), **C** (Frontend, UX, Integration), **I** (Integrator der Welle; gerade Wellen G, ungerade C, Übergabe erlaubt).

Paketstatus und Zuständigkeit: `STATE.md`. Schnittstellen: `CONTRACTS.md`. Entscheidungen: `DECISIONS.md`.

| Epic / Welle | Pakete | Gate |
|---|---|---|
| 15 Stabilisierung | W15.01–30 (abgeschlossen, Branch `claude/kickbase-insights-w15-y6bq0y`) | M15 |
| 16 Manager Intelligence Foundation | 01 Bestand [G] · 02 Manager DNA [G] · 03 Strategie-Mapping [G] · 04 Recommendation Contract [G] · 05 DNA-Editor [C] · 06 Action Center [C] · 07 Mehr-Ligen-Übersicht [C] · 08 Abnahme [I] | M16 Manager Core |
| 17 Squad Intelligence | 01 Kaderbewertung · 02 Schwachstellen · 03 Mehrspieltag-Prognose · 04 Transferziel-Ranking · 05 Kaderentwicklungsplan · 06 Transferketten [G] · 07 Squad-Cockpit · 08 Kaderplaner [C] · 09 Abnahme [I] | M17 Squad Pro |
| 18 Trading Intelligence 4.0 | 01 Kapitalallokation · 02 Kapitaleffizienz · 03 Marktphasen · 04 Portfolio-Risiko · 05 Handelsprioritäten (Shadow) · 06 Exit-Optimierung [G] · 07 Opportunity Scanner · 08 Marktbarometer [C] · 09 Abnahme [I] | M18 Trading Pro |
| 19 Competitive Intelligence | 01 Gegnerprofile · 02 Konkurrenzstärke · 03 Positionsknappheit · 04 Konkurrenzvergleich [G] · 05 Konkurrenz-Cockpit [C] · 06 Abnahme [I] | M19 League Intelligence |
| 20 Season Intelligence | 01 Saisonziele · 02 Saisonphasen · 03 Saisonprognose · 04 Szenarien · 05 Strategieanpassung [G] · 06 Saisonplaner [C] · 07 Abnahme [I] | M20 Season Manager |
| 21 Unified Decision Engine | 01 Decision Context · 02 Handlungsgenerator · 03 Nutzenfunktion · 04 Ressourcenplanung · 05 Risk-Integration · 06 Decision Replay [G] · 07 Decision Center [C] · 08 Abnahme [I] | M21 Intelligence 4.0 |
| 22 Strategy Lab 2.0 | 01 Simulation · 02 Benchmark · 03 Lern-Evidenz · 04 Kalibrierung · 05 Adaptivität · 06 Champion-Challenger [G] · 07 Strategy Lab UI [C] · 08 Abnahme [I] | M22 Adaptive Manager |
| 23 AI Manager Assistant | 01 Tool Contracts · 02 Provider · 03 Kontext/Token · 04 KI-Sicherheit [G] · 05 Assistant UI [C] · 06 Abnahme [I] | M23 AI Assistant |
| 24 Final Product Experience | 01 Dashboard · 02 Design System · 03 Mobile/Desktop · 04 Benachrichtigungen [C] · 05 Performance · 06 Langzeitbetrieb · 07 Security [G] · 08 E2E-Abnahme [C] · 09 Release [I] | M24 4.0 Final |

Jedes Gate ist ein möglicher Zwischenrelease (Ablauf und Voraussetzungen: `RELEASES.md`, `docs/autotrader/RELEASE_CHECKLIST.md`). Push und Deployment nur nach ausdrücklicher Freigabe.
