"""W18.01 capital allocation self-check; run with python tests/check_w18_allocation.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.capital_allocation import Candidate, allocate


def main() -> None:
    candidates = [
        Candidate("a", 600_000, 100, 0.8, 0.25),
        Candidate("b", 400_000, 50, 1, 0),
        Candidate("c", 400_000, 50, 1, 0),
        Candidate("risky", 200_000, 50, 1, 1),
    ]
    result = allocate(candidates, 1_000_000, reserve=200_000, risk_aversion=0.5)
    assert [row["player_id"] for row in result["selected"]] == ["b", "c"]
    assert result["available"] == 800_000 and result["allocated"] == 800_000 and result["remaining"] == 0
    assert result["risk_adjusted_points"] == 100

    unknown = allocate(candidates, None, reserve=200_000)
    assert unknown["status"] == "unknown" and unknown["available"] is None and unknown["allocated"] is None
    short = allocate(candidates, 199_999, reserve=200_000)
    assert short["status"] == "reserve_unmet" and short["reserve_shortfall"] == 1
    assert short["available"] == short["allocated"] == short["remaining"] == 0 and short["selected"] == []
    assert allocate(list(reversed(candidates)), 1_000_000, 200_000) == allocate(candidates, 1_000_000, 200_000)

    for bad_candidates, budget, reserve, aversion in [
        ([Candidate("x", 100_001, 2, 1, 0)], 200_000, 0, 0.5),
        ([Candidate("x", 100_000, 2, 1.1, 0)], 200_000, 0, 0.5),
        ([Candidate("x", 100_000, 2, 1, 0), Candidate("x", 200_000, 3, 1, 0)], 300_000, 0, 0.5),
        ([Candidate("x", 100_000, 2, 1, 0)], 200_000, 0, 1.1),
    ]:
        try:
            allocate(bad_candidates, budget, reserve, aversion)
        except ValueError:
            continue
        raise AssertionError("invalid allocation input was accepted")

    print("W18.01 capital allocation checks passed")


if __name__ == "__main__":
    main()
