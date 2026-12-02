"""W15.22: the multi-league cockpit keeps every user's leagues apart, marks inactive leagues and has no
shared live switch: the mode of each league comes from that league's own settings only."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from api.routes import AppState, get_session, get_state, get_viewer, router
from auth.accounts import Viewer
from core import cockpit
from core.config import Settings
from db import create_db_engine, init_db
from db.models import League, MarketBid, TradeLog, UserAutomation, UserLeague

FAILED = []


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def pure() -> None:
    check(cockpit.mode(True, True, True) == cockpit.LIVE, "server and league on, live: live")
    check(cockpit.mode(False, True, True) == cockpit.OFF, "server kill switch wins over the league")
    check(cockpit.mode(True, False, True) == cockpit.OFF and cockpit.mode(True, True, False) == cockpit.DRY, "league off / dry run")
    now = datetime(2026, 12, 2, 12, tzinfo=UTC)
    base = dict(now=now, league_id="1", name="L", inactive=False, server_on=True, trader=True, live=False, budget=1_000_000,
                own_bids=1, own_bid_sum=2_000_000, unsettled=0, data_blocking=[], data_stale=[], deadline=now + timedelta(hours=5))
    r = cockpit.row(**base)
    check(r["attention"] == ["Gebote übersteigen den Kontostand"] and r["deadline_soon"], f"bids over budget, deadline soon ({r['attention']})")
    r = cockpit.row(**{**base, "budget": None, "unsettled": 2, "data_blocking": ["deadline"]})
    check(len(r["attention"]) == 3 and "Kontostand unbekannt" in r["attention"], f"unknown budget is named, not 0 ({r['attention']})")
    r = cockpit.row(**{**base, "inactive": True, "budget": -5})
    check(r["inactive"] and r["attention"] == [], "inactive league: marked, asks for nothing")


def api() -> None:
    engine = create_db_engine("sqlite://")
    init_db(engine)
    with Session(engine) as s:
        s.add_all([
            League(id="10", name="Büro"), League(id="20", name="Familie"), League(id="30", name="Fremd"),
            UserLeague(user_id="1", league_id="10", budget=5_000_000),
            UserLeague(user_id="1", league_id="20", budget=None, inactive=True),
            UserLeague(user_id="2", league_id="10", budget=-1_000_000),
            UserLeague(user_id="2", league_id="30", budget=9),
            UserAutomation(user_id="1", league_id="10", trader=True, trader_live=True),
            UserAutomation(user_id="1", league_id="20", trader=True, trader_live=False),
            UserAutomation(user_id="2", league_id="10", trader=False, trader_live=True),
            MarketBid(user_id="2", league_id="10", player_id="p", price=7_000_000),
            MarketBid(user_id="1", league_id="10", player_id="q", price=1_000_000),
            TradeLog(user_id="1", league_id="20", player_id="x", kind="bid", purpose="profit", status="pending"),
            TradeLog(user_id="2", league_id="10", player_id="y", kind="bid", purpose="profit", status="unknown"),
        ])
        s.commit()
    app = FastAPI()
    app.include_router(router)

    def sessions():
        with Session(engine) as session:
            yield session

    state = AppState(settings=Settings(), engine=engine, accounts=None, sync=None, live=None, scheduler=None)
    app.dependency_overrides[get_session] = sessions
    app.dependency_overrides[get_state] = lambda: state
    app.dependency_overrides[get_viewer] = lambda: Viewer("1", "One", None, ("10", "20"), "s1")
    with TestClient(app) as client:
        rows = {r["league_id"]: r for r in client.get("/api/cockpit").json()}
        check(set(rows) == {"10", "20"}, f"only the viewer's leagues ({sorted(rows)})")
        office, family = rows["10"], rows["20"]
        check(office["mode"] == "live" and family["mode"] == "dry_run", "mode per league, no shared live switch")
        check(office["own_bids"] == 1 and office["own_bid_sum"] == 1_000_000, "only own bids of this league")
        check(office["unsettled"] == 0 and family["unsettled"] == 1, "unsettled actions per user and league")
        check(office["budget"] == 5_000_000 and family["budget"] is None, "budget per league, unknown stays unknown")
        check(family["inactive"] and family["attention"] == [], "inactive league marked")
        check(office["data_blocking"] == ["deadline"], f"no sync yet: the deadline blocks ({office['data_blocking']})")

        app.dependency_overrides[get_viewer] = lambda: Viewer("2", "Two", None, ("10", "30"), "s2")
        other = {r["league_id"]: r for r in client.get("/api/cockpit").json()}
        check(other["10"]["mode"] == "off" and other["10"]["own_bid_sum"] == 7_000_000 and other["10"]["budget"] == -1_000_000,
              "the same league seen by another user: their own values")
        check("Kontostand negativ" in other["10"]["attention"] and other["10"]["unsettled"] == 1, "their own attention")

        state.settings.automation.trader = False
        app.dependency_overrides[get_viewer] = lambda: Viewer("1", "One", None, ("10", "20"), "s1")
        check(all(r["mode"] == "off" for r in client.get("/api/cockpit").json()), "server kill switch: every league off")


def main() -> None:
    pure()
    api()
    print(f"\n{'All' if not FAILED else len(FAILED)} cockpit checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
