"""W15.20: the personal rating of a market player; missing data stays missing.

Run from backend/: python tests/check_w15_player_rating.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import player_rating as pr  # noqa: E402

PASSED = 0


def ok(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def main() -> None:
    full = pr.rate(expected=80.0, ahead=75.0, play_probability=0.9, samples=5, price=5_000_000, weakest_starter=60.0, club_full=False)
    ok(full["fit"] == 20.0 and full["points_per_million"] == 15.0 and full["uncertainty"] == pr.LOW and full["missing"] == [], f"complete data ({full})")
    ok("Startelf um +20.0 Punkte stärker." in full["notes"], "the fit in words")

    bare = pr.rate(expected=50.0, ahead=None, play_probability=None, samples=1, price=2_000_000, weakest_starter=None, club_full=True)
    ok(bare["fit"] is None and bare["play_probability"] is None and bare["ahead"] is None, "nothing made up")
    ok(bare["missing"] == ["Kader", "Einsatzquote", "Spielplan"] and bare["uncertainty"] == pr.HIGH, f"missing named, uncertainty high ({bare})")
    ok(bare["points_per_million"] == 25.0, "points per million from the next match when the schedule is missing")
    ok(bare["notes"][0].startswith("Vereinslimit erreicht"), "club limit noted")

    worse = pr.rate(expected=40.0, ahead=41.0, play_probability=0.8, samples=4, price=0, weakest_starter=55.0, club_full=False)
    ok(worse["fit"] == -15.0 and "Keine Verbesserung der Startelf." in worse["notes"], "no improvement said")
    ok(worse["points_per_million"] is None, "no price: no ratio (no division by zero)")
    ok(worse["uncertainty"] == pr.MEDIUM, "four of five matches: medium")
    ok(pr.rate(expected=None, ahead=None, play_probability=0.5, samples=5, price=1, weakest_starter=1.0, club_full=False)["fit"] is None, "no expectation: no fit")
    print(f"W15 player rating checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
