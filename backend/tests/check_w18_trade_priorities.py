"""W18.05 shadow-priority self-check; run with python tests/check_w18_trade_priorities.py."""

import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.capital_allocation import Candidate
from core.market_phase import Fixture
from core.market_phase import assess as assess_market_phase
from core.portfolio_risk import Holding
from core.trade_priorities import Opportunity, prioritize


def main() -> None:
    opportunities = [
        Opportunity(Candidate("p1", 400_000, 50, 1, 0), "club-a", 1),
        Opportunity(Candidate("p2", 400_000, 50, 1, 0), "club-b", 2),
        Opportunity(Candidate("risky", 200_000, 40, 0.5, 0.5), "club-a", 1),
    ]
    holdings = [Holding("owned", 1_000_000, "club-a", 1, 0.8)]
    phase = assess_market_phase(datetime(2026, 12, 4, 12, tzinfo=UTC),
                                [Fixture(datetime(2026, 12, 5, 12, tzinfo=UTC))])
    result = prioritize(opportunities, holdings, 900_000, reserve=100_000, risk_aversion=0.5, market_phase=phase)
    assert result["stage"] == "shadow" and result["shadow_only"] is True
    assert result["market_phase"] == phase
    assert result["allocation"]["selected"] == [
        {"player_id": "p1", "cost": 400_000, "expected_points": 50, "play_probability": 1, "risk": 0},
        {"player_id": "p2", "cost": 400_000, "expected_points": 50, "play_probability": 1, "risk": 0},
    ]
    rows = result["priorities"]
    assert [row["player_id"] for row in rows] == ["p2", "p1", "risky"]
    assert [row["priority"] for row in rows] == [1, 2, 3]
    assert rows[0]["risk_adjusted_points_per_million"] == 125
    assert rows[0]["concentration_delta"] == -0.8164
    assert rows[2]["risk_adjusted_points"] == 15
    assert all(row["shadow_only"] for row in rows)

    unknown = prioritize(opportunities, holdings, None)
    assert unknown["allocation"]["status"] == "unknown"
    assert not any(row["selected_for_shadow"] for row in unknown["priorities"])
    assert prioritize(opportunities, holdings, 900_000, 100_000) == prioritize(opportunities, holdings, 900_000, 100_000)

    root = Path(__file__).resolve().parent.parent
    assert "trade_priorities" not in (root / "core" / "trader.py").read_text()
    assert not any("trade_priorities" in path.read_text() for path in (root / "sync").glob("*.py"))

    print("W18.05 shadow-priority checks passed")


if __name__ == "__main__":
    main()
