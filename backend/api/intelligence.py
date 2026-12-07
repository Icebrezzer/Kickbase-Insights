"""W16: Manager Intelligence endpoints. The Manager DNA (W16.02) and its mapping onto the strategy (W16.03).

Nothing here changes trading: the DNA is stored on its own, and the mapping is a preview. Taking a
proposal over is the existing, versioned POST /automation/trader/config/activate.
"""

from __future__ import annotations

import asyncio
import math
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from sqlmodel import Session, select

from api.context import load_context
from api.routes import LeagueDep, LeagueIdDep, StateDep, ViewerDep, insights, scouted_list
from core import (
    capital,
    capital_allocation,
    coach,
    exit_optimizer,
    manager_dna,
    market_phase,
    portfolio_risk,
    trade_priorities,
    trader,
)
from db.models import Fixture, Player, UserAutomation
from sync import manager_dna as store
from sync.strategy import StrategyStore

router = APIRouter(prefix="/api")


def _dna_out(state, user_id: str, league_id: str) -> dict:
    version, dna, stored = store.active(state.engine, user_id, league_id)
    history = store.history(state.engine, user_id, league_id)
    return {
        "version": version, "stored": stored, "dna": dna, "label": manager_dna.label(dna),
        "conflicts": manager_dna.conflicts(dna),
        "history": [{"version": r.version, "created_at": r.created_at.isoformat(), "created_by": r.created_by, "note": r.note, "active": r.active}
                    for r in history],
    }


@router.get("/manager-dna/schema")
def dna_schema(viewer: ViewerDep) -> dict:
    """Goals, traits with bounds and texts, presets and which strategy settings are (not) mapped"""
    return manager_dna.schema()


@router.get("/manager-dna")
async def dna_get(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    return await asyncio.to_thread(_dna_out, state, viewer.user_id, league_id)


@router.put("/manager-dna")
async def dna_put(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """Saves a DNA as a new version on top of `expected_version` (409 when another save came first,
    422 with every error when invalid; nothing is stored then). Changes no trading."""
    expected = body.get("expected_version")
    if isinstance(expected, bool) or not isinstance(expected, int):
        raise HTTPException(422, "expected_version fehlt")
    dna, errors = manager_dna.validate(body.get("dna"))
    if errors:
        raise HTTPException(422, {"errors": errors})
    created_by = "preset" if body.get("created_by") == "preset" else "editor"
    try:
        await asyncio.to_thread(store.save, state.engine, viewer.user_id, league_id, dna, expected, created_by, str(body.get("note") or ""))
    except store.ProfileConflict as error:
        raise HTTPException(409, "Die Manager-DNA wurde inzwischen an anderer Stelle geändert. Die aktuelle Fassung ist geladen, bitte die Änderung prüfen.") from error
    return await asyncio.to_thread(_dna_out, state, viewer.user_id, league_id)


@router.post("/manager-dna/mapping")
async def dna_mapping(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """W16.03: the strategy configuration a DNA proposes on top of the active one, with every change, its
    trait, whether it is riskier, and the conflicts. Writes nothing. `dna` defaults to the stored one."""
    if body.get("dna") is None:
        dna = (await asyncio.to_thread(store.active, state.engine, viewer.user_id, league_id))[1]
    else:
        dna, errors = manager_dna.validate(body.get("dna"))
        if errors:
            raise HTTPException(422, {"errors": errors})
    active = await asyncio.to_thread(StrategyStore(state.engine).active, viewer.user_id, league_id)
    return {"base_version": active.version, **manager_dna.mapping(dna, active.data)}


@router.get("/squad-intelligence")
async def squad_intelligence(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> dict:
    """W17.01-W17.04: the viewer's squad assessed, its weak spots, its expected points over 1, 3 and 5
    matchdays with the assumptions, and the transfer targets ranked. Analytic only."""
    scouted = await scouted_list(state, viewer, league.id)

    def build() -> dict:
        with Session(state.engine) as session:
            return insights(state, session, league, viewer).squad_intelligence(scouted.players)

    return await asyncio.to_thread(build)


@router.get("/trading-intelligence")
async def trading_intelligence(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> dict:
    """W18: read-only shadow analysis for the viewer's own league portfolio and market."""
    scouted = await scouted_list(state, viewer, league.id)

    def build() -> dict:
        now = datetime.now(UTC)
        with Session(state.engine) as session:
            manager = insights(state, session, league, viewer)
            squad = manager._squad()
            own_ids = [pid for pid, row in squad.items() if row.manager_id == viewer.user_id]
            player_ids = list(dict.fromkeys([*own_ids, *(entry.id for entry in scouted.players)]))
            players = {p.id: p for p in session.exec(select(Player).where(Player.id.in_(player_ids)))} if player_ids else {}
            context = load_context(session, league.competition_id, player_ids, now)
            analysis = manager.squad_intelligence(scouted.players)
            automation = session.get(UserAutomation, (viewer.user_id, league.id))
            options = trader.Options.load(automation.trader_options if automation else {})
            locked = set(trader.player_rules(automation.trader_player_rules if automation else {}))

            risk_holdings = []
            exit_holdings = []
            names = analysis.get("names", {})
            starters = set(analysis.get("assessment", {}).get("eleven", []))
            for player_id in own_ids:
                player = players.get(player_id) or session.get(Player, player_id)
                if player is None:
                    continue
                expectation = context.expectation(player.id, player.position, player.status, player.team_id, player.average_points)
                position = player.position if player.position > 0 else None
                risk_holdings.append(portfolio_risk.Holding(player.id, player.market_value, player.team_id,
                                                            position, expectation.play_probability))
                if position is not None:
                    exit_holdings.append(exit_optimizer.ExitHolding(
                        player.id, player.market_value, expectation.expected, expectation.play_probability,
                        1 - expectation.play_probability if expectation.play_probability is not None else None,
                        player.team_id, position, player.id in starters, player.id in locked,
                    ))

            opportunities = []
            for target in analysis.get("targets", []):
                player_id = target.get("player_id")
                price, points, probability = target.get("price"), target.get("points"), target.get("play_probability")
                if (not player_id or type(price) is not int or price <= 0
                        or type(points) not in (int, float) or not math.isfinite(points) or points < 0
                        or type(probability) not in (int, float) or not math.isfinite(probability) or not 0 <= probability <= 1):
                    continue
                player = players.get(player_id)
                position = target.get("position")
                if type(position) is not int or position < 1:
                    continue
                cost = ((price + capital_allocation.UNIT - 1) // capital_allocation.UNIT) * capital_allocation.UNIT
                candidate = capital_allocation.Candidate(player_id, cost, points, probability, 1 - probability)
                opportunities.append(trade_priorities.Opportunity(candidate, player.team_id if player else target.get("team_id"), position))

            fixtures = list(session.exec(select(Fixture).where(Fixture.competition_id == league.competition_id)))
            infos = [coach.FixtureInfo(f.day, f.kickoff, f.status, f.team1_id, f.team2_id, f.id) for f in fixtures]
            live_day = coach.live_matchday(infos, now)
            next_day = coach.next_matchday(infos, now)
            phase_day = live_day if live_day is not None else next_day.day if next_day else max((f.day for f in fixtures), default=None)
            phase_fixtures = [
                market_phase.Fixture(f.kickoff, f.kickoff if f.status == coach.MATCH_FINISHED else None)
                for f in fixtures if f.day == phase_day and f.kickoff is not None
            ]
            phase = market_phase.assess(now, phase_fixtures)
            budget = manager.own_budget()
            reserve = options.reserve
            priorities = trade_priorities.prioritize(opportunities, risk_holdings, budget, reserve, market_phase=phase)
            allocation = priorities["allocation"]
            efficiency = capital.allocation_efficiency(allocation)
            exits = exit_optimizer.optimize(exit_holdings, opportunities, budget, reserve, options.sell_ratio / 100)
            names.update({player_id: p.last_name for player_id, p in players.items()})
            return {
                "contract_version": 1, "league_id": league.id, "as_of": now.isoformat(),
                "stage": "shadow", "shadow_only": True, "names": names,
                "market_phase": phase,
                "portfolio_risk": portfolio_risk.assess(risk_holdings),
                "capital_allocation": allocation,
                "capital_efficiency": efficiency,
                "trade_priorities": priorities["priorities"],
                "exit_optimization": exits,
            }

    return await asyncio.to_thread(build)
