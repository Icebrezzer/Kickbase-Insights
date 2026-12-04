"""W18.02 capital-efficiency self-check; run with python tests/check_w18_capital_efficiency.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.capital import allocation_efficiency
from core.capital_allocation import Candidate, allocate


def main() -> None:
    plan = allocate([Candidate("p1", 400_000, 50, 1, 0), Candidate("p2", 400_000, 50, 1, 0)],
                    budget=1_000_000, reserve=200_000)
    result = allocation_efficiency(plan)
    assert result == {"status": "ready", "risk_adjusted_points_per_million": 125,
                      "capital_utilization": 1.0, "unallocated": 0}

    unused = allocation_efficiency(allocate([], budget=1_000_000))
    assert unused["risk_adjusted_points_per_million"] is None
    assert unused["capital_utilization"] == 0 and unused["unallocated"] == 1_000_000

    unknown = allocation_efficiency(allocate([], budget=None))
    assert unknown == {"status": "unknown", "risk_adjusted_points_per_million": None,
                       "capital_utilization": None, "unallocated": None}
    reserve_unmet = allocation_efficiency(allocate([], budget=50_000, reserve=100_000))
    assert reserve_unmet["status"] == "reserve_unmet" and reserve_unmet["capital_utilization"] is None

    for bad_plan in (
        {"available": 100_000, "allocated": 100_000, "risk_adjusted_points": float("nan")},
        {"available": 100_000, "allocated": 110_000, "risk_adjusted_points": 10},
    ):
        try:
            allocation_efficiency(bad_plan)
        except ValueError:
            continue
        raise AssertionError("invalid allocation plan was accepted")

    print("W18.02 capital-efficiency checks passed")


if __name__ == "__main__":
    main()
