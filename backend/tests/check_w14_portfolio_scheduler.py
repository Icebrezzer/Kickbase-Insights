"""Slow portfolio jobs stay in a bounded background queue and resume without duplicates."""

from __future__ import annotations

import sys
import tempfile
import threading
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, SQLModel, select  # noqa: E402

from db import create_db_engine  # noqa: E402
from db.models import ShadowPortfolio, UserAutomation  # noqa: E402
from kickbase import models as kb  # noqa: E402
from sync import shadow_portfolios  # noqa: E402


def main() -> None:
    database_dir = tempfile.TemporaryDirectory()
    engine = create_db_engine(f"sqlite:///{Path(database_dir.name, 'scheduler.sqlite').as_posix()}")
    SQLModel.metadata.create_all(engine)
    now = datetime(2026, 11, 29, 12, tzinfo=UTC)
    trader = SimpleNamespace(engine=engine, _latest={})
    league = SimpleNamespace(id="league", name="Demo")
    row = UserAutomation(user_id="user", league_id="league", trader_flags={"shadow_portfolios": "shadow"})
    squad = kb.ManagerSquad(id="", players=[])
    market = kb.Market(day=1, players=[])
    with Session(engine) as session:
        session.add_all([
            ShadowPortfolio(user_id="user", league_id="league", name=f"p{i}", started_at=now - timedelta(days=2),
                            last_run_at=now - timedelta(hours=2))
            for i in range(5)
        ])
        session.commit()

    release = threading.Event()
    both_started = threading.Event()
    condition = threading.Condition()
    calls: Counter[int] = Counter()
    active = maximum = finished = 0

    def slow_run(_trader, session, _league, _row, portfolio, _squad, _market, run_at):
        nonlocal active, maximum, finished
        with condition:
            calls[portfolio.id] += 1
            active += 1
            maximum = max(maximum, active)
            if active == 2:
                both_started.set()
        release.wait(3)
        portfolio.last_run_at = run_at
        session.add(portfolio)
        with condition:
            active -= 1
            finished += 1
            condition.notify_all()

    def wait_finished(target: int) -> None:
        with condition:
            assert condition.wait_for(lambda: finished >= target, timeout=3), f"workers finished {finished}, expected {target}"
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with shadow_portfolios._RUNNING_LOCK:
                if not shadow_portfolios._RUNNING:
                    return
            time.sleep(0.01)
        raise AssertionError("scheduler workers did not commit and release their slots")

    try:
        with patch.object(shadow_portfolios, "_run_one", side_effect=slow_run):
            started = time.monotonic()
            assert shadow_portfolios.schedule(trader, league, row, squad, 0, market, now) == 2
            assert time.monotonic() - started < 0.2, "schedule waits for slow simulations"
            assert both_started.wait(2), "bounded workers did not start together"
            assert shadow_portfolios.schedule(trader, league, row, squad, 0, market, now) == 0, "same tick duplicated in-flight portfolios"
            assert len(calls) == 2 and sum(calls.values()) == 2
            release.set()
            wait_finished(2)

            assert shadow_portfolios.schedule(trader, league, row, squad, 0, market, now + timedelta(minutes=5)) == 2
            wait_finished(4)
            with Session(engine) as session:
                run_times = [(p.id, p.last_run_at) for p in session.exec(select(ShadowPortfolio).order_by(ShadowPortfolio.id)).all()]
            submitted = shadow_portfolios.schedule(trader, league, row, squad, 0, market, now + timedelta(minutes=10))
            assert submitted == 1, f"expected one remaining portfolio, submitted={submitted}, run_times={run_times}, running={shadow_portfolios._RUNNING}"
            wait_finished(5)
            assert maximum == 2, f"parallelism exceeded: {maximum}"
            assert len(calls) == 5 and all(count == 1 for count in calls.values()), calls
            with Session(engine) as session:
                rows = session.exec(select(ShadowPortfolio).where(ShadowPortfolio.kind == "shadow")).all()
            assert sum(p.last_run_at is not None and p.last_run_at > now - timedelta(hours=2) for p in rows) == 5
    finally:
        release.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with shadow_portfolios._RUNNING_LOCK:
                if not shadow_portfolios._RUNNING:
                    break
            time.sleep(0.01)
        engine.dispose()
        database_dir.cleanup()
    print("All W14 portfolio scheduler checks passed.")


if __name__ == "__main__":
    main()
