"""W15.28: long-running data over several users and leagues. 90 days of synthetic history (market values,
trades, bids, trader rounds) for 3 users in 3 leagues, two users per league; one user owns the same player
ids in two leagues. Every W15 view is recomputed independently here and must match, per user and league,
within a time budget. With KBI_TEST_POSTGRES_URL set, the same runs on PostgreSQL (its tables are dropped).

Run from backend/: python tests/check_w15_longrun.py
"""

from __future__ import annotations

import math
import os
import random
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel  # noqa: E402

from api.insights import Insights  # noqa: E402
from api.routes import AppState, get_session, get_state, get_viewer, router  # noqa: E402
from auth.accounts import Viewer  # noqa: E402
from core import analytics  # noqa: E402
from core.config import Settings  # noqa: E402
from db import create_db_engine, init_db  # noqa: E402
from db.models import (  # noqa: E402
    League,
    MarketBid,
    MarketValueHistory,
    Player,
    SquadEntry,
    TradeLog,
    TraderDebug,
    UserAutomation,
    UserLeague,
)
from sync.trader import TraderService  # noqa: E402

### The history ends now: the views compute holding days from the real clock
NOW = datetime.now(UTC).replace(microsecond=0)
DAYS = 90
USERS = ("u1", "u2", "u3")
MEMBERS = {"L1": ("u1", "u2"), "L2": ("u1", "u3"), "L3": ("u2", "u3")}
SQUAD = 16
BUDGET_SECONDS = 3.0
PASSED = 0


def check(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def owned(user: str) -> list[str]:
    """A user owns the same player ids in every league they play in; two users never share one"""
    base = USERS.index(user) * SQUAD
    return [f"p{base + k}" for k in range(SQUAD)]


def open_slots(league: str) -> list[int]:
    """Which owned players hold an open profit position: different in every league"""
    li = int(league[1:])
    return [(li * 4 + k) % SQUAD for k in range(3)]


def seed(engine, rng: random.Random) -> dict:
    expected: dict = {"trades": {}, "bids": {}, "open": {}, "history": {}}
    first_day = analytics.day_number((NOW - timedelta(days=DAYS)).date())
    with Session(engine) as s:
        for league in MEMBERS:
            s.add(League(id=league, name=f"Liga {league}", competition_id=1, synced_at=NOW))
        ### Players: the owned ones and the ones traded in and out again; 90 days of market values each
        ids = [pid for u in USERS for pid in owned(u)] + [f"x{i}" for i in range(400)]
        for i, pid in enumerate(ids):
            value = rng.randrange(500_000, 30_000_000, 10_000)
            points = []
            for d in range(DAYS + 1):
                value = max(100_000, int(value * (1 + rng.uniform(-0.04, 0.05))))
                points.append([first_day + d, value])
            expected["history"][pid] = points
            s.add(Player(id=pid, team_id=f"t{i % 18}", last_name=f"N{pid}", position=1 + i % 4, status=0,
                         market_value=points[-1][1], average_points=40 + i % 60))
            s.add(MarketValueHistory(player_id=pid, points=points))
        x = 0
        for league, users in MEMBERS.items():
            for ui, user in enumerate(users):
                s.add(UserLeague(user_id=user, league_id=league, budget=rng.randrange(-2_000_000, 20_000_000, 10_000)))
                s.add(UserAutomation(user_id=user, league_id=league, trader=True,
                                     trader_options={"trailing_stop": 4 + USERS.index(user), "position_stop": 8 + ui, "max_hold_days": 6 + ui}))
                for pid in owned(user):
                    s.add(SquadEntry(league_id=league, player_id=pid, manager_id=user))
                bids = [rng.randrange(1_000_000, 9_000_000, 10_000) for _ in range(rng.randrange(0, 4))]
                for b, price in enumerate(bids):
                    s.add(MarketBid(league_id=league, user_id=user, player_id=f"bid-{b}", price=price))
                expected["bids"][(user, league)] = bids
                rows = []
                ### 90 days of trading: a closed profit cycle most days, some lost auctions, some unknown profits
                for d in range(DAYS):
                    at = NOW - timedelta(days=DAYS - d, hours=rng.randrange(0, 10))
                    if rng.random() < 0.3:
                        rows.append(TradeLog(user_id=user, league_id=league, player_id=f"x{x % 400}", at=at, kind="bid", purpose="profit",
                                             status="lost", price=1_000_000, market_value=1_000_000))
                    if rng.random() < 0.7 and d < DAYS - 7:
                        pid, x = f"x{x % 400}", x + 1
                        paid = rng.randrange(1_000_000, 10_000_000, 10_000)
                        rows.append(TradeLog(user_id=user, league_id=league, player_id=pid, at=at, resolved_at=at + timedelta(hours=1),
                                             kind="bid", purpose="profit", status="won", price=paid, paid=paid, market_value=paid))
                        sold = at + timedelta(days=rng.randrange(1, 7), hours=2)
                        profit = None if rng.random() < 0.1 else rng.randrange(-800_000, 1_500_000, 10_000)
                        rows.append(TradeLog(user_id=user, league_id=league, player_id=pid, at=sold, kind="sell", purpose="profit",
                                             status="sold", price=paid + (profit or 0), market_value=paid, profit=profit))
                ### Open profit positions on owned players, bought a few days ago, never sold
                opened = {}
                for slot in open_slots(league):
                    pid = owned(user)[slot]
                    at = NOW - timedelta(days=rng.randrange(2, 12), hours=3)
                    paid = rng.randrange(1_000_000, 10_000_000, 10_000)
                    rows.append(TradeLog(user_id=user, league_id=league, player_id=pid, at=at, resolved_at=at + timedelta(hours=1),
                                         kind="bid", purpose="profit", status="won", price=paid, paid=paid, market_value=paid))
                    opened[pid] = (paid, at + timedelta(hours=1))
                expected["open"][(user, league)] = opened
                expected["trades"][(user, league)] = [(r.kind, r.status, r.player_id, r.at, r.resolved_at, r.paid, r.price, r.profit) for r in rows]
                s.add_all(rows)
                ### One stored trader round per day; only the newest counts
                for d in range(DAYS):
                    squad = [{"id": pid, "name": f"N{pid}", "value": expected["history"][pid][-1][1], "forecast": -1,
                              "fit": True, "in_best": False, "locked": False} for pid in owned(user)]
                    s.add(TraderDebug(user_id=user, league_id=league, at=NOW - timedelta(days=DAYS - d), data={
                        "squad": squad, "sell_ratio": 0.97,
                        "roles": {pid: ["flip"] if pid in opened else ["backup"] for pid in owned(user)},
                        "positions": {pid: {"cost": paid, "net_now": 0, "verdict": "halten"} for pid, (paid, _) in opened.items()} if d == DAYS - 1 else {},
                    }))
        s.commit()
    return expected


def stats_by_hand(trades: list) -> dict:
    sells = [t for t in trades if t[0] == "sell" and t[1] == "sold"]
    known = [t for t in sells if t[7] is not None]
    won = sorted((t for t in trades if t[0] == "bid" and t[1] == "won"), key=lambda t: t[3])
    holds = []
    for sale in known:
        start = max((b[4] or b[3] for b in won if b[2] == sale[2] and (b[4] or b[3]) <= sale[3]), default=None)
        if start is not None:
            holds.append(max((sale[3] - start).days, 1))
    return {"realized": sum(t[7] for t in known), "sales": len(sells), "unknown_profits": len(sells) - len(known),
            "auctions_won": len(won), "auctions_lost": sum(1 for t in trades if t[0] == "bid" and t[1] == "lost"),
            "avg_hold_days": round(sum(holds) / len(holds), 1) if holds else None}


def timed(label: str, timings: dict, call, *args):
    start = time.perf_counter()
    result = call(*args)
    timings.setdefault(label, []).append(time.perf_counter() - start)
    return result


def run(url: str) -> dict:
    engine = create_db_engine(url)
    SQLModel.metadata.drop_all(engine)
    init_db(engine)
    expected = seed(engine, random.Random(15))
    trader = TraderService(SimpleNamespace(engine=engine, settings=None))
    timings: dict = {}

    for (user, league), trades in expected["trades"].items():
        ### Statistics (W15.26 reads them): only this user's trades in this league
        stats = timed("stats", timings, trader._stats, user, league)
        by_hand = stats_by_hand(trades)
        check({k: stats[k] for k in by_hand} == by_hand, f"{user}/{league}: statistics match the recount ({stats} vs {by_hand})")

        ### Capital (W15.24): open profit positions exactly the ones of this league
        with Session(engine) as s:
            view = timed("capital", timings, Insights(s, s.get(League, league), user).capital_view, stats["return_per_euro_day"])
        positions = {p["player_id"]: p for p in view["positions"]}
        opened = expected["open"][(user, league)]
        check(set(positions) == set(opened), f"{user}/{league}: profit positions of this league only ({sorted(positions)} vs {sorted(opened)})")
        check(all(positions[pid]["paid"] == paid for pid, (paid, _) in opened.items()), f"{user}/{league}: paid per position")
        bids = next(b for b in view["buckets"] if b["key"] == "bids")["value"]
        check(bids == sum(expected["bids"][(user, league)]), f"{user}/{league}: own bids only")

        ### Exit plans (W15.25): the newest round, the peak since the purchase, this user's options
        plans = timed("exits", timings, trader.exit_plans, user, league)
        by_id = {p["player_id"]: p for p in plans["players"]}
        check(set(by_id) == set(owned(user)), f"{user}/{league}: plan for the own squad from the newest round")
        trail_pct = 4 + USERS.index(user)
        hold_days = 6 + MEMBERS[league].index(user)
        for pid, (paid, since) in opened.items():
            day = analytics.market_value_day(since)
            peak = max(v for d, v in expected["history"][pid] if d >= day)
            triggers = {t["code"]: t for t in by_id[pid]["triggers"]}
            if peak * 0.97 > paid:
                check(triggers["TRAIL"]["at_value"] == math.floor(peak * (1 - trail_pct / 100) / 10_000) * 10_000,
                      f"{user}/{league}/{pid}: trailing stop from the true peak and this user's {trail_pct} %")
            else:
                check("TRAIL" not in triggers, f"{user}/{league}/{pid}: no trailing stop without a profit peak")
            check(triggers["TIME"]["days_left"] == hold_days - (datetime.now(UTC) - since).days,
                  f"{user}/{league}/{pid}: time limit from this user's {hold_days} days")

    ### Cockpit (W15.22): every user sees their two leagues with their own bids
    app = FastAPI()
    app.include_router(router)

    def sessions():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = sessions
    app.dependency_overrides[get_state] = lambda: AppState(settings=Settings(), engine=engine, accounts=None, sync=None, live=None, scheduler=None)
    with TestClient(app) as client:
        for user in USERS:
            leagues = tuple(league for league, users in MEMBERS.items() if user in users)
            app.dependency_overrides[get_viewer] = lambda user=user, leagues=leagues: Viewer(user, user, None, leagues, "s")
            rows = timed("cockpit", timings, client.get, "/api/cockpit").json()
            check([r["league_id"] for r in rows] == list(leagues), f"{user}: cockpit lists exactly the own leagues")
            check(all(r["own_bid_sum"] == sum(expected["bids"][(user, r["league_id"])]) for r in rows), f"{user}: cockpit bids per league")
    for label, values in timings.items():
        check(max(values) < BUDGET_SECONDS, f"{label}: slowest call {max(values):.2f} s within {BUDGET_SECONDS} s")
    return {label: (round(min(v) * 1000), round(max(v) * 1000)) for label, v in timings.items()}


def main() -> None:
    folder = tempfile.mkdtemp()
    print("SQLite ms (min, max):", run(f"sqlite:///{folder}/longrun.db"))
    if os.environ.get("KBI_TEST_POSTGRES_URL"):
        print("PostgreSQL ms (min, max):", run(os.environ["KBI_TEST_POSTGRES_URL"]))
    print(f"W15 long-run checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
