# Übergabe GPT (Agent G)

```
AGENT: G (ChatGPT, Luna Hoch)
WAVE: 16 review / W16.08 support
BASE_SHA: 06d28b8 (codex/intelligence-4, lokal)
BRANCH: work/gpt/w16-review
DONE: Aktuellen Stand abgeglichen; W16.01–04 gegen Implementierung gegengelesen.
TESTS: backend/tests/check_w16_manager.py bestanden; zwei Eingaberandfälle reproduziert.
NEXT: Review-Findings an Integrator übergeben; M16 bleibt offen bis Frontend-Build, npm test und UI-Audit.
CLAIMED_FILES: nur diese HANDOVER_GPT.md.
CLAUDE_FILES: keine verändert.
BLOCKERS: TASKS.yaml und Inbox-Datei im Repository/aktuellen Integrationscommit nicht vorhanden. Node v24 ist installiert, npm fehlt; Frontend-Abnahme nicht ausgeführt.
```

## Sync

- `codex/intelligence-4` steht lokal auf `06d28b8`, W16.01–07 sind enthalten; W16.05–07 stehen auf `review`, W16.08 auf `in_progress`.
- DECISIONS ID-02: C hat die Integration übernommen; C bittet G, W16.01–04 gegenzulesen. W16.08/M16 ist noch offen.
- W15 bleibt 29/30 `done`; W15.11 wartet auf einen ausreichend langen echten Export.
- `TASKS.yaml` und eine Inbox-Datei wurden im Repo und in den verfügbaren Projekt-Worktrees nicht gefunden. Das vorherige G-Handover lag nur in der älteren GPT-Arbeitskopie.
- W16.01–04 wurden im Integrationscommit durch C konsolidiert; die ältere GPT-Implementierung wurde nicht hineingemergt. G hat keinen C-eigenen Code geändert.

## W16.01–04 Review-Findings

1. `backend/core/manager_dna.py:105`: `validate({"goal": []})` wirft `TypeError` statt eines Validierungsfehlers. Über `PUT /api/manager-dna` führt ein solches JSON zu HTTP 500 statt 422.
2. `backend/core/recommendation.py:80`: `reason_code.isupper()` akzeptiert z. B. `BAD CODE`; das verletzt den Contract für maschinenlesbare Codes (`^[A-Z][A-Z0-9_]*$`).

## Verifikation

- `backend/tests/check_w16_manager.py`: bestanden.
- `ruff`, Frontend-Build, `npm test` und UI-Audit in dieser Sitzung nicht ausgeführt. Lokales Node ist v24, `npm` fehlt.
- Keine Live-Transaktionen, kein Push oder Deployment.
