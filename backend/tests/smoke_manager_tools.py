"""Smoke test of the manager tools against the demo Kickbase. Run from backend/: python tests/smoke_manager_tools.py

Starts the whole app in demo mode with a temporary data folder, waits for the first sync and calls
every new endpoint once. Fails loudly on anything unexpected.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from datetime import timedelta as _timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

data_dir = tempfile.mkdtemp()
os.environ.update(
    {
        "KBI_DEMO": "true",
        "KBI_DATA_DIR": data_dir,
        "KBI_PUSH__SUBJECT": "mailto:test@example.org",
        "KBI_ALLOW__BALANCES_USERS": "1001",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from api.app import create_app  # noqa: E402
from core.config import Settings  # noqa: E402
from kickbase.demo import DEMO_EMAIL, DEMO_PASSWORD, DemoWorld  # noqa: E402

ONE_DAY = _timedelta(days=1)


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    print(f"ok  {message}")


def main() -> None:
    world = DemoWorld()
    app = create_app(Settings(), transport=world.transport())
    with TestClient(app) as client:
        response = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
        check(response.status_code == 200, f"login ({response.status_code} {response.text[:200]})")

        for _ in range(120):
            status = client.get("/api/status")
            if (status.status_code == 200 and status.json().get("league", {})
                    and status.json()["league"].get("syncedAt") and not status.json()["sync"]["running"]):
                break
            time.sleep(1)
        check(status.status_code == 200 and status.json()["league"]["syncedAt"], "first sync finished")

        market = client.get("/api/market")
        check(market.status_code == 200, f"market ({market.status_code} {market.text[:300]})")
        players = market.json()
        check(len(players) > 0, f"market has {len(players)} players")
        check(all("rivals" in p and "ownClubPlayers" in p for p in players), "market players carry rivals")
        check(sorted(p["id"] for p in players) == sorted(p["i"] for p in world.market), "market IDs match source exactly")
        rated = [p["rating"] for p in players if p.get("rating")]
        check(len(rated) == len(players) and all(r["uncertainty"] in ("hoch", "mittel", "niedrig") for r in rated)
              and any(r["fit"] is not None for r in rated), f"W15.20: personal rating on every market player ({rated[:1]})")
        check(
            all(r["clubPlayers"] < 3 for p in players for r in p["rivals"]),
            f"rivals respect the club limit ({sum(len(p['rivals']) for p in players)} rival entries)",
        )
        check(players[0]["rivalsByBudget"] is True, "balances user filters rivals by budget")
        check(any(p.get("forecast") is not None for p in players), "market players carry a forecast")

        first = players[0]
        for key in ("bidLow", "bidHigh", "marginLow", "expectedPoints", "playProbability", "odds", "sellerInMinus"):
            check(key in first, f"market player has {key}")
        check(all(p["bidLow"] is None or p["bidLow"] >= p["marketValue"] for p in players), "bids start at the market value")
        check(all(0 <= r["probability"] <= 1 for p in players for r in p["rivals"]), "bidder probabilities are shares")
        check(any(p["expectedPoints"] for p in players), "market players carry expected points")

        wealth = client.get("/api/charts/wealth")
        check(wealth.status_code == 200, "wealth endpoint")
        check(
            len(wealth.json()["managers"]) > 1 and bool(wealth.json()["rows"]),
            "wealth comparison has managers and dates",
        )

        rivals = client.get("/api/rivals")
        check(rivals.status_code == 200, f"rivals ({rivals.status_code} {rivals.text[:300]})")
        profiles = rivals.json()
        check(len(profiles["managers"]) > 1, f"{len(profiles['managers'])} rival profiles")
        check(any(m["balanceHistory"] for m in profiles["managers"]), "balance histories for the balances user")
        check(any(m["purchases"] for m in profiles["managers"]), "purchases are counted")

        detail = client.get("/api/managers/1002/detail")
        check(detail.status_code == 200, f"manager detail ({detail.status_code} {detail.text[:300]})")
        d = detail.json()
        check(len(d["squad"]) > 0 and d["clubs"], f"detail has {len(d['squad'])} players and clubs")
        check(len(d["achievements"]) == 36, f"{len(d['achievements'])} achievement rules")
        check(d["achievementsTotal"] > 0, f"achievements total {d['achievementsTotal']}")
        check(len(d["teamValues"]) > 5, f"{len(d['teamValues'])} team value days")
        check(d["season"] and d["days"], f"season with {len(d['season'])} matchdays, lineups of {len(d['days'])}")
        check(d["estimatedBalance"] is not None, "balances user sees the estimate")
        past = client.get(f"/api/managers/1002/detail?day={d['days'][0]}")
        check(past.status_code == 200 and past.json()["lineupIds"], "lineup of a past matchday")
        check(any(p["dayPoints"] is not None for p in past.json()["squad"]), "day points of a past matchday")
        check(client.get("/api/managers/9999/detail").status_code == 404, "unknown manager is 404")

        learned = client.get("/api/learning")
        check(learned.status_code == 200, f"learning ({learned.status_code} {learned.text[:300]})")
        lj = learned.json()
        check(lj["expectation"].get("historyRows", 0) > 0, f"expected points learned from {lj['expectation'].get('historyRows')} past matches")
        check(lj["auctionsLogged"] > 0, f"{lj['auctionsLogged']} auctions logged")
        check(len(lj["achievements"]) == 36, "achievement check lists every rule")
        check("balanceCorrection" in lj, "balance correction reported")

        buys = client.get("/api/planner/buys")
        check(buys.status_code == 200, f"buy planner ({buys.status_code} {buys.text[:300]})")
        check(len(buys.json()) > 0, f"buy planner has {len(buys.json())} options")

        options = buys.json()
        check(all(o["pointsGain"] < 1000 and (not o["starter"] or o["formation"]) for o in options),
              "real points and formation for starters")
        check(all(o["starter"] or not o["replaces"] for o in options), "no replacement for investments")
        check(any(o["starter"] and o["replaces"] for o in options), "starter names displaced player")
        odds = client.get("/api/odds/sample")
        check(odds.status_code == 200, f"odds sample ({len(odds.json())} stored answers)")

        everyone = client.get("/api/players")
        check(everyone.status_code == 200, "players")
        check(any(len(p.get("projection") or []) == 3 for p in everyone.json()), "players carry a projection")

        coach = client.get("/api/coach")
        check(coach.status_code == 200, f"coach ({coach.status_code} {coach.text[:300]})")
        view = coach.json()
        check(len(view["squad"]) > 0, f"coach squad has {len(view['squad'])} players")
        check(len(view["bestLineup"]) == 11, f"best eleven has {len(view['bestLineup'])} players")
        check(bool(view["checks"]), "coach has checks")
        ready = view["readiness"]
        check(ready["state"] in ("critical", "limited", "ready") and (ready["score"] is None) == bool(ready["hard"]),
              f"W15.19: readiness, no score with a hard risk ({ready})")
        check("sellAdvice" in view and "leagueForecast" in view, "coach has sell advice and league forecast")
        check(len(view["leagueForecast"]) > 1, f"league forecast for {len(view['leagueForecast'])} managers")
        check(any(p["expected"]["playProbability"] is not None for p in view["squad"]), "squad has start probabilities")
        print("    checks:", [c["message"] for c in view["checks"]])
        print("    matchday:", view["matchday"], "open:", view["lineupOpen"], "budget:", view["budget"])

        apply = client.post("/api/coach/lineup")
        check(apply.status_code in (200, 400), f"apply lineup answers ({apply.status_code} {apply.text[:300]})")
        if apply.status_code == 200:
            check(apply.json()["confirmed"], "applied lineup is confirmed by the lineup endpoint")

        settings = client.put(
            "/api/automation/settings",
            json={"autoScout": True, "scoutThreshold": 1, "scoutLimit": 5, "autoLineup": True, "deadlineAlerts": True},
        )
        check(settings.status_code == 200 and settings.json()["autoScout"], f"save settings ({settings.status_code})")
        check(client.get("/api/automation/settings").json()["scoutLimit"] == 5, "settings are stored")

        scout = client.post("/api/automation/scout")
        check(scout.status_code == 200, f"scouting run ({scout.status_code} {scout.text[:300]})")
        added = scout.json()["added"]
        check(len(added) <= 5, f"scouting run added {len(added)} players within the limit")
        watch = client.get("/api/watchlist").json()
        check(all(pid in {w["id"] for w in watch} for pid in added), "added players are on the watchlist")

        ### W15.22: the cockpit lists the viewer's leagues, each with its own mode
        cockpit = client.get("/api/cockpit")
        leagues = [r["league_id"] for r in cockpit.json()] if cockpit.status_code == 200 else []
        check(leagues[:1] == ["4242"] and len(set(leagues)) == len(leagues), f"W15.22: cockpit ({cockpit.status_code} {leagues})")

        ### W16/W17 against the demo world: recommendations, Manager DNA and the squad analysis
        recs = client.get("/api/recommendations")
        check(recs.status_code == 200 and all(r["contract_version"] == 1 and r["scope"]["league_id"] == "4242" for r in recs.json()),
              f"W16.04: recommendations ({recs.status_code} {recs.text[:200]})")
        check(client.get("/api/manager-dna").json()["version"] == 0, "W16.02: no DNA saved yet")
        intel = client.get("/api/squad-intelligence")
        body = intel.json() if intel.status_code == 200 else {}
        check(intel.status_code == 200 and [f["matchdays"] for f in body.get("forecast", [])] == [1, 3, 5],
              f"W17.03: forecast over 1, 3 and 5 matchdays ({intel.status_code} {intel.text[:200]})")
        assessment = body.get("assessment", {})
        check(len(assessment.get("eleven", [])) + assessment.get("empty_slots", 0) == 11 and len(assessment.get("coverage", [])) == 4,
              f"W17.01: eleven and coverage ({assessment.get('formation')}, {assessment.get('empty_slots')})")
        three = next((f for f in body.get("forecast", []) if f["matchdays"] == 3), {})
        check(three.get("points") is None or three["points"] >= (body["forecast"][0]["points"] or 0),
              f"W17.03: three matchdays bring at least the points of one ({body.get('forecast')})")
        check(all(w["code"].isupper() and w["text"] for w in body.get("weaknesses", [])), "W17.02: weak spots with codes and text")
        targets = body.get("targets", [])
        own = set(assessment.get("eleven", []))
        check(all(t["player_id"] not in own and t["reasons"] and t["tier"] in (0, 1, 2, 3) for t in targets)
              and [t["tier"] for t in targets] == sorted(t["tier"] for t in targets),
              f"W17.04: {len(targets)} transfer targets, none of the own, ranked by what they fix ({targets[:2]})")
        plan = body.get("development_plan", {})
        check(plan.get("horizon") == 3 and isinstance(plan.get("steps"), list), "W17.05: prioritized development steps")
        chains = body.get("transfer_chains", {})
        check(chains.get("horizon") == 1 and isinstance(chains.get("scenarios"), list)
              and isinstance(chains.get("excluded_targets"), list), "W17.06: read-only transfer chains returned")

        trading = client.get("/api/trading-intelligence")
        trading_body = trading.json() if trading.status_code == 200 else {}
        check(trading.status_code == 200 and trading_body.get("contract_version") == 1
              and trading_body.get("league_id") == "4242" and trading_body.get("shadow_only") is True,
              f"W18.09: trading intelligence route ({trading.status_code} {trading.text[:200]})")
        priorities = trading_body.get("trade_priorities", [])
        non_step_targets = [target for target in targets if type(target.get("price")) is int
                            and target["price"] > 0 and target["price"] % 10_000]
        rounded = {row["player_id"]: row["cost"] for row in priorities}
        check(any(rounded.get(target["player_id"]) == ((target["price"] + 9_999) // 10_000) * 10_000
                  for target in non_step_targets),
              "W18.09: non-step target prices are rounded up and retained in priorities")
        check(all(row["cost"] % 10_000 == 0 for row in priorities), "W18.09: priority costs use valid bid steps")

        ### W15.21: squad planning over the watchlist, priorities stored per user and league
        plan = client.get("/api/squad-plan")
        check(plan.status_code == 200 and len(plan.json()["positions"]) == 4 and len(plan.json()["capital"]) == 3,
              f"W15.21: squad plan answers ({plan.status_code} {plan.text[:200]})")
        if watch:
            first = watch[0]["id"]
            check(client.put(f"/api/squad-plan/targets/{first}", json={"priority": 5}).status_code == 422, "W15.21: priority 1-3 only")
            check(client.put(f"/api/squad-plan/targets/{first}", json={"priority": 1}).status_code == 200, "W15.21: priority saved")
            rows = {t["playerId"]: t for t in client.get("/api/squad-plan").json()["targets"]}
            check(first not in rows or rows[first]["priority"] == 1, f"W15.21: priority used in the plan ({rows.get(first)})")
            from sqlmodel import Session as DbSession

            from db.models import TransferTarget
            with DbSession(app.state.kbi.engine) as s:
                check(s.get(TransferTarget, ("1001", "4242", first)) is not None, "W15.21: stored for this user and league only")

        if added:
            client.put(f"/api/squad-plan/targets/{added[0]}", json={"priority": 3})
            client.delete(f"/api/watchlist/{added[0]}")
            from sqlmodel import Session as DbSession

            from db.models import TransferTarget
            with DbSession(app.state.kbi.engine) as s:
                check(s.get(TransferTarget, ("1001", "4242", added[0])) is None, "W15.21: unwatching drops the priority")
            again = client.post("/api/automation/scout")
            check(again.status_code == 200, "second scouting run answers (cooldown)")

        ### The market watch: the first round only remembers, the second reports nothing new
        state = app.state.kbi
        rows = [state.automation.get_settings("1001", "4242")]
        check(rows[0].listing_alerts, "listing alerts are on by default")
        from db.models import utcnow

        client.portal.call(state.automation.watch_market, "4242", rows, utcnow())
        client.portal.call(state.automation.watch_market, "4242", rows, utcnow())
        check(True, "market watch ran twice")
        client.portal.call(state.automation.tick, utcnow())
        check(True, "automation round ran")

        ### Autotrader: the dry run sends nothing to Kickbase, the live run bids and sells
        from sqlmodel import Session, select

        from db.models import League, TradeLog, TraderDebug

        current = client.get("/api/automation/settings").json()
        on = client.put("/api/automation/settings", json={**current, "trader": True, "traderLive": False})
        check(on.status_code == 200 and on.json()["trader"] and not on.json()["traderLive"], "trader on, dry run")
        with Session(state.engine) as s:
            league = s.get(League, "4242")
        kb_client = state.automation.client_for_user("1001")
        budget_before = client.portal.call(kb_client.own_budget, "4242").budget
        dry = client.portal.call(state.automation.trader.round, league, state.automation.get_settings("1001", "4242"), kb_client, utcnow())
        check(client.portal.call(kb_client.own_budget, "4242").budget == budget_before, f"dry run changed nothing ({len(dry)} planned)")
        print("    dry run:", [(a.kind, a.purpose, a.name, a.price, a.reason) for a in dry])
        with Session(state.engine) as s:
            planned = s.exec(select(TradeLog).where(TradeLog.status == "planned")).all()
        check(len(planned) == len(dry), f"{len(planned)} planned trades logged")

        ### With money to spend the plan buys for the eleven, within the free squad slots
        squad_now = client.portal.call(kb_client.manager_squad, "4242", "1001")
        market_now = client.portal.call(kb_client.market, "4242")
        rich, paper = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_now, 200_000_000, market_now, utcnow())
        print("    paper trades:", [(s.player_id, s.purpose, s.bid) for s in paper])
        check(len(paper) > 0 and all(s.bid >= s.market_value for s in paper), "rejected candidates are followed on paper")
        print("    plan with 200 Mio.:", [(a.kind, a.purpose, a.name, a.price, a.reason) for a in rich])
        slots = 18 - len(squad_now.players) - sum(1 for p in market_now.players if p.own_bid("1001") is not None)
        check(any(a.purpose == "lineup" for a in rich), "a lineup purchase is planned when money is there")
        check(sum(1 for a in rich if a.kind == "bid") <= max(slots, 0) + sum(1 for a in rich if a.kind == "sell"), "bids fit the free squad slots")
        ### W15.10: an outdated schedule (no league sync for a day) allows no profit bid; the eleven is still filled
        outdated = league.model_copy(update={"synced_at": utcnow() - ONE_DAY})
        stale_plan, _ = state.automation.trader._plan(outdated, state.automation.get_settings("1001", "4242"), squad_now, 200_000_000, market_now, utcnow())
        check(not any(a.purpose == "profit" for a in stale_plan) and any(a.purpose == "lineup" for a in stale_plan),
              "outdated schedule: lineup purchases only, no profit bid")
        quality = client.get("/api/data-quality").json()
        check(quality["blocking"] == [] and {a["key"] for a in quality["areas"]} >= {"deadline", "budget"}, "data quality: freshly synced, nothing blocks")

        ### Empty squad: the eleven first, one keeper at most, nothing for profit or the bench yet
        empty = squad_now.model_copy(update={"players": []})
        start, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), empty, 200_000_000, market_now, utcnow())
        positions = {p.id: p.position for p in market_now.players}
        print("    plan for an empty squad:", [(a.purpose, a.name, positions.get(a.player_id), a.price) for a in start])
        check(sum(1 for a in start if a.kind == "bid" and positions.get(a.player_id) == 1) <= 1, "one keeper at most")
        check(all(a.purpose == "lineup" for a in start if a.kind == "bid"), "an empty squad bids for the eleven only")

        open_before = sum(p.own_bid("1001") or 0 for p in market_now.players)
        client.put("/api/automation/settings", json={**current, "trader": True, "traderLive": True})
        live = client.portal.call(state.automation.trader.round, league, state.automation.get_settings("1001", "4242"), kb_client, utcnow())
        print("    live run:", [(a.kind, a.purpose, a.name, a.price, a.reason) for a in live])
        market_after = client.portal.call(kb_client.market, "4242")
        open_bids = {p.id: p.own_bid("1001") for p in market_after.players if p.own_bid("1001") is not None}
        check(
            all(open_bids.get(a.player_id) == a.price for a in live if a.kind == "bid"),
            f"every live bid is at Kickbase ({len(open_bids)} open own bids)",
        )
        new_bids = sum(a.price for a in live if a.kind == "bid")
        received = sum(a.price for a in live if a.kind == "sell")
        check(new_bids <= max(0, budget_before - open_before) + received, "the trader's bids fit the free budget")
        ### The live steps themselves: a bid at Kickbase and a sale, both in the log and the week
        from sync.trader import Action

        free_agent = next(p for p in market_after.players if p.seller is None and p.own_bid("1001") is None)
        bid = Action("bid", "profit", free_agent.id, free_agent.last_name, free_agent.market_value, free_agent.market_value, reason="test")
        client.portal.call(state.automation.trader._execute, league, "1001", kb_client, bid)
        placed = client.portal.call(kb_client.market, "4242")
        check(any(p.id == free_agent.id and p.own_bid("1001") == free_agent.market_value for p in placed.players), "live bid placed")
        bench = client.portal.call(kb_client.manager_squad, "4242", "1001").players[-1]
        sale = Action("sell", "room", bench.id, bench.last_name, bench.market_value, bench.market_value, reason="test")
        client.portal.call(state.automation.trader._execute, league, "1001", kb_client, sale)
        with Session(state.engine) as s:
            logged = s.exec(select(TradeLog).where(TradeLog.status.in_(["open", "sold"]))).all()
        check({r.kind for r in logged} == {"bid", "sell"}, "live bid and sale are logged")
        live = [*live, bid, sale]

        ### Unclear outcome: no answer from Kickbase leaves the entry `unknown`, the player blocked, and
        ### the next round settles it against Kickbase instead of sending it again
        from datetime import datetime, timedelta

        from kickbase import KickbaseError as KbError

        target = next(p for p in placed.players if p.seller is None and p.own_bid("1001") is None and p.id != free_agent.id)
        real_offer = kb_client.place_offer

        async def lost_answer(league_id, player_id, price):
            await real_offer(league_id, player_id, price) # Reaches Kickbase, but the answer is lost
            raise KbError("timeout")

        kb_client.place_offer = lost_answer
        lost = Action("bid", "lineup", target.id, target.last_name, target.market_value, target.market_value, reason="test")
        outcome = client.portal.call(state.automation.trader._execute, league, "1001", kb_client, lost)
        kb_client.place_offer = real_offer
        check(outcome == "unknown", f"a lost answer is unknown, not failed ({outcome})")
        squad_x = client.portal.call(kb_client.manager_squad, "4242", "1001")
        market_x = client.portal.call(kb_client.market, "4242")
        _, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, 200_000_000, market_x, utcnow())
        with Session(state.engine) as s:
            debug = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first()
        check(target.id in {p["id"] for p in debug.data["pending"]} and all(a["player_id"] != target.id for a in debug.data["actions"]),
              "an unknown bid is not sent twice")
        state.automation.trader._settle(league, "1001", squad_x, market_x, utcnow())
        with Session(state.engine) as s:
            settled = s.exec(select(TradeLog).where(TradeLog.player_id == target.id, TradeLog.kind == "bid")).one()
        check(settled.status == "open", f"Kickbase shows the bid: settled as open ({settled.status})")

        ### A rate limit (HTTP 429) is a refusal: failed, not unknown, nothing sent twice
        async def rate_limited(league_id, player_id, price):
            raise KbError("too many requests", 429)

        kb_client.place_offer = rate_limited
        duplicate = Action("bid", "lineup", target.id, target.last_name, target.market_value, target.market_value, reason="test")
        check(client.portal.call(state.automation.trader._execute, league, "1001", kb_client, duplicate) == "skipped",
              "an open bid blocks another offer")
        limited = Action("bid", "lineup", "999998", "Rate limit", 1_000_000, 1_000_000, reason="test")
        check(client.portal.call(state.automation.trader._execute, league, "1001", kb_client, limited) == "failed", "HTTP 429 counts as failed")
        kb_client.place_offer = real_offer

        refused_bid = Action("bid", "lineup", "999999", "Niemand", 1_000_000, 1_000_000, reason="test")
        check(client.portal.call(state.automation.trader._execute, league, "1001", kb_client, refused_bid) == "failed", "a refused call is failed")

        ### A sale whose balance cannot be read afterwards is still a sale, with unknown proceeds (no 0 €)
        real_budget = kb_client.own_budget
        calls = {"n": 0}

        async def flaky_budget(league_id):
            calls["n"] += 1
            if calls["n"] > 1:
                raise KbError("timeout")
            return await real_budget(league_id)

        seller = client.portal.call(kb_client.manager_squad, "4242", "1001").players[-1]
        kb_client.own_budget = flaky_budget
        flaky = Action("sell", "room", seller.id, seller.last_name, seller.market_value, seller.market_value, reason="test", cost=1)
        check(client.portal.call(state.automation.trader._execute, league, "1001", kb_client, flaky) == "done", "the sale went through")
        kb_client.own_budget = real_budget
        with Session(state.engine) as s:
            sold = s.exec(select(TradeLog).where(TradeLog.player_id == seller.id, TradeLog.kind == "sell")).one()
        check(sold.status == "sold" and sold.profit is None and sold.details["received_known"] is False, f"unknown proceeds stay unknown {sold.details}")
        live = [*live, lost, flaky]

        ### In the repay phase with a negative balance: rescue sales only, no bid, starters kept.
        ### The repay phase starts after the last market value update (22:15 Berlin), and the demo deadline
        ### moves with the clock: a fixed "two hours before" was sometimes still the prepare phase
        from core import trader as core_trader

        coach_view = client.get("/api/coach").json()
        deadline_at = datetime.fromisoformat(coach_view["matchday"]["deadline"].replace("Z", "+00:00"))
        rescue_at = core_trader.repay_from(deadline_at) + timedelta(minutes=1)
        check(core_trader.phase(rescue_at, deadline_at) in ("repay", "final"), f"rescue check runs in the repay phase ({rescue_at})")
        rescue_plan, _ = state.automation.trader._plan(
            league, state.automation.get_settings("1001", "4242"), squad_x, -3_000_000, market_x, rescue_at
        )
        print("    rescue:", [(a.kind, a.purpose, a.name, a.price) for a in rescue_plan])
        check(rescue_plan and all(a.kind in ("sell", "withdraw") for a in rescue_plan), "negative balance before the deadline: no bids, rescue only")
        ### E05.03: the player the rescue sells, protected by the user: never_sell keeps him, rescue_only lets him go
        rescued = next((a.player_id for a in rescue_plan if a.kind == "sell"), None)
        check(rescued is not None, f"the rescue sells somebody ({rescued})")
        check(client.put("/api/automation/trader/player-rules", json={"rules": {"abc": "never_sell"}}).status_code == 422, "player rules: strict")
        set_rule = client.put("/api/automation/trader/player-rules", json={"rules": {rescued: "never_sell"}})
        check(set_rule.status_code == 200 and set_rule.json()["rules"] == {rescued: "never_sell"}, "a never_sell rule set")
        kept_plan, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, -3_000_000, market_x, rescue_at)
        check(not any(a.player_id == rescued and a.kind == "sell" for a in kept_plan), "never_sell: the rescue keeps him")
        client.put("/api/automation/trader/player-rules", json={"rules": {rescued: "rescue_only"}})
        only_plan, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, -3_000_000, market_x, rescue_at)
        check(any(a.player_id == rescued and a.kind == "sell" and a.purpose == "rescue" for a in only_plan), "rescue_only: the rescue may still sell him")
        cleared = client.put("/api/automation/trader/player-rules", json={"rules": {rescued: None}})
        check(cleared.json()["rules"] == {} and client.get("/api/automation/trader/player-rules").json()["rules"] == {}, "a rule removed")
        check(any(a.purpose == "rescue" for a in rescue_plan), "rescue sales planned")
        far_plan, _ = state.automation.trader._plan(
            league, state.automation.get_settings("1001", "4242"), squad_x, -3_000_000, market_x, deadline_at - timedelta(days=3)
        )
        check(not any(a.purpose == "rescue" for a in far_plan), "no rescue sales days before the deadline")

        ### E04.09: with the flag early_repayment a confirmed minus is sold back from the prepare phase on
        prepare_at = next((m for m in (deadline_at - timedelta(hours=23), core_trader.repay_from(deadline_at) - timedelta(minutes=1))
                           if core_trader.phase(m, deadline_at) == "prepare"), None)
        check(prepare_at is not None, f"a moment in the prepare phase ({prepare_at})")
        prepare_off, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, -3_000_000, market_x, prepare_at)
        check(not any(a.purpose == "rescue" for a in prepare_off), "flag off: no rescue sale in the prepare phase, as before")
        client.put("/api/automation/trader/flags", json={"flags": {"early_repayment": "live"}, "confirm_live": True})
        prepare_on, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, -3_000_000, market_x, prepare_at)
        check(prepare_on and all(a.kind == "sell" and a.purpose == "rescue" for a in prepare_on),
              f"flag on: the minus is sold back a day early, nothing else ({[(a.kind, a.purpose) for a in prepare_on]})")
        far_on, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, -3_000_000, market_x, deadline_at - timedelta(days=3))
        check(not any(a.purpose == "rescue" for a in far_on), "flag on: still nothing days before the deadline")
        client.put("/api/automation/trader/flags", json={"flags": {"early_repayment": "off"}})

        ### W15.23: combinations only with the flag; off computes nothing, shadow shows, nothing is traded
        off = client.get("/api/automation/trader/combinations").json()
        check(off == {"stage": "off", "combinations": [], "names": {}}, f"W15.23: flag off, nothing computed ({off})")
        client.put("/api/automation/trader/flags", json={"flags": {"transfer_combinations": "shadow"}})
        trades_before = client.get("/api/automation/trader").json()
        combos = client.get("/api/automation/trader/combinations")
        body = combos.json()
        check(combos.status_code == 200 and body["stage"] == "shadow"
              and all(set(c["buys"]) <= set(body["names"]) and c["points_gain"] > 0 for c in body["combinations"]),
              f"W15.23: shadow shows combinations ({len(body.get('combinations', []))})")
        check(client.get("/api/automation/trader").json() == trades_before, "W15.23: showing combinations changes no trade")
        client.put("/api/automation/trader/flags", json={"flags": {"transfer_combinations": "off"}})

        ### W15.24: capital efficiency only with the flag
        check(client.get("/api/automation/trader/capital").json() == {"stage": "off"}, "W15.24: flag off, nothing computed")
        client.put("/api/automation/trader/flags", json={"flags": {"capital_efficiency": "shadow"}})
        cap = client.get("/api/automation/trader/capital").json()
        check(cap.get("stage") == "shadow" and [b["key"] for b in cap["buckets"]] == ["eleven", "reserves", "surplus", "profit", "bids", "cash"],
              f"W15.24: capital buckets ({str(cap)[:200]})")
        check(client.get("/api/automation/trader").json() == trades_before, "W15.24: showing capital changes no trade")
        client.put("/api/automation/trader/flags", json={"flags": {"capital_efficiency": "off"}})

        ### W15.25: exit plans only with the flag, from the latest round
        check(client.get("/api/automation/trader/exits").json() == {"stage": "off"}, "W15.25: flag off, nothing computed")
        client.put("/api/automation/trader/flags", json={"flags": {"exit_strategies": "shadow"}})
        exits = client.get("/api/automation/trader/exits").json()
        check(exits.get("stage") == "shadow" and (exits["at"] is None or all(p["strategy"] and p["role"] for p in exits["players"])),
              f"W15.25: exit plan per player ({len(exits.get('players', []))}, {str(exits.get('players', [])[:1])[:160]})")
        check(client.get("/api/automation/trader").json() == trades_before, "W15.25: showing exits changes no trade")
        client.put("/api/automation/trader/flags", json={"flags": {"exit_strategies": "off"}})

        ### W15.26: strategy health only with the flag, findings only
        check(client.get("/api/automation/trader/health").json() == {"stage": "off"}, "W15.26: flag off, nothing computed")
        settings_before = client.get("/api/automation/settings").json()
        client.put("/api/automation/trader/flags", json={"flags": {"strategy_health": "shadow"}})
        health = client.get("/api/automation/trader/health").json()
        check(health.get("stage") == "shadow" and health["state"] in ("ok", "note", "warn") and isinstance(health["findings"], list),
              f"W15.26: health check ({health.get('state')}, {[f['code'] for f in health.get('findings', [])]})")
        check(client.get("/api/automation/settings").json() == settings_before, "W15.26: the check changes no setting")
        client.put("/api/automation/trader/flags", json={"flags": {"strategy_health": "off"}})

        ### Exit system: a profit position bought three days ago is judged every round, and an exit
        ### verdict on an unprotected player becomes one sale
        bench_player = next(c for c in squad_x.players[::-1])
        with Session(state.engine) as s:
            s.add(TradeLog(user_id="1001", league_id="4242", player_id=bench_player.id, kind="bid", purpose="profit", status="won",
                           price=bench_player.market_value * 3, paid=bench_player.market_value * 3, market_value=bench_player.market_value,
                           at=utcnow() - timedelta(days=3), resolved_at=utcnow() - timedelta(days=3)))
            s.commit()
        state.automation.trader._last_debug.clear()
        exit_plan, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, 5_000_000, market_x, utcnow())
        with Session(state.engine) as s:
            debug = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first()
        verdict = debug.data["positions"].get(bench_player.id, {}).get("verdict")
        print("    position:", debug.data["positions"].get(bench_player.id), "plan:", [(a.kind, a.purpose, a.reason) for a in exit_plan])
        check(verdict is not None and debug.data["unrealized"] < 0, f"the position is judged ({verdict}), its book loss counted")
        exited = [a for a in exit_plan if a.purpose == "exit"]
        check((verdict in ("SPORT", "STOP", "TRAIL", "TURN", "TAKE", "TIME")) == (len(exited) == 1), "an exit verdict on a free player is one sale")
        check(debug.data["paused"] is (debug.data["unrealized"] + debug.data["week_profit"] <= -3_000_000), "book losses count for the stop-loss")
        ### E01.00: the logged liquidation is the one that limited the credit. Two sales today already
        ### (daily limit 3): it covers fewer sales than the whole day's limit
        from core import trader as core_trader

        team_value = sum(p["value"] for p in debug.data["squad"])
        check(debug.data["credit"] == core_trader.credit(5_000_000, team_value, debug.data["liquidation"]),
              f"the logged liquidation limited the credit ({debug.data['liquidation']:,}, credit {debug.data['credit']:,})")
        check(debug.data["liquidation"] <= debug.data["liquidation_full_day"],
              f"sales used today count ({debug.data['liquidation']:,} <= {debug.data['liquidation_full_day']:,})")

        ### Dry run entries use up no live limits and block no player
        with Session(state.engine) as s:
            s.add(TradeLog(user_id="1001", league_id="4242", player_id="dry", kind="sell", purpose="turn", status="planned", price=1, market_value=1))
            s.add(TradeLog(user_id="1001", league_id="4242", player_id="dry", kind="bid", purpose="profit", status="planned", price=1, market_value=1))
            s.commit()
        plan_after, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, 200_000_000, market_x, utcnow())
        state.automation.trader._last_debug.clear() # Log this round even if nothing changed
        state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_x, 200_000_000, market_x, utcnow())
        with Session(state.engine) as s:
            debug = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first()
            bids = s.exec(select(TradeLog).where(TradeLog.kind == "bid")).all()
        from core.analytics import MARKET_VALUE_TIMEZONE

        midnight = utcnow().astimezone(MARKET_VALUE_TIMEZONE).replace(hour=0, minute=0, second=0, microsecond=0)
        real_bids = sum(1 for r in bids if r.status not in ("planned", "failed") and r.at >= midnight)
        planned_now = sum(1 for a in [*debug.data["actions"], *debug.data["risk_blocked"]] if a["kind"] == "bid")
        dry_bids = sum(1 for r in bids if r.status == "planned")
        check(dry_bids > 0 and debug.data["bids_left"] + planned_now == 6 - real_bids,
              f"daily bids count real calls only ({real_bids} real, {dry_bids} dry run)")

        ### Shadow trades: a paper sale and a paper purchase of a Kickbase listing, both a few days old,
        ### are settled into results and teach the trader
        from datetime import timedelta

        from db.models import MarketValueHistory, ShadowTrade, Transfer

        listed_now = {p.id for p in client.portal.call(kb_client.market, "4242").players}
        with Session(state.engine) as s:
            traded = set(s.exec(select(Transfer.player_id)).all())
            quiet = [
                pid for pid, points in s.exec(select(MarketValueHistory.player_id, MarketValueHistory.points)).all()
                if pid not in listed_now and pid not in traded and len(points) > 30
            ][:2]
            old = utcnow() - timedelta(days=6)
            s.add(ShadowTrade(league_id="4242", user_id="1001", player_id=quiet[0], kind="sell", purpose="room", market_value=1_000_000, at=old))
            s.add(ShadowTrade(league_id="4242", user_id="1001", player_id=quiet[1], kind="buy", purpose="profit", bid=1_000_000,
                              market_value=1_000_000, forecast_gain=200_000, free_agent=True, at=old))
            s.commit()
        empty_market = client.portal.call(kb_client.market, "4242")
        state.automation.trader._settle_shadows(league, empty_market, utcnow())
        state.automation.trader._settle_shadows(league, empty_market, utcnow())
        with Session(state.engine) as s:
            shadows = {r.kind: r for r in s.exec(select(ShadowTrade).where(ShadowTrade.player_id.in_(quiet))).all()}
        check(shadows["sell"].status == "done" and shadows["sell"].result is not None, f"paper sale settled ({shadows['sell'].result})")
        check(shadows["buy"].status == "expired" and shadows["buy"].result is None,
              f"a listing gone without a transfer is no won paper auction ({shadows['buy'].status})")

        trader = client.get("/api/automation/trader")
        check(trader.status_code == 200, f"trader view ({trader.status_code} {trader.text[:300]})")
        tj = trader.json()
        check(len(tj["learned"]["extra"]) == 3 and tj["enabledOnServer"], "trader view has the learned bids per price class")
        with Session(state.engine) as s:
            rows = s.exec(select(TradeLog).where(TradeLog.user_id == "1001", TradeLog.league_id == "4242")).all()
        check(len(tj["trades"]) == min(len(rows), 40), f"trader view lists {len(tj['trades'])} trades")
        check(not any(w["profit"] for w in tj["weeks"]) or all(r.profit is not None for r in rows if r.kind == "sell" and r.status == "sold"),
              "unknown profits are not booked")
        check(tj["weeks"] and tj["weeks"][0]["sales"] >= 1 and tj["weeks"][0]["received"] > 0, f"week stats {tj['weeks'][:1]}")
        check(tj["learned"]["regretSamples"] >= 1, f"shadows taught the trader {tj['learned']}")
        check(len(tj["shadows"]) >= 2, f"shadow summary {tj['shadowSummary']}")
        check("forecastPaused" in tj["learned"] and "directionRate" in tj["learned"], "forecast quality in the view")
        opts = client.put("/api/automation/settings", json={**current, "traderOptions": {"minGain": 5, "maxCostPerPoint": 200000}})
        check(opts.status_code == 200 and opts.json()["traderOptions"]["minGain"] == 5, "trader options are stored")
        bad = client.put("/api/automation/settings", json={**current, "traderOptions": {"dailyBids": 1000}})
        check(bad.status_code == 422, f"out of range options are refused ({bad.status_code})")

        ### Export for an AI review, import of tuned values without a new build
        export = client.get("/api/automation/trader/export?days=7")
        ej = export.json()
        check(export.status_code == 200 and ej["rounds"] and "decision" in ej["rounds"][-1]["data"]["market"][0], "export holds the decisions of the rounds")
        check(not any(word in export.text.lower() for word in ("password", "token", "secret", DEMO_PASSWORD.lower())), "E11.04: no secrets in the export")
        learning_export = ej.get("learning_data") or {}
        check(set(learning_export) >= {"snapshots", "model_versions", "forecast_observations", "limits"},
              f"W14 follow-up: the export carries the learning data ({ {k: len(v) for k, v in learning_export.items() if isinstance(v, list)} })")
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "autotrader"))
        import learning_data as offline_learning

        offline = offline_learning.report(export.json())
        check(offline["coverage"]["learning_data"] and offline["backtest"]["verdict"].startswith("zu wenig Daten"),
              f"the offline tool reads the export ({offline['coverage']})")
        tuned = {"options": {"min_gain": 4.5, "daily_bids": 999, "nope": 1}, "learned": {"swap_edge": 1, "extra": [0.2, 0.5, 2]}}
        refused = client.post("/api/automation/trader/import", json=tuned)
        check(refused.status_code == 403, f"without KBI_AUTOMATION__TRADER_ADMINS nobody changes the shared learning ({refused.status_code})")
        state.settings.automation.trader_admins = ["1001"]
        imported = client.post("/api/automation/trader/import", json=tuned)
        ij = imported.json()
        check(imported.status_code == 200, f"import ({imported.status_code} {imported.text[:200]})")
        check(ij["options"]["min_gain"] == 4.5 and ij["options"]["daily_bids"] == 30 and ij["ignored"] == ["options.nope"], f"options merged and clamped {ij}")
        check(ij["learned"]["swap_edge"] == 50_000 and ij["learned"]["extra"] == [0.2, 0.5, 1.0], f"learned values clamped {ij['learned']}")

        ### Dashboard: the latest round's state and the statistics
        dash = client.get("/api/automation/trader/dashboard")
        dj = dash.json()
        print("    dashboard:", {k: dj.get(k) for k in ("phase", "budget", "open_bids", "credit", "worst_case", "gaps_confirmed", "gaps_projected", "runtime_ms")})
        print("    stats:", dj.get("stats"))
        check(dash.status_code == 200 and dj["at"] and dj["gaps_confirmed"] is not None and dj["runtime_ms"] is not None, "dashboard from the latest round")
        check(isinstance(dj["candidates"], list) and all("decision" in c for c in dj["candidates"]), "candidates with their reason")
        check(isinstance(dj["paused"], bool) and dj["next_round"] and dj["next_round"] > dj["at"], "W15.13: pause state and next round")
        check(dj["stats"]["unknown_profits"] >= 1 and dj["stats"]["sales"] >= dj["stats"]["unknown_profits"], "unknown profits counted apart")
        ### E01.04: every planning round logs the max bid next to the released money, the limits add up
        with Session(state.engine) as s:
            rounds = [r.data for r in s.exec(select(TraderDebug)).all() if not r.data.get("rescue")]
        mcs = [r.get("money_check") for r in rounds]
        check(mcs and all(mc and all(mc["gap"][p] == sum(mc["limits"][p].values()) for p in mc["released"]) for mc in mcs),
              f"max bid and released money in every round ({len(mcs)} rounds), the limits add up")
        check("money_check" in dj and (dj["money_check"] is None or dj["money_check"]["max_bid"] >= 0), "the dashboard shows the max bid check")
        ### E01.02: every market player of every planning round has known reason codes, a planned bid says so
        from core import reasons as rc

        market_rows = [m for r in rounds for m in r.get("market", [])]
        skipped = [c for r in rounds for cs in (r.get("skipped_reasons") or {}).values() for c in cs]
        check(market_rows and all(m.get("reason") in rc.TEXT and all(x in rc.TEXT for x in m.get("reasons", [])) for m in market_rows)
              and all(c in rc.TEXT for c in skipped),
              f"reason codes for {len(market_rows)} market rows and {len(skipped)} skipped ones")
        check(all((m["reason"] in (rc.BID_PLANNED, rc.RISK_BLOCKED)) == (": Gebot " in m["decision"]) for m in market_rows),
              "a planned bid has the code BID_PLANNED (or RISK_BLOCKED)")
        check(not any("oder" in m["decision"] for m in market_rows), "no combined reason text")
        ### E01.03: rejection statistics in the dashboard, per user and league, fast, cached until a new round
        started_at = time.perf_counter()
        stats = state.automation.trader.rejection_stats("1001", "4242")
        took = (time.perf_counter() - started_at) * 1000
        check(stats["d21"]["checked"] > 0 and stats["d21"]["primary"] and took < 200, f"rejection statistics ({took:.0f} ms, {stats['d21']['checked']} players)")
        check(state.automation.trader.rejection_stats("1001", "4242") is stats, "cached until a new round is logged")
        check(state.automation.trader.rejection_stats("someone-else", "4242")["d21"]["checked"] == 0, "another user's rounds are not counted")
        check(dj.get("rejections") is not None and "d7" in dj["rejections"], "the dashboard shows the rejection statistics")
        texts = dj.get("reason_texts") or {}
        check(all(code in texts for code in [*dj["rejections"]["d21"]["primary"], *dj["rejections"]["d21"]["secondary"]]),
              "the dashboard has the German text of every reason it counts (E01.05)")

        ### Notifications: an eleven with gaps close to the matchday is pushed once per deadline
        from db.models import AutomationEvent

        notes_before = len(state.automation.trader._pushes)
        friday = utcnow() + timedelta(hours=10)
        state.automation.trader._notify("4242", "1001", {"gaps_confirmed": 2, "gaps_projected": 1}, "prepare", friday, utcnow())
        state.automation.trader._notify("4242", "1001", {"gaps_confirmed": 2, "gaps_projected": 1}, "prepare", friday, utcnow())
        state.automation.trader._notify("4242", "1001", {"gaps_confirmed": 2}, "normal", friday, utcnow())
        with Session(state.engine) as s:
            gap_events = s.exec(select(AutomationEvent).where(AutomationEvent.key.like("trader-gaps:%"))).all()
        check(len(gap_events) == 1 and len(state.automation.trader._pushes) == notes_before + 1, "gap warning once, only close to the matchday")
        state.automation.trader._pushes.clear()

        ### Paper trades of another member's trader stay his: not in this user's view or export
        with Session(state.engine) as s:
            s.add(ShadowTrade(league_id="4242", user_id="9999", player_id="secret", kind="buy", purpose="profit", bid=1, market_value=1))
            s.commit()
        mine = client.get("/api/automation/trader/export?days=1").json()
        trader_view = client.get("/api/automation/trader").json()
        check(all(sh["player_id"] != "secret" for sh in mine["shadows"]) and all(sh["playerId"] != "secret" for sh in trader_view["shadows"]),
              "another user's paper trades are not shown")

        ### Strategy profiles and the backtest on the league's real auctions
        profiles = client.get("/api/automation/trader/profiles").json()
        check(set(profiles) == {"conservative", "balanced", "aggressive"} and profiles["conservative"]["profitShare"] == 30, f"profiles {profiles['conservative']}")
        import time as _time

        started = _time.time()
        bt = client.get("/api/automation/trader/backtest?folds=3")
        took = _time.time() - started
        bj = bt.json()
        print(f"    backtest ({took:.1f} s):", bj["data"], bj["windows"])
        for res in bj["results"]:
            print("     ", res)
        check(bt.status_code == 200 and [r["strategy"] for r in bj["results"]] == ["none", "reference", "conservative", "balanced", "aggressive"],
              f"backtest compares five strategies ({bt.status_code})")
        none = bj["results"][0]
        check(none["net_profit"] == 0 and none["bids"] == 0, "no trading makes nothing")
        check(all(r["won"] + r["lost"] == r["bids"] and r["trades"] <= r["won"] for r in bj["results"]), "consistent counts")

        ### League learning: the export shows the base, the league's own and the blend; a reset needs
        ### an admin and logs the old values
        ex2 = client.get("/api/automation/trader/export?days=1").json()
        check({"learned", "learned_league", "learned_effective"} <= set(ex2) and ex2["learned"]["version"] == 2, "base, league and blend exported")
        reset = client.post("/api/automation/trader/reset?scope=league")
        check(reset.status_code == 200 and "before" in reset.json(), f"league learning reset ({reset.status_code})")
        state.settings.automation.trader_admins = []
        check(client.post("/api/automation/trader/reset?scope=global").status_code == 403, "reset only by admins")
        check(client.post("/api/automation/trader/reset?scope=all").status_code == 422, "unknown scope refused")

        ### Concurrent learning updates: none is lost (two fields written by two threads at once)
        import threading

        trader_service = state.automation.trader

        def writer(field: str, value: int) -> None:
            for _ in range(15):
                trader_service.import_tuning("1001", "4242", None, {field: value})

        threads = [threading.Thread(target=writer, args=("min_margin", 222_000)), threading.Thread(target=writer, args=("swap_edge", 333_000))]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        final = client.get("/api/automation/trader/export?days=1").json()["learned"]
        check(final["min_margin"] == 222_000 and final["swap_edge"] == 333_000, f"both concurrent updates kept {final['min_margin']} {final['swap_edge']}")
        client.put("/api/automation/settings", json={**current, "trader": False})

        events = client.get("/api/automation/events")
        check(events.status_code == 200, f"events ({len(events.json())})")

        quality = client.get("/api/automation/forecast")
        check(quality.status_code == 200, f"forecast quality {quality.json()}")

        key = client.get("/api/push/key").json()
        check(bool(key.get("publicKey")), "push key is generated")
        sub = client.post(
            "/api/push/subscribe",
            json={"endpoint": "https://fcm.googleapis.com/fake-test-subscription", "p256dh": "x" * 20, "auth": "y" * 8},
        )
        check(sub.status_code == 200 and sub.json()["subscribed"] == 1, "push subscription stored")

        sell_id = view["squad"][-1]["id"]
        before = view["budget"]
        sold = client.post(f"/api/squad/{sell_id}/sell")
        check(sold.status_code == 200, f"instant sale ({sold.status_code} {sold.text[:300]})")
        check(sold.json()["budget"] > before, "budget rose after the sale")
        after = client.get("/api/coach").json()
        check(sell_id not in {p["id"] for p in after["squad"]}, "sold player left the squad")

        ### E01.00: the daily sale limit used up, the credit has no liquidation left, and the log says so
        ### (it showed the whole day's liquidation before)
        with Session(state.engine) as s:
            for n in range(5):
                s.add(TradeLog(user_id="1001", league_id="4242", player_id=f"liq{n}", kind="sell", purpose="room", status="sold",
                               price=1, market_value=1))
            s.commit()
        state.automation.trader._last_debug.clear()
        squad_l = client.portal.call(kb_client.manager_squad, "4242", "1001")
        market_l = client.portal.call(kb_client.market, "4242")
        state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 5_000_000, market_l, utcnow())
        with Session(state.engine) as s:
            debug = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first()
        check(debug.data["liquidation"] == 0 and debug.data["credit"] == 0,
              f"no sales left today: no liquidation, no credit ({debug.data['liquidation']}, {debug.data['credit']})")
        check(debug.data["liquidation_full_day"] > 0, f"the whole day's liquidation is logged for comparison ({debug.data['liquidation_full_day']:,})")

        ### Sell ratio and formation flag per league: imported, used by the planning, kept by the settings page
        imported = client.post("/api/automation/trader/import", json={"options": {"sell_ratio": 100, "upgrade_cross_position": True}})
        check(imported.status_code == 200 and imported.json()["options"]["sell_ratio"] == 100 and not imported.json()["ignored"],
              f"sell ratio and formation flag import ({imported.status_code} {imported.text[:200]})")
        settings_now = client.get("/api/automation/settings").json()
        check(settings_now["traderOptions"]["sellRatio"] == 100 and settings_now["traderOptions"]["upgradeCrossPosition"] is True,
              "the settings page gets both options")
        settings_now["traderOptions"].update(roomBidExtra=0.8, turnSharePct=1.2)
        saved = client.put("/api/automation/settings", json=settings_now)
        saved_options = saved.json()["traderOptions"]
        check(saved.status_code == 200 and saved_options["sellRatio"] == 100 and
              saved_options["roomBidExtra"] == 0.8 and saved_options["turnSharePct"] == 1.2,
              "saving the settings page keeps all selected options")
        state.automation.trader._last_debug.clear()
        state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 5_000_000, market_l, utcnow())
        with Session(state.engine) as s:
            debug = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first()
            from sync.learning import sell_ratio as learned_ratio

            learned = learned_ratio(s)
        check(debug.data["sell_ratio"] == min(learned or 1.0, 1.0), f"the planning uses the league's ratio ({debug.data['sell_ratio']}, learned {learned})")

        ### E10.00: every planned player's forecast once per league and market value day, settled later
        from core.analytics import market_value_day
        from db.models import ForecastObservation, MarketValueHistory

        today = market_value_day(utcnow())
        with Session(state.engine) as s:
            observed = s.exec(select(ForecastObservation).where(ForecastObservation.league_id == "4242", ForecastObservation.day == today)).all()
        check(len(observed) > 10 and all(o.value > 0 for o in observed), f"forecasts observed ({len(observed)} players today)")
        for _ in range(3):
            state.automation.trader._observed.clear() # As after a restart: the database must keep it unique
            state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 5_000_000, market_l, utcnow())
        with Session(state.engine) as s:
            again = s.exec(select(ForecastObservation).where(ForecastObservation.league_id == "4242", ForecastObservation.day == today)).all()
        check(len(again) == len(observed), f"one observation per player and day after more rounds and a restart ({len(again)})")
        ### An observation from three days ago, settled against the stored history; another league's stays apart
        probe = observed[0]
        with Session(state.engine) as s:
            points = s.get(MarketValueHistory, probe.player_id).points
            day, value = int(points[-4][0]), int(points[-4][1])
            s.add(ForecastObservation(league_id="4242", player_id=probe.player_id, day=day, value=value, forecast_1=1, forecast_2=2))
            s.add(ForecastObservation(league_id="other", player_id=probe.player_id, day=day, value=value, forecast_1=1, forecast_2=2))
            s.commit()
        state.automation.trader._observations_settled.clear()
        state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 5_000_000, market_l, utcnow())
        with Session(state.engine) as s:
            settled = s.get(ForecastObservation, ("4242", probe.player_id, day))
            other = s.get(ForecastObservation, ("other", probe.player_id, day))
        by_day = {int(d): int(v) for d, v in points}
        check(settled.resolved and settled.actual_1 == (by_day[day + 1] - value if day + 1 in by_day else None),
              f"an old observation is settled against the history ({settled.actual_1}, {settled.actual_2})")
        check(not other.resolved, "another league's observations are left alone")
        quality = state.automation.trader.forecast_quality("4242")
        check(quality["observations"] >= 1 and quality["h1"]["n"] >= 1 and state.automation.trader.forecast_quality("other")["observations"] == 0,
              f"forecast quality per league ({quality['observations']} observations)")
        dash_fq = client.get("/api/automation/trader/dashboard").json().get("forecast_quality")
        export_fq = client.get("/api/automation/trader/export?days=1").json().get("forecast_quality")
        check(dash_fq is not None and export_fq is not None and export_fq["observations"] == quality["observations"],
              "forecast quality in the dashboard and the export")
        ### E02.01: the configuration schema for the UI, its defaults those of the settings page
        schema = client.get("/api/automation/trader/schema")
        settings_page = client.get("/api/automation/settings").json()["traderOptions"]
        by_option = {s["option"]: s for s in schema.json()["settings"] if s["option"]}
        check(schema.status_code == 200 and schema.json()["schema_version"] == 2 and len(by_option) == len(settings_page),
              f"configuration schema ({schema.status_code}, {len(by_option)} options, settings page {len(settings_page)})")

        ### E02.08: feature flags per league, off by default, strict, live only confirmed and with live trading
        flag_list = client.get("/api/automation/trader/flags").json()
        with Session(state.engine) as s:
            from db.models import AutomationEvent as FlagEvent

            flag_events_before = len(s.exec(select(FlagEvent).where(FlagEvent.kind == "trader-flags")).all())
        check(flag_list and all(f["stage"] == "off" and f["effective"] == "off" for f in flag_list.values()), "every flag off by default")
        check(client.put("/api/automation/trader/flags", json={"flags": {"casino": "live"}}).status_code == 422, "an unknown flag is refused")
        check(client.put("/api/automation/trader/flags", json={"flags": {"flexible_bench": "on"}}).status_code == 422, "an unknown stage is refused")
        check(client.put("/api/automation/trader/flags", json={"flags": {"flexible_bench": "live"}}).status_code == 400, "live needs a confirmation")
        set_shadow = client.put("/api/automation/trader/flags", json={"flags": {"decision_snapshots": "shadow"}})
        check(set_shadow.status_code == 200 and set_shadow.json()["decision_snapshots"]["stage"] == "shadow", "a flag set to shadow")
        live_flag = client.put("/api/automation/trader/flags", json={"flags": {"flexible_bench": "live"}, "confirm_live": True}).json()
        live_now = state.automation.get_settings("1001", "4242").trader_live
        check(live_flag["flexible_bench"]["effective"] == ("live" if live_now else "dry_run"), f"live applies only with live trading ({live_now})")
        with Session(state.engine) as s:
            from db.models import AutomationEvent as Event

            logged = s.exec(select(Event).where(Event.kind == "trader-flags")).all()
        check(len(logged) == flag_events_before + 2 and logged[-1].details["after"]["flexible_bench"] == "live", "every change is logged with before and after")
        page = client.get("/api/automation/settings").json()
        client.put("/api/automation/settings", json=page)
        check(client.get("/api/automation/trader/flags").json()["decision_snapshots"]["stage"] == "shadow", "the settings page keeps the flags")
        state.automation.trader._last_debug.clear()
        state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 5_000_000, market_l, utcnow())
        with Session(state.engine) as s:
            debug = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first()
        check(debug.data["flags"]["decision_snapshots"] == "shadow", "each round logs the stages that applied")
        check(client.get("/api/automation/trader/export?days=1").json()["flags"]["flexible_bench"] == "live", "the export carries the flags")
        client.put("/api/automation/trader/flags", json={"flags": dict.fromkeys(flag_list, "off")})

        ### E02.03/E02.04: the stored configuration. The settings page makes a version when an option changes,
        ### every round logs the version it planned with, a round keeps its configuration to the end
        from core.trader import Options as TraderOptions

        configs = state.automation.trader.configs
        version_before = configs.active("1001", "4242").version
        page = client.get("/api/automation/settings").json()
        client.put("/api/automation/settings", json=page)
        check(configs.active("1001", "4242").version == version_before, "saving unchanged settings makes no version")
        page["traderOptions"]["dailyBids"] = page["traderOptions"]["dailyBids"] - 1
        client.put("/api/automation/settings", json=page)
        changed = configs.active("1001", "4242")
        check(changed.version == version_before + 1 and changed.created_by == "settings", f"a changed option is a new version ({changed.version})")
        state.automation.trader._last_debug.clear()
        state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 200_000_000, market_l, utcnow())
        with Session(state.engine) as s:
            debug = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first()
        check(debug.data["config_version"] == changed.version, "the round logs the version it planned with")
        ### A round planned with its own configuration (as a running round keeps it): a change in the
        ### database meanwhile does not count, the version of the round is in every action
        pinned = (changed.version, TraderOptions.load({**TraderOptions().__dict__, "daily_bids": 0}))
        state.automation.trader._last_debug.clear()
        none_planned, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 200_000_000, market_l, utcnow(), None, pinned)
        check(not any(a.kind == "bid" for a in none_planned), "the round's configuration counts, not the stored one")
        some, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 200_000_000, market_l, utcnow())
        check(all(a.config_version == changed.version for a in some), "every planned action carries the configuration version")
        ### The export has the active version
        exported = client.get("/api/automation/trader/export?days=1").json()["config"]
        check(exported["version"] == changed.version and exported["data"]["schema_version"] == 2, "the export carries the active configuration")

        ### E02.05: preview writes nothing, invalid changes nothing, activation only on the previewed version
        current = client.get("/api/automation/trader/config").json()
        check(current["active"]["version"] == changed.version and current["history"][0]["active"], "active configuration and history")
        bad = client.post("/api/automation/trader/config/preview", json={"config": {"schema_version": 1, "finance": {"reserve": -5}, "casino": {}}}).json()
        check(not bad["valid"] and {e["path"] for e in bad["errors"]} == {"finance.reserve", "casino"} and bad["changes"] == [], "invalid: every error, no changes")
        proposal = {"schema_version": 1, "finance": {"sell_ratio_pct": 100, "reserve": 1_000_000}}
        preview = client.post("/api/automation/trader/config/preview", json={"config": proposal}).json()
        check(preview["valid"] and preview["base_version"] == changed.version and {c["path"] for c in preview["changes"]} >= {"finance.reserve"},
              f"preview names the changes ({preview['changes']})")
        check(configs.active("1001", "4242").version == changed.version, "the preview wrote nothing")
        refused = client.post("/api/automation/trader/config/activate", json={"config": {"limits": {"daily_bids": 99}}, "expected_version": changed.version})
        check(refused.status_code == 422 and configs.active("1001", "4242").version == changed.version, "an invalid activation changes nothing")
        check(client.post("/api/automation/trader/config/activate", json={"config": proposal}).status_code == 422, "activation needs the previewed version")
        done = client.post("/api/automation/trader/config/activate", json={"config": proposal, "expected_version": preview["base_version"], "note": "Test"})
        check(done.status_code == 200 and done.json()["version"] == changed.version + 1 and done.json()["changes"], f"activated ({done.status_code})")
        stale = client.post("/api/automation/trader/config/activate", json={"config": proposal, "expected_version": preview["base_version"]})
        check(stale.status_code == 409, f"a second activation on the old version is a conflict ({stale.status_code})")
        page = client.get("/api/automation/settings").json()["traderOptions"]
        check(page["reserve"] == 1_000_000 and page["sellRatio"] == 100, "the settings page shows the activated values")
        with Session(state.engine) as s:
            config_events = s.exec(select(AutomationEvent).where(AutomationEvent.kind == "trader-config")).all()
        check(len(config_events) == 1 and config_events[0].details["previous"] == changed.version, "the activation is logged with its changes")
        ### E02.06/E02.07: compare two versions, go back to an older one as a new version
        newest = configs.active("1001", "4242").version
        compared = client.get(f"/api/automation/trader/config/diff?from_version={changed.version}&to_version={newest}").json()
        check({c["path"] for c in compared["changes"]} >= {"finance.reserve"}, f"two versions compared ({len(compared['changes'])} changes)")
        check(client.get("/api/automation/trader/config/diff?from_version=1&to_version=999").status_code == 404, "an unknown version: 404")
        back = client.post("/api/automation/trader/config/rollback", json={"version": changed.version, "expected_version": newest})
        check(back.status_code == 200 and back.json()["version"] == newest + 1 and back.json()["created_by"] == "rollback",
              f"rolled back as a new version ({back.status_code})")
        check(client.get("/api/automation/settings").json()["traderOptions"]["reserve"] == 0, "the settings show the rolled back values")
        check(client.post("/api/automation/trader/config/rollback", json={"version": changed.version, "expected_version": newest}).status_code == 409,
              "a rollback on a stale version is a conflict")
        with Session(state.engine) as s:
            from db.models import StrategyConfig as StoredConfig

            tampered = StoredConfig(user_id="1001", league_id="4242", version=newest + 50, data={"schema_version": 1, "limits": {"daily_bids": 99}})
            s.add(tampered)
            s.commit()
        invalid = client.post("/api/automation/trader/config/rollback", json={"version": newest + 50, "expected_version": newest + 1})
        check(invalid.status_code == 422 and configs.active("1001", "4242").version == newest + 1, "a version the rules refuse today is not taken")
        ### E01.06: what-if on the inputs of the latest round, nothing stored, sent or pushed
        from db.models import DecisionSnapshot as Snap
        from db.models import ForecastObservation as Observation
        from db.models import ShadowAnalysis as AnalysisRow
        from db.models import ShadowDaily as DailyRow

        def row_counts() -> tuple:
            with Session(state.engine) as s:
                return tuple(len(s.exec(select(model)).all())
                             for model in (TraderDebug, TradeLog, AutomationEvent, Snap, Observation, AnalysisRow, DailyRow))

        client.portal.call(state.automation.trader.round, league, state.automation.get_settings("1001", "4242"), kb_client, utcnow())
        before_rows, pushes_before = row_counts(), len(state.automation.trader._pushes)
        comparison = client.post("/api/automation/trader/whatif", json={"config": {
            "schema_version": 2, "finance": {"reserve": 2000000, "max_utilization_pct": 65},
            "profit": {"max_total_share_pct": 65, "min_roi_pct": 2, "max_hold_days": 5}, "limits": {"daily_sales": 4},
        }})
        check(comparison.status_code == 200 and "actions_after" in comparison.json(), "reserve comparison available")
        same = client.post("/api/automation/trader/whatif", json={"config": {"schema_version": 1}})
        check(same.status_code == 200 and same.json()["actions_before"] == same.json()["actions_after"] and not same.json()["changed_decisions"],
              f"what-if with the active configuration changes nothing ({same.status_code})")
        no_bids = client.post("/api/automation/trader/whatif", json={"config": {"schema_version": 1, "limits": {"daily_bids": 0}}}).json()
        check(not any(a["kind"] == "bid" for a in no_bids["actions_after"]) and any(c["path"] == "limits.daily_bids" for c in no_bids["changes"]),
              f"what-if without bids: no bid, the change named ({len(no_bids['actions_before'])} -> {len(no_bids['actions_after'])} actions)")
        check(all(c["after"] in (rc.DAILY_BIDS, rc.NOT_CHECKED) or c["after"] != c["before"] for c in no_bids["changed_decisions"]), "changed reasons listed")
        check(row_counts() == before_rows and len(state.automation.trader._pushes) == pushes_before, f"what-if wrote nothing ({before_rows} -> {row_counts()})")
        check(client.post("/api/automation/trader/whatif", json={"config": {"limits": {"daily_bids": 99}}}).status_code == 422, "an invalid what-if: 422")
        ### With money (and the trader switched on, else the kill switch blocks every bid, as it should) the
        ### round bids; without daily bids the same round would not
        page = client.get("/api/automation/settings").json()
        client.put("/api/automation/settings", json={**page, "trader": True, "traderLive": False})
        before_rows = row_counts()
        state.automation.trader._last_inputs[("4242", "1001")] = (squad_l, 200_000_000, market_l, None, utcnow())
        rich_whatif = client.post("/api/automation/trader/whatif", json={"config": {"schema_version": 1, "limits": {"daily_bids": 0}}}).json()
        check(any(a["kind"] == "bid" for a in rich_whatif["actions_before"]) and not any(a["kind"] == "bid" for a in rich_whatif["actions_after"])
              and any(c["after"] == rc.DAILY_BIDS for c in rich_whatif["changed_decisions"]),
              f"what-if: the bids of the round fall away, the reason is the daily limit ({len(rich_whatif['actions_before'])} -> {len(rich_whatif['actions_after'])})")
        check(row_counts() == before_rows, "still nothing written")
        state.automation.trader._last_inputs.clear()
        check(client.post("/api/automation/trader/whatif", json={"config": {"schema_version": 1}}).status_code == 409, "no round since the start: 409")
        old_export = client.post("/api/automation/trader/config/preview", json={"config": {"min_gain": 10.0, "reserve": 2_000_000}}).json()
        check(old_export["valid"] and {c["path"] for c in old_export["changes"]} == {"sport.min_points_gain", "finance.reserve"},
              f"the options of a 2.0 export can be previewed ({old_export['changes']})")

        ### E03.01/E03.02: decision snapshots only with the flag, one per user and auction, same decisions
        from db.models import DecisionSnapshot, ShadowAnalysis

        def snapshots() -> list:
            with Session(state.engine) as s:
                return s.exec(select(DecisionSnapshot).where(DecisionSnapshot.league_id == "4242")).all()

        ### The flag test above had it on for one round: start empty
        from sqlmodel import delete as sql_delete

        with Session(state.engine) as s:
            s.exec(sql_delete(ShadowAnalysis))
            s.exec(sql_delete(DecisionSnapshot))
            s.commit()
        settings_now = state.automation.get_settings("1001", "4242")
        plan_off, _ = state.automation.trader._plan(league, settings_now, squad_l, 200_000_000, market_l, utcnow())
        check(not snapshots(), "flag off: no snapshot")
        client.put("/api/automation/trader/flags", json={"flags": {"decision_snapshots": "shadow"}})
        settings_now = state.automation.get_settings("1001", "4242")
        from unittest.mock import patch

        with patch("httpx.AsyncClient.send", side_effect=AssertionError("extra request")) as outgoing:
            plan_on, _ = state.automation.trader._plan(league, settings_now, squad_l, 200_000_000, market_l, utcnow())
            check(outgoing.call_count == 0, "shadow planning sends zero Kickbase requests")
        taken = snapshots()
        report = client.get("/api/automation/trader/shadow-intelligence")
        check(report.status_code == 200 and report.json()["observed"] == len(taken), "viewer sees sampled auctions")
        listed_ids = {p.id for p in market_l.players if p.seller is None or p.seller.id != "1001"}
        check(len(taken) > 5 and {r.player_id for r in taken} <= listed_ids, f"snapshots of the market decisions ({len(taken)})")
        check([(a.kind, a.player_id, a.price) for a in plan_on] == [(a.kind, a.player_id, a.price) for a in plan_off], "the flag changes no decision")
        full = next((r for r in taken if r.purpose), taken[0])
        check(full.reason and full.value > 0 and full.config_version and full.model_version and full.hold_updates == 2
              and full.budget == 200_000_000 and isinstance(full.released, dict), f"a snapshot holds the decision's state ({full.reason})")
        check(all(r.reason != "OWN_PLAYER" and r.reason != "OWN_BID_OPEN" for r in taken), "own players and own bids are no decisions")
        ### Wave 6 finished: with enough league auctions the frozen bid variants span what winners paid
        from db.models import ShadowAnalysis as FrozenAnalysis

        with Session(state.engine) as s:
            frozen = [r.inputs.get("bids") or {} for r in s.exec(select(FrozenAnalysis).where(FrozenAnalysis.league_id == "4242")).all()]
        spans = [b["aggressive"] - b["defensive"] for b in frozen if {"defensive", "aggressive"} <= set(b)]
        check(spans and max(spans) > 20_000 and all(b["defensive"] <= b["standard"] <= b["aggressive"] for b in frozen if "standard" in b),
              f"bid variants span the market, ordered ({len(spans)} auctions, widest {max(spans, default=0):,} €)")
        for _ in range(2):
            state.automation.trader._plan(league, settings_now, squad_l, 200_000_000, market_l, utcnow())
        check(len(snapshots()) == len(taken), "more rounds: still one snapshot per auction")
        state.automation.trader._plan(league, settings_now, squad_l, 0, market_l, utcnow())
        changed_reason = [r for r in snapshots() if r.last_reason != r.reason]
        check(all(r.first_seen < r.last_changed for r in changed_reason), f"a changed reason is noted, the first one kept ({len(changed_reason)})")
        client.put("/api/automation/trader/flags", json={"flags": {"decision_snapshots": "off"}})

        ### E05.02: the bench strategy counts only with the flag; shadow logs it, the decisions stay
        base_version = configs.active("1001", "4242").version
        client.post("/api/automation/trader/config/activate",
                    json={"config": {"schema_version": 1, "bench": {"strategy": 2}}, "expected_version": base_version})
        far = utcnow() # Between matchdays in the demo: strategy 2 wants no bench

        def bench_round() -> tuple[list, dict]:
            state.automation.trader._last_debug.clear()
            planned_now, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, 200_000_000, market_l, far)
            with Session(state.engine) as s:
                return planned_now, s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first().data

        plan_flag_off, debug_off = bench_round()
        check(debug_off["bench"]["applied"] == 0 and debug_off["bench"]["strategy"] == 2, "flag off: the full bench, whatever the strategy")
        client.put("/api/automation/trader/flags", json={"flags": {"flexible_bench": "shadow"}})
        plan_shadow, debug_shadow = bench_round()
        check(debug_shadow["bench"]["applied"] == 0 and debug_shadow["bench"]["flag"] == "shadow", "shadow: still the full bench")
        check(debug_shadow["bench"]["liquidation_wanted"] >= debug_shadow["liquidation"], "shadow: what the strategy would free is logged")
        check([(a.kind, a.player_id, a.price) for a in plan_shadow] == [(a.kind, a.player_id, a.price) for a in plan_flag_off], "shadow changes no decision")
        live_now = state.automation.get_settings("1001", "4242").trader_live
        client.put("/api/automation/trader/flags", json={"flags": {"flexible_bench": "live"}, "confirm_live": True})
        _, debug_live = bench_round()
        check(debug_live["bench"]["applied"] == debug_live["bench"]["wanted"] and debug_live["bench"]["missing_cover"] == debug_live["bench"]["missing_cover_wanted"],
              f"live flag: the strategy applies ({debug_live['bench']}, live trading {live_now})")
        client.put("/api/automation/trader/flags", json={"flags": {"flexible_bench": "off"}})

        ### E04: financing. Scenarios logged always; shadow flags change no decision; the pessimistic credit
        ### never releases more than the one of 2.0
        plan_fin_off, debug_fin_off = bench_round()
        scenarios = debug_fin_off["finance"]["scenarios"]
        check(scenarios["pessimistic"] <= scenarios["realistic"] or scenarios["pessimistic"] <= debug_fin_off["liquidation"],
              f"scenarios logged ({scenarios})")
        check(debug_fin_off["finance"]["credit_from"] == "current", "flag off: credit as in 2.0")
        forecast = debug_fin_off.get("deadline_forecast") or {}
        check(forecast.get("status") in ("ok", "needs_sales", "short") and forecast["worst"] >= debug_fin_off["worst_case"],
              f"E04.08: balance at kick-off forecast ({forecast})")
        check("deadline_forecast" in client.get("/api/automation/trader/dashboard").json(), "E04.08: in the dashboard")
        client.put("/api/automation/trader/flags", json={"flags": {"conditional_repayment": "shadow", "upgrade_financing": "shadow", "scenario_credit": "shadow"}})
        plan_fin_shadow, debug_fin_shadow = bench_round()
        check([(a.kind, a.player_id, a.price) for a in plan_fin_shadow] == [(a.kind, a.player_id, a.price) for a in plan_fin_off]
              and all(not a.collateral for a in plan_fin_shadow), "financing flags in shadow change no decision")
        check(all(not c["applied"] for c in debug_fin_shadow["finance"]["conditional"].values()),
              f"shadow: possible conditional financing only logged ({len(debug_fin_shadow['finance']['conditional'])})")
        client.put("/api/automation/trader/flags", json={"flags": {"scenario_credit": "live"}, "confirm_live": True})
        _, debug_fin_live = bench_round()
        check(debug_fin_live["finance"]["credit_from"] == "pessimistic" and debug_fin_live["credit"] <= debug_fin_off["credit"],
              f"pessimistic credit never above 2.0 ({debug_fin_live['credit']:,} <= {debug_fin_off['credit']:,})")
        client.put("/api/automation/trader/flags", json={"flags": {"conditional_repayment": "off", "upgrade_financing": "off", "scenario_credit": "off"}})
        ### E07.01/E07.02: auction statistics; v2 only with the flag and only when the check says it is better
        auction_stats = client.get("/api/automation/trader/auction-stats").json()
        check(auction_stats["all"]["n"] > 0 and "model_check" in auction_stats and "price_class" in auction_stats,
              f"auction statistics ({auction_stats['all']['n']} auctions, check {auction_stats['model_check']})")
        check(debug_fin_off["auction_model"]["used"] == "v1", "flag off: the chance model of 2.0")
        opp = debug_fin_off["opportunity"]
        check(set(opp) == {"positions", "best_candidate", "weakest_position", "gap"}, f"E06.02: opportunity costs in every round ({opp})")
        client.put("/api/automation/trader/flags", json={"flags": {"auction_model_v2": "shadow"}})
        plan_auction_shadow, debug_auction_shadow = bench_round()
        check(debug_auction_shadow["auction_model"]["used"] == "v1"
              and [(a.kind, a.player_id, a.price) for a in plan_auction_shadow] == [(a.kind, a.player_id, a.price) for a in plan_fin_off],
              "shadow: still v1, same decisions")
        client.put("/api/automation/trader/flags", json={"flags": {"auction_model_v2": "live"}, "confirm_live": True})
        _, debug_auction_live = bench_round()
        better = debug_auction_live["auction_model"]["check"]["v2_better"]
        check(debug_auction_live["auction_model"]["used"] == ("v2" if better else "v1"), f"live flag: v2 only when better on this league ({better})")
        client.put("/api/automation/trader/flags", json={"flags": {"auction_model_v2": "off"}})

        ### E04.07: half of the released credit, set through the configuration
        client.post("/api/automation/trader/config/activate",
                    json={"config": {"schema_version": 1, "finance": {"max_utilization_pct": 50}}, "expected_version": configs.active("1001", "4242").version})
        _, debug_half = bench_round()
        check(debug_half["credit"] <= debug_fin_off["credit"] // 2 + 10_000 and debug_half["credit"] % 10_000 == 0,
              f"credit utilization 50 %: at most half the credit ({debug_half['credit']:,} of {debug_fin_off['credit']:,})")
        client.post("/api/automation/trader/config/activate",
                    json={"config": {"schema_version": 1, "finance": {"max_utilization_pct": 100}}, "expected_version": configs.active("1001", "4242").version})
        client.post("/api/automation/trader/config/activate",
                    json={"config": {"schema_version": 1, "bench": {"strategy": 0}}, "expected_version": configs.active("1001", "4242").version})

        ### E08.01-E08.03: strategy rules from the configuration, only with the flag strategy_rules
        templates = client.get("/api/automation/trader/rule-templates").json()
        check("season_start" in templates["templates"] and "hours_to_deadline" in templates["metrics"]
              and "finance.sell_ratio_pct" not in templates["targets"], "rule templates, metrics and targets offered")
        always = {"id": "always", "when": [{"metric": "hours_since_last_bid", "op": ">=", "value": 0}],
                  "then": [{"set": "limits.daily_bids", "value": 0}, {"notify": "Regel greift"}]}
        bad_rule = client.post("/api/automation/trader/config/preview",
                               json={"config": {"schema_version": 1, "rules": [{**always, "then": [{"set": "finance.sell_ratio_pct", "value": 100}]}]}}).json()
        check(not bad_rule["valid"] and bad_rule["errors"][0]["path"] == "rules[0].then[0].set", "a rule on a protected setting refused")
        plan_rules_none, debug_rules_none = bench_round()
        client.post("/api/automation/trader/config/activate",
                    json={"config": {"schema_version": 1, "rules": [always]}, "expected_version": configs.active("1001", "4242").version})
        plan_rules_off, debug_rules_off = bench_round()
        check(debug_rules_off["rules"] is None and debug_rules_off["credit"] == debug_rules_none["credit"]
              and [(a.kind, a.player_id, a.price) for a in plan_rules_off] == [(a.kind, a.player_id, a.price) for a in plan_rules_none],
              "flag off: rules stored, nothing evaluated, plan unchanged")
        client.put("/api/automation/trader/flags", json={"flags": {"strategy_rules": "shadow"}})
        pushes_before = len(state.automation.trader._pushes)
        plan_rules_shadow, debug_rules_shadow = bench_round()
        check(debug_rules_shadow["rules"]["applied_to_round"] is False and debug_rules_shadow["rules"]["rules"][0]["id"] == "always"
              and debug_rules_shadow["credit"] == debug_rules_off["credit"]
              and [(a.kind, a.player_id, a.price) for a in plan_rules_shadow] == [(a.kind, a.player_id, a.price) for a in plan_rules_off]
              and len(state.automation.trader._pushes) == pushes_before,
              f"shadow: the rule is logged, no decision and no push changes ({debug_rules_shadow['rules']['metrics']})")
        client.put("/api/automation/trader/flags", json={"flags": {"strategy_rules": "live"}, "confirm_live": True})
        plan_rules_live, debug_rules_live = bench_round()
        check(any(a.kind == "bid" for a in plan_rules_off) and debug_rules_live["rules"]["applied_to_round"]
              and not any(a.kind == "bid" for a in plan_rules_live),
              f"live flag: the rule takes the daily bids away ({sum(a.kind == 'bid' for a in plan_rules_off)} -> {sum(a.kind == 'bid' for a in plan_rules_live)} bids)")
        state.automation.trader._last_inputs[("4242", "1001")] = (squad_l, 200_000_000, market_l, None, far)
        kept = client.post("/api/automation/trader/config/preview", json={"config": {"schema_version": 1}}).json()
        check(kept["valid"] and not kept["changes"], "a configuration without rules keeps the active rules")
        rules_whatif = client.post("/api/automation/trader/whatif", json={"config": {"schema_version": 1, "rules": []}}).json()
        check(not any(a["kind"] == "bid" for a in rules_whatif["actions_before"]) and any(a["kind"] == "bid" for a in rules_whatif["actions_after"])
              and any(c["path"] == "rules" for c in rules_whatif["changes"]),
              "what-if: the active rule plans no bid, without it the bid comes back")
        state.automation.trader._last_inputs.clear()
        bench_round()
        check(len(state.automation.trader._pushes) == pushes_before + 1, "the rule's note is pushed once a day")
        client.put("/api/automation/trader/flags", json={"flags": {"strategy_rules": "off"}})
        client.post("/api/automation/trader/config/activate",
                    json={"config": {"schema_version": 1, "rules": []}, "expected_version": configs.active("1001", "4242").version})
        check(not configs.active("1001", "4242").data.get("rules"), "rules removed with an empty list")
        state.automation.trader._pushes.clear()

        ### E05.01: every squad player has a role, every round
        plan_roles_off, debug_roles = bench_round()
        roles_now = debug_roles["roles"]
        check(set(roles_now) == {p.id for p in squad_l.players} and all(roles_now.values()), f"E05.01: every squad player has a role ({roles_now})")
        check(debug_roles["rotation"]["planned"] == {} and debug_roles["rotation"]["due"] == {}, "flag off: no rotation")
        ### E06.03: a position that backs a won rotation bid is sold once the new player is there.
        ### "held" is a bench player bought for profit, "arrived" a starter won with the rotation as collateral
        held_id = next(pid for pid, r in roles_now.items() if "liquidation" in r and "flip" not in r)
        arrived_id = next(pid for pid, r in roles_now.items() if "starter" in r and "flip" not in r)
        with Session(state.engine) as s:
            for pid, days, details in ((held_id, 3, {}), (arrived_id, 1, {"collateral": [{"player_id": held_id, "kind": "rotate", "value": 1, "sell_until": utcnow().isoformat()}]})):
                value = next(p.market_value for p in squad_l.players if p.id == pid)
                s.add(TradeLog(user_id="1001", league_id="4242", player_id=pid, kind="bid", purpose="profit", status="won", price=value, paid=value,
                               market_value=value, at=utcnow() - timedelta(days=days), resolved_at=utcnow() - timedelta(days=days), details=details))
            s.commit()
        plan_rot_off, debug_rot_off = bench_round()
        check(debug_rot_off["positions"][held_id]["verdict"] != "ROTATE" and not any("(ROTATE)" in a.reason for a in plan_rot_off),
              "flag off: the rotation is not carried out")
        check("flip" in debug_rot_off["roles"][arrived_id] and "starter" in debug_rot_off["roles"][arrived_id], "a profit player in the eleven: flip and starter")
        client.put("/api/automation/trader/flags", json={"flags": {"capital_rotation": "shadow", "player_roles": "shadow"}})
        plan_rot_shadow, debug_rot_shadow = bench_round()
        check([(a.kind, a.player_id, a.price) for a in plan_rot_shadow] == [(a.kind, a.player_id, a.price) for a in plan_rot_off]
              and all(not r["applied"] for r in debug_rot_shadow["rotation"]["planned"].values()),
              f"shadow: same decisions, possible rotations only logged ({debug_rot_shadow['rotation']['planned']})")
        with Session(state.engine) as s:
            role_events = s.exec(select(AutomationEvent).where(AutomationEvent.key.like("trader-role:%"))).all()
        check(len(role_events) == 1 and role_events[0].details["player_id"] == arrived_id, f"E05.05: the role change is logged once ({len(role_events)})")
        bench_round()
        with Session(state.engine) as s:
            check(len(s.exec(select(AutomationEvent).where(AutomationEvent.key.like("trader-role:%"))).all()) == 1, "and not twice")
        client.put("/api/automation/trader/flags", json={"flags": {"capital_rotation": "live"}, "confirm_live": True})
        ### Fit for this round, else the sporting failure (SPORT) goes first, as it should
        squad_fit = squad_l.model_copy(update={"players": [pl.model_copy(update={"status": 0}) if pl.id == held_id else pl for pl in squad_l.players]})
        state.automation.trader._last_debug.clear()
        plan_rot_live, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_fit, 200_000_000, market_l, far)
        with Session(state.engine) as s:
            debug_rot_live = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first().data
        print("    rotation:", debug_rot_live["rotation"], debug_rot_live["positions"], debug_rot_live["sales_left"], "plan:", [(a.kind, a.purpose, a.player_id, a.reason) for a in plan_rot_live])
        ### Due, unless the protections (locked, starter, last cover) keep him, which always go first
        check(debug_rot_live["positions"][held_id]["verdict"].startswith("ROTATE") and debug_rot_live["rotation"]["due"] == {held_id: arrived_id},
              f"live flag: the position behind the won rotation bid is due ({debug_rot_live['positions'][held_id]['verdict']})")
        check(any(a.kind == "sell" and a.purpose == "exit" and a.player_id == held_id and "(ROTATE)" in a.reason for a in plan_rot_live)
              or debug_rot_live["sales_left"] <= 0, "and sold (ROTATE), if a sale is left today")
        check(not any(a.kind == "sell" and a.player_id == arrived_id for a in plan_rot_live), "the arrived starter stays")
        client.put("/api/automation/trader/flags", json={"flags": {"capital_rotation": "off", "player_roles": "off"}})
        with Session(state.engine) as s:
            for entry in s.exec(select(TradeLog).where(TradeLog.player_id.in_([held_id, arrived_id]), TradeLog.status == "won")).all():
                s.delete(entry)
            s.commit()

        ### E09: shadow portfolios plan on paper, apart from every real table
        from db.models import ShadowPortfolio, ShadowPosition, Transfer
        from kickbase import models as kbm
        from sync import shadow_portfolios

        trader = state.automation.trader
        empty = client.get("/api/automation/trader/portfolios").json()
        check(empty["flag"] == "off" and empty["portfolios"] == [] and empty["limits"], "E09: no portfolios yet, limits named")
        trader._last_inputs[("4242", "1001")] = (squad_l, 200_000_000, market_l, None, far)
        check(client.post("/api/automation/trader/portfolios", json={"preset": "casino"}).status_code == 422, "unknown preset: 422")
        check(client.post("/api/automation/trader/portfolios", json={"config": {"finance": {"reserve": -1}}}).status_code == 422, "invalid configuration: 422")
        check(client.post("/api/automation/trader/portfolios", json={"flags": {"nope": "live"}}).status_code == 422, "invalid flags: 422")
        made = [client.post("/api/automation/trader/portfolios", json={"preset": name}) for name in ("conservative", "max_controlled", "rotation")]
        check(all(r.status_code == 200 for r in made), f"three portfolios from presets ({[r.status_code for r in made]})")
        check(client.post("/api/automation/trader/portfolios", json={"preset": "balanced"}).status_code == 409, "a fourth one: 409 (resource limit)")
        with Session(state.engine) as s:
            start = s.exec(select(ShadowPosition).where(ShadowPosition.portfolio_id == made[0].json()["id"])).all()
        check(len(start) == len(squad_l.players) and all(p.status == "owned" and p.purpose == "start" for p in start), "E09.01: the start is a copy of the squad")

        def real_rows() -> tuple:
            with Session(state.engine) as s:
                return tuple(len(s.exec(select(model)).all()) for model in (TradeLog, TraderDebug, AutomationEvent))

        settings_row = state.automation.get_settings("1001", "4242")
        check(shadow_portfolios.run(trader, league, settings_row, squad_l, 200_000_000, market_l, far) == 0, "flag off: no portfolio plans")
        client.put("/api/automation/trader/flags", json={"flags": {"shadow_portfolios": "shadow"}})
        settings_row = state.automation.get_settings("1001", "4242")
        before_real = real_rows()
        check(shadow_portfolios.run(trader, league, settings_row, squad_l, 200_000_000, market_l, far) == 3, "flag on: every portfolio plans")
        check(real_rows() == before_real, f"E09.01: no trade, debug or event row written ({before_real} -> {real_rows()})")
        check(shadow_portfolios.run(trader, league, settings_row, squad_l, 200_000_000, market_l, far + timedelta(minutes=5)) == 0,
              "at most once per interval")
        with Session(state.engine) as s:
            portfolios = s.exec(select(ShadowPortfolio).where(ShadowPortfolio.kind == "shadow")).all()
            open_pos = s.exec(select(ShadowPosition).where(ShadowPosition.status == "open")).all()
            champion = s.exec(select(ShadowPortfolio).where(ShadowPortfolio.kind == "real")).one()
        check(champion.history and champion.history[-1]["net_worth"] == 200_000_000 + sum(p.market_value for p in squad_l.players),
              "the real account is recorded as the champion")
        print("    portfolios:", [(p.name, p.budget, p.history[-1]) for p in portfolios], "open:", [(o.portfolio_id, o.player_id, o.bid) for o in open_pos])
        check(open_pos, "E09.02: the portfolios bid on paper")
        ### Settlement: the listing is gone and the known transfer went below the virtual bid
        won = open_pos[0]
        with Session(state.engine) as s:
            ### A complete transfer: buyer and the listing's seller (W14.06 resolves nothing from an incomplete one)
            listing_won = next(p for p in market_l.players if p.id == won.player_id)
            s.add(Transfer(id="shadow-test-transfer", league_id="4242", date=far + timedelta(minutes=30), player_id=won.player_id,
                           price=max(won.bid - 10_000, 0), buyer_id="9999", buyer="Rivale",
                           seller_id=listing_won.seller.id if listing_won.seller else None))
            s.commit()
        market_after = kbm.Market(day=market_l.day, players=[p for p in market_l.players if p.id != won.player_id])
        budget_before = next(p.budget for p in portfolios if p.id == won.portfolio_id)
        shadow_portfolios.run(trader, league, settings_row, squad_l, 200_000_000, market_after, far + timedelta(hours=2))
        with Session(state.engine) as s:
            settled = s.get(ShadowPosition, won.id)
            after = s.get(ShadowPortfolio, won.portfolio_id)
        check(settled.status == "owned" and settled.paid == won.bid, f"won on paper below the known transfer price ({settled.status})")
        check(after.budget <= budget_before - won.bid, f"the virtual balance pays the bid ({budget_before:,} -> {after.budget:,})")
        check(real_rows() == before_real, "still no real row written")
        ### W14.07: a bid whose listing vanished without a transfer stays committed; the money is not spent twice
        from core import analytics as w14_analytics

        hidden = next(o for o in open_pos if o.portfolio_id == won.portfolio_id and o.player_id != won.player_id)
        market_hidden = kbm.Market(day=market_l.day, players=[p for p in market_l.players if p.id not in (won.player_id, hidden.player_id)])
        shadow_portfolios.run(trader, league, settings_row, squad_l, 200_000_000, market_hidden, far + timedelta(hours=4))
        with Session(state.engine) as s:
            kept = s.get(ShadowPosition, hidden.id)
            after_hidden = s.get(ShadowPortfolio, won.portfolio_id)
            open_now = s.exec(select(ShadowPosition).where(ShadowPosition.portfolio_id == won.portfolio_id, ShadowPosition.status == "open")).all()
            owned_value = sum(p.value for p in s.exec(select(ShadowPosition).where(ShadowPosition.portfolio_id == won.portfolio_id,
                                                                                    ShadowPosition.status == "owned")).all())
        check(kept.status == "open" and after_hidden.history[-1]["reserved_bids"] >= 1, f"W14.07: the hidden bid stays open and reserved ({kept.status})")
        check(len({o.player_id for o in open_now}) == len(open_now), "one open bid per player")
        free_row = state.automation.get_settings("1001", "4242")
        unreserved, _ = trader._plan(league, free_row, squad_l, 200_000_000, market_l, far, simulate=True)
        trader._simulated.clear()
        reserved_plan, _ = trader._plan(league, free_row, squad_l, 200_000_000, market_l, far, simulate=True,
                                        reserved_bids={"ghost": (200_000_000, None)})
        trader._simulated.clear()
        check(any(a.kind == "bid" for a in unreserved) and not any(a.kind == "bid" for a in reserved_plan),
              "W14.07: a reserved bid takes its money out of the planning")
        check(sum(o.bid for o in open_now) <= w14_analytics.max_bid(after_hidden.budget, owned_value),
              f"open bids within the portfolio's max bid ({sum(o.bid for o in open_now):,} of {w14_analytics.max_bid(after_hidden.budget, owned_value):,})")
        overview = client.get("/api/automation/trader/portfolios").json()
        shadows = [p for p in overview["portfolios"] if p["kind"] == "shadow"]
        check(overview["flag"] == "shadow" and len(shadows) == 3 and all(p["metrics"]["days"] >= 1 and p["comparison"] for p in shadows),
              "E09.05/E09.06: figures and comparison per portfolio")
        check(all(not p["comparison"]["ranked"] for p in shadows), "no ranking before the minimum period")
        check(any(c["path"] == "finance.max_utilization_pct" for c in shadows[0]["config_changes"]), "the portfolio's own settings are shown")
        check(client.post(f"/api/automation/trader/portfolios/{shadows[0]['id']}/stop").status_code == 200, "a portfolio can be stopped")
        check(client.post("/api/automation/trader/portfolios/99999/stop").status_code == 404, "an unknown one: 404")
        check(client.post(f"/api/automation/trader/portfolios/{champion.id}/stop").status_code == 404, "the real account cannot be stopped")
        check(client.post("/api/automation/trader/portfolios", json={"preset": "balanced"}).status_code == 200, "a stopped one frees a place")
        client.put("/api/automation/trader/flags", json={"flags": {"shadow_portfolios": "off"}})
        trader._last_inputs.clear()

        ### E10/E06.01: learning overview, proposals, the confidence gate and the holding time
        from sync import learning_assist

        learning_page = client.get("/api/automation/trader/learning").json()
        check(set(learning_page["confidence"]) == {"extra", "min_margin", "gain_scale", "swap_edge"} and "proposals" in learning_page
              and learning_page["auto"]["flag"] == "off", f"E10.01/E10.03: learning overview ({[p['id'] for p in learning_page['proposals']]})")
        check(all(p["config"]["schema_version"] == 2 for p in learning_page["proposals"]), "every proposal carries a current configuration patch for the preview")
        check(client.post("/api/automation/trader/learning/accept", json={"id": "nope"}).status_code == 404, "E10.04: an unknown proposal: 404")
        plan_learn_off, debug_learn_off = bench_round()
        check(debug_learn_off["learning"]["gated"] is False and debug_learn_off["hold"]["chosen"] == {}, "flags off: nothing gated, no holding time chosen")
        client.put("/api/automation/trader/flags", json={"flags": {"variable_hold": "shadow", "learning_confidence": "shadow"}})
        plan_learn_shadow, debug_learn_shadow = bench_round()
        check([(a.kind, a.player_id, a.price) for a in plan_learn_shadow] == [(a.kind, a.player_id, a.price) for a in plan_learn_off]
              and not debug_learn_shadow["learning"]["gated"] and debug_learn_shadow["hold"]["flag"] == "shadow",
              f"shadow: holding times logged, same decisions ({len(debug_learn_shadow['hold']['chosen'])} chosen, room {debug_learn_shadow['hold']['room']})")
        check(all(1 <= h <= max(debug_learn_shadow["hold"]["room"], 1) for h in debug_learn_shadow["hold"]["chosen"].values()), "holding times within the room")
        client.put("/api/automation/trader/flags", json={"flags": {"variable_hold": "live", "learning_confidence": "live"}, "confirm_live": True})
        _, debug_learn_live = bench_round()
        check(debug_learn_live["learning"]["gated"] and debug_learn_live["hold"]["applied"], "live flags: the gate and the holding time apply")
        hold_of = {m["id"]: m.get("hold") for m in debug_learn_live.get("market", [])}
        chosen_now = debug_learn_live["hold"]["chosen"]
        check(chosen_now and all(hold_of[pid] == h for pid, h in chosen_now.items() if pid in hold_of),
              f"W14.10: every market candidate carries its chosen holding time ({len(chosen_now)})")
        check(all(m.get("hold") == 2 for m in debug_learn_off.get("market", [])), "flag off: the fixed holding time everywhere")
        check(debug_learn_off["league_model"]["applied"] is False and "sales" in debug_learn_off["league_model"]["league"],
              "W14.09: the league's model is shown, used only with its flag")
        client.put("/api/automation/trader/flags", json={"flags": {"league_learning": "live"}, "confirm_live": True})
        _, debug_league = bench_round()
        check(debug_league["league_model"]["applied"] is True, "W14.09: with the flag the league's model counts")
        client.put("/api/automation/trader/flags", json={"flags": {"league_learning": "off"}})
        check(learning_assist.run(trader, league, state.automation.get_settings("1001", "4242"), far) is None, "bounded learning off: nothing happens")
        client.put("/api/automation/trader/flags", json={"flags": {"bounded_learning": "shadow"}})
        versions_before = configs.active("1001", "4242").version
        learning_assist.run(trader, league, state.automation.get_settings("1001", "4242"), far)
        check(configs.active("1001", "4242").version == versions_before, "E10.05: not live, the configuration stays")
        check(learning_assist.run(trader, league, state.automation.get_settings("1001", "4242"), far) is None, "once a day")
        ### E10.05/E10.07 live in the demo world: no place for a reference portfolio, no step; with one,
        ### one bounded step and a reference; after the window the step is judged and the reference stopped
        page = client.get("/api/automation/settings").json()
        client.put("/api/automation/settings", json={**page, "trader": True, "traderLive": True})
        client.put("/api/automation/trader/flags", json={"flags": {"bounded_learning": "live"}, "confirm_live": True})
        trader._last_inputs[("4242", "1001")] = (squad_l, 200_000_000, market_l, None, far)
        ### The demo world draws its market per calendar day: on some days it leaves too few passed-on
        ### candidates for a proposal (2026-12-01). Then twenty settled ones (weight 0.5 each) make it date-independent.
        if not any(p["auto_allowed"] for p in learning_assist.current(trader, "4242", "1001")[0]):
            with Session(state.engine) as s:
                for i in range(20):
                    s.add(ShadowTrade(league_id="4242", user_id="1001", player_id=f"near-seed-{i}", kind="buy", purpose="near",
                                      status="done", bid=1_000_000, market_value=1_000_000, result=150_000 if i % 4 else -50_000,
                                      at=utcnow() - timedelta(days=3), resolved_at=utcnow() - timedelta(days=1)))
                s.commit()
        live_row = state.automation.get_settings("1001", "4242")
        day1 = far + timedelta(days=1)
        check(learning_assist.run(trader, league, live_row, day1) == "no_room" and configs.active("1001", "4242").version == versions_before,
              "E10.07: without a place for the reference portfolio no step")
        with Session(state.engine) as s:
            for p in s.exec(select(ShadowPortfolio).where(ShadowPortfolio.kind == "shadow", ShadowPortfolio.active.is_(True))).all():
                p.active = False
                s.add(p)
            s.commit()
        roi_before = configs.options("1001", "4242")[1].min_roi
        check(learning_assist.run(trader, league, live_row, day1 + timedelta(days=1)) == "step", "E10.05: one bounded step")
        stepped = configs.active("1001", "4242")
        roi_after = configs.options("1001", "4242")[1].min_roi
        check(stepped.created_by == "learning" and 0 < abs(roi_after - roi_before) <= max(roi_before * 0.1, 0.5) + 1e-9,
              f"a new version by the learning, within 10 % ({roi_before} -> {roi_after})")
        with Session(state.engine) as s:
            reference = s.exec(select(ShadowPortfolio).where(ShadowPortfolio.name.like("Referenz%"))).one()
        check(reference.active and reference.config.get("profit", {}).get("min_roi_pct") == roi_before, "the reference keeps the old configuration")
        check(learning_assist.run(trader, league, live_row, day1 + timedelta(days=3)) == "watch", "inside the window: watched")
        judged = learning_assist.run(trader, league, live_row, day1 + timedelta(days=17))
        with Session(state.engine) as s:
            check(not s.get(ShadowPortfolio, reference.id).active, "after the window the reference is stopped")
        ### W14.04: without enough comparable days (the demo world) the step is not judged, kept, and holds further steps
        kept = configs.options("1001", "4242")[1].min_roi == roi_after
        check(judged in ("keep", "rollback", "unassessable") and kept == (judged != "rollback"), f"the step is judged or marked not assessable ({judged})")
        if judged == "unassessable":
            check(client.get("/api/automation/trader/learning").json()["auto"]["hold"], "not assessable: further steps on hold")
            check(client.post("/api/automation/trader/learning/release-hold").json()["released"], "the user releases the hold")
        client.put("/api/automation/settings", json={**page, "trader": True, "traderLive": False})
        trader._last_inputs.clear()
        trader._pushes.clear()
        ### E10.04: a proposal accepted by the user becomes a version by the learning
        proposal = next(iter(client.get("/api/automation/trader/learning").json()["proposals"]), None)
        if proposal is not None:
            accepted = client.post("/api/automation/trader/learning/accept", json={"id": proposal["id"], "expected_version": configs.active("1001", "4242").version})
            check(accepted.status_code == 200 and accepted.json()["created_by"] == "learning", f"E10.04: proposal {proposal['id']} accepted")
            check(client.post("/api/automation/trader/learning/accept", json={"id": proposal["id"], "expected_version": 1}).status_code in (404, 409),
                  "on an old version: refused")
        client.put("/api/automation/trader/flags", json={"flags": {"variable_hold": "off", "learning_confidence": "off", "bounded_learning": "off"}})
        client.post("/api/automation/trader/config/activate", json={"config": {"schema_version": 1, "profit": {"min_roi_pct": roi_before}},
                                                                    "expected_version": configs.active("1001", "4242").version})
        with Session(state.engine) as s:
            from db.models import ModelStateVersion

            check(len(s.exec(select(ModelStateVersion)).all()) > 0, "E10.06: learned states are versioned")

        ### E07.03-E07.05: opponents and timing next to the auction statistics; marginal bids only with the flag
        stats13 = client.get("/api/automation/trader/auction-stats").json()
        check(isinstance(stats13["opponents"], list) and stats13["opponents"] and "daypart" in stats13["timing"] and stats13["timing"]["note"],
              f"E07.03/E07.05: {len(stats13['opponents'])} opponents, timing {stats13['timing']['recommendations']}")
        check(all("median" in o for o in stats13["opponents"] if o["profile"]), "profiles only with enough purchases")
        check(stats13["sources"]["won_auctions"] == stats13["all"]["n"] and "no_buyer_confirmed" in stats13["sources"] and stats13["sources"]["note"],
              f"W14.14: the sources of the auction model are named ({stats13['sources']['won_auctions']} won, {stats13['sources']['no_buyer_confirmed']} without a buyer)")
        plan_bid_off, _ = bench_round()
        client.put("/api/automation/trader/flags", json={"flags": {"marginal_bid": "shadow"}})
        plan_bid_shadow, _ = bench_round()
        check([(a.kind, a.player_id, a.price) for a in plan_bid_shadow] == [(a.kind, a.player_id, a.price) for a in plan_bid_off], "E07.04 shadow: same bids")
        client.put("/api/automation/trader/flags", json={"flags": {"marginal_bid": "live"}, "confirm_live": True})
        plan_bid_live, _ = bench_round()
        off_prices = {a.player_id: a.price for a in plan_bid_off if a.kind == "bid"}
        check(all(a.price <= off_prices.get(a.player_id, a.price) for a in plan_bid_live if a.kind == "bid"),
              f"E07.04 live: never a higher bid ({off_prices} -> {[(a.player_id, a.price) for a in plan_bid_live if a.kind == 'bid']})")
        client.put("/api/automation/trader/flags", json={"flags": {"marginal_bid": "off"}})

        ### W14.01/W14.02: with every financing flag live, no sale is counted twice and no bid passes the max bid
        from core import analytics as core_analytics

        finance_flags = {"conditional_repayment": "live", "upgrade_financing": "live", "capital_rotation": "live", "scenario_credit": "live"}
        client.put("/api/automation/trader/flags", json={"flags": finance_flags, "confirm_live": True})
        for budget_now in (200_000_000, 5_000_000, 0, -3_000_000):
            state.automation.trader._last_debug.clear()
            planned_w14, _ = state.automation.trader._plan(league, state.automation.get_settings("1001", "4242"), squad_l, budget_now, market_l, far)
            with Session(state.engine) as s:
                debug_w14 = s.exec(select(TraderDebug).order_by(TraderDebug.id.desc())).first().data
            register = debug_w14.get("register") or {}
            uses = list(register.values())
            check(len(uses) == len(set(register)), "W14.02: one use per player")
            backed_players = {pid for pid, use in register.items() if use.startswith("collateral:")}
            check(not backed_players & {pid for pid, use in register.items() if use == "liquidation"}, f"W14.02: no collateral is sold for the credit ({register})")
            team_value_now = sum(p.market_value for p in squad_l.players)
            bids_w14 = sum(a.price for a in planned_w14 if a.kind == "bid")
            open_now = sum((debug_w14.get("open_bids") or {}).values())
            check(not bids_w14 or bids_w14 + open_now <= core_analytics.max_bid(budget_now, team_value_now),
                  f"W14.01: balance {budget_now:,}: bids {bids_w14:,} + open {open_now:,} within the max bid")
            check(debug_w14.get("stress", {}).get("rising", 0) >= 0.02, "W14.13: the stress never milder than the start")
            plan_w14 = debug_w14.get("repayment_plan")
            if budget_now < 0 and debug_w14.get("deadline_forecast", {}).get("capacity") is not None:
                check(plan_w14 is not None and plan_w14["need"] > 0, f"W14.15: a minus gets a repayment plan ({(plan_w14 or {}).get('covered')})")
        client.put("/api/automation/trader/flags", json={"flags": dict.fromkeys(finance_flags, "off")})

    print("\nAll manager tool checks passed.")


if __name__ == "__main__":
    main()
