"""W14.19 follow-up: shadow portfolios over many simulated hours, with real portfolio planning.

    python tests/benchmark_portfolio_catchup.py [hours] [outage_hours] [portfolios] [pressure]

"pressure": the next round starts at once, while the portfolio workers may still run (worst case).

Every 5 simulated minutes one complete trader round (dry run, demo world) runs; the portfolio work it
schedules runs for real in the bounded worker pool. A gap without rounds (server down) follows in the
middle, then the rounds go on. Measured: trader round latency (p50/p95/max, normal and right after the
gap), every portfolio run with its simulated time, and duplicates: two runs of one portfolio closer than
RUN_EVERY_MINUTES, one open bid twice, two history entries for one day. Prints JSON; exits non-zero on a
duplicate. No Kickbase write: the demo world, live trading off.
"""

import json
import logging
import sys
import tempfile
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, select  # noqa: E402

from api.app import create_app  # noqa: E402
from core import portfolios as pf  # noqa: E402
from core.config import Settings  # noqa: E402
from db.models import League, ShadowPortfolio, ShadowPosition, utcnow  # noqa: E402
from kickbase.demo import DEMO_EMAIL, DEMO_PASSWORD  # noqa: E402
from sync import shadow_portfolios  # noqa: E402

STEP = timedelta(minutes=5)
### W14.19: binding latency targets of a complete trader round (ms), decided 29.11.2026.
### realistic: the workers have the 5 minutes until the next round; pressure: the next round starts at once
TARGETS = {"realistic": {"p95": 250, "max": 1000}, "pressure": {"p95": 500, "max": 1500}}


def wait_idle(limit: float = 30.0) -> None:
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        with shadow_portfolios._RUNNING_LOCK:
            if not shadow_portfolios._RUNNING:
                return
        time.sleep(0.005)
    raise AssertionError("portfolio workers did not finish")


def quantile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return round(ordered[min(int(len(ordered) * share), len(ordered) - 1)], 2)


def main() -> None:
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 36
    outage = float(sys.argv[2]) if len(sys.argv) > 2 else 6
    count = int(sys.argv[3]) if len(sys.argv) > 3 else pf.MAX_PORTFOLIOS
    pressure = len(sys.argv) > 4 and sys.argv[4] == "pressure"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        settings = Settings(_env_file=None, demo=True, data_dir=Path(folder), automation={"trader": True},
                            push={"subject": None}, odds={"api_key": None})
        with TestClient(create_app(settings, start_scheduler=False)) as client:
            logging.getLogger().setLevel(logging.ERROR)
            assert client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD}).status_code == 200
            for _ in range(300):
                status = client.get("/api/status").json()
                if status.get("league", {}).get("syncedAt") and not status["sync"]["running"]:
                    break
                time.sleep(0.1)
            state = client.app.state.kbi
            trader = state.automation.trader
            with Session(state.engine) as session:
                league = session.get(League, "4242")
            kb = state.accounts.service
            row = state.automation.get_settings("1001", "4242")
            row.trader, row.trader_live = True, False
            row.trader_flags = {"shadow_portfolios": "shadow"}
            squad = client.portal.call(kb.manager_squad, "4242", "1001")
            budget = client.portal.call(kb.own_budget, "4242").budget
            market_size = len(client.portal.call(kb.market, "4242").players)
            start = utcnow()
            config = trader.configs.active(row.user_id, league.id).data
            with Session(state.engine) as session:
                for i in range(count):
                    shadow_portfolios.create(session, row.user_id, league.id, f"catch-up-{i}", config, {}, squad, budget, start)
            runs: list[tuple[int, object]] = []
            original = shadow_portfolios._run_one

            def counted(trader_, session, league_, row_, portfolio, squad_, market_, now):
                runs.append((portfolio.id, now))
                return original(trader_, session, league_, row_, portfolio, squad_, market_, now)

            shadow_portfolios._run_one = counted
            latencies: list[float] = []
            after_gap: list[float] = []
            gap_from = start + timedelta(hours=hours / 2)
            gap_to = gap_from + timedelta(hours=outage)
            now, rounds = start + STEP, 0
            try:
                while now <= start + timedelta(hours=hours + outage):
                    if gap_from <= now < gap_to:
                        now += STEP
                        continue
                    began = time.perf_counter()
                    client.portal.call(trader.round, league, row, kb, now)
                    elapsed = (time.perf_counter() - began) * 1000
                    (after_gap if gap_to <= now < gap_to + timedelta(hours=1) else latencies).append(elapsed)
                    rounds += 1
                    ### The next round comes 5 minutes later: the workers have that time (not under pressure)
                    if not pressure:
                        wait_idle()
                    now += STEP
            finally:
                wait_idle()
                shadow_portfolios._run_one = original
            per_portfolio: dict[int, list] = {}
            for pid, at in runs:
                per_portfolio.setdefault(pid, []).append(at)
            too_close = sum(1 for times in per_portfolio.values() for a, b in zip(sorted(times), sorted(times)[1:], strict=False)
                            if b - a < timedelta(minutes=pf.RUN_EVERY_MINUTES))
            same_time = sum(n - 1 for n in Counter(runs).values() if n > 1)
            with Session(state.engine) as session:
                open_bids = session.exec(select(ShadowPosition.portfolio_id, ShadowPosition.player_id).where(ShadowPosition.status == "open")).all()
                double_bids = sum(n - 1 for n in Counter(open_bids).values() if n > 1)
                double_days = sum(len(p.history) - len({h["day"] for h in p.history})
                                  for p in session.exec(select(ShadowPortfolio).where(ShadowPortfolio.kind == "shadow")).all())
            expected = {pid: len(times) for pid, times in per_portfolio.items()}
            result = {
                "simulated_hours": hours, "outage_hours": outage, "portfolios": count, "rounds": rounds, "pressure": pressure,
                "market_size": market_size, "squad_size": len(squad.players),
                "round_ms": {"p50": quantile(latencies, 0.5), "p95": quantile(latencies, 0.95), "max": round(max(latencies), 2)},
                "round_ms_first_hour_after_outage": {"p95": quantile(after_gap, 0.95), "max": round(max(after_gap), 2)} if after_gap else None,
                "portfolio_runs": expected, "max_runs_possible_per_portfolio": int(hours * 60 // pf.RUN_EVERY_MINUTES) + 1,
                "duplicates": {"runs_closer_than_interval": too_close, "same_moment": same_time, "open_bid_twice": double_bids,
                               "history_day_twice": double_days},
                "live_trading": row.trader_live,
            }
            print(json.dumps(result, indent=2, default=str))
            assert not row.trader_live, "never live"
            assert too_close == same_time == double_bids == double_days == 0, "duplicates found"
            target = TARGETS["pressure" if pressure else "realistic"]
            measured = [*latencies, *after_gap]
            p95, worst = quantile(measured, 0.95), max(measured)
            assert p95 <= target["p95"] and worst <= target["max"], (
                f"latency target missed ({'pressure' if pressure else 'realistic'}): p95 {p95} ms (<= {target['p95']}), "
                f"max {worst:.1f} ms (<= {target['max']})")
            print(f"target met: p95 {p95} ms <= {target['p95']} ms, max {worst:.1f} ms <= {target['max']} ms")
            ### After the gap each portfolio runs again soon, and only once for the gap (no burst of missed runs)
            for pid, times in per_portfolio.items():
                resumed = [t for t in times if t >= gap_to]
                assert resumed and resumed[0] - gap_to <= timedelta(minutes=pf.RUN_EVERY_MINUTES), f"portfolio {pid} did not resume"
            state.engine.dispose()


if __name__ == "__main__":
    main()
