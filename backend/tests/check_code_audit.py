"""Offline regression checks for calculation boundaries and repeat auctions."""

from dataclasses import replace
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from check_trader_finance import NOW, A, ctx, eleven, p
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine, select

from core import analytics, coach, finance, risk
from core import trader as t
from db.models import BidHistory, MarketBid, UserLeague
from sync.service import _write_personal
from sync.trader import TraderService


def calculations():
    assert coach.bid_range(5_000_000, 0, [0.12], [], None).low == 5_600_000
    assert coach.bid_range(5_000_001, 0, [0.12], [], None).low == 5_610_000
    purchases = [SimpleNamespace(market_value=5_000_000, overpay_share=0.12)] * analytics.MIN_COMPARABLE
    assert set(analytics.bid_advice(purchases, 5_000_000).amounts) == {5_600_000}
    for roi, gain in [(0.07, 350_000), (0.12, 600_000)]:
        target = p("a", 3, 80, value=5_000_000, gain=gain, forecast=100_000)
        assert t.max_profit_bid(target, 1, 0, roi) == 5_000_000
        assert t.is_profit_buy(target, 5_000_000, 0, 1, roi)
        assert not t.is_profit_buy(replace(target, gain=gain - 1), 5_000_000, 0, 1, roi)
    for direction in (1, -1, 0):
        points = [[i, 1_000_000 + direction * i] for i in [0, 1, *range(4, 12)]]
        assert coach.forecast(points).streak == direction * 7
    for month, day in [(3, 28), (10, 24)]:
        start = datetime(2026, month, day, 22, tzinfo=ZoneInfo("Europe/Berlin"))
        end = start + timedelta(days=2)
        assert coach.updates_until(end, start) == 1
        assert coach.updates_until(end + timedelta(microseconds=1), start) == 2

    positions = [1] + [2] * 4 + [3] * 4 + [4] * 2
    players = [coach.LineupCandidate(str(i), pos, -1500 if i == 4 else 80) for i, pos in enumerate(positions)]
    assert coach.best_eleven(players).empty_slots == 0
    plan = coach.rescue_sales(-10, [coach.SellCandidate("a", 1, 75, 10), coach.SellCandidate("b", 2, 80, 10)])
    assert (plan.expected_before, plan.expected_after) == (155, 80)


def financing():
    team = eleven()
    cutoff = NOW + finance.SAFETY_MARGIN
    for delta, count in [(-1, 0), (0, 2)]:
        plan = finance.repayment_plan(team, 1, t.BENCH_NONE, NOW, cutoff + timedelta(seconds=delta), 2, 2, 100)
        assert plan["sales_possible"] == count
        assert plan["covered"] == bool(count)

    repay = NOW + timedelta(days=6)
    star = p("s", 3, 90, expires_at=NOW + timedelta(hours=5), value=7_000_000, price=7_000_000, bid_low=7_000_000)
    mid = min((c for c in team if c.position == 3 and c.in_best), key=lambda c: c.expected)
    claim = finance.replaced_collateral(team, star, mid.player_id, 1.0, t.BENCH_FULL, NOW, repay)
    listings = {"s": star, "other": replace(star, player_id="other")}
    for pid, reason in [("s", None), ("other", risk.FINANCE_PLAN_INVALID)]:
        context = ctx(team, listings, collateral={pid: [claim]}, repay_from=repay)
        assert risk.validate([A("bid", "lineup", pid, star.price)], context) == [reason]


def warnings():
    automation = SimpleNamespace(_has_key=lambda key: False, record=lambda *a, **kw: None)
    service = SimpleNamespace(automation=automation, _pushes=[])
    for budget, capacity, text in [(500_000, 200_000, "300.000"), (-500_000, 100_000, "400.000"), (100, None, "offen")]:
        forecast = finance.deadline_forecast(budget, {}, {}, 1_000_000, capacity)
        debug = {"deadline_forecast": forecast, "reserve": 1_000_000}
        TraderService._notify(service, "league", "me", debug, "normal", NOW + timedelta(days=4), NOW)
        assert text in service._pushes[-1][2]


def repeat_auction():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine, tables=[m.__table__ for m in (BidHistory, MarketBid, UserLeague)])
    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, sql, *args: statements.append(sql.lower()))
    players = [SimpleNamespace(id=str(i), own_bid=lambda uid: 100) for i in range(25)]
    market = SimpleNamespace(players=[*players, players[0]])
    with Session(engine) as session:
        for uid in ("me", "other"):
            _write_personal(session, "league", uid, 1000, market)
        session.commit()
        key = ("league", "me", "0")
        old = session.get(BidHistory, key)
        old.last_seen -= timedelta(days=4)
        old.first_seen = old.last_seen
        session.commit()
        statements.clear()
        _write_personal(session, "league", "me", None, market)
        session.commit()
        assert sum(sql.startswith("select") for sql in statements) <= 3
        assert not any(sql.startswith(("insert into marketbid", "delete from marketbid")) for sql in statements)
        assert old.first_seen == old.last_seen
        first = old.first_seen
        _write_personal(session, "league", "me", None, SimpleNamespace(players=[SimpleNamespace(id="0", own_bid=lambda uid: 200)]))
        session.commit()
        assert old.first_seen == first and old.price == 200
        assert session.get(MarketBid, key).price == 200
        _write_personal(session, "league", "me", None, SimpleNamespace(players=[]))
        session.commit()
        assert len(session.exec(select(MarketBid)).all()) == 25
        assert session.get(MarketBid, key) is None and session.get(BidHistory, key) is not None


if __name__ == "__main__":
    calculations()
    financing()
    warnings()
    repeat_auction()
    print("Calculation, financing and repeat auction checks passed")
