"""Capital rotation (E06.03) and player roles (E05.01): who backs a better bid, and what a player is for.

    python tests/check_trader_rotation.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import finance, risk  # noqa: E402
from core import trader as t  # noqa: E402

NOW = datetime(2026, 11, 23, 10, 0, tzinfo=UTC) # A Monday morning
REPAY = NOW + timedelta(days=4)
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
             p("f1", 4, 70), p("f2", 4, 65), p("f3", 4, 20),
             ### Two profit positions on the bench: one barely rising, one rising well
             p("slow", 3, 5, forecast=10_000, gain=20_000, value=8_000_000), p("fast", 2, 5, forecast=300_000, gain=600_000, value=8_000_000)]
    best = set(t.best_of(squad).player_ids)
    return [replace(c, in_best=c.player_id in best) for c in squad]


def main() -> None:
    squad = team()
    by_id = {c.player_id: c for c in squad}
    target = p("new", 3, 5, forecast=400_000, gain=900_000, value=6_000_000, price=6_000_000, bid_low=6_000_000,
               expires_at=NOW + timedelta(hours=8))
    positions = {"slow": by_id["slow"], "fast": by_id["fast"]}

    ### E06.03: which position pays for a better candidate
    pick = t.rotation_pick(positions, target, 6_000_000, 1.0, 0.8, 100_000)
    ok(pick is not None and pick.held_id == "slow", f"the weaker position is given up ({pick})")
    ok(pick.advantage == int(0.8 * 900_000) - 20_000 and pick.rate_candidate > pick.rate_held, f"advantage weighs the chance ({pick.advantage:,})")
    ok(t.rotation_pick(positions, target, 6_000_000, 1.0, None, 100_000) is None, "unknown chance to win: no rotation (fail closed)")
    ok(t.rotation_pick(positions, target, 6_000_000, 1.0, 0.0, 100_000) is None, "no chance: no rotation")
    ok(t.rotation_pick(positions, target, 6_000_000, 1.0, 0.1, 100_000) is None, "a small chance does not beat holding by the margin")
    ok(t.rotation_pick(positions, replace(target, forecast=-1), 6_000_000, 1.0, 0.8, 100_000) is None, "a falling candidate: no rotation")
    ok(t.rotation_pick(positions, replace(target, fit=False), 6_000_000, 1.0, 0.8, 100_000) is None, "an unfit candidate: no rotation")
    ok(t.rotation_pick({"fast": by_id["fast"]}, replace(target, gain=300_000), 6_000_000, 1.0, 0.9, 100_000) is None,
       "a position that earns more per euro is kept")
    ok(t.rotation_pick({}, target, 6_000_000, 1.0, 0.8, 100_000) is None, "no position, no rotation")
    ok(t.rotation_pick({"new": target}, target, 6_000_000, 1.0, 0.8, 100_000) is None, "never the target itself")
    lower = t.rotation_pick(positions, target, 6_000_000, 0.9, 0.8, 100_000)
    ok(lower is not None and lower.advantage < pick.advantage, "the sell ratio lowers the advantage")

    ### The collateral: sold only after the won auction, well before the repay phase
    back = finance.rotation_collateral(squad, target, "slow", 1.0, t.BENCH_FULL, NOW, REPAY)
    ok(back is not None and back.kind == "rotate" and back.player_id == "slow" and back.bid_for == "new", "the position backs the bid")
    ok(back.sell_from == target.expires_at and back.sell_until == REPAY, "sold between the won auction and the repay phase")
    ok(0 < back.value < by_id["slow"].value, f"counted pessimistically ({back.value:,})")
    ok(finance.rotation_collateral(squad, target, "nobody", 1.0, t.BENCH_FULL, NOW, REPAY) is None, "a player not in the squad backs nothing")
    starter = next(c.player_id for c in squad if c.in_best)
    ok(finance.rotation_collateral(squad, target, starter, 1.0, t.BENCH_FULL, NOW, REPAY) is None, "a starter backs no rotation")
    locked = [replace(c, locked=c.player_id == "slow") for c in squad]
    ok(finance.rotation_collateral(locked, target, "slow", 1.0, t.BENCH_FULL, NOW, REPAY) is None, "a locked position backs nothing")
    ok(finance.rotation_collateral(squad, replace(target, expires_at=REPAY), "slow", 1.0, t.BENCH_FULL, NOW, REPAY) is None, "too late: nothing")
    ok(finance.rotation_collateral(squad, target, "slow", 1.0, t.BENCH_FULL, NOW, None) is None, "no deadline known: nothing")
    ### Only "slow" left as midfield cover: he is the last one and stays
    thin = [c for c in squad if c.position != 3 or c.in_best or c.player_id == "slow"]
    ok(not t.keeps_cover(thin, by_id["slow"], t.BENCH_FULL), "precondition: slow is the last midfield cover")
    ok(finance.rotation_collateral(thin, target, "slow", 1.0, t.BENCH_FULL, NOW, REPAY) is None, "the last cover backs nothing")

    ### The risk engine rebuilds the claim like every other collateral (E04.10)
    ok(finance.check_collateral(back, squad, target, 1.0, t.BENCH_FULL, NOW, REPAY) is None, "the risk engine accepts the rebuilt claim")
    ok(finance.check_collateral(replace(back, value=back.value + 1), squad, target, 1.0, t.BENCH_FULL, NOW, REPAY) == "FINANCE_PLAN_INVALID",
       "a claim above the rebuilt value is refused")
    ok(finance.check_collateral(back, locked, target, 1.0, t.BENCH_FULL, NOW, REPAY) == "FINANCE_PLAN_INVALID", "a position locked since is refused")
    ok(finance.check_collateral(replace(back, kind="swap"), squad, target, 1.0, t.BENCH_FULL, NOW, REPAY) == "FINANCE_PLAN_INVALID", "unknown kinds refused")
    ### W14: a profit bid may only use credit (also a collateral's) in credit mode 2
    base = dict(now=NOW, switches_on=True, deadline=None, budget=0, reserve=0, credit=0, credit_mode=2, open_bids={}, trader_bids=set(),
                squad=squad, listings={"new": target}, club_of={"new": "club-new"}, max_squad=30, max_club=9, bids_left=10, sales_left=3, ratio=1.0,
                min_margin=0, min_roi=0.0, repay_from=REPAY, team_value=200_000_000, collateral_sales=10)
    bid = A("bid", "profit", "new", 6_000_000)
    ok(risk.validate([bid], risk.Context(**base)) == [risk.OVER_BUDGET], "without the rotation: over budget")
    ok(risk.validate([bid], risk.Context(**{**base, "collateral": {"new": [back]}})) == [None], "backed by the rotation: allowed")
    ok(risk.validate([bid], risk.Context(**{**base, "collateral": {"new": [back]}, "used_collateral": {"slow"}})) == [risk.FINANCE_COLLATERAL_TAKEN],
       "a position already backing a bid backs no second one")

    ### E05.01: roles, at least one per player
    for c in squad:
        ok(len(t.roles(c, None, squad, t.BENCH_FULL)) >= 1, f"{c.player_id} has a role")
    flip_starter = t.roles(replace(by_id["slow"], in_best=True), "profit", squad, t.BENCH_FULL)
    ok("flip" in flip_starter and "starter" in flip_starter and "core" not in flip_starter, f"a profit player in the eleven: flip and starter ({flip_starter})")
    ok(t.roles(by_id["slow"], "profit", squad, t.BENCH_FULL) == ["flip", "liquidation"], "a profit player on the bench may be sold")
    ok("core" in t.roles(by_id[starter], None, squad, t.BENCH_FULL), "a starter not bought for profit is core")
    ok("upgrade" in t.roles(by_id[starter], "lineup", squad, t.BENCH_FULL), "bought for the eleven: upgrade")
    ok("growth" in t.roles(by_id["fast"], None, squad, t.BENCH_FULL), "rising and not a trade: growth")
    ok("growth" not in t.roles(by_id["fast"], "profit", squad, t.BENCH_FULL), "a trade is a flip, not growth")
    ok("collateral" in t.roles(by_id["slow"], "profit", squad, t.BENCH_FULL, collateral=True), "backing a bid: collateral")
    ok(t.roles(replace(by_id["slow"], locked=True), "profit", squad, t.BENCH_FULL)[-1] == "backup", "a locked bench player is backup")
    ok(t.roles(by_id["g2"], None, squad, t.BENCH_FULL) == ["backup"], "the second keeper is needed cover")
    ok(t.roles(by_id["g2"], None, squad, t.BENCH_NONE) == ["liquidation"], "without a bench he may be sold")
    ok(set(t.ROLES) >= {r for c in squad for r in t.roles(c, "profit", squad, t.BENCH_FULL, True)}, "every role is described")
    print(f"All {passed} rotation and role checks passed.")


if __name__ == "__main__":
    main()
