"""W18.04 portfolio-risk self-check; run with python tests/check_w18_portfolio_risk.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.portfolio_risk import Holding, assess


def main() -> None:
    result = assess([
        Holding("p1", 6_000_000, "club-a", 1, 0.2),
        Holding("p2", 2_000_000, "club-a", 2, 0.8),
        Holding("p3", 2_000_000, "club-b", 2, None),
    ])
    assert result["market_value"] == 10_000_000 and result["holdings"] == 3
    assert result["player_concentration"]["hhi"] == 0.44
    assert result["team_concentration"]["hhi"] == 0.68
    assert result["team_concentration"]["top_share"] == 0.8
    assert result["position_concentration"]["hhi"] == 0.52
    assert result["availability"] == {
        "unlikely_play_threshold": 0.5,
        "low_probability_value_share": 0.6,
        "unknown_probability_value_share": 0.2,
        "known_value_weighted_play_probability": 0.35,
    }

    partial = assess([Holding("a", 6_000_000, "club-a", 1, 0.9),
                      Holding("b", 2_000_000, "club-b", 2, 0.9),
                      Holding("c", 2_000_000, None, None, 0.9)])
    assert partial["team_concentration"]["known_value_share"] == 0.8
    assert partial["team_concentration"]["unknown_value_share"] == 0.2
    assert partial["team_concentration"]["hhi"] == 0.625
    assert partial["position_concentration"]["unknown_value_share"] == 0.2

    empty = assess([])
    zero = assess([Holding("p", 0, None, None, None)])
    assert empty["status"] == zero["status"] == "unknown"
    assert zero["player_concentration"]["hhi"] is None
    assert assess([Holding("a", 1_000_000, "x", 1, 1)]) == assess([Holding("a", 1_000_000, "x", 1, 1)])

    for bad in (
        [Holding("a", -1, "x", 1, 1)],
        [Holding("a", 1, "x", 1, 1.1)],
        [Holding("a", 1, "x", 1, 1), Holding("a", 2, "y", 2, 1)],
        [Holding("a", 1, "", 1, 1)],
        [Holding("a", 1, "x", 0, 1)],
    ):
        try:
            assess(bad)
        except ValueError:
            continue
        raise AssertionError("invalid portfolio holding was accepted")

    print("W18.04 portfolio-risk checks passed")


if __name__ == "__main__":
    main()
