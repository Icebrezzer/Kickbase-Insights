# Koordination der Agenten (E00-P)

Zusammenarbeit von **gpt** (ChatGPT/Codex) und **claude** (Claude Code) über das Repository, ohne zusätzliche Infrastruktur. Werkzeug: `python tools/agents.py` (nur Standardbibliothek, kein Push, kein Deployment, keine Kickbase-Aufrufe).

## Struktur (P00.01)

| Pfad | Inhalt | Schreibt |
|---|---|---|
| `config.json` | Agenten, Integrator, Welle, Integrationsbranch und -commit | Integrator |
| `tasks/<ID>.json` | ein Paket je Datei (zentrale Aufgabenübersicht: `agents.py status`) | beanspruchender Agent, Integrator |
| `.git/agents/status/<agent>.json` | aktuelles Paket, letzter HEAD, Zeitpunkt (live, nicht versioniert) | nur dieser Agent |
| `.git/agents/inbox/<agent>/<ID>.json` | eine Nachricht je Datei, sofort in allen Worktrees sichtbar (P00.08) | Absender; `ack` setzt den Status |
| `inbox/<agent>/<ID>.json` | Archiv der Nachrichten (`archive`, Integrator) und ältere, im Branch committete Nachrichten | Integrator |
| `../HANDOVER_<AGENT>.md` | Übergabe, höchstens 150 Wörter | nur dieser Agent |

Eine Datei je Paket und Nachricht: Zwei Agenten schreiben nie dieselbe Datei. **Nachrichten und Status gehen nicht über Branches** (P00.08): `send` schreibt in den gemeinsamen Ordner `.git/agents/` aller Worktrees, `inbox` liest zusätzlich Nachrichten aus jedem lokalen Branch. Gleiche Nachricht an mehreren Orten zählt einmal, mit dem weitesten Status (`open` → `read` → `done`). Beanspruchen zwei Agenten getrennt dasselbe Paket, wird das beim Zusammenführen ein Git-Konflikt auf genau dieser Datei.

## Paketschema (P00.02)

```
{ id, title, status: todo|claimed|in_progress|review|done|blocked,
  owner,            # geplant zuständig (Masterplan)
  agent,            # tatsächlich beansprucht
  gate, depends_on[], files[], base_commit, result_commit,
  tests,            # Text; nicht ausgeführte Tests ausdrücklich nennen
  blockers[{by, reason, at}], takeover?{from, reason, at},
  claimed_at, completed_at, integrated_at, updated_at }
```

Regeln, die `agents.py` durchsetzt:
- `claim` nur bei `todo`, erledigten Abhängigkeiten, freien Dateien (gleich oder Ordner/Unterordner zählt als Überschneidung) und aktuellem Stand (HEAD enthält `integration_commit`). Fremde Pakete nur mit `--takeover "Grund"`; der bisherige Owner bekommt eine Nachricht.
- `complete` nur mit eigenem Commit, ohne offene Änderungen an beanspruchten Dateien und mit Testergebnis; gibt die Dateien frei und meldet dem Integrator.
- `accept` (nur Integrator) erst, wenn der Ergebniscommit integriert ist.
- `release-ready` blockiert bei offenen Paketen, nicht integrierten Commits, Konflikten und Testangaben wie „nicht ausgeführt“.

## Protokoll (P00.03)

1. **Sitzungsstart und Paketgrenzen:** `python tools/agents.py start --agent <name>` – Stand, eigene Pakete, Inbox, nächstes Paket. Nichts weiter lesen als das und die betroffenen Quelldateien.
2. **Vor der Arbeit:** `claim`, dann `progress`.
3. **Nach jedem Paket:** Commit, `complete --tests "..."`, Übergabe aktualisieren, `handover-check`.
4. **Neue Abhängigkeit, fertige Schnittstelle:** `send --to <agent> --task <ID> --text "..."` und `CONTRACTS.md` (über den Integrator).
5. **Blocker:** `block <ID> --reason "..." [--to <zuständig>]`.
6. **Gelesen/erledigt:** `ack <Nachricht> [--done]`.
7. **Review-Findings** (P00.08): Der Integrator macht aus jedem Finding sofort ein Paket mit Owner (`add`) und antwortet dem Finder. Wer es behebt, beansprucht es vorher – keine Fixes ohne `claim`, sonst wird doppelt gearbeitet.
8. **Immer vom Integrationsbranch aus:** `start` warnt, wenn der Integrationsbranch Commits hat, die der eigene Stand nicht enthält; dann zuerst `git merge <Integrationsbranch>`.
9. **Umgebung:** Was lokal nicht läuft (fehlende Python-Pakete, kein Node/npm), wird in `complete --tests` als „nicht ausgeführt“ genannt. Der Integrator führt die vollen Suiten aus, CI ist maßgeblich. `agents.py` läuft ab Python 3.10.

Nachrichten: höchstens 100 Wörter, mit ID, Absender, Empfänger, Paketbezug und Status (`open`, `read`, `done`).

## Git-Workflow (P00.05)

- Am Sitzungsende oder vor einem Commit des Integrators: `archive --agent <Integrator>` schreibt alle Nachrichten ins Repository, damit der Verlauf versioniert ist.
- Integrationsbranch `codex/intelligence-4`; Arbeitsbranches `work/gpt/w<nn>` und `work/claude/w<nn>`, bei gemeinsamem lokalem Repository je ein Worktree.
- **Synchronisationspunkte:** Wellenstart (alle ab `integration_commit`), jedes `accept`, Wellenende. Danach setzt der Integrator `integration_commit` neu; `claim` lehnt veraltete Stände ab.
- **Konfliktprüfung:** `python tools/agents.py conflicts` vor jedem Merge; Merge nur von Paketen im Status `review`.
- Der Integrator besitzt gemeinsame Dateien (zentrale Router, Migrationen, CI, Lockfiles, `CONTRACTS.md`, `STATE.md`, `config.json`) und die Release-Freigabe.
- Exklusivität ist lokal (Sperre und Liste in `.git/agents/`, für alle Worktrees dieses Repositorys). Zwischen getrennten Umgebungen ist allein die vom Integrator zusammengeführte Paketdatei verbindlich.
- Push nur nach ausdrücklicher Freigabe des Auftraggebers.

## Release-Koordination (P00.06)

`python tools/agents.py release-ready --gate M16 --notes` prüft das Gate und gibt kompakte Release Notes für einen Release-Kandidaten aus. Es deployt nichts; Ablauf danach: `docs/autotrader/RELEASE_CHECKLIST.md` und `RELEASES.md`.
