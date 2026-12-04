"""W18.01: risk-adjusted, read-only allocation of a known transfer budget."""

from __future__ import annotations

import math
from dataclasses import dataclass


UNIT = 10_000


@dataclass(frozen=True)
class Candidate:
    player_id: str
    cost: int
    expected_points: float
    play_probability: float
    risk: float


def allocate(candidates: list[Candidate], budget: int | None, reserve: int = 0,
             risk_aversion: float = 0.5) -> dict[str, object]:
    """Choose a utility-maximizing subset without spending the protected reserve.

    Costs use the platform's 10,000 € step. Missing budget remains unknown; this
    function only returns a plan and is never connected to the trader.
    """
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("budget must be a non-negative integer or None")
    if type(reserve) is not int or reserve < 0:
        raise ValueError("reserve must be a non-negative integer")
    if type(risk_aversion) not in (int, float) or not math.isfinite(risk_aversion) or not 0 <= risk_aversion <= 1:
        raise ValueError("risk_aversion must be between 0 and 1")

    seen: set[str] = set()
    for candidate in candidates:
        if not isinstance(candidate.player_id, str) or not candidate.player_id.strip() or candidate.player_id in seen:
            raise ValueError("candidate player IDs must be non-empty and unique")
        seen.add(candidate.player_id)
        if type(candidate.cost) is not int or candidate.cost <= 0 or candidate.cost % UNIT:
            raise ValueError(f"{candidate.player_id}: cost must be a positive multiple of {UNIT}")
        if type(candidate.expected_points) not in (int, float) or not math.isfinite(candidate.expected_points) or candidate.expected_points < 0:
            raise ValueError(f"{candidate.player_id}: expected_points must be non-negative and finite")
        if type(candidate.play_probability) not in (int, float) or not math.isfinite(candidate.play_probability) or not 0 <= candidate.play_probability <= 1:
            raise ValueError(f"{candidate.player_id}: play_probability must be between 0 and 1")
        if type(candidate.risk) not in (int, float) or not math.isfinite(candidate.risk) or not 0 <= candidate.risk <= 1:
            raise ValueError(f"{candidate.player_id}: risk must be between 0 and 1")

    if budget is None:
        return {"status": "unknown", "budget": None, "reserve": reserve, "available": None,
                "reserve_shortfall": None, "allocated": None, "remaining": None,
                "risk_adjusted_points": None, "selected": []}

    available = max(budget - reserve, 0)
    reserve_shortfall = max(reserve - budget, 0)
    capacity = available // UNIT
    eligible = [(candidate, candidate.cost // UNIT,
                 candidate.expected_points * candidate.play_probability * (1 - risk_aversion * candidate.risk))
                for candidate in sorted(candidates, key=lambda item: item.player_id) if candidate.cost <= available]
    capacity = min(capacity, sum(weight for _, weight, _ in eligible))

    ### 0/1 knapsack: maximize risk-adjusted expected points, then prefer lower spend and stable IDs.
    scores = [float("-inf")] * (capacity + 1)
    selections: list[tuple[int, ...] | None] = [None] * (capacity + 1)
    scores[0], selections[0] = 0.0, ()
    for index, (_, weight, utility) in enumerate(eligible):
        for used in range(capacity, weight - 1, -1):
            previous = selections[used - weight]
            if previous is None:
                continue
            score = scores[used - weight] + utility
            current = selections[used]
            if score > scores[used] + 1e-12 or (abs(score - scores[used]) <= 1e-12 and current is not None
                                                   and tuple(sorted(previous + (index,))) < tuple(sorted(current))):
                scores[used] = score
                selections[used] = previous + (index,)

    best_units = min(range(capacity + 1), key=lambda used: (-scores[used], used,
                                                            tuple(eligible[i][0].player_id for i in selections[used] or ())))
    chosen = [eligible[index][0] for index in selections[best_units] or ()]
    chosen.sort(key=lambda candidate: candidate.player_id)
    allocated = sum(candidate.cost for candidate in chosen)
    points = sum(candidate.expected_points * candidate.play_probability * (1 - risk_aversion * candidate.risk)
                 for candidate in chosen)
    return {"status": "reserve_unmet" if reserve_shortfall else "ready", "budget": budget, "reserve": reserve,
            "available": available, "reserve_shortfall": reserve_shortfall,
            "allocated": allocated, "remaining": available - allocated,
            "risk_adjusted_points": round(points, 4),
            "selected": [{"player_id": c.player_id, "cost": c.cost, "expected_points": c.expected_points,
                          "play_probability": c.play_probability, "risk": c.risk} for c in chosen]}
