"""W15.25: the exit plan shows the thresholds the trader really uses. At the shown stop and trailing value
`core.trader.exit_reason` fires; one bid step above it does not. Roles map to their strategy, protection
is named, the planning rounds never read the module."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import exit_plan, flags
from core import trader as t

FAILED = []
ROOT = Path(__file__).resolve().parent.parent


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def candidate(value: int, forecast: int = -1, fit: bool = True) -> t.Candidate:
    return t.Candidate("p", 3, 50, None, None, None, fit, -1, forecast, 0, value)


def main() -> None:
    opts = t.Options.load({"position_stop": 10, "trailing_stop": 5, "max_hold_days": 7})
    ratio, cost = 0.97, 5_000_000
    planned = exit_plan.plan(["flip"], value=5_200_000, forecast=-1, fit=True, in_best=False, locked=False, cost=cost,
                             peak=6_000_000, held_days=3, ratio=ratio, position_stop=10, trailing_stop=5, max_hold_days=7)
    triggers = {tr["code"]: tr for tr in planned["triggers"]}
    check(planned["role"] == "flip" and set(triggers) == {"STOP", "TRAIL", "TURN", "TIME"}, f"profit position: all triggers ({sorted(triggers)})")

    stop = triggers["STOP"]["at_value"]
    check(t.exit_reason(candidate(stop), cost, None, 0, ratio, 10**9, opts) is not None
          and t.exit_reason(candidate(stop), cost, None, 0, ratio, 10**9, opts)[0] == "STOP", f"at the shown stop value the trader stops ({stop})")
    above = t.exit_reason(candidate(stop + 10_000), cost, None, 0, ratio, 10**9, opts)
    check(above is None or above[0] != "STOP", "one step above: no stop")

    trail = triggers["TRAIL"]["at_value"]
    hit = t.exit_reason(candidate(trail), cost, 6_000_000, 0, ratio, 10**9, opts)
    check(hit is not None and hit[0] in ("STOP", "TRAIL"), f"at the shown trailing value the trader exits ({trail}, {hit})")
    miss = t.exit_reason(candidate(trail + 10_000), cost, 6_000_000, 0, ratio, 10**9, opts)
    check(miss is None or miss[0] not in ("TRAIL",), "one step above: no trailing stop")
    check(triggers["TIME"]["days_left"] == 4 and triggers["STOP"]["distance"] == 5_200_000 - stop, "days left and distance")

    loss = exit_plan.plan(["flip"], value=4_000_000, forecast=1, fit=True, in_best=False, locked=False, cost=cost, peak=5_000_000,
                          held_days=1, ratio=ratio, position_stop=10, trailing_stop=5, max_hold_days=7)
    check("TRAIL" not in {tr["code"] for tr in loss["triggers"]}, "no trailing stop while the peak never was a profit")
    check(exit_plan.plan(["starter", "core"], value=1, forecast=0, fit=False, in_best=True, locked=False)["role"] == "core"
          and exit_plan.plan(["starter", "core"], value=1, forecast=0, fit=False, in_best=True, locked=False)["triggers"][0]["code"] == "SPORT",
          "core player: hold, injury named")
    check(exit_plan.plan(["growth"], value=1, forecast=-5, fit=True, in_best=False, locked=False)["triggers"][0]["code"] == "TURN", "growth ends on a turn")
    check(exit_plan.plan(["flip", "starter"], value=1, forecast=0, fit=True, in_best=True, locked=False)["protected"], "profit position in the eleven is protected")
    check(exit_plan.plan(["liquidation"], value=1, forecast=0, fit=True, in_best=False, locked=True)["protected"], "locked is protected")
    check(exit_plan.plan([], value=1, forecast=0, fit=True, in_best=False, locked=False)["strategy"], "no role: still a strategy")

    check("exit_strategies" in flags.FLAGS and flags.load({})["exit_strategies"] == flags.OFF, "flag exists, default off")
    source = (ROOT / "sync" / "trader.py").read_text()
    uses = [m.start() for m in re.finditer(r"exit_plan\.", source)]
    method = source.index("    def exit_plans(")
    end = source.index("\n    def ", method + 10)
    check(uses and all(method < u < end for u in uses), "only the What-if method uses it, never a planning round")

    print(f"\n{'All' if not FAILED else len(FAILED)} exit plan checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
