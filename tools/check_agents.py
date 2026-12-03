"""P00.07: the agent coordination (tools/agents.py) on throwaway git repositories.

Double claims, overlapping files, a stale git state, incomplete handovers, blocked dependencies, a switch
between agents and a restarted session. Run: python -I tools/check_agents.py
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("agents", HERE / "agents.py")
agents = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agents)

FAILED: list[str] = []


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def refused(action, label: str, contains: str = "") -> None:
    try:
        action()
    except agents.CoordinationError as error:
        check(contains in str(error), f"{label} ({error})")
        return
    check(False, f"{label}: not refused")


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout.strip()


def commit(root: Path, name: str, text: str = "x") -> str:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", f"change {name}")
    return git(root, "rev-parse", "HEAD")


def setup(base: Path) -> tuple[Path, agents.Repo]:
    root = base / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "user.name", "Test")
    coordination = root / "docs" / "intelligence" / "coordination"
    coordination.mkdir(parents=True)
    head = commit(root, "README.md")
    (coordination / "config.json").write_text(json.dumps({
        "schema_version": 1, "agents": ["gpt", "claude"], "integrator": "claude", "wave": 16,
        "integration_branch": "main", "integration_commit": head,
    }), encoding="utf-8")
    repo = agents.Repo(root)
    agents.add(repo, "claude", "W16.01", "Bestand", "gpt", "M16", [], ["backend/core/a.py"])
    agents.add(repo, "claude", "W16.02", "DNA", "gpt", "M16", ["W16.01"], ["backend/core"])
    agents.add(repo, "claude", "W16.05", "Editor", "claude", "M16", [], ["frontend/src/x.tsx"])
    agents.add(repo, "claude", "W16.06", "Action", "claude", "M16", [], ["backend/core/a.py"])
    commit(root, "docs/intelligence/coordination/.seed")
    return root, repo


def scenarios(base: Path) -> None:
    root, repo = setup(base)

    ### Only the integrator adds tasks; ids follow the schema
    refused(lambda: agents.add(repo, "gpt", "W16.09", "x", None, None, [], []), "only the integrator adds tasks", "Integrator")
    refused(lambda: agents.add(repo, "claude", "foo", "x", None, None, [], []), "task id schema", "Schema")

    ### Double claim
    agents.claim(repo, "W16.01", "gpt")
    refused(lambda: agents.claim(repo, "W16.01", "claude", takeover="test"), "double claim refused", "nicht todo")

    ### Overlapping files: W16.06 wants a file W16.01 holds
    refused(lambda: agents.claim(repo, "W16.06", "claude"), "overlapping file refused", "backend/core/a.py")
    refused(lambda: agents.claim(repo, "W16.05", "claude", files=["backend"]), "a folder over a claimed file refused", "backend")

    ### Blocked dependency
    refused(lambda: agents.claim(repo, "W16.02", "gpt"), "open dependency refused", "W16.01")

    ### Complete needs an own commit, committed files and a test result
    agents.progress(repo, "W16.01", "gpt")
    refused(lambda: agents.complete(repo, "W16.01", "gpt", "ok"), "no own commit refused", "Kein eigener Commit")
    (root / "backend" / "core").mkdir(parents=True, exist_ok=True)
    (root / "backend" / "core" / "a.py").write_text("x = 1\n", encoding="utf-8")
    refused(lambda: agents.complete(repo, "W16.01", "gpt", "ok"), "uncommitted claimed file refused", "a.py")
    sha = commit(root, "backend/core/a.py", "x = 2\n")
    refused(lambda: agents.complete(repo, "W16.01", "gpt", " "), "missing test result refused", "Testergebnis")
    refused(lambda: agents.complete(repo, "W16.01", "claude", "ok"), "someone else's task refused", "gpt")
    task = agents.complete(repo, "W16.01", "gpt", "check_a green")
    check(task["status"] == "review" and task["result_commit"] == sha, "complete: review with the result commit")
    check(any(m["task"] == "W16.01" for m in repo.messages("claude")), "integrator is told")
    check(agents.claim(repo, "W16.06", "claude")["status"] == "claimed", "files are free again after complete")
    refused(lambda: agents.accept(repo, "W16.01", "gpt"), "only the integrator accepts", "Integrator")
    check(agents.accept(repo, "W16.01", "claude")["status"] == "done", "integrator accepts an integrated commit")
    agents.release(repo, "W16.06", "claude")

    ### Messages: at most 100 words, id, sender, recipient, task, status
    refused(lambda: agents.message(repo, "gpt", "claude", "W16.02", "wort " * 101), "message over 100 words refused", "100")
    entry = agents.message(repo, "gpt", "claude", "W16.02", "Schnittstelle Dna steht in CONTRACTS.md")
    check(set(entry) >= {"id", "from", "to", "task", "status"} and entry["status"] == "open", "message fields")

    ### Agent switch: gpt's task only with a reason, and gpt is told
    refused(lambda: agents.claim(repo, "W16.02", "claude"), "takeover needs a reason", "--takeover")
    agents.claim(repo, "W16.02", "claude", takeover="gpt am Limit")
    check(any(m["task"] == "W16.02" and m["from"] == "claude" for m in repo.messages("gpt")), "previous owner is told about the takeover")
    agents.release(repo, "W16.02", "claude")
    check(agents.claim(repo, "W16.02", "gpt")["agent"] == "gpt", "after release the owner claims again")

    ### Blocker into the inbox of who can resolve it
    agents.block(repo, "W16.02", "gpt", "Vertrag unklar", to="claude")
    check(repo.task("W16.02")["status"] == "blocked" and any("Blocker W16.02" in m["text"] for m in repo.messages("claude")), "blocker reported to the integrator")
    check(agents.next_task(repo, "gpt") is None, "nothing else free for gpt")
    agents.unblock(repo, "W16.02", "gpt")

    ### Session restart: a new process sees its task and inbox from the files alone
    again = agents.Repo(root)
    summary = agents.start(again, "gpt")
    check("W16.02 in_progress" in summary and "Übernehme W16.02" in summary, f"restart: own task and inbox ({summary.splitlines()[2:4]})")
    for m in again.messages("gpt"):
        agents.ack(again, "gpt", m["id"], done=True)
    check("Inbox leer" in agents.start(again, "gpt"), "acknowledged messages leave the start summary")

    ### Incomplete handover
    handover = root / "docs" / "intelligence" / "HANDOVER_GPT.md"
    handover.write_text("```\nAGENT: gpt\nWAVE: 16\nDONE: W16.01\n```\n", encoding="utf-8")
    problems = agents.handover_check(again, "gpt")
    check(any("BASE_SHA" in p for p in problems) and any("W16.02" in p for p in problems), f"handover: missing fields and active task named ({len(problems)})")
    fields = "\n".join(f"{f}: W16.02" for f in agents.HANDOVER_FIELDS)
    handover.write_text(f"```\n{fields}\n```\n", encoding="utf-8")
    check(agents.handover_check(again, "gpt") == [], "complete handover accepted")
    handover.write_text(f"```\n{fields}\nNEXT2: {'wort ' * 160}\n```\n", encoding="utf-8")
    check(any("Wörter" in p for p in agents.handover_check(again, "gpt")), "handover over 150 words named")

    ### Stale git state: the integration moved on, this checkout did not
    other = base / "stale"
    git(root, "worktree", "add", "-q", "-b", "old", str(other), "HEAD~1")
    config_path = repo.dir / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["integration_commit"] = git(root, "rev-parse", "HEAD")
    shutil.copytree(repo.dir, agents.Repo(other).dir, dirs_exist_ok=True)
    agents.Repo(other).write(agents.Repo(other).dir / "config.json", config)
    refused(lambda: agents.claim(agents.Repo(other), "W16.05", "claude"), "stale checkout refused", "Veralteter Stand")

    ### Two worktrees of one repository: the local ledger stops the second claim
    fresh = base / "second"
    git(root, "worktree", "add", "-q", "-b", "second", str(fresh), "HEAD")
    shutil.copytree(repo.dir, agents.Repo(fresh).dir, dirs_exist_ok=True)
    agents.claim(repo, "W16.05", "claude")
    refused(lambda: agents.claim(agents.Repo(fresh), "W16.05", "gpt", takeover="x"), "same task from another worktree refused", "lokal")

    ### P00.08: messages and status are shared between worktrees at once, no merge needed
    other_repo = agents.Repo(fresh)
    live = agents.message(other_repo, "gpt", "claude", "W16.05", "Review fertig, zwei Findings")
    check(not (other_repo.dir / "inbox").exists() or not list((other_repo.dir / "inbox").rglob(f"{live['id']}.json")),
          "P00.08: a message is not written into the branch")
    check(any(m["id"] == live["id"] for m in repo.messages("claude")), "P00.08: the other worktree sees the message at once")
    agents.ack(repo, "claude", live["id"], done=False)
    check(next(m for m in other_repo.messages("claude") if m["id"] == live["id"])["status"] == "read", "P00.08: ack is seen by every worktree")
    refused(lambda: agents.ack(repo, "claude", "nope", done=True), "P00.08: unknown message refused", "nope")
    check("claude: W16.05" in agents.start(other_repo, "gpt"), "P00.08: start shows what the other agent is on")
    ### A message committed only on another branch (the older way) is read too, and its ack survives
    legacy = {"id": "20200101T000000-gpt-1", "from": "gpt", "to": "claude", "task": "W16.02", "status": "open", "text": "nur im Branch", "at": "x"}
    (other_repo.dir / "inbox" / "claude").mkdir(parents=True, exist_ok=True)
    other_repo.write(other_repo.dir / "inbox" / "claude" / f"{legacy['id']}.json", legacy)
    git(fresh, "add", "-A")
    git(fresh, "commit", "-q", "-m", "legacy message")
    (other_repo.dir / "inbox" / "claude" / f"{legacy['id']}.json").unlink()
    check(any(m["id"] == legacy["id"] for m in repo.messages("claude")), "P00.08: a message on another branch is read")
    agents.ack(repo, "claude", legacy["id"], done=True)
    check(next(m for m in repo.messages("claude") if m["id"] == legacy["id"])["status"] == "done", "P00.08: its ack wins over the branch copy")
    ### The integration branch moved on: start says so
    commit(root, "docs/next.md")
    check("ist weiter" in agents.start(other_repo, "gpt"), "P00.08: start warns when the integration branch is ahead")
    refused(lambda: agents.archive(other_repo, "gpt"), "P00.08: only the integrator archives", "Integrator")
    check(agents.archive(repo, "claude") >= 2 and (repo.dir / "inbox" / "claude" / f"{legacy['id']}.json").exists(), "P00.08: archive writes the messages into the repository")

    ### conflicts: a double claim merged from separate environments, a cycle, an unknown dependency
    forged = repo.task("W16.06")
    forged.update(status="in_progress", agent="gpt", files=["frontend/src"])
    repo.save_task(forged)
    cycle = repo.task("W16.01")
    cycle["depends_on"] = ["W16.02"]
    repo.save_task(cycle)
    lost = repo.task("W16.05")
    lost["depends_on"] = ["W99.99"]
    repo.save_task(lost)
    found = agents.conflicts(repo)
    check(any("doppelt" in f for f in found), "conflicts: overlapping files")
    check(any("zyklus" in f for f in found), "conflicts: dependency cycle")
    check(any("W99.99" in f for f in found), "conflicts: unknown dependency")

    ### Release readiness
    ready, problems, _ = agents.release_ready(repo, "M16")
    check(not ready and any("W16.02" in p for p in problems), "gate with open packages is not ready")
    for path in (repo.dir / "tasks").glob("*.json"):
        task = json.loads(path.read_text(encoding="utf-8"))
        task.update(status="done", result_commit=sha, tests="all green", depends_on=[], files=[])
        repo.write(path, task)
    agents.Repo(root).save_ledger({})
    ready, problems, tasks = agents.release_ready(repo, "M16")
    check(ready, f"gate with every package done and integrated is ready ({problems})")
    check("W16.05" in agents.release_notes("M16", tasks, sha) and "nicht deployt" in agents.release_notes("M16", tasks, sha), "release notes")
    task = repo.task("W16.05")
    task["tests"] = "backend green; frontend not run"
    repo.save_task(task)
    check(not agents.release_ready(repo, "M16")[0], "tests marked not run block the release")

    ### Atomic: a held lock makes the next change wait and then refuse
    agents.LOCK_WAIT = 0.2
    lock = repo.local_dir() / "agents.lock"
    lock.write_text("held", encoding="utf-8")
    refused(lambda: agents.release(repo, "W16.05", "claude"), "held lock refuses instead of writing", "Sperre")
    lock.unlink()
    check(not list(repo.dir.rglob("*.tmp")), "no temporary files left")


def main() -> None:
    base = Path(tempfile.mkdtemp(prefix="agents-check-"))
    try:
        scenarios(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(f"\n{'All' if not FAILED else len(FAILED)} coordination checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
