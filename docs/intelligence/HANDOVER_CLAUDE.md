# Übergabe Claude (Agent C)

```
AGENT: C (Claude Code)
WAVE: 16 (Integrator: G)
BASE_SHA: 4ffc0c7 (W15 final, 3.1.0, CI „Build“ grün)
HEAD_SHA: siehe Commit dieser Datei auf work/claude/w16
DONE: Bestandsprüfung. M15 erfüllt (W15.11 partial, Datenblocker dokumentiert).
TESTS: keine, nur Doku geändert.
FAILED: –
NEXT: W16.06 sobald W16.04 done; W16.05/W16.07 sobald W16.02 done.
CLAIMED_FILES: keine (W16.06 später: frontend/src/lib/actions.ts, pages/Dashboard.tsx)
CONTRACT_CHANGES: nur Vorschlag unten, nicht verbindlich.
BLOCKERS: Alle C-Pakete der Welle 16 hängen von W16.02/W16.04 (G) ab.
  Es gibt noch keinen Integrationsbranch codex/intelligence-4,
  kein STATE.md und kein CONTRACTS.md. Beides legt der Integrator (G) an.
```

## Anhang: Vertragsbedarf des Frontends (Vorschlag für W16.04 / W16.02)

Vorschlag für die Arbeit an CONTRACTS.md, keine Festlegung.

- **Recommendation (W16.04):** stabile `id` zur Deduplizierung, `reason_code` (GROSSBUCHSTABEN, wie `core/risk.py`), `priority`, `title`, `reason`, `as_of` (UTC), `valid_until`, `user_id`/`league_id`/`season`, `config_version`, `evidence_level`, `expected_effect` (Euro als `int`, Punkte), `uncertainty`, `alternatives[]`, `blocked_by[]` (Reason Codes) und `target` (Route + Parameter für den Deep Link).
  - Grund: `lib/actions.ts` (W15.18) leitet die Priorität heute aus Textpräfixen der Coach-Prüfungen ab (z. B. „Budget negativ“). Mit `reason_code` entfällt diese Geschäftsregel im Frontend.
- **Manager DNA (W16.02):** `GET`/`PUT` je Liga mit `revision` und Konflikterkennung wie bei `userautomation.settings_revision` (409 bei veralteter Revision). Felder mit Wertebereich, Standard und Typ, damit der Editor keine Grenzen selbst festlegt. Die Vorschau (W16.03) liefert die betroffenen Strategieparameter mit alt/neu.
- **Cockpit (W16.07):** `/api/cockpit` je Zeile um eine Kurzfassung der Manager DNA (Profilname, Revision) und die Anzahl offener Empfehlungen je Priorität ergänzen. Die bestehenden Felder bleiben unverändert.
