"""W18.06: rank one-for-one exit/replacement what-ifs; never submit a transfer."""

from __future__ import annotations

import math
from dataclasses import dataclass

from core.capital_allocation import allocate
from core.portfolio_risk import Holding
from core.portfolio_risk import assess as assess_portfolio
from core.trade_priorities import Opportunity


@dataclass(frozen=True)
class ExitHolding:
    player_id: str
    market_value: int | None
    expected_points: float | None
    play_probability: float | None
    risk: float | None
    team_id: str | None
    position: int
    in_best: bool = False
    locked: bool = False


def _expected_points(points: float, probability: float, risk: float, risk_aversion: float) -> float:
    return points * probability * (1 - risk_aversion * risk)


def _portfolio_risk(holdings: list[ExitHolding]) -> dict[str, object] | None:
    if any(holding.market_value is None for holding in holdings):
        return None
    return assess_portfolio([Holding(h.player_id, h.market_value, h.team_id, h.position, h.play_probability)
                             for h in holdings])


def optimize(holdings: list[ExitHolding], opportunities: list[Opportunity], budget: int | None,
             reserve: int = 0, sale_ratio: float = 0.9, risk_aversion: float = 0.5) -> dict[str, object]:
    """Rank single, mutually exclusive replacements while protecting starters and locked players."""
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("budget must be a non-negative integer or None")
    if type(reserve) is not int or reserve < 0:
        raise ValueError("reserve must be a non-negative integer")
    if type(sale_ratio) not in (int, float) or not math.isfinite(sale_ratio) or not 0 <= sale_ratio <= 1:
        raise ValueError("sale_ratio must be between 0 and 1")
    if type(risk_aversion) not in (int, float) or not math.isfinite(risk_aversion) or not 0 <= risk_aversion <= 1:
        raise ValueError("risk_aversion must be between 0 and 1")

    candidates = [opportunity.candidate for opportunity in opportunities]
    allocate(candidates, 0, risk_aversion=risk_aversion) # Reuse W18.01 validation for candidate inputs.
    ids = [holding.player_id for holding in holdings]
    if any(not isinstance(player_id, str) or not player_id.strip() for player_id in ids) or len(set(ids)) != len(ids):
        raise ValueError("holding player IDs must be non-empty and unique")
    current_ids = set(ids)
    for holding in holdings:
        if holding.market_value is not None and (type(holding.market_value) is not int or holding.market_value < 0):
            raise ValueError(f"{holding.player_id}: market_value must be non-negative or None")
        if holding.expected_points is not None and (type(holding.expected_points) not in (int, float)
                                                    or not math.isfinite(holding.expected_points) or holding.expected_points < 0):
            raise ValueError(f"{holding.player_id}: expected_points must be non-negative and finite or None")
        if holding.play_probability is not None and (type(holding.play_probability) not in (int, float)
                                                     or not math.isfinite(holding.play_probability)
                                                     or not 0 <= holding.play_probability <= 1):
            raise ValueError(f"{holding.player_id}: play_probability must be between 0 and 1 or None")
        if holding.risk is not None and (type(holding.risk) not in (int, float) or not math.isfinite(holding.risk)
                                         or not 0 <= holding.risk <= 1):
            raise ValueError(f"{holding.player_id}: risk must be between 0 and 1 or None")
        if type(holding.position) is not int or holding.position < 1:
            raise ValueError(f"{holding.player_id}: position must be a positive integer")
        if holding.team_id is not None and (not isinstance(holding.team_id, str) or not holding.team_id.strip()):
            raise ValueError(f"{holding.player_id}: team_id must be a string or None")

    baseline_risk = _portfolio_risk(holdings)
    skipped = []
    options = []
    for holding in holdings:
        if holding.locked or holding.in_best:
            skipped.append({"player_id": holding.player_id, "reason_code": "PROTECTED"})
            continue
        if budget is None:
            skipped.append({"player_id": holding.player_id, "reason_code": "BUDGET_UNKNOWN"})
            continue
        if (holding.market_value is None or holding.market_value <= 0 or holding.expected_points is None
                or holding.play_probability is None or holding.risk is None):
            skipped.append({"player_id": holding.player_id, "reason_code": "HOLDING_DATA_UNKNOWN"})
            continue

        matches = [opportunity for opportunity in opportunities
                   if opportunity.position == holding.position and opportunity.candidate.player_id not in current_ids]
        if not matches:
            skipped.append({"player_id": holding.player_id, "reason_code": "NO_POSITION_MATCH"})
            continue

        sale_proceeds = int(holding.market_value * sale_ratio)
        current_points = _expected_points(holding.expected_points, holding.play_probability, holding.risk, risk_aversion)
        current_efficiency = current_points / (holding.market_value / 1_000_000)
        affordable = [opportunity for opportunity in matches
                      if opportunity.candidate.cost <= max(budget + sale_proceeds - reserve, 0)]
        replacements = []
        for opportunity in affordable:
            candidate = opportunity.candidate
            replacement_points = _expected_points(candidate.expected_points, candidate.play_probability,
                                                  candidate.risk, risk_aversion)
            if replacement_points <= current_points:
                continue
            cost = candidate.cost
            after_holdings = [h for h in holdings if h.player_id != holding.player_id]
            after_holdings.append(ExitHolding(candidate.player_id, cost, candidate.expected_points,
                                              candidate.play_probability, candidate.risk, opportunity.team_id,
                                              opportunity.position))
            risk_after = _portfolio_risk(after_holdings)
            replacements.append({
                "player_id": holding.player_id,
                "replacement_id": candidate.player_id,
                "reason_code": "BETTER_RISK_ADJUSTED_RETURN",
                "sale_proceeds": sale_proceeds,
                "replacement_cost": cost,
                "budget_after": budget + sale_proceeds - cost,
                "risk_adjusted_points_before": round(current_points, 4),
                "risk_adjusted_points_after": round(replacement_points, 4),
                "risk_adjusted_points_gain": round(replacement_points - current_points, 4),
                "efficiency_before": round(current_efficiency, 2),
                "efficiency_after": round(replacement_points / (cost / 1_000_000), 2),
                "portfolio_risk_after": risk_after,
                "selected": False,
                "shadow_only": True,
            })
        if replacements:
            options.append(min(replacements, key=lambda row: (-row["risk_adjusted_points_gain"],
                                                               row["replacement_cost"], row["replacement_id"])))
        elif not affordable:
            skipped.append({"player_id": holding.player_id, "reason_code": "RESERVE_REQUIRED"})
        else:
            skipped.append({"player_id": holding.player_id, "reason_code": "NO_BETTER_REPLACEMENT"})

    options.sort(key=lambda row: (-row["risk_adjusted_points_gain"], -row["efficiency_after"],
                                  row["replacement_cost"], row["player_id"]))
    if options:
        options[0]["selected"] = True
    return {"status": "unknown" if budget is None else "ready", "shadow_only": True,
            "mutually_exclusive": True, "budget": budget, "reserve": reserve, "sale_ratio": sale_ratio,
            "portfolio_risk_before": baseline_risk, "options": options, "skipped": skipped}
