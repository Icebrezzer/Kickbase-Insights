"""P00.04: coordination of the agents of Kickbase Insights 4.0 (docs/intelligence/coordination/README.md).

Standard library only. Reads and writes the coordination files in the repository and runs read-only git
commands (rev-parse, merge-base, status). It never pushes, deploys or talks to Kickbase.

Exclusivity is local: a lock and a claim ledger in the git common directory serialize every worktree of
this one repository. P00.08: messages and each agent's live status live there too, so every worktree
sees them at once without a merge; messages committed on any local branch (the older way) are read as
well, and `archive` copies the shared messages into the repository for the record. Across separate environments (another machine, a cloud agent) nothing here is
global: there the task file merged by the integrator into the integration branch is binding, and a
second claim of the same task shows up as a git conflict on that task's file or in `conflicts`.

    python tools/agents.py start --agent claude       # session start: state, inbox, next task
    python tools/agents.py status
    python tools/agents.py next --agent gpt
    python tools/agents.py claim W16.03 --agent gpt [--files a b] [--takeover "reason"]
    python tools/agents.py progress W16.03 --agent gpt
    python tools/agents.py complete W16.03 --agent gpt --tests "check_x green"
    python tools/agents.py accept W16.03 --agent claude          # integrator: review -> done
    python tools/agents.py block W16.03 --agent gpt --reason "..." [--to claude]
    python tools/agents.py unblock W16.03 --agent gpt
    python tools/agents.py release W16.03 --agent gpt
    python tools/agents.py send --from gpt --to claude --task W16.03 --text "..."
    python tools/agents.py inbox --agent claude [--all]
    python tools/agents.py ack <message id> --agent claude [--done]
    python tools/agents.py archive --agent claude                # integrator: shared messages into the repo
    python tools/agents.py add W17.01 --agent claude --title "..." --owner gpt --gate M17 [--deps W16.08] [--files backend/core/x.py]
    python tools/agents.py conflicts
    python tools/agents.py handover-check --agent claude
    python tools/agents.py release-ready --gate M16 [--notes]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

UTC = timezone.utc  # noqa: UP017 - Python 3.10 has no datetime.UTC; G works with 3.10

STATUSES = ("todo", "claimed", "in_progress", "review", "done", "blocked")
ACTIVE = ("claimed", "in_progress", "review")
### Files are held while the work is going on; `complete` gives them free for the next package
HOLDING = ("claimed", "in_progress", "blocked")
MAX_MESSAGE_WORDS = 100
MAX_HANDOVER_WORDS = 150
HANDOVER_FIELDS = ("AGENT", "WAVE", "BASE_SHA", "HEAD_SHA", "DONE", "TESTS", "FAILED", "NEXT", "CLAIMED_FILES", "CONTRACT_CHANGES", "BLOCKERS")
TASK_ID = re.compile(r"^[A-Z]\d{2}(-P)?\.\d{2}[a-z]?$|^P\d{2}\.\d{2}$")
LOCK_WAIT = 10.0
### A message only moves forward: open -> read -> done
MESSAGE_RANK = {"open": 0, "read": 1, "done": 2}
INBOX = "docs/intelligence/coordination/inbox"


class CoordinationError(Exception):
    """A refused change; the message says why, in German like the rest of the docs."""


def now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


### ===============================================================================
### Files and git
### ===============================================================================


class Repo:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.dir = self.root / "docs" / "intelligence" / "coordination"

    ### git, read only; None when git or the repository is not there
    def git(self, *args: str) -> str | None:
        try:
            result = subprocess.run(["git", "-C", str(self.root), *args], check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout.strip() if result.returncode == 0 else None

    def head(self) -> str | None:
        return self.git("rev-parse", "HEAD")

    def contains(self, commit: str, tip: str = "HEAD") -> bool | None:
        """True when `commit` is part of `tip`; None when it cannot be checked"""
        if self.head() is None:
            return None
        try:
            result = subprocess.run(["git", "-C", str(self.root), "merge-base", "--is-ancestor", commit, tip], check=False, capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return {0: True, 1: False}.get(result.returncode)

    def dirty(self, paths: list[str]) -> list[str]:
        if not paths:
            return []
        out = self.git("status", "--porcelain", "--", *paths)
        return [line[3:] for line in (out or "").splitlines() if line.strip()]

    def local_dir(self) -> Path:
        """Shared by every worktree of this repository: the git common directory, else the coordination dir"""
        common = self.git("rev-parse", "--git-common-dir")
        if common:
            path = Path(common)
            path = path if path.is_absolute() else (self.root / path)
            return path / "agents"
        return self.dir / ".local"

    ### JSON files, written atomically (temp file + replace)
    def read(self, path: Path, default=None):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default

    def write(self, path: Path, data) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temp, path)

    @contextmanager
    def lock(self):
        """One change at a time across every worktree of this repository"""
        folder = self.local_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "agents.lock"
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(handle, f"{os.getpid()} {now()}".encode())
                os.close(handle)
                break
            except FileExistsError:
                if time.monotonic() > deadline:
                    raise CoordinationError(f"Sperre {path} seit über {LOCK_WAIT:.0f} s belegt. Läuft ein anderer Aufruf? Sonst die Datei prüfen und von Hand löschen.") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            path.unlink(missing_ok=True)

    ### Coordination state
    def config(self) -> dict:
        config = self.read(self.dir / "config.json")
        if not config:
            raise CoordinationError(f"{self.dir / 'config.json'} fehlt")
        return config

    def task_path(self, task_id: str) -> Path:
        return self.dir / "tasks" / f"{task_id}.json"

    def task(self, task_id: str) -> dict:
        task = self.read(self.task_path(task_id))
        if task is None:
            raise CoordinationError(f"Paket {task_id} gibt es nicht")
        return task

    def tasks(self) -> list[dict]:
        folder = self.dir / "tasks"
        return sorted((self.read(p) for p in folder.glob("*.json")), key=lambda t: t["id"]) if folder.exists() else []

    def save_task(self, task: dict) -> None:
        task["updated_at"] = now()
        self.write(self.task_path(task["id"]), task)

    def ledger(self) -> dict:
        return self.read(self.local_dir() / "claims.json", {}) or {}

    def save_ledger(self, data: dict) -> None:
        self.write(self.local_dir() / "claims.json", data)

    def shared_inbox(self, agent: str) -> Path:
        return self.local_dir() / "inbox" / agent

    def branch_messages(self, agent: str) -> list[dict]:
        """Messages committed on any local branch, read with git only (nothing is checked out)"""
        found = []
        for ref in (self.git("for-each-ref", "--format=%(refname)", "refs/heads") or "").splitlines():
            for name in (self.git("ls-tree", "-r", "--name-only", ref, "--", f"{INBOX}/{agent}/") or "").splitlines():
                if name.endswith(".json"):
                    try:
                        found.append(json.loads(self.git("show", f"{ref}:{name}") or ""))
                    except ValueError:
                        continue
        return found

    def messages(self, agent: str) -> list[dict]:
        """Every message to `agent`: the shared store, this checkout and every local branch. The same
        message in several places counts once, with its most advanced status."""
        by_id: dict[str, dict] = {}
        sources = [self.branch_messages(agent)]
        for folder in (self.dir / "inbox" / agent, self.shared_inbox(agent)):
            if folder.exists():
                sources.append([self.read(p) for p in folder.glob("*.json")])
        for source in sources:
            for m in source:
                if not isinstance(m, dict) or "id" not in m:
                    continue
                old = by_id.get(m["id"])
                if old is None or MESSAGE_RANK.get(m.get("status"), 0) > MESSAGE_RANK.get(old.get("status"), 0):
                    by_id[m["id"]] = m
        return sorted(by_id.values(), key=lambda m: m["id"])

    def status_file(self, agent: str) -> Path:
        return self.local_dir() / "status" / f"{agent}.json"


### ===============================================================================
### Rules
### ===============================================================================


def _agent(repo: Repo, agent: str) -> str:
    if agent not in repo.config()["agents"]:
        raise CoordinationError(f"unbekannter Agent {agent}")
    return agent


def _integrator(repo: Repo, agent: str) -> None:
    if agent != repo.config()["integrator"]:
        raise CoordinationError(f"nur der Integrator ({repo.config()['integrator']}) darf das")


def overlaps(a: str, b: str) -> bool:
    """Two claimed paths collide when equal or one is a folder of the other"""
    a, b = a.strip("/"), b.strip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def file_conflicts(tasks: list[dict], task_id: str, files: list[str]) -> list[str]:
    found = []
    for other in tasks:
        if other["id"] == task_id or other["status"] not in HOLDING or not other.get("agent"):
            continue
        for mine in files:
            for theirs in other.get("files", []):
                if overlaps(mine, theirs):
                    found.append(f"{mine} <-> {theirs} ({other['id']}, {other.get('agent')})")
    return found


def open_deps(tasks: list[dict], task: dict) -> list[str]:
    by_id = {t["id"]: t for t in tasks}
    return [d for d in task.get("depends_on", []) if by_id.get(d, {}).get("status") != "done"]


def message(repo: Repo, sender: str, to: str, task: str | None, text: str) -> dict:
    words = len(text.split())
    if words > MAX_MESSAGE_WORDS:
        raise CoordinationError(f"Nachricht hat {words} Wörter, höchstens {MAX_MESSAGE_WORDS}")
    _agent(repo, sender), _agent(repo, to)
    folder = repo.shared_inbox(to)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    taken = {m["id"] for m in repo.messages(to)}
    n = 1
    while f"{stamp}-{sender}-{n}" in taken or (folder / f"{stamp}-{sender}-{n}.json").exists():
        n += 1
    entry = {"id": f"{stamp}-{sender}-{n}", "from": sender, "to": to, "task": task, "status": "open", "text": text, "at": now()}
    repo.write(folder / f"{entry['id']}.json", entry)
    return entry


def ack(repo: Repo, agent: str, message_id: str, done: bool) -> dict:
    """Read or done, wherever the message was written: the status goes into the shared store"""
    _agent(repo, agent)
    with repo.lock():
        entry = next((m for m in repo.messages(agent) if m["id"] == message_id), None)
        if entry is None:
            raise CoordinationError(f"Nachricht {message_id} gibt es in der Inbox von {agent} nicht")
        status = "done" if done else "read"
        if MESSAGE_RANK[status] > MESSAGE_RANK.get(entry.get("status"), 0):
            entry = {**entry, "status": status, "acked_at": now()}
        repo.write(repo.shared_inbox(agent) / f"{message_id}.json", entry)
        return entry


def archive(repo: Repo, agent: str) -> int:
    """Integrator: every message, as it stands, into the repository so it can be committed for the record"""
    _integrator(repo, agent)
    written = 0
    with repo.lock():
        for to in repo.config()["agents"]:
            for m in repo.messages(to):
                path = repo.dir / "inbox" / to / f"{m['id']}.json"
                if repo.read(path) != m:
                    repo.write(path, m)
                    written += 1
    return written


def _note_status(repo: Repo, agent: str, **fields) -> None:
    path = repo.status_file(agent)
    data = repo.read(path, {"agent": agent}) or {"agent": agent}
    data.update(fields, updated_at=now(), head_sha=repo.head())
    repo.write(path, data)


def claim(repo: Repo, task_id: str, agent: str, files: list[str] | None = None, takeover: str | None = None) -> dict:
    _agent(repo, agent)
    with repo.lock():
        tasks = repo.tasks()
        task = repo.task(task_id)
        if task["status"] != "todo":
            raise CoordinationError(f"{task_id} ist {task['status']} ({task.get('agent')}), nicht todo")
        local = repo.ledger().get(task_id)
        if local and local["agent"] != agent:
            raise CoordinationError(f"{task_id} ist lokal schon von {local['agent']} beansprucht ({local['worktree']})")
        owner = task.get("owner")
        if owner and owner != agent and not takeover:
            raise CoordinationError(f"{task_id} gehört {owner}. Übernahme nur mit --takeover \"Grund\" nach Absprache")
        missing = open_deps(tasks, task)
        if missing:
            raise CoordinationError(f"Abhängigkeiten nicht done: {', '.join(missing)}")
        config = repo.config()
        base = config.get("integration_commit")
        if base:
            fresh = repo.contains(base)
            if fresh is False:
                raise CoordinationError(f"Veralteter Stand: HEAD enthält den Integrationscommit {base[:9]} nicht. Erst den Integrationsbranch übernehmen")
        claimed = sorted(set(files if files is not None else task.get("files", [])))
        clash = file_conflicts(tasks, task_id, claimed)
        if clash:
            raise CoordinationError("Dateien schon beansprucht: " + "; ".join(clash))
        task.update(status="claimed", agent=agent, files=claimed, base_commit=repo.head(), claimed_at=now(), result_commit=None, blockers=[])
        if takeover:
            task["takeover"] = {"from": owner, "reason": takeover, "at": now()}
        repo.save_task(task)
        ledger = repo.ledger()
        ledger[task_id] = {"agent": agent, "worktree": str(repo.root), "at": now()}
        repo.save_ledger(ledger)
        if takeover and owner:
            message(repo, agent, owner, task_id, f"Übernehme {task_id}: {takeover}")
        _note_status(repo, agent, current=task_id)
        return task


def _own(repo: Repo, task_id: str, agent: str) -> dict:
    task = repo.task(task_id)
    if task.get("agent") != agent:
        raise CoordinationError(f"{task_id} ist von {task.get('agent') or 'niemandem'} beansprucht, nicht von {agent}")
    return task


def _free(repo: Repo, task_id: str) -> None:
    ledger = repo.ledger()
    if ledger.pop(task_id, None) is not None:
        repo.save_ledger(ledger)


def progress(repo: Repo, task_id: str, agent: str) -> dict:
    with repo.lock():
        task = _own(repo, task_id, agent)
        if task["status"] not in ("claimed", "blocked"):
            raise CoordinationError(f"{task_id} ist {task['status']}")
        task["status"] = "in_progress"
        repo.save_task(task)
        return task


def complete(repo: Repo, task_id: str, agent: str, tests: str, commit: str | None = None) -> dict:
    with repo.lock():
        task = _own(repo, task_id, agent)
        if task["status"] not in ("claimed", "in_progress"):
            raise CoordinationError(f"{task_id} ist {task['status']}, nicht in Arbeit")
        if not tests.strip():
            raise CoordinationError("Testergebnis fehlt (nicht ausgeführte Tests ausdrücklich nennen)")
        dirty = repo.dirty(task.get("files", []))
        if dirty:
            raise CoordinationError("Nicht committete Änderungen an beanspruchten Dateien: " + ", ".join(dirty))
        result = commit or repo.head()
        if result is None:
            raise CoordinationError("Ergebniscommit unbekannt (kein git)")
        if result == task.get("base_commit"):
            raise CoordinationError("Kein eigener Commit seit dem Beanspruchen")
        task.update(status="review", result_commit=result, tests=tests, completed_at=now())
        repo.save_task(task)
        _free(repo, task_id)
        integrator = repo.config()["integrator"]
        if integrator != agent:
            message(repo, agent, integrator, task_id, f"{task_id} fertig zur Integration: {result[:9]}. Tests: {' '.join(tests.split()[:60])}")
        _note_status(repo, agent, current=None, last_done=task_id)
        return task


def accept(repo: Repo, task_id: str, agent: str) -> dict:
    _integrator(repo, agent)
    with repo.lock():
        task = repo.task(task_id)
        if task["status"] != "review":
            raise CoordinationError(f"{task_id} ist {task['status']}, nicht review")
        if repo.contains(task["result_commit"]) is False:
            raise CoordinationError(f"Ergebniscommit {task['result_commit'][:9]} ist noch nicht integriert")
        task.update(status="done", integrated_at=now(), files_released=True)
        repo.save_task(task)
        return task


def block(repo: Repo, task_id: str, agent: str, reason: str, to: str | None = None) -> dict:
    with repo.lock():
        task = repo.task(task_id)
        if task.get("agent") not in (None, agent) and agent != repo.config()["integrator"]:
            raise CoordinationError(f"{task_id} ist von {task['agent']} beansprucht")
        task.setdefault("blockers", []).append({"by": agent, "reason": reason, "at": now()})
        task["status"] = "blocked"
        repo.save_task(task)
        target = to or repo.config()["integrator"]
        if target != agent:
            message(repo, agent, target, task_id, f"Blocker {task_id}: {reason}")
        return task


def unblock(repo: Repo, task_id: str, agent: str) -> dict:
    with repo.lock():
        task = repo.task(task_id)
        if task["status"] != "blocked":
            raise CoordinationError(f"{task_id} ist nicht blockiert")
        if task.get("agent") not in (None, agent) and agent != repo.config()["integrator"]:
            raise CoordinationError(f"{task_id} ist von {task['agent']} beansprucht")
        task["status"] = "in_progress" if task.get("agent") else "todo"
        repo.save_task(task)
        return task


def release(repo: Repo, task_id: str, agent: str) -> dict:
    with repo.lock():
        task = repo.task(task_id)
        if task.get("agent") != agent and agent != repo.config()["integrator"]:
            raise CoordinationError(f"{task_id} ist von {task.get('agent')} beansprucht")
        if task["status"] in ("review", "done"):
            raise CoordinationError(f"{task_id} ist {task['status']}")
        task.update(status="todo", agent=None, base_commit=None)
        repo.save_task(task)
        _free(repo, task_id)
        return task


def add(repo: Repo, agent: str, task_id: str, title: str, owner: str | None, gate: str | None, deps: list[str], files: list[str]) -> dict:
    _integrator(repo, agent)
    if not TASK_ID.match(task_id):
        raise CoordinationError(f"Paket-ID {task_id} passt nicht zum Schema (z. B. W16.03, P00.04)")
    with repo.lock():
        if repo.read(repo.task_path(task_id)) is not None:
            raise CoordinationError(f"{task_id} gibt es schon")
        task = {"id": task_id, "title": title, "status": "todo", "owner": owner, "agent": None, "gate": gate, "depends_on": deps,
                "files": files, "base_commit": None, "result_commit": None, "tests": None, "blockers": []}
        repo.save_task(task)
        return task


def next_task(repo: Repo, agent: str) -> dict | None:
    tasks = repo.tasks()
    for task in tasks:
        if task["status"] == "todo" and task.get("owner") in (agent, None) and not open_deps(tasks, task) \
                and not file_conflicts(tasks, task["id"], task.get("files", [])):
            return task
    return None


def conflicts(repo: Repo) -> list[str]:
    tasks = repo.tasks()
    ids = {t["id"] for t in tasks}
    found = []
    for task in tasks:
        if task["status"] not in STATUSES:
            found.append(f"{task['id']}: unbekannter Status {task['status']}")
        for dep in task.get("depends_on", []):
            if dep not in ids:
                found.append(f"{task['id']}: unbekannte Abhängigkeit {dep}")
        if task["status"] in ACTIVE:
            if not task.get("agent"):
                found.append(f"{task['id']}: {task['status']} ohne Agent")
            missing = open_deps(tasks, task)
            if missing:
                found.append(f"{task['id']}: aktiv, aber Abhängigkeiten offen ({', '.join(missing)})")
        if task["status"] in HOLDING and task.get("agent"):
            found += [f"{task['id']}: Datei doppelt beansprucht: {c}" for c in file_conflicts(tasks, task["id"], task.get("files", []))]
        if task["status"] in ("review", "done") and (not task.get("result_commit") or not task.get("tests")):
            found.append(f"{task['id']}: {task['status']} ohne Ergebniscommit oder Testergebnis")
    ### Cycles in the dependencies
    graph = {t["id"]: t.get("depends_on", []) for t in tasks}
    state: dict[str, int] = {}

    def visit(node: str, path: list[str]) -> None:
        if state.get(node) == 1:
            found.append("Abhängigkeitszyklus: " + " -> ".join(path[path.index(node):] + [node]))
            return
        if state.get(node) == 2 or node not in graph:
            return
        state[node] = 1
        for dep in graph[node]:
            visit(dep, path + [node])
        state[node] = 2

    for node in graph:
        visit(node, [])
    ### A local claim the task file does not know (another worktree, or a file reset by git)
    for task_id, entry in repo.ledger().items():
        task = repo.read(repo.task_path(task_id))
        if task is None or task.get("agent") != entry["agent"] or task["status"] not in ACTIVE:
            found.append(f"{task_id}: lokale Beanspruchung durch {entry['agent']} ({entry['worktree']}) passt nicht zur Paketdatei")
    return sorted(set(found), key=found.index)


def handover_check(repo: Repo, agent: str) -> list[str]:
    path = repo.root / "docs" / "intelligence" / f"HANDOVER_{agent.upper()}.md"
    if not path.exists():
        return [f"{path.name} fehlt"]
    text = path.read_text(encoding="utf-8")
    block = re.search(r"```\n(.*?)```", text, re.DOTALL)
    body = block.group(1) if block else text
    problems = [f"Feld {field} fehlt" for field in HANDOVER_FIELDS if not re.search(rf"^{field}:", body, re.MULTILINE)]
    words = len(body.split())
    if words > MAX_HANDOVER_WORDS:
        problems.append(f"Übergabe hat {words} Wörter, höchstens {MAX_HANDOVER_WORDS}")
    for task in repo.tasks():
        if task.get("agent") == agent and task["status"] in ACTIVE and task["id"] not in body:
            problems.append(f"aktives Paket {task['id']} fehlt in der Übergabe")
    return problems


def release_ready(repo: Repo, gate: str) -> tuple[bool, list[str], list[dict]]:
    tasks = [t for t in repo.tasks() if t.get("gate") == gate]
    problems = [] if tasks else [f"keine Pakete für {gate}"]
    for task in tasks:
        if task["status"] != "done":
            problems.append(f"{task['id']}: {task['status']}")
        elif repo.contains(task["result_commit"]) is False:
            problems.append(f"{task['id']}: {task['result_commit'][:9]} nicht im aktuellen Stand")
        if task.get("tests") and re.search(r"nicht ausgef|not run|fehlgeschlagen|failed", task["tests"], re.IGNORECASE):
            problems.append(f"{task['id']}: Tests unvollständig ({task['tests'][:80]})")
    problems += [c for c in conflicts(repo) if any(c.startswith(t["id"]) for t in tasks)]
    return not problems, problems, tasks


def release_notes(gate: str, tasks: list[dict], head: str | None) -> str:
    lines = [f"# Release-Kandidat {gate}", "", f"Commit: `{head or 'unbekannt'}` · erstellt {now()} · nicht deployt", ""]
    lines += [f"- {t['id']} {t.get('title', '')} ({(t.get('result_commit') or '')[:9]})" for t in tasks]
    lines += ["", "Vor dem Deployment: `docs/autotrader/RELEASE_CHECKLIST.md`, Backup, Testinstanz mit Datenbankkopie, neue Flags bleiben aus."]
    return "\n".join(lines)


def start(repo: Repo, agent: str) -> str:
    """P00.03: everything a new session reads first, compact"""
    _agent(repo, agent)
    config = repo.config()
    lines = [f"Welle {config.get('wave')} · Integrator {config['integrator']} · Branch {config.get('integration_branch')} · Basis {(config.get('integration_commit') or '?')[:9]}"]
    base = config.get("integration_commit")
    fresh = repo.contains(base) if base else None
    lines.append("Stand: " + {True: "enthält den Integrationscommit", False: "VERALTET, erst den Integrationsbranch übernehmen", None: "nicht geprüft"}[fresh])
    branch = config.get("integration_branch")
    tip = repo.git("rev-parse", "--verify", "-q", f"refs/heads/{branch}") if branch else None
    if tip and repo.contains(tip) is False:
        lines.append(f"Integrationsbranch {branch} ist weiter ({tip[:9]}): vor dem nächsten Paket übernehmen (git merge {branch})")
    for other in config["agents"]:
        live = repo.read(repo.status_file(other)) if other != agent else None
        if live:
            lines.append(f"{other}: {live.get('current') or 'kein Paket'} · HEAD {(live.get('head_sha') or '?')[:9]} · {live.get('updated_at')}")
    mine = [t for t in repo.tasks() if t.get("agent") == agent and t["status"] in (*ACTIVE, "blocked")]
    lines += [f"Eigenes Paket: {t['id']} {t['status']} – {t.get('title', '')}" for t in mine] or ["Kein eigenes aktives Paket"]
    inbox = [m for m in repo.messages(agent) if m["status"] != "done"]
    lines += [f"Nachricht {m['id']} von {m['from']} ({m.get('task') or '-'}, {m['status']}): {m['text']}" for m in inbox] or ["Inbox leer"]
    nxt = next_task(repo, agent)
    lines.append(f"Nächstes Paket: {nxt['id']} – {nxt.get('title', '')}" if nxt else "Kein freies Paket")
    problems = conflicts(repo)
    if problems:
        lines.append(f"Konflikte: {len(problems)} (python tools/agents.py conflicts)")
    return "\n".join(lines)


### ===============================================================================
### CLI
### ===============================================================================


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agents.py", description="Koordination der Agenten (lokal, ohne Push oder Deployment)")
    parser.add_argument("--root", default=None, help="Repository (Standard: dieses)")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "next", "inbox", "handover-check", "archive"):
        p = sub.add_parser(name)
        p.add_argument("--agent", required=True)
        if name == "inbox":
            p.add_argument("--all", action="store_true")
    sub.add_parser("status")
    sub.add_parser("conflicts")
    p = sub.add_parser("claim")
    p.add_argument("task"), p.add_argument("--agent", required=True), p.add_argument("--files", nargs="*"), p.add_argument("--takeover")
    for name in ("progress", "release", "unblock", "accept"):
        p = sub.add_parser(name)
        p.add_argument("task"), p.add_argument("--agent", required=True)
    p = sub.add_parser("complete")
    p.add_argument("task"), p.add_argument("--agent", required=True), p.add_argument("--tests", required=True), p.add_argument("--commit")
    p = sub.add_parser("block")
    p.add_argument("task"), p.add_argument("--agent", required=True), p.add_argument("--reason", required=True), p.add_argument("--to")
    p = sub.add_parser("send")
    p.add_argument("--from", dest="sender", required=True), p.add_argument("--to", required=True), p.add_argument("--task"), p.add_argument("--text", required=True)
    p = sub.add_parser("ack")
    p.add_argument("message"), p.add_argument("--agent", required=True), p.add_argument("--done", action="store_true")
    p = sub.add_parser("add")
    p.add_argument("task"), p.add_argument("--agent", required=True), p.add_argument("--title", required=True)
    p.add_argument("--owner"), p.add_argument("--gate"), p.add_argument("--deps", nargs="*", default=[]), p.add_argument("--files", nargs="*", default=[])
    p = sub.add_parser("release-ready")
    p.add_argument("--gate", required=True), p.add_argument("--notes", action="store_true")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr): # Umlauts on every console, also the Windows one
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    repo = Repo(Path(args.root) if args.root else Path(__file__).resolve().parent.parent)
    try:
        return run(repo, args)
    except CoordinationError as error:
        print(f"Abgelehnt: {error}", file=sys.stderr)
        return 2


def run(repo: Repo, args) -> int:
    c = args.command
    show = lambda task: print(f"{task['id']}: {task['status']} ({task.get('agent') or '-'})")
    if c == "start":
        print(start(repo, args.agent))
    elif c == "status":
        config = repo.config()
        print(f"Welle {config.get('wave')} · Integrator {config['integrator']} · Basis {(config.get('integration_commit') or '?')[:9]}")
        for task in repo.tasks():
            print(f"{task['id']:<9} {task['status']:<11} {task.get('agent') or task.get('owner') or '-':<7} {task.get('gate') or '':<4} {task.get('title', '')}")
        for agent in config["agents"]:
            open_count = sum(1 for m in repo.messages(agent) if m["status"] == "open")
            live = repo.read(repo.status_file(agent)) or {}
            print(f"Inbox {agent}: {open_count} offen · aktuell {live.get('current') or '-'} · {live.get('updated_at') or 'kein Status'}")
    elif c == "next":
        task = next_task(repo, args.agent)
        print(f"{task['id']} – {task.get('title', '')}" if task else "Kein freies Paket")
    elif c == "claim":
        task = claim(repo, args.task, args.agent, args.files, args.takeover)
        show(task)
        print("Exklusiv nur für die Worktrees dieses Repositorys; verbindlich ist die vom Integrator zusammengeführte Paketdatei.")
    elif c == "progress":
        show(progress(repo, args.task, args.agent))
    elif c == "complete":
        show(complete(repo, args.task, args.agent, args.tests, args.commit))
    elif c == "accept":
        show(accept(repo, args.task, args.agent))
    elif c == "block":
        show(block(repo, args.task, args.agent, args.reason, args.to))
    elif c == "unblock":
        show(unblock(repo, args.task, args.agent))
    elif c == "release":
        show(release(repo, args.task, args.agent))
    elif c == "add":
        show(add(repo, args.agent, args.task, args.title, args.owner, args.gate, args.deps, args.files))
    elif c == "send":
        print(message(repo, args.sender, args.to, args.task, args.text)["id"])
    elif c == "inbox":
        for m in repo.messages(_agent(repo, args.agent)):
            if args.all or m["status"] != "done":
                print(f"{m['id']} [{m['status']}] von {m['from']} ({m.get('task') or '-'}): {m['text']}")
    elif c == "ack":
        entry = ack(repo, args.agent, args.message, args.done)
        print(f"{entry['id']}: {entry['status']}")
    elif c == "archive":
        print(f"{archive(repo, args.agent)} Nachrichten ins Repository geschrieben (docs/intelligence/coordination/inbox), bitte committen")
    elif c == "conflicts":
        problems = conflicts(repo)
        print("\n".join(problems) if problems else "Keine Konflikte")
        return 1 if problems else 0
    elif c == "handover-check":
        problems = handover_check(repo, args.agent)
        print("\n".join(problems) if problems else "Übergabe vollständig")
        return 1 if problems else 0
    elif c == "release-ready":
        ready, problems, tasks = release_ready(repo, args.gate)
        print(f"{args.gate}: {'bereit' if ready else 'nicht bereit'}")
        for problem in problems:
            print(f"- {problem}")
        if ready and args.notes:
            print("\n" + release_notes(args.gate, tasks, repo.head()))
        return 0 if ready else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
