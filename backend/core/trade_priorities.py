"""W18.05: rank transfer candidates for observation; never create trader actions."""

from __future__ import annotations

from dataclasses import dataclass

from core.capital import allocation_efficiency
from core.capital_allocation import Candidate, allocate
from core.portfolio_risk import Holding, assess


@dataclass(frozen=True)
class Opportunity:
    candidate: Candidate
    team_id: str | None
    position: int | None


def prioritize(opportunities: list[Opportunity], holdings: list[Holding], budget: int | None, reserve: int = 0,
              risk_aversion: float = 0.5, market_phase: dict | None = None) -> dict[str, object]:
    """Return a risk-adjusted watch list and a read-only shadow allocation plan."""
    candidates = [opportunity.candidate for opportunity in opportunities]
    plan = allocate(candidates, budget, reserve, risk_aversion)
    selected = {row["player_id"] for row in plan["selected"]}
    current = assess(holdings)
    rows = []
    for opportunity in opportunities:
        candidate = opportunity.candidate
        one = allocate([candidate], candidate.cost, risk_aversion=risk_aversion)
        efficiency = allocation_efficiency(one)["risk_adjusted_points_per_million"]
        adjusted = round(candidate.expected_points * candidate.play_probability
                         * (1 - risk_aversion * candidate.risk), 4)
        after = assess([*holdings, Holding(candidate.player_id, candidate.cost, opportunity.team_id,
                                           opportunity.position, candidate.play_probability)])
        team_hhi = after["team_concentration"]["hhi"]
        position_hhi = after["position_concentration"]["hhi"]
        team_delta = team_hhi - current["team_concentration"]["hhi"] if team_hhi is not None and current["team_concentration"]["hhi"] is not None else None
        position_delta = position_hhi - current["position_concentration"]["hhi"] if position_hhi is not None and current["position_concentration"]["hhi"] is not None else None
        known_deltas = [delta for delta in (team_delta, position_delta) if delta is not None]
        concentration_delta = round(sum(known_deltas), 4) if len(known_deltas) == 2 else None
        rows.append({
            "player_id": candidate.player_id,
            "cost": candidate.cost,
            "risk_adjusted_points": adjusted,
            "risk_adjusted_points_per_million": efficiency,
            "team_hhi_after": team_hhi,
            "position_hhi_after": position_hhi,
            "concentration_delta": concentration_delta,
            "selected_for_shadow": candidate.player_id in selected,
            "shadow_only": True,
        })
    rows.sort(key=lambda row: (-(row["risk_adjusted_points_per_million"] or 0),
                               row["concentration_delta"] is None, row["concentration_delta"] or 0,
                               row["player_id"]))
    for rank, row in enumerate(rows, start=1):
        row["priority"] = rank

    phase = market_phase or {"phase": "unknown", "evidence": "unknown"}
    if phase.get("phase") not in ("between_matchdays", "pre_matchday", "matchday", "post_matchday", "unknown"):
        raise ValueError("market_phase has an unknown phase")
    return {"stage": "shadow", "shadow_only": True, "market_phase": phase,
            "allocation": plan, "priorities": rows}
