"""W15.21: squad planning is analytic and honest: gaps, priorities, capital need with unknown prices
counted, replacements only from fit players, owned wish players never counted as a buy."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.squad_plan import GAP, THIN, Member, Target, plan

FAILED = []


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def squad() -> list[Member]:
    ### 1 keeper, 4 defenders, 4 midfielders, 1 forward; one defender injured
    members = [Member("gk", 1, 50, True, 5_000_000)]
    members += [Member(f"d{i}", 2, 40 + i, True, 4_000_000) for i in range(3)]
    members += [Member("d_inj", 2, 0, False, 9_000_000)]
    members += [Member(f"m{i}", 3, 45 + i, True, 6_000_000) for i in range(4)]
    members += [Member("f0", 4, 60, True, 10_000_000)]
    return members


def target(pid, position, priority=2, expected=70.0, price=8_000_000, available=True, owned=False, ahead=None):
    return Target(pid, position, priority, expected, ahead, available, price, price is not None, owned)


def main() -> None:
    result = plan(squad(), [], 20_000_000)
    states = {p["position"]: p["state"] for p in result["positions"]}
    check(states == {1: THIN, 2: THIN, 3: THIN, 4: GAP}, f"depth per position ({states})")
    check(result["target_positions"][0] == 4, "missing starters before missing reserves")
    sample = [Member(str(i), pos, 50, True) for i, pos in enumerate([1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4])]
    forward = plan(sample, [], 0)["positions"][3]
    check(forward["state"] == GAP and forward["needed"] == 4, "4-3-3 requires three forwards plus reserve")

    short = [m for m in squad() if m.position != 1]
    gap = plan(short, [], None)
    check(next(p for p in gap["positions"] if p["position"] == 1)["state"] == GAP and gap["target_positions"][0] == 1,
          "missing keeper is a gap and comes first")

    targets = [target("a", 4, 1, 80, 12_000_000), target("b", 3, 2, 52, None), target("c", 2, 3, 30, 3_000_000),
               target("own", 3, 1, 99, 50_000_000, owned=True)]
    result = plan(squad(), targets, 10_000_000)
    order = [t["player_id"] for t in result["targets"]]
    check(order == ["a", "b", "c"], f"targets by priority, owned left out ({order})")
    fit_a = result["targets"][0]["fit"]
    check(fit_a == 20.0, f"fit against the weakest starter of the row ({fit_a})")
    capital = {c["priority"]: c for c in result["capital"]}
    check(capital[1]["cost"] == 12_000_000 and capital[1]["shortfall"] == 2_000_000, "priority 1 costs and shortfall")
    check(capital[2]["unknown_prices"] == 1 and capital[2]["cost"] == 12_000_000, "unknown price counted, not taken as 0")
    check(capital[3]["cost"] == 15_000_000 and capital[3]["players"] == 3, "capital cumulative over priorities")
    check(plan(squad(), targets, None)["capital"][0]["shortfall"] is None, "unknown budget: shortfall unknown")

    reps = result["replacements"]
    check(len(reps) == 1 and reps[0]["player_id"] == "d_inj" and reps[0]["bench_id"] is None,
          f"injured defender: no fit bench defender left ({reps})")
    more = plan(squad() + [Member("d_bench", 2, 10, True), Member("f1", 4, 55, True), Member("f2", 4, 50, True)], [target("c", 2, 3, 30, 3_000_000)], 0)
    rep = more["replacements"][0]
    check(rep["bench_id"] == "d_bench" and rep["target_id"] == "c", f"replacement from bench and wish list ({rep})")
    unfit = plan(squad(), [target("x", 2, 1, 90, 1, available=False)], 0)
    check(unfit["replacements"][0]["target_id"] is None, "an unavailable wish player is no replacement")
    check(plan(squad(), targets, 10_000_000) == result, "deterministic")
    no_expect = plan(squad(), [target("n", 4, 1, None)], 0)
    check(no_expect["targets"][0]["fit"] is None, "unknown expectation stays unknown")

    print(f"\n{'All' if not FAILED else len(FAILED)} squad plan checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
