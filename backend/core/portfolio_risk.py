"""W18.04: portfolio exposure metrics for concentration and uncertain availability."""

from __future__ import annotations

import math
from dataclasses import dataclass


UNLIKELY_PLAY_THRESHOLD = 0.5


@dataclass(frozen=True)
class Holding:
    player_id: str
    market_value: int
    team_id: str | None
    position: int | None
    play_probability: float | None


def _concentration(groups: dict[str, int], total: int, unknown_value: int) -> dict[str, object]:
    known_total = sum(groups.values())
    ranked = sorted(groups.items(), key=lambda item: (-item[1], item[0]))
    return {
        "hhi": round(sum((value / known_total) ** 2 for value in groups.values()), 4) if known_total else None,
        "top_share": round(ranked[0][1] / total, 4) if ranked and total else None,
        "known_value_share": round(known_total / total, 4) if total else None,
        "unknown_value_share": round(unknown_value / total, 4) if total else None,
        "groups": [{"id": key, "value": value, "share": round(value / total, 4) if total else None}
                   for key, value in ranked],
    }


def assess(holdings: list[Holding]) -> dict[str, object]:
    """Report transparent risk components; do not combine them into an uncalibrated score."""
    seen: set[str] = set()
    total = 0
    teams: dict[str, int] = {}
    positions: dict[str, int] = {}
    players: dict[str, int] = {}
    team_unknown = position_unknown = low_play = unknown_play = known_play_value = weighted_play = 0

    for holding in holdings:
        if not isinstance(holding.player_id, str) or not holding.player_id.strip() or holding.player_id in seen:
            raise ValueError("player IDs must be non-empty and unique")
        seen.add(holding.player_id)
        if type(holding.market_value) is not int or holding.market_value < 0:
            raise ValueError(f"{holding.player_id}: market_value must be a non-negative integer")
        probability = holding.play_probability
        if probability is not None and (type(probability) not in (int, float) or not math.isfinite(probability)
                                        or not 0 <= probability <= 1):
            raise ValueError(f"{holding.player_id}: play_probability must be between 0 and 1 or None")
        if holding.team_id is not None and (not isinstance(holding.team_id, str) or not holding.team_id.strip()):
            raise ValueError(f"{holding.player_id}: team_id must be a string or None")
        if holding.position is not None and (type(holding.position) is not int or holding.position < 1):
            raise ValueError(f"{holding.player_id}: position must be a positive integer or None")

        value = holding.market_value
        total += value
        players[holding.player_id] = value
        if holding.team_id is None:
            team_unknown += value
        else:
            teams[holding.team_id] = teams.get(holding.team_id, 0) + value
        if holding.position is None:
            position_unknown += value
        else:
            key = str(holding.position)
            positions[key] = positions.get(key, 0) + value
        if probability is None:
            unknown_play += value
        else:
            known_play_value += value
            weighted_play += value * probability
            if probability < UNLIKELY_PLAY_THRESHOLD:
                low_play += value

    if total == 0:
        return {"status": "unknown", "market_value": 0, "holdings": len(holdings),
                "player_concentration": _concentration({}, 0, 0),
                "team_concentration": _concentration({}, 0, 0),
                "position_concentration": _concentration({}, 0, 0),
                "availability": {"unlikely_play_threshold": UNLIKELY_PLAY_THRESHOLD,
                                 "low_probability_value_share": None, "unknown_probability_value_share": None,
                                 "known_value_weighted_play_probability": None}}

    return {
        "status": "ready",
        "market_value": total,
        "holdings": len(holdings),
        "player_concentration": _concentration(players, total, 0),
        "team_concentration": _concentration(teams, total, team_unknown),
        "position_concentration": _concentration(positions, total, position_unknown),
        "availability": {
            "unlikely_play_threshold": UNLIKELY_PLAY_THRESHOLD,
            "low_probability_value_share": round(low_play / total, 4),
            "unknown_probability_value_share": round(unknown_play / total, 4),
            "known_value_weighted_play_probability": round(weighted_play / known_play_value, 4) if known_play_value else None,
        },
    }
