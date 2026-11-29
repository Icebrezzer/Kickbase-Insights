"""Offline demo benchmark; optional argv[1] selects a baseline backend checkout."""
from __future__ import annotations

import json
import logging
import os
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1
                else str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session

from api.app import create_app
from core.config import Settings
from db.models import League, ShadowPortfolio, utcnow
from kickbase.demo import DEMO_EMAIL, DEMO_PASSWORD


def main():
    with tempfile.TemporaryDirectory() as folder:
        settings = Settings(_env_file=None, demo=True, data_dir=Path(folder),
                            automation={"trader": True}, push={"subject": None}, odds={"api_key": None})
        with TestClient(create_app(settings, start_scheduler=False)) as client:
            logging.getLogger().setLevel(logging.ERROR)
            response = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
            assert response.status_code == 200, response.text
            for _ in range(300):
                status = client.get("/api/status").json()
                if status.get("league", {}).get("syncedAt") and not status["sync"]["running"]:
                    break
                time.sleep(0.1)
            else:
                raise AssertionError("Demo sync did not finish")
            state = client.app.state.kbi
            with Session(state.engine) as session:
                league = session.get(League, "4242")
            kb = state.accounts.service
            squad = client.portal.call(kb.manager_squad, "4242", "1001")
            market = client.portal.call(kb.market, "4242")
            row = state.automation.get_settings("1001", "4242")
            row.trader = True
            row.trader_live = False
            row.trader_flags = {"shadow_portfolios": "shadow"}
            if os.environ.get("KBI_BENCH_SNAPSHOTS") == "1":
                row.trader_flags["decision_snapshots"] = "shadow"
            queries = []

            def count(*args):
                queries.append(1)

            event.listen(state.engine, "before_cursor_execute", count)
            timings, counts = [], []
            for _ in range(20):
                queries.clear()
                start = time.perf_counter()
                state.automation.trader._plan(league, row, squad, 200_000_000, market, utcnow())
                timings.append((time.perf_counter() - start) * 1000)
                counts.append(len(queries))
            event.remove(state.engine, "before_cursor_execute", count)

            ### Measure complete demo trader rounds while the bounded portfolio workers are occupied.
            ### The workers are held by an event so every measured round sees sustained queue pressure.
            from sync import shadow_portfolios

            round_at = utcnow()
            with Session(state.engine) as session:
                session.add_all([
                    ShadowPortfolio(user_id=row.user_id, league_id=league.id, name=f"benchmark-{i}",
                                    started_at=round_at - timedelta(days=2),
                                    last_run_at=round_at - timedelta(hours=1))
                    for i in range(3)
                ])
                session.commit()
            release_workers = threading.Event()
            workers_started = threading.Event()
            round_workers = []
            round_worker_lock = threading.Lock()

            def hold_portfolio(_trader, session, _league, _row, portfolio, _squad, _market, run_at):
                with round_worker_lock:
                    round_workers.append(portfolio.id)
                    if len(round_workers) >= 2:
                        workers_started.set()
                if not release_workers.wait(15):
                    raise AssertionError("benchmark portfolio workers were not released")
                portfolio.last_run_at = run_at
                session.add(portfolio)

            with patch.object(shadow_portfolios, "_run_one", side_effect=hold_portfolio):
                client.portal.call(state.automation.trader.round, league, row, kb, round_at)
                assert workers_started.wait(3), "two slow portfolio workers did not start"
                round_latencies = []
                for _ in range(40):
                    started = time.perf_counter()
                    client.portal.call(state.automation.trader.round, league, row, kb, round_at)
                    round_latencies.append((time.perf_counter() - started) * 1000)
                assert len(set(round_workers)) == 2, f"expected two distinct in-flight portfolios: {round_workers}"
                release_workers.set()
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    with shadow_portfolios._RUNNING_LOCK:
                        if not shadow_portfolios._RUNNING:
                            break
                    time.sleep(0.01)
                else:
                    raise AssertionError("benchmark portfolio workers did not finish")

                ### One later round must dispatch the third due portfolio after slots are released.
                client.portal.call(state.automation.trader.round, league, row, kb,
                                   round_at + timedelta(minutes=1))
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    with shadow_portfolios._RUNNING_LOCK:
                        if not shadow_portfolios._RUNNING:
                            break
                    time.sleep(0.01)
                else:
                    raise AssertionError("deferred benchmark portfolio did not finish")
            assert len(round_workers) == 3 and len(set(round_workers)) == 3, round_workers
            assert not row.trader_live, "demo benchmark must never enable live trading"

            def request(index):
                start = time.perf_counter()
                response = client.get(("/api/market", "/api/players", "/api/managers")[index % 3])
                assert response.status_code == 200, response.text[:200]
                return (time.perf_counter() - start) * 1000

            for i in range(3):
                request(i)
            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=8) as pool:
                latencies = list(pool.map(request, range(240)))
            elapsed = time.perf_counter() - start
            print(json.dumps({
                "plan_rounds": 20, "plan_median_ms": round(statistics.median(timings), 2),
                "plan_sql_median": statistics.median(counts), "requests": len(latencies), "concurrency": 8,
                "requests_per_second": round(len(latencies) / elapsed, 2),
                "request_median_ms": round(statistics.median(latencies), 2),
                "request_p95_ms": round(sorted(latencies)[int(len(latencies) * 0.95) - 1], 2),
                "full_trader_rounds_under_two_blocked_portfolio_workers": len(round_latencies),
                "trader_round_median_ms": round(statistics.median(round_latencies), 2),
                "trader_round_p95_ms": round(sorted(round_latencies)[int(len(round_latencies) * 0.95) - 1], 2),
                "trader_round_max_ms": round(max(round_latencies), 2),
                "deferred_portfolios_caught_up": len(round_workers),
                "errors": 0,
            }, indent=2))


if __name__ == "__main__":
    main()

