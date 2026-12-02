"""W15.03: saves of the settings page cannot undo each other.

Run from backend/: python tests/check_w15_settings.py
With KBI_TEST_POSTGRES_URL set, the same checks also run on PostgreSQL.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, SQLModel  # noqa: E402

from db import create_db_engine, init_db  # noqa: E402
from db.models import UserAutomation  # noqa: E402
from sync.automation import AutomationService, SettingsConflict  # noqa: E402

PASSED = 0


def check(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def service(engine) -> AutomationService:
    """Only what `update_settings` needs: no client, no push, no trader"""
    svc = AutomationService.__new__(AutomationService)
    svc.engine = engine
    svc._settings_lock = threading.Lock()
    return svc


def conflict(call) -> bool:
    try:
        call()
    except SettingsConflict:
        return True
    return False


def run(url: str) -> None:
    engine = create_db_engine(url)
    SQLModel.metadata.drop_all(engine)
    init_db(engine)
    a = service(engine)
    ### A second process on the same database: its own lock, same rows
    b = service(create_db_engine(url))

    first = a.update_settings("u", "L1", {"auto_lineup": True}, 0)
    check(first.settings_revision == 1 and first.auto_lineup, "first save creates revision 1")
    check(conflict(lambda: a.update_settings("u", "L1", {"trader": True}, 0)), "a save on top of an older revision is refused")
    check(not a.get_settings("u", "L1").trader, "the refused save changed nothing")

    ### Double change from two tabs: tab 2 still has revision 1 after tab 1 saved revision 2
    a.update_settings("u", "L1", {"scout_limit": 7}, 1)
    check(conflict(lambda: b.update_settings("u", "L1", {"scout_limit": 9, "auto_lineup": False}, 1)), "the stale tab of another process gets a conflict")
    row = a.get_settings("u", "L1")
    check(row.scout_limit == 7 and row.auto_lineup, "the newer save is kept")

    ### Old clients send no revision: still saved, still counted
    legacy = a.update_settings("u", "L1", {"scout_limit": 8}, None)
    check(legacy.settings_revision == 3 and legacy.scout_limit == 8, "a save without revision is accepted and counted")

    ### Flags and player rules are not part of the page: a parallel change of them survives a page save
    with Session(engine) as session:
        stored = session.get(UserAutomation, ("u", "L1"))
        stored.trader_flags = {"decision_snapshots": "shadow"}
        stored.trader_player_rules = {"p1": "never_sell"}
        session.add(stored)
        session.commit()
    saved = b.update_settings("u", "L1", {"deadline_alerts": False}, 3)
    check(saved.trader_flags == {"decision_snapshots": "shadow"} and saved.trader_player_rules == {"p1": "never_sell"},
          "flags and player rules written in between are kept")

    ### Leagues are separate: the same revision number in another league is another row
    other = a.update_settings("u", "L2", {"trader": True}, 0)
    check(other.settings_revision == 1 and not a.get_settings("u", "L1").trader, "league B's save does not touch league A")
    check(conflict(lambda: a.update_settings("u", "L2", {"trader": False}, 4)), "league A's revision is no ticket for league B")

    ### Many parallel saves on the same revision: exactly one wins
    base = a.get_settings("u", "L1").settings_revision
    wins: list[int] = []
    losses: list[int] = []

    def save(i: int) -> None:
        svc = a if i % 2 else b
        try:
            svc.update_settings("u", "L1", {"scout_limit": 10 + i}, base)
            wins.append(i)
        except SettingsConflict:
            losses.append(i)

    threads = [threading.Thread(target=save, args=(i,)) for i in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    row = a.get_settings("u", "L1")
    check(len(wins) == 1 and len(losses) == 11, f"one of 12 parallel saves wins ({len(wins)} won)")
    check(row.settings_revision == base + 1 and row.scout_limit == 10 + wins[0], "the winner's values are stored")

    ### The configuration follows in the order of saves, and a failing save does not call it
    order: list[int] = []
    a.update_settings("u", "L1", {"scout_limit": 50}, base + 1, follow=lambda r: order.append(r.scout_limit))
    conflict(lambda: a.update_settings("u", "L1", {"scout_limit": 60}, base + 1, follow=lambda r: order.append(r.scout_limit)))
    check(order == [50], "follow runs once, for the successful save only")
    engine.dispose()
    b.engine.dispose()


def main() -> None:
    folder = tempfile.mkdtemp()
    run(f"sqlite:///{folder}/settings.db")
    if os.environ.get("KBI_TEST_POSTGRES_URL"):
        run(os.environ["KBI_TEST_POSTGRES_URL"])
        print("(also on PostgreSQL)")
    print(f"W15 settings checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
