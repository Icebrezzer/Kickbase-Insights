"""Auction statistics (E07.01) and the chance models (E07.02).

    python tests/check_trader_auctions.py
"""

from __future__ import annotations

import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auctions, coach  # noqa: E402
from core import trader as t  # noqa: E402

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def main() -> None:
    rng = random.Random(3)
    rows = [auctions.Auction(NOW - timedelta(days=rng.randrange(0, 90), hours=rng.randrange(0, 24)), rng.choice((2_000_000, 8_000_000, 20_000_000)),
                             round(rng.uniform(0, 0.2), 3), rng.choice((1, 2, 3, 4))) for _ in range(120)]

    ### E07.01: statistics, with the sample size in every cell, thin ones marked
    s = auctions.stats(rows, NOW)
    ok(s["all"]["n"] == 120 and 0 <= s["all"]["median"] <= 0.2, "all auctions")
    ok(sum(c["n"] for c in s["price_class"].values()) == 120 and sum(c["n"] for c in s["weekday"].values()) == 120, "every auction in one cell")
    ok(s["recent_45_days"]["n"] + s["before"]["n"] == 120, "recent and before split")
    ok(set(s["daypart"]) <= {"nachts", "morgens", "mittags", "abends"}, "parts of the day")
    few = auctions.stats(rows[:3], NOW)
    ok(few["all"]["thin"] and few["all"]["n"] == 3, "fewer than 8: marked thin")
    ok(auctions.stats([], NOW)["all"]["median"] is None, "no auctions: nothing claimed")
    at_value = auctions.stats([auctions.Auction(NOW, 1_000_000, 0.0)] * 2 + [auctions.Auction(NOW, 1_000_000, 0.1)] * 2, NOW)
    ok(at_value["all"]["at_value"] == 0.5, "share won at the market value")

    ### E07.02: v1 is the chance of 2.0 exactly
    shares = [(a.value, a.markup) for a in rows]
    for value in (2_000_000, 8_000_000, 20_000_000):
        for markup in (0.0, 0.05, 0.1, 0.15, 0.3):
            bid = int(value * (1 + markup))
            ok(auctions.p_win_v1(rows, value, (bid - value) / value) == t.win_probability(bid, value, t.winning_markups(shares, value)), "v1 = 2.0")
    ok(auctions.p_win_v1(rows[:5], 1_000_000, 0.1) is None and auctions.p_win_v2(rows[:5], 1_000_000, 0.1, NOW) is None, "fewer than 8: no model")
    ### v2: recent auctions count more
    old_cheap = [auctions.Auction(NOW - timedelta(days=200), 5_000_000, 0.0) for _ in range(20)]
    new_dear = [auctions.Auction(NOW - timedelta(days=1), 5_000_000, 0.2) for _ in range(5)]
    v1 = auctions.p_win_v1(old_cheap + new_dear, 5_000_000, 0.1)
    v2 = auctions.p_win_v2(old_cheap + new_dear, 5_000_000, 0.1, NOW)
    ok(v1 == 0.8 and v2 < 0.2, f"v2 follows the recent market ({v1}, {v2:.3f})")
    ok(0.0 <= auctions.p_win_v2(rows, 8_000_000, 0.05, NOW) <= 1.0, "v2 is a probability")
    ### v2: a price class with few auctions leans on the league
    league = [auctions.Auction(NOW, 2_000_000, 0.0) for _ in range(30)]
    one_expensive = [auctions.Auction(NOW, 30_000_000, 0.3)]
    p = auctions.p_win_v2(league + one_expensive, 30_000_000, 0.1, NOW)
    ok(0.8 < p < 1.0, f"one auction of the class barely moves it ({p:.3f})")
    ok(coach.price_class(30_000_000) != coach.price_class(2_000_000), "different classes in this case")

    ### The time-split check: a market that got dearer is predicted better by v2
    drift = ([auctions.Auction(NOW - timedelta(days=100 - i), 5_000_000, 0.0 + (0.002 * i)) for i in range(100)])
    check = auctions.evaluate(drift)
    ok(check["n_train"] == 70 and check["n_test"] == 30 and check["v2_better"], f"a rising market: v2 better ({check})")
    stable = [auctions.Auction(NOW - timedelta(days=i), 5_000_000, rng.choice((0.0, 0.05, 0.1))) for i in range(100)]
    ok(auctions.evaluate(stable)["brier_v1"] is not None, "a stable market: both scored")
    ok(auctions.evaluate(rows[:10])["v2_better"] is False, "too few auctions: no verdict, v1 stays")
    ok(auctions.evaluate(list(reversed(drift))) == check, "order of the input does not matter")

    ### best_bid with another chance model; without one exactly as before
    target = t.Candidate("x", 3, 50, 50, 50, 1.0, True, 0, 100_000, 200_000, 5_000_000, price=5_000_000)
    markups = [a.markup for a in rows]
    ok(t.best_bid(target, 5_800_000, 6_000_000, markups) == t.best_bid(target, 5_800_000, 6_000_000, markups, None), "no model given: 2.0")
    sure = t.best_bid(target, 5_800_000, 6_000_000, [], lambda bid: 1.0)
    ok(sure is not None and sure[0] == 5_000_000 and sure[1] == 1.0, "a model that always wins: the lowest bid")

    print(f"All {passed} trader auction checks passed.")


if __name__ == "__main__":
    main()
