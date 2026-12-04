# Releases Kickbase Insights 4.0

Ablauf je Release: `docs/autotrader/RELEASE_CHECKLIST.md`. Nur unveränderliche Images (Digest oder SHA-Tag). Push und Deployment nur nach ausdrücklicher Freigabe.

| Gate | Commit | Version | CI | Deployt | Offene Risiken |
|---|---|---|---|---|---|
| M15 | `4ffc0c7` | 3.1.0 | „Build“ grün | nein | W15.11 partial (realer Export fehlt), `docs/autotrader/RELEASE_W15.md` §7 |
| M16 | `0a18323` | – | Lauf 47116767188 grün (backend, postgres, frontend, ui-audit, image) | nein | Image nur mit Branch-Tag; DB-Upgrade additiv (`managerprofile`); gpt-Review W16.01–04 offen |
| M17 | `965c352` | – | Lauf 47313207689 grün (backend, postgres, frontend, ui-audit, image) | nein | Image nur mit Branch-Tag; keine DB-Änderung, kein Handelscode berührt (nur Analyse, `GET /squad-intelligence`); Transferketten sind What-if |
