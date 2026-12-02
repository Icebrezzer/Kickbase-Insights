"""Wave 14A (audit P0.01-P0.03): the risk engine never releases more than the Kickbase max bid, never
counts a sale twice, and keeps the balance at kick-off safe for every mix of won and lost auctions.

    python tests/check_w14_finance.py

The scenarios R1-R7 reproduce the audit findings; they failed on a66e862/b14766c.
"""

from __future__ import annotations

import itertools
import random
import sys
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import analytics, finance, risk  # noqa: E402
from core import trader as t  # noqa: E402

NOW = datetime(2026, 11, 23, 10, 0, tzinfo=UTC) # Monday morning, matchday on Saturday
DEADLINE = NOW + timedelta(days=5)
REPAY = t.repay_from(DEADLINE)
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


def team() -> list[t.Candidate]:
    squad = [p("g1", 1, 50), p("g2", 1, 10), *(p(f"d{i}", 2, 60 - i) for i in range(5)), *(p(f"m{i}", 3, 60 - i) for i in range(5)),
             p("f1", 4, 70), p("f2", 4, 65), p("f3", 4, 20), *(p(f"x{i}", 3, 3, value=4_000_000) for i in range(4))]
    best = set(t.best_of(squad).player_ids)
    return [replace(c, in_best=c.player_id in best) for c in squad]


def listing(pid: str, value: int, hours: float = 8) -> t.Candidate:
    return p(pid, 3, 80, value=value, price=value, bid_low=value, forecast=300_000, gain=900_000, expires_at=NOW + timedelta(hours=hours))


def claim(target: str, player: str, value: int, kind: str = "replaced") -> finance.Collateral:
    return finance.Collateral(target, player, kind, value, NOW + timedelta(hours=8), REPAY)


def ctx(squad, listings, **kw) -> risk.Context:
    base = dict(now=NOW, switches_on=True, deadline=DEADLINE, budget=0, reserve=0, credit=0, credit_mode=1, open_bids={}, trader_bids=set(),
                squad=squad, listings=listings, club_of={pid: f"club-{pid}" for pid in listings}, max_squad=40, max_club=9, bids_left=10, sales_left=3, ratio=1.0,
                min_margin=0, min_roi=0.0, repay_from=REPAY, team_value=200_000_000, collateral_sales=10)
    return risk.Context(**{**base, **kw})


def main() -> None:
    squad = team()
    ### Money only: the rebuild of each claim from squad and listing (E04.10) is covered by check_trader_finance
    finance.check_collateral = lambda *args, **kwargs: None

    ### R1 (P0.01): the credit mode holds for conditional financing too
    target = {"t": listing("t", 6_000_000)}
    backed = {"t": [claim("t", "x0", 6_000_000, "self")]}
    profit_bid = A("bid", "profit", "t", 6_000_000)
    ok(risk.validate([profit_bid], ctx(squad, target, budget=1_000_000, credit_mode=1, collateral=backed)) == [risk.OVER_BUDGET],
       "R1: credit mode 1 gives a profit bid no credit, also none through a collateral")
    ok(risk.validate([profit_bid], ctx(squad, target, budget=1_000_000, credit_mode=2, collateral=backed)) == [None],
       "credit mode 2: the collateral may back a profit bid")
    lineup_bid = A("bid", "lineup", "t", 6_000_000)
    ok(risk.validate([lineup_bid], ctx(squad, target, budget=1_000_000, credit_mode=0, collateral=backed)) == [risk.OVER_BUDGET],
       "credit mode 0: no conditional financing at all")

    ### R2 (P0.01): never above the Kickbase max bid (balance + 33 % of the team value, minus open bids)
    small = 10_000_000 # Max bid 3.3 million
    ok(risk.validate([lineup_bid], ctx(squad, target, budget=0, team_value=small, collateral=backed)) == [risk.MAX_BID_EXCEEDED],
       "R2: a collateral never lifts a bid above the max bid")
    ok(risk.validate([A("bid", "lineup", "t", 6_000_000)], ctx(squad, target, budget=6_000_000, team_value=0)) == [None],
       "the whole balance is allowed without team value")
    ok(risk.validate([A("bid", "lineup", "t", 6_000_000)], ctx(squad, target, budget=5_000_000, team_value=None, credit=5_000_000)) == [risk.MAX_BID_EXCEEDED],
       "unknown team value: only the balance (fail closed)")
    manual = {"m": 2_000_000}
    ok(risk.validate([A("bid", "lineup", "t", 6_000_000)], ctx(squad, target, budget=7_000_000, team_value=0, credit=5_000_000, open_bids=manual)) == [risk.MAX_BID_EXCEEDED],
       "manual open bids count against the max bid")
    two = {"t": listing("t", 3_000_000), "u": listing("u", 3_000_000)}
    ok(risk.validate([A("bid", "lineup", "t", 3_000_000), A("bid", "lineup", "u", 3_000_000)], ctx(squad, two, budget=5_000_000, team_value=0, credit=5_000_000))
       == [None, risk.MAX_BID_EXCEEDED], "new bids of the round count against the max bid together")

    ### R3 (P0.01): the credit utilization holds for conditional financing too
    ok(risk.validate([lineup_bid], ctx(squad, target, budget=0, collateral=backed, credit_utilization=50)) == [risk.OVER_BUDGET],
       "R3: 50 % utilization halves the collateral")
    ok(risk.validate([A("bid", "lineup", "t", 6_000_000)], ctx(squad, target, budget=3_000_000, collateral=backed, credit_utilization=50)) == [None],
       "half of the collateral and the balance together")
    ok(risk.validate([lineup_bid], ctx(squad, target, budget=0, collateral=backed, credit_utilization=0)) == [risk.OVER_BUDGET],
       "0 % utilization: no conditional financing")

    ### R4 (P0.01): the phase holds for conditional financing too
    final = DEADLINE - timedelta(minutes=30)
    late = {"t": replace(target["t"], expires_at=final + timedelta(minutes=10))}
    ok(risk.validate([lineup_bid], ctx(squad, late, now=final, collateral=backed)) == [risk.OVER_BUDGET], "R4: the last hour gives no collateral credit")

    ### R5 (P0.02): a sale already counted for the credit backs no bid
    ok(risk.validate([lineup_bid], ctx(squad, target, collateral=backed, liquidation_ids={"x0"})) == [risk.FINANCE_DOUBLE_COUNTED],
       "R5: a player in the credit's liquidation is no collateral")

    ### R6 (P0.03): a collateral only pays its own bid; a lost auction leaves the other one unfinanced
    pair = {"a": listing("a", 6_000_000), "b": listing("b", 3_000_000)}
    claims = {"a": [claim("a", "x1", 9_000_000)]}
    verdicts = risk.validate([A("bid", "lineup", "a", 6_000_000), A("bid", "lineup", "b", 3_000_000)], ctx(squad, pair, budget=1_000_000, collateral=claims))
    ok(verdicts == [None, risk.OVER_BUDGET], f"R6: b is not financed by a's surplus ({verdicts})")

    ### R7 (P0.03): every collateral needs a sale before the repay phase
    many = {"a": listing("a", 5_000_000), "b": listing("b", 5_000_000)}
    two_claims = {"a": [claim("a", "x1", 5_000_000)], "b": [claim("b", "x2", 5_000_000)]}
    ok(risk.validate([A("bid", "lineup", "a", 5_000_000), A("bid", "lineup", "b", 5_000_000)], ctx(squad, many, collateral=two_claims, collateral_sales=1))
       == [None, risk.COLLATERAL_NO_SALES], "R7: two collaterals, one sale left before the repay phase")
    ok(risk.validate([lineup_bid], ctx(squad, target, collateral=backed, collateral_sales=None)) == [risk.COLLATERAL_NO_SALES],
       "unknown sale capacity: no conditional financing")

    ### Review W14.03: a sale of the round uses one of the sales before the repay phase; the capacity given is the one before the round
    sale_then_bid = [A("sell", "exit", "x3", 4_000_000), lineup_bid]
    ok(risk.validate(sale_then_bid, ctx(squad, target, budget=1_000_000, collateral=backed, collateral_sales=1)) == [None, risk.COLLATERAL_NO_SALES],
       "one sale left: the exit takes it, the collateral has none")
    ok(risk.validate(sale_then_bid, ctx(squad, target, budget=1_000_000, collateral=backed, collateral_sales=2)) == [None, None],
       "two sales left: the exit and the collateral each get one")

    ### W14.03: for every mix of won and lost auctions the balance at kick-off holds, and the max bid too
    rng = random.Random(14)
    for _ in range(2000):
        n = rng.randint(1, 5)
        pool = {f"r{i}": listing(f"r{i}", rng.randrange(1_000_000, 9_000_000, 10_000)) for i in range(n)}
        bids = [A("bid", rng.choice(("lineup", "cover", "profit")), pid, c.value + rng.randrange(0, 1_000_000, 10_000)) for pid, c in pool.items()]
        claims = {pid: [claim(pid, f"x{i}", rng.randrange(0, 10_000_000, 10_000))] for i, pid in enumerate(pool) if rng.random() < 0.6 and i < 4}
        budget = rng.randrange(-3_000_000, 12_000_000, 10_000)
        reserve = rng.choice((0, 1_000_000))
        credit = rng.choice((0, 3_000_000, 8_000_000))
        mode = rng.choice((0, 1, 2))
        util = rng.choice((0, 50, 100))
        team_value = rng.choice((None, 0, 20_000_000, 60_000_000))
        opened = {"manual": rng.choice((0, 2_000_000))} if rng.random() < 0.3 else {}
        context = ctx(squad, pool, budget=budget, reserve=reserve, credit=credit, credit_mode=mode, credit_utilization=util, team_value=team_value,
                      collateral=claims, open_bids=opened, collateral_sales=rng.choice((None, 1, 2, 5)))
        verdicts = risk.validate(bids, context)
        approved = [b for b, v in zip(bids, verdicts, strict=True) if v is None]
        cap = analytics.max_bid(budget, team_value or 0)
        ok(not approved or sum(b.price for b in approved) + sum(opened.values()) <= max(cap, 0), "never a new bid above the Kickbase max bid")
        for won in itertools.product((False, True), repeat=len(approved)):
            spent = sum(b.price for b, w in zip(approved, won, strict=True) if w)
            ### A collateral brings money only when its own auction was won; credit only as the mode and utilization allow
            backing = sum(min(sum(c.value for c in claims.get(b.player_id, [])), b.price) for b, w in zip(approved, won, strict=True) if w)
            credit_used = 0 if mode == 0 else credit
            balance = budget - sum(opened.values()) - spent + backing * util // 100 + credit_used
            ok(balance >= reserve or not any(won), f"won {won}: balance {balance:,} keeps the reserve {reserve:,}")
    ### W14.02: the register knows exactly the players the credit's liquidation sells
    for _ in range(300):
        pool = [replace(c, value=rng.randrange(1_000_000, 20_000_000, 10_000), forecast=rng.choice((0, -200_000)),
                        locked=rng.random() < 0.2) for c in squad]
        best = set(t.best_of(pool).player_ids)
        pool = [replace(c, in_best=c.player_id in best) for c in pool]
        sales = rng.randint(0, 5)
        bench = rng.choice((t.BENCH_FULL, t.BENCH_NONE))
        ids = t.liquidation_ids(pool, sales, bench)
        by_id = {c.player_id: c for c in pool}
        ok(len(ids) <= sales and len(set(ids)) == len(ids), "at most the sales left, each player once")
        ok(sum(int(max(by_id[i].value + min(by_id[i].forecast, 0), 0)) for i in ids) == t.liquidation_value(pool, 1.0, sales, bench),
           "the register's players are the liquidation's")
        ok(not any(by_id[i].locked or by_id[i].in_best for i in ids), "never a locked player or a starter")
    ### W14.13: stress from the league's forecast errors, never milder than the starting values
    ok(finance.stress_rates({}) == {"rising": finance.STRESS_RISING, "falling": finance.STRESS_FALLING, "empirical": False, "basis": {}},
       "no data: the starting values")
    thin = {"h1": {"rising": {"n": 50, "error_pct_p5": -9.0}}}
    ok(finance.stress_rates(thin)["rising"] == finance.STRESS_RISING, "too few errors: the starting value")
    rough = {"h1": {"rising": {"n": 300, "error_pct_p5": -6.0}, "falling": {"n": 300, "error_pct_p5": -1.0}},
             "h2": {"rising": {"n": 300, "error_pct_p5": -8.0}}}
    rates = finance.stress_rates(rough)
    ok(rates["rising"] == 0.06 and rates["empirical"], f"a rougher league: 6 % per update ({rates})")
    ok(rates["falling"] == finance.STRESS_FALLING, "a calmer side never gets milder than the start")
    ok(finance.stress_rates({"h1": {"rising": {"n": 300, "error_pct_p5": -80.0}}})["rising"] == finance.STRESS_MAX, "capped")
    ok(finance.stress_rates({"h2": {"falling": {"n": 300, "error_pct_p5": -12.0}}})["falling"] == 0.06, "two updates spread per update")
    sample = p("s", 3, 5, value=10_000_000, forecast=100_000)
    ok(finance.sale_value(sample, 1.0, "pessimistic", 3, stress=rates) < finance.sale_value(sample, 1.0, "pessimistic", 3),
       "a higher stress lowers the pessimistic value")
    ok(finance.sale_value(sample, 1.0, "pessimistic", 3, stress=None) == finance.sale_value(sample, 1.0, "pessimistic", 3,
                                                                                            stress=finance.stress_rates({})), "no stress given: the starting values")
    ### W14.15: the repayment day by day
    repay = NOW + timedelta(days=3)
    bench_players = [replace(c, forecast=-50_000 if c.player_id in ("x0", "x1") else 80_000) if c.player_id.startswith("x") else c for c in squad]
    plan = finance.repayment_plan(bench_players, 1.0, t.BENCH_FULL, NOW, repay, 1, 2, 9_000_000)
    ok(plan["covered"] and plan["steps"] and plan["steps"][-1]["debt_after"] == 0, f"a minus of 9 million paid back ({plan['shortfall']:,})")
    ok(len(plan["steps"]) <= plan["sales_possible"] and len({s["player_id"] for s in plan["steps"]}) == len(plan["steps"]), "within the sales, each player once")
    falling = [s for s in plan["steps"] if not s["rising"]]
    rising = [s for s in plan["steps"] if s["rising"]]
    ok(all(f["recommended"] <= r["recommended"] for f in falling for r in rising), "falling players first, rising ones as late as safe")
    ok(all(s["recommended"] <= s["latest_safe"][:10] and s["pessimistic"] <= s["expected"] for s in plan["steps"]),
       "never after the latest safe day, pessimistic below expected")
    per_day = {}
    for s in plan["steps"]:
        per_day[s["recommended"]] = per_day.get(s["recommended"], 0) + 1
    ok(per_day.get(NOW.date().isoformat(), 0) <= 1 and all(v <= 2 for v in per_day.values()), "the daily limits hold (1 left today, 2 a day)")
    short = finance.repayment_plan(bench_players, 1.0, t.BENCH_FULL, NOW, repay, 1, 2, 90_000_000)
    ok(not short["covered"] and short["shortfall"] > 0, "too big a minus: not covered, the shortfall named early")
    ok(finance.repayment_plan(bench_players, 1.0, t.BENCH_FULL, NOW, NOW + timedelta(hours=3), 0, 2, 1_000_000)["steps"] == [],
       "no time left before the repay phase: no plan, not covered")
    ok(finance.repayment_plan(bench_players, 1.0, t.BENCH_FULL, NOW, repay, 1, 2, 0)["steps"] == [], "nothing to pay back: no sale")
    print(f"All {passed} wave 14A finance checks passed.")


if __name__ == "__main__":
    main()
