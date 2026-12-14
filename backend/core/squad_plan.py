"""W15.21: transfer targets and squad planning for one manager. Analytic only: nothing here bids or sells.

Inputs are the own squad and the watchlist (the wish players) with a personal priority. Out come the
positions that need a player, the targets in order, what buying them costs against the budget, and who
replaces a starter who cannot play. Unknown prices or budgets stay unknown and are counted, never guessed.
"""

from __future__ import annotations

from dataclasses import dataclass

from core import coach

### Smallest row of each position over all allowed formations, plus one reserve
MIN_ROW = {1: 1, 2: 3, 3: 2, 4: 1}
RESERVE = 1
### 1 must have, 2 want, 3 maybe. A watched player without a stored priority counts as 2
PRIORITIES = (1, 2, 3)
DEFAULT_PRIORITY = 2
GAP, THIN, OK = "gap", "thin", "ok"


@dataclass(frozen=True)
class Member:
    player_id: str
    position: int
    expected: float | None
    available: bool
    market_value: int = 0


@dataclass(frozen=True)
class Target:
    player_id: str
    position: int
    priority: int
    expected: float | None
    ahead: float | None
    available: bool
    price: int | None # Listing price, or market value when not listed; None: unknown
    listed: bool
    owned: bool = False # Already in the own squad: shown, never counted as a buy


def _fit(target: Target, weakest: dict[int, float]) -> float | None:
    if target.expected is None:
        return None
    if target.position not in weakest:
        return round(target.expected, 1) # Empty row: every point is a gain
    return round(target.expected - weakest[target.position], 1)


def plan(squad: list[Member], targets: list[Target], budget: int | None) -> dict:
    fit_players = [m for m in squad if m.available]
    eleven = coach.best_eleven([coach.LineupCandidate(m.player_id, m.position, m.expected or 0.0, m.market_value) for m in fit_players])
    starters = set(eleven.player_ids)
    by_id = {m.player_id: m for m in squad}
    weakest: dict[int, float] = {}
    for pid in eleven.player_ids:
        member = by_id[pid]
        weakest[member.position] = min(weakest.get(member.position, member.expected or 0.0), member.expected or 0.0)

    open_targets = [t for t in targets if not t.owned]
    fits = {t.player_id: _fit(t, weakest) for t in open_targets}

    ### Positions: too few fit players is a gap, no reserve is thin; the best wish player shows the upgrade
    positions = []
    for position, minimum in coach.row_sizes(eleven.formation).items():
        available = sum(1 for m in fit_players if m.position == position)
        state = GAP if available < minimum else THIN if available < minimum + RESERVE else OK
        gains = [fits[t.player_id] for t in open_targets if t.available and t.position == position and fits[t.player_id] is not None]
        positions.append({
            "position": position, "available": available, "needed": minimum + RESERVE, "state": state,
            "weakest_starter": round(weakest[position], 1) if position in weakest else None,
            "best_gain": max(gains) if gains else None,
        })
    severity = {GAP: 0, THIN: 1, OK: 2}
    target_positions = [p["position"] for p in sorted(positions, key=lambda p: (severity[p["state"]], -(p["best_gain"] or 0)))
                        if p["state"] != OK or (p["best_gain"] or 0) > 0]

    ordered = sorted(open_targets, key=lambda t: (t.priority, -(fits[t.player_id] if fits[t.player_id] is not None else -1e9), t.player_id))
    target_rows = [{"player_id": t.player_id, "priority": t.priority, "fit": fits[t.player_id], "ahead": t.ahead,
                    "price": t.price, "listed": t.listed, "available": t.available} for t in ordered]

    ### Capital: cumulative per priority, unknown prices are counted instead of taken as zero
    capital = []
    for level in PRIORITIES:
        chosen = [t for t in open_targets if t.priority <= level]
        known = [t.price for t in chosen if t.price is not None]
        cost = sum(known)
        capital.append({
            "priority": level, "players": len(chosen), "cost": cost, "unknown_prices": len(chosen) - len(known),
            "shortfall": None if budget is None else max(0, cost - budget),
        })

    ### Replacements: a squad player who cannot play gets the best fit bench player and wish player of his row
    replacements = []
    for member in sorted((m for m in squad if not m.available), key=lambda m: -m.market_value):
        bench = max((m for m in fit_players if m.position == member.position and m.player_id not in starters),
                    key=lambda m: m.expected or 0.0, default=None)
        wish = next((t for t in ordered if t.position == member.position and t.available), None)
        replacements.append({"player_id": member.player_id, "bench_id": bench.player_id if bench else None,
                             "target_id": wish.player_id if wish else None})

    return {"formation": eleven.formation, "budget": budget, "positions": positions, "target_positions": target_positions,
            "targets": target_rows, "capital": capital, "replacements": replacements}
