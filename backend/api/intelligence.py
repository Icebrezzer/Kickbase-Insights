"""W16: Manager Intelligence endpoints. The Manager DNA (W16.02) and its mapping onto the strategy (W16.03).

Nothing here changes trading: the DNA is stored on its own, and the mapping is a preview. Taking a
proposal over is the existing, versioned POST /automation/trader/config/activate.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException
from sqlmodel import Session

from api.routes import LeagueDep, LeagueIdDep, StateDep, ViewerDep, insights, scouted_list
from core import manager_dna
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
