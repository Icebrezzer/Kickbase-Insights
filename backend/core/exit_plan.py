"""W15.25: roles and exit strategies as a What-if. For every squad player the role the trader gave him in its
latest round, and the exit that applies to that role. For a profit position the thresholds of
`core.trader.exit_reason` are turned around: at which market value the position stop and trailing stop
would fire, and how many days are left until the time limit. Nothing here decides; the trader keeps
deciding with `exit_reason` itself, and does not read this module.
"""

from __future__ import annotations

import math

### Role -> the exit strategy in words; the first role of a player that is listed here decides
STRATEGY = {
    "flip": "Gewinnposition: verkaufen bei Stop, Trailing-Stop, Prognosewende, Gewinnmitnahme oder Zeitlimit",
    "collateral": "Sichert ein Gebot ab: Verkauf, sobald das Gebot gewonnen ist",
    "core": "Stammspieler: halten, Verkauf nur zur Rettung eines Minus oder bei Ausfall",
    "upgrade": "Startelf-Verstärkung: halten, solange er in der besten Elf steht",
    "starter": "Startelf: halten",
    "growth": "Wertsteigerung: halten, solange die Prognose steigt",
    "backup": "Absicherung der Position: halten, bis Ersatz da ist",
    "liquidation": "Verkaufskandidat, wenn Kapital gebraucht wird",
}
ORDER = tuple(STRATEGY)


def _at_or_below(value: float) -> int:
    """The threshold in whole 10,000s, rounded down: at this market value the exit surely fires"""
    return int(math.floor(value / 10_000) * 10_000)


def plan(roles: list[str], *, value: int, forecast: int, fit: bool, in_best: bool, locked: bool,
         cost: int | None = None, peak: int | None = None, held_days: int | None = None, ratio: float | None = None,
         position_stop: int = 0, trailing_stop: int = 0, max_hold_days: int = 0) -> dict:
    role = next((r for r in ORDER if r in roles), roles[0] if roles else "starter")
    triggers = []
    if role == "flip" and cost is not None and ratio:
        if not fit:
            triggers.append({"code": "SPORT", "text": "fällt aus: Verkauf fällig"})
        if position_stop:
            ### exit_reason: value x ratio - cost <= -cost x stop%  ->  value <= cost x (1 - stop%) / ratio
            at = _at_or_below(cost * (1 - position_stop / 100) / ratio)
            triggers.append({"code": "STOP", "at_value": at, "distance": value - at, "text": f"Positionsstopp bei {at / 1e6:.2f} Mio. € Marktwert, solange die Prognose nicht steigt"})
        if trailing_stop and peak is not None and peak * ratio > cost:
            at = _at_or_below(peak * (1 - trailing_stop / 100))
            triggers.append({"code": "TRAIL", "at_value": at, "distance": value - at, "text": f"Trailing-Stop bei {at / 1e6:.2f} Mio. € (Höchststand {peak / 1e6:.2f}), solange die Prognose nicht steigt"})
        if forecast < 0:
            triggers.append({"code": "TURN", "text": "Prognose im Minus: Wende möglich"})
        if max_hold_days and held_days is not None:
            left = max_hold_days - held_days
            triggers.append({"code": "TIME", "days_left": left, "text": "Zeitlimit erreicht" if left <= 0 else f"Zeitlimit in {left} Tag{'en' if left > 1 else ''}"})
    elif role == "growth" and forecast < 0:
        triggers.append({"code": "TURN", "text": "Prognose im Minus: Wachstum endet"})
    elif not fit and role in ("core", "starter", "upgrade"):
        triggers.append({"code": "SPORT", "text": "fällt aus: Ersatz prüfen, Verkauf nur zur Rettung"})
    ### The trader never sells a locked player or one of the best eleven out of a profit position
    protected = locked or (role == "flip" and in_best)
    return {"role": role, "roles": roles, "strategy": STRATEGY.get(role, "halten"), "triggers": triggers, "protected": protected}
