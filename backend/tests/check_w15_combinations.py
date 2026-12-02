"""W15.23: transfer combinations are a What-if only: they find buys that need a sale, respect squad size,
club limit, budget and player rules, never call an unknown budget feasible, and the trader never reads them."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import flags
from core.combinations import BUDGET, BUDGET_UNKNOWN, CLUB_LIMIT, SQUAD_FULL, Held, Offer, search

FAILED = []
ROOT = Path(__file__).resolve().parent.parent


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def squad() -> list[Held]:
    ### 3-4-3 full plus a weak bench: 15 players
    rows = [Held("gk", 1, 50, 1_000_000, "t1"), Held("gk2", 1, 10, 500_000, "t2")]
    rows += [Held(f"d{i}", 2, 40 + i, 2_000_000, f"t{i + 3}") for i in range(4)]
    rows += [Held(f"m{i}", 3, 45 + i, 3_000_000, f"t{i + 7}") for i in range(5)]
    rows += [Held(f"f{i}", 4, 55 + i, 4_000_000, f"t{i + 12}") for i in range(4)]
    return rows


def main() -> None:
    star = Offer("star", 4, 90, 10_000_000, "tx")
    rows = search(squad(), [star], 20_000_000, 16, 3)
    check(rows and rows[0]["buys"] == ["star"] and rows[0]["sells"] == [] and rows[0]["feasible"], f"room left: buy alone ({rows[:1]})")

    rows = search(squad(), [star], 20_000_000, 15, 3)
    check(rows[0]["feasible"] and len(rows[0]["sells"]) == 1 and rows[0]["sells"][0] == "gk2", f"full squad: sell the weakest bench player ({rows[0]})")
    check(rows[0]["points_gain"] > 0 and rows[0]["net"] == 10_000_000 - 500_000, "gain and net cost of the swap")

    rows = search(squad(), [star], 5_000_000, 16, 3)
    check(rows[0]["feasible"] and sum(h.sale_value for h in squad() if h.player_id in rows[0]["sells"]) >= 5_000_000,
          f"short budget: a sale finances the buy ({rows[0]})")

    rows = search(squad(), [star], None, 16, 3)
    check(not rows[0]["feasible"] and BUDGET_UNKNOWN in rows[0]["blocked"], "unknown budget is never feasible")

    locked = [Held(h.player_id, h.position, h.expected, h.sale_value, h.team_id, locked=True) for h in squad()]
    rows = search(locked, [star], 20_000_000, 15, 3)
    check(rows and not rows[0]["feasible"] and SQUAD_FULL in rows[0]["blocked"] and rows[0]["sells"] == [], "player rules: no sale, stays blocked")

    poor = search(locked, [star], 1_000_000, 16, 3)
    check(BUDGET in poor[0]["blocked"], "budget shortfall named")

    same_club = [Held(h.player_id, h.position, h.expected, h.sale_value, "tx" if h.player_id in ("d0", "d1", "m0") else h.team_id) for h in squad()]
    rows = search(same_club, [star], 20_000_000, 16, 3)
    check(rows[0]["feasible"] and set(rows[0]["sells"]) & {"d0", "d1", "m0"}, f"club limit: sell one of that club ({rows[0]})")
    rows = search([Held(h.player_id, h.position, h.expected, h.sale_value, h.team_id, locked=h.player_id != "gk2") for h in same_club], [star], 20_000_000, 16, 3)
    check(CLUB_LIMIT in rows[0]["blocked"], "club limit named when no sale helps")

    two = search(squad(), [star, Offer("mid", 3, 80, 6_000_000, "ty"), Offer("bad", 3, 1, 1, "tz")], 30_000_000, 17, 3)
    check(any(r["buys"] == ["star", "mid"] or r["buys"] == ["mid", "star"] for r in two), "two buys combined")
    check(all("bad" not in r["buys"] for r in two), "no combination without points gain")
    check(search(squad(), [star], 20_000_000, 15, 3) == search(squad(), [star], 20_000_000, 15, 3), "deterministic")

    check("transfer_combinations" in flags.FLAGS and flags.load({})["transfer_combinations"] == flags.OFF, "flag exists, default off")
    readers = [p for p in (ROOT / "sync").glob("*.py") if re.search(r"\bcombinations\b", p.read_text()) and "from core import" in p.read_text()
               and re.search(r"from core import[^\n]*\bcombinations\b", p.read_text())]
    check(not readers and "combinations" not in (ROOT / "core" / "trader.py").read_text(), f"the trader never reads it ({readers})")

    print(f"\n{'All' if not FAILED else len(FAILED)} combination checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
