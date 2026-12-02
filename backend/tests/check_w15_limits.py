"""W15.06: personal analysis limits never lift the hard trading limits (S1).

Run from backend/: python tests/check_w15_limits.py
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from check_trader_safety import A, ctx, p  # noqa: E402

from api.routes import analysis_limits, trade_limits  # noqa: E402
from core import coach, risk  # noqa: E402

PASSED = 0


def ok(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def settings(squad=18):
    return SimpleNamespace(automation=SimpleNamespace(max_squad_size=squad))


def member(squad=None, club=None):
    return SimpleNamespace(analysis_squad_limit=squad, analysis_club_limit=club)


def main() -> None:
    ### Limits: own analysis values only make trading stricter
    ok(trade_limits(settings(), None) == (18, coach.MAX_PER_CLUB), "no personal values: the hard limits")
    ok(analysis_limits(settings(), member(25, 5)) == (25, 5), "the analysis keeps the personal values")
    ok(trade_limits(settings(), member(25, 5)) == (18, 3), "a personal 25/5 does not lift squad 18 and club 3")
    ok(trade_limits(settings(), member(15, 2)) == (15, 2), "stricter personal values apply to trading")
    ok(trade_limits(settings(20), member(None, None)) == (20, 3), "a changed server squad size applies")
    ok(trade_limits(settings(None), member(25, 5))[0] == 0, "an unknown hard squad limit allows no purchase")

    ### The risk engine with the trading limits: several bids that could all be won at once
    listings = {pid: p(pid, 3, 50, value=1_000_000, price=1_000_000, bid_low=1_000_000, team_id="t1") for pid in ("x", "y", "z")}
    bids = [A("bid", "lineup", pid, 1_000_000) for pid in listings]
    full = ctx(listings=listings, max_squad=19)  # 17 players in the squad
    ok(risk.validate(bids, full) == [None, None, risk.SQUAD_FULL], "17 + 2 bids fill 19; the third is refused (all could be won)")
    with_open = ctx(listings=listings, max_squad=19, open_bids={"o": 1_000_000}, club_of={"o": "t9", **{k: "t1" for k in listings}})
    ok(risk.validate(bids, with_open)[1] == risk.SQUAD_FULL, "an open bid (manual too) takes a squad slot")

    club = ctx(listings=listings, max_club=3, club_of={"o": "t1", **{k: "t1" for k in listings}}, open_bids={"o": 1_000_000}, max_squad=30)
    ok(risk.validate(bids, club) == [None, None, risk.CLUB_FULL], "club 3 with an open bid of the club: two more, not three")
    personal = ctx(listings=listings, max_club=trade_limits(settings(), member(30, 5))[1], club_of={k: "t1" for k in listings}, max_squad=30)
    ok(risk.validate(bids, personal) == [None, None, None], "three of one club within the hard limit")
    four = {**listings, "w": replace(listings["x"], player_id="w")}
    four_bids = [*bids, A("bid", "lineup", "w", 1_000_000)]
    personal = ctx(listings=four, max_club=trade_limits(settings(), member(30, 5))[1], club_of={k: "t1" for k in four}, max_squad=30)
    ok(risk.validate(four_bids, personal)[3] == risk.CLUB_FULL, "a personal club limit of 5 does not allow a fourth")

    unknown = ctx(listings=listings, club_of={"x": None, "y": "t1", "z": "t1"}, max_squad=30)
    ok(risk.validate(bids, unknown)[0] == risk.CLUB_UNKNOWN, "unknown club: refused instead of skipping the limit (S18)")
    print(f"W15 limit checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
