"""W18.06 exit-optimizer self-check; run with python tests/check_w18_exit_optimizer.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.capital_allocation import Candidate
from core.exit_optimizer import ExitHolding, optimize
from core.trade_priorities import Opportunity


def main() -> None:
    holding = ExitHolding("owned", 5_000_000, 20, 0.8, 0.2, "club-a", 3)
    other = ExitHolding("other", 2_000_000, 25, 0.9, 0.1, "club-a", 2, in_best=True)
    opportunities = [
        Opportunity(Candidate("upgrade", 4_000_000, 30, 0.9, 0.1), "club-b", 3),
        Opportunity(Candidate("weak", 3_000_000, 10, 0.9, 0.1), "club-c", 3),
    ]
    result = optimize([holding, other], opportunities, budget=500_000, reserve=100_000, sale_ratio=0.9)
    assert result["status"] == "ready" and result["shadow_only"] and result["mutually_exclusive"]
    assert len(result["options"]) == 1
    option = result["options"][0]
    assert option["player_id"] == "owned" and option["replacement_id"] == "upgrade" and option["selected"]
    assert option["sale_proceeds"] == 4_500_000 and option["replacement_cost"] == 4_000_000
    assert option["budget_after"] == 1_000_000 and option["budget_after"] >= result["reserve"]
    assert option["risk_adjusted_points_gain"] > 0 and option["portfolio_risk_after"]["status"] == "ready"
    assert {row["reason_code"] for row in result["skipped"]} == {"PROTECTED"}

    protected = ExitHolding("protected", 5_000_000, 20, 0.8, 0.2, "club-a", 3, in_best=True)
    assert optimize([protected], opportunities, 500_000)["options"] == []
    assert optimize([holding], opportunities, None)["skipped"] == [
        {"player_id": "owned", "reason_code": "BUDGET_UNKNOWN"}
    ]
    too_expensive = [Opportunity(Candidate("upgrade", 6_000_000, 30, 0.9, 0.1), "club-b", 3)]
    blocked = optimize([holding], too_expensive, budget=500_000, reserve=100_000)
    assert blocked["options"] == [] and blocked["skipped"][0]["reason_code"] == "RESERVE_REQUIRED"
    no_upgrade = optimize([holding], [Opportunity(Candidate("weak", 3_000_000, 10, 0.9, 0.1), "club-b", 3)], 500_000)
    assert no_upgrade["skipped"][0]["reason_code"] == "NO_BETTER_REPLACEMENT"

    unknown_value = ExitHolding("unknown", None, 20, 0.8, 0.2, "club-a", 3)
    incomplete = optimize([holding, unknown_value], opportunities, budget=500_000)
    assert incomplete["portfolio_risk_before"] is None
    assert optimize([holding], opportunities, 500_000) == optimize([holding], opportunities, 500_000)

    root = Path(__file__).resolve().parent.parent
    assert "exit_optimizer" not in (root / "core" / "trader.py").read_text()
    assert not any("exit_optimizer" in path.read_text() for path in (root / "sync").glob("*.py"))
    print("W18.06 exit-optimizer checks passed")


if __name__ == "__main__":
    main()
