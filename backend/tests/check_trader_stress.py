"""Financial stress tests (E11.02): the required finance scenarios of the handover (§25) as checks.

    python tests/check_trader_stress.py

Each scenario drives the pure finance functions and the independent risk engine: whatever the plan
says, the engine has to keep the balance at kick-off out of the minus it cannot pay back.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import finance, risk  # noqa: E402
from core import trader as t  # noqa: E402

NOW = datetime(2026, 11, 23, 10, 0, tzinfo=UTC) # Monday morning
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def p(pid: str, pos: int, expected: float, **kw) -> t.Candidate:
    base = dict(average=expected, form=expected, play=1.0, fit=True, today=0, forecast=0, gain=0, value=10_000_000, team_id=pid)
    return t.Candidate(pid, pos, expected, **{**base, **kw})


@dataclass
class A:
    kind: str
    purpose: str
    player_id: str
    price: int


def team(extra: int = 4) -> list[t.Candidate]:
    squad = [p("g1", 1, 50), p("g2", 1, 10), *(p(f"d{i}", 2, 60 - i) for i in range(5)), *(p(f"m{i}", 3, 60 - i) for i in range(5)),
             p("f1", 4, 70), p("f2", 4, 65), p("f3", 4, 20), *(p(f"x{i}", 3, 3, value=5_000_000) for i in range(extra))]
    best = set(t.best_of(squad).player_ids)
    return [replace(c, in_best=c.player_id in best) for c in squad]


def ctx(squad, listings, **kw) -> risk.Context:
    base = dict(now=NOW, switches_on=True, deadline=None, budget=0, reserve=0, credit=0, credit_mode=1, open_bids={}, trader_bids=set(),
                squad=squad, listings=listings, club_of={pid: f"club-{pid}" for pid in listings}, max_squad=30, max_club=9, bids_left=10, sales_left=3, ratio=1.0,
                min_margin=0, min_roi=0.0, team_value=200_000_000, collateral_sales=10)  # W14: max bid and sales before the repay phase are required
    return risk.Context(**{**base, **kw})


def listing(pid: str, value: int, hours: float = 8) -> t.Candidate:
    return p(pid, 3, 80, value=value, price=value, bid_low=value, forecast=200_000, gain=500_000, expires_at=NOW + timedelta(hours=hours))


def main() -> None:
    squad = team()

    ### Matchday in 6 days / 24 h / < 1 h / unknown deadline
    deadline = NOW + timedelta(days=6)
    ok(t.phase(NOW, deadline) == "normal", "6 days ahead: normal trading")
    ok(t.phase(deadline - timedelta(hours=23), deadline) in ("prepare", "repay"), "24 h ahead: preparing")
    ok(t.phase(deadline - timedelta(minutes=30), deadline) == "final", "< 1 h: final")
    ok(t.phase(NOW, None) == "normal", "unknown deadline: normal, and no credit for it below")
    ok(risk.credit_for("profit", NOW + timedelta(hours=8), "normal", None, 5_000_000, 1) <= 5_000_000, "unknown deadline: never more than the loan")

    ### Fully used max bid: one step more is refused
    listings = {"a": listing("a", 6_000_000)}
    budget = 6_000_000
    ok(risk.validate([A("bid", "lineup", "a", 6_000_000)], ctx(squad, listings, budget=budget)) == [None], "a bid of the whole balance")
    ok(risk.validate([A("bid", "lineup", "a", 6_010_000)], ctx(squad, listings, budget=budget)) == [risk.OVER_BUDGET], "one bid step more: refused")
    ok(risk.validate([A("bid", "lineup", "a", 6_000_000)], ctx(squad, listings, budget=budget, reserve=10_000)) == [risk.OVER_BUDGET], "the reserve is never spent")

    ### Negative balance and several auctions won at once
    forecast = finance.deadline_forecast(-2_000_000, {}, {}, 0, 5_000_000)
    ok(forecast["status"] == "needs_sales" and forecast["after_sales"] == 3_000_000, "a minus that sales cover")
    ok(finance.deadline_forecast(-2_000_000, {}, {}, 0, 1_000_000)["status"] == "short", "a minus sales cannot cover: short")
    ok(finance.deadline_forecast(-2_000_000, {}, {}, 0, None)["status"] == "short", "unknown sale capacity: short (fail closed)")
    due = {"a": 4_000_000, "b": 5_000_000, "c": 3_000_000}
    many = finance.deadline_forecast(10_000_000, due, {"a": 0.5, "b": 0.5, "c": None}, 0, 1_000_000)
    ok(many["worst"] == -2_000_000 and many["expected"] == 10_000_000 - 4_500_000 - 3_000_000, "every open bid won counts in the worst case")
    two = {"a": listing("a", 4_000_000), "b": listing("b", 4_000_000)}
    ok(risk.validate([A("bid", "lineup", "a", 4_000_000), A("bid", "lineup", "b", 4_000_000)], ctx(squad, two, budget=6_000_000))
       == [None, risk.OVER_BUDGET], "two bids that together break the balance: the second refused")
    ok(risk.validate([A("bid", "lineup", "b", 4_000_000)], ctx(squad, two, budget=6_000_000, open_bids={"a": 4_000_000}))
       == [risk.OVER_BUDGET], "an open bid counts as spent")

    ### Lost auctions: the expected balance with chances, the worst case without
    lost = finance.deadline_forecast(5_000_000, {"a": 4_000_000}, {"a": 0.0}, 0, 0)
    ok(lost["expected"] == 5_000_000 and lost["worst"] == 1_000_000, "a surely lost auction costs nothing expected, the worst case still counts it")

    ### Used sale limits and locked players: no credit from sales that cannot happen
    ok(t.liquidation_value(squad, 1.0, 0, t.BENCH_FULL) == 0, "no sale left today: nothing to pay back with")
    locked = [replace(c, locked=True) for c in squad]
    ok(t.liquidation_value(locked, 1.0, 3, t.BENCH_FULL) == 0, "every player locked: nothing")
    free_value = t.liquidation_value(squad, 1.0, 3, t.BENCH_FULL)
    ok(0 < free_value <= 3 * 5_000_000, f"three sales at most, starters and last cover kept ({free_value:,})")
    ok(t.credit(0, 100_000_000, 0) == 0, "no repayable sales: no credit")

    ### Falling market values, worse proceeds
    x = next(c for c in squad if c.player_id == "x0")
    values = {s: finance.sale_value(x, 1.0, s, 4) for s in finance.SCENARIOS}
    ok(values["pessimistic"] < values["realistic"] <= values["optimistic"], f"pessimistic below realistic ({values})")
    ok(finance.sale_value(x, 0.9, "pessimistic", 4) < values["pessimistic"], "a lower sale ratio lowers it further")
    ok(finance.liquidation(squad, 1.0, 3, t.BENCH_FULL, "pessimistic", 4, 1.0) <= finance.liquidation(squad, 1.0, 3, t.BENCH_FULL, "realistic", 4, 1.0),
       "the pessimistic liquidation never above the realistic one")
    repay = NOW + timedelta(days=4)
    target = listing("t", 6_000_000)
    back = finance.self_collateral(target, 1.0, NOW, repay)
    crashed = replace(target, value=int(target.value * 0.8))
    ok(back is not None and finance.check_collateral(back, squad, crashed, 1.0, t.BENCH_FULL, NOW, repay) == "FINANCE_PLAN_INVALID",
       "a collateral counted before a 20 % fall is refused afterwards")

    ### Doubly claimed proceeds
    claims = {"t": [back], "t2": [replace(back, bid_for="t2")]}
    both = {"t": target, "t2": replace(target, player_id="t2")}
    twice = risk.validate([A("bid", "profit", "t", 6_000_000), A("bid", "profit", "t2", 6_000_000)],
                          ctx(squad, both, budget=1_000_000, credit_mode=2, collateral=claims, repay_from=repay))
    ok(twice[0] is None and twice[1] is not None, f"the same proceeds never back two bids ({twice})")
    ok(risk.validate([A("bid", "profit", "t", 6_000_000)], ctx(squad, both, budget=1_000_000, collateral=claims, repay_from=repay,
                                                                 used_collateral={"t"})) == [risk.FINANCE_COLLATERAL_TAKEN],
       "proceeds counted by an earlier round are taken")

    ### Repaying before the deadline: sales left until the repay phase
    ok(finance.sales_until(NOW, NOW + timedelta(days=2), 1, 3) >= 1, "sales left today and the following days count")
    ok(finance.sales_until(NOW, NOW + timedelta(hours=1), 2, 3) == 2, "repay phase later today: only the sales left today")

    ### Random stress: the risk engine never lets planned bids exceed balance minus reserve plus loan
    rng = random.Random(11)
    for _ in range(500):
        budget = rng.randrange(-5_000_000, 30_000_000, 10_000)
        reserve = rng.choice((0, 1_000_000, 3_000_000))
        loan = rng.choice((0, 2_000_000, 10_000_000))
        pool = {f"r{i}": listing(f"r{i}", rng.randrange(1_000_000, 15_000_000, 10_000), hours=rng.choice((2, 30, 100))) for i in range(4)}
        bids = [A("bid", "lineup", pid, c.value + rng.randrange(0, 2_000_000, 10_000)) for pid, c in pool.items()]
        verdicts = risk.validate(bids, ctx(squad, pool, budget=budget, reserve=reserve, credit=loan))
        approved = sum(b.price for b, v in zip(bids, verdicts, strict=True) if v is None)
        ok(approved <= max(budget - reserve, 0) + loan, f"approved {approved:,} within {budget - reserve:,} + loan {loan:,}")
    print(f"All {passed} financial stress checks passed.")


if __name__ == "__main__":
    main()
