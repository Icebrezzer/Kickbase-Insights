"""W15.10: data quality per area; unknown is not zero, an outdated schedule blocks risky trades.

Run from backend/: python tests/check_w15_data_quality.py
"""

from __future__ import annotations

import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from check_trader_safety import NOW, A, ctx, p  # noqa: E402
from sqlmodel import Session  # noqa: E402

from api.routes import league_quality  # noqa: E402
from core import data_quality as dq  # noqa: E402
from core import risk  # noqa: E402
from db import create_db_engine, init_db  # noqa: E402
from db.models import League, LeagueSeason, UserLeague  # noqa: E402

PASSED = 0


def ok(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def areas(report: dict) -> dict[str, dict]:
    return {a["key"]: a for a in report["areas"]}


def main() -> None:
    ### The model: every area, unknown is missing (never fresh, never 0), stale and incomplete apart
    empty = dq.assess(NOW, {})
    ok({a["key"] for a in empty["areas"]} == {"squad", "budget", "market", "transfers", "forecasts", "deadline"}, "six areas")
    ok(all(a["status"] == dq.MISSING and a["age_minutes"] is None and a["at"] is None for a in empty["areas"]), "no timestamp: missing, no age")
    ok(empty["blocking"] == ["deadline"], "a missing schedule blocks")
    fresh = dq.assess(NOW, dict.fromkeys(("squad", "budget", "market", "transfers", "forecasts", "deadline"), NOW - timedelta(hours=1)))
    ok(all(a["status"] == dq.FRESH for a in fresh["areas"]) and fresh["blocking"] == [], "an hour old: fresh, nothing blocks")
    ok(areas(fresh)["deadline"]["age_minutes"] == 60, "age in minutes")
    old = dq.assess(NOW, {"deadline": NOW - timedelta(hours=13), "forecasts": NOW - timedelta(hours=30)})
    ok(areas(old)["deadline"]["status"] == dq.STALE and old["blocking"] == ["deadline"], "13 h without league sync: stale, blocks")
    ok(areas(old)["forecasts"]["status"] == dq.FRESH, "market values of yesterday are still current")
    partial = dq.assess(NOW, {"transfers": NOW}, {"transfers": False})
    ok(areas(partial)["transfers"]["status"] == dq.INCOMPLETE, "an incomplete transfer sync is not fresh")
    ok(not any(a["safety"] for a in partial["areas"] if a["key"] != "deadline"), "only the schedule is safety-relevant (the trader reads the rest live)")
    ok(dq.deadline_stale(NOW, None) and dq.deadline_stale(NOW, NOW - timedelta(hours=13)), "never synced or 13 h: stale")
    ok(not dq.deadline_stale(NOW, NOW - timedelta(hours=11)), "11 h: current")

    ### The risk engine: no profit bid and no credit with an outdated schedule; the rest as before
    x = p("x", 3, 30, value=5_000_000, price=5_000_000, bid_low=5_000_000, team_id="t9", expires_at=NOW + timedelta(hours=5))
    listings = {"x": x}
    profit = [A("bid", "profit", "x", 5_000_000)]
    ok(risk.validate(profit, ctx(listings=listings, deadline_stale=True)) == [risk.DATA_STALE], "profit bid: DATA_STALE")
    ok(risk.validate(profit, ctx(listings=listings)) != [risk.DATA_STALE], "current schedule: no DATA_STALE")
    credit = dict(listings=listings, budget=9_000_000, open_bids={"o": 5_000_000}, club_of={"o": "t1", "x": "t9"}, credit=1_000_000)
    lineup = [A("bid", "lineup", "x", 5_000_000)]
    ok(risk.validate(lineup, ctx(**credit)) == [None], "covered credit allows the lineup bid")
    ok(risk.validate(lineup, ctx(**credit, deadline_stale=True)) == [risk.OVER_BUDGET], "outdated schedule: no credit")
    ok(risk.validate(lineup, ctx(listings=listings, deadline_stale=True)) == [None], "a lineup bid from own money stays allowed")
    s = ctx().squad
    seller = next(c for c in s if not c.in_best)
    sale = [A("sell", "rescue", seller.player_id, seller.value)]
    ok(risk.validate(sale, ctx(deadline_stale=True)) == risk.validate(sale, ctx()), "sales (rescues) are not affected")
    ok(risk.validate(lineup, ctx(listings={"x": replace(x, expires_at=None)}, deadline_stale=True)) == [None], "lineup without end time unchanged")

    ### The view of one league: sources from the database, transfers incomplete after a partial sync
    engine = create_db_engine("sqlite://")
    init_db(engine)
    with Session(engine) as session:
        league = League(id="l", name="L", synced_at=NOW - timedelta(hours=2), market_values_updated_at=NOW - timedelta(hours=14))
        session.add_all([league, LeagueSeason(league_id="l", transfers_synced_at=NOW - timedelta(hours=6)),
                         UserLeague(user_id="u", league_id="l", budget=None, budget_updated_at=None)])
        session.commit()
        view = areas(league_quality(session, league, "u", NOW))
        ok(view["budget"]["status"] == dq.MISSING, "an unknown balance is missing, not 0")
        ok(view["transfers"]["status"] == dq.INCOMPLETE and view["transfers"]["complete"] is False, "last sync missed transfers: incomplete")
        ok(view["deadline"]["status"] == dq.FRESH and view["forecasts"]["status"] == dq.FRESH, "schedule and market values current")
        other = areas(league_quality(session, league, "someone", NOW))
        ok(other["budget"]["status"] == dq.MISSING, "another user's balance is never shown")
    print(f"W15 data quality checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
