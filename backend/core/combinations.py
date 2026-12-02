"""W15.23: transfer combinations as a What-if. Up to two buys with up to two sales, each combination valued
by the same best-eleven model as the coach. Shown only, never planned or sent: the trader does not read
this module.

A single buy that fails on a full squad, the club limit or the budget may work together with a sale; that
is what this finds. Sales are valued at the market value (Kickbase's instant sale). An unknown budget is
not taken as zero: the combination is marked and not called feasible.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from core import coach

MAX_BUYS, MAX_SELLS = 2, 2
### Bounded search: the best offers by single gain, the weakest sellable players by expected points
TOP_OFFERS, TOP_SALES = 8, 6
LIMIT = 10

SQUAD_FULL, CLUB_LIMIT, BUDGET, BUDGET_UNKNOWN = "SQUAD_FULL", "CLUB_LIMIT", "BUDGET", "BUDGET_UNKNOWN"


@dataclass(frozen=True)
class Held:
    player_id: str
    position: int
    expected: float
    sale_value: int
    team_id: str | None
    locked: bool = False # A player rule forbids selling him


@dataclass(frozen=True)
class Offer:
    player_id: str
    position: int
    expected: float
    price: int
    team_id: str | None


def _eleven(players) -> float:
    return coach.best_eleven([coach.LineupCandidate(p.player_id, p.position, p.expected) for p in players]).expected


def _rank(row: dict) -> tuple:
    """Per set of buys the best way to make it work: feasible, fewer sales, more points, then the weakest
    players sold (keeps the better reserves), then the lower net cost"""
    return (not row["feasible"], len(row["sells"]), -row["points_gain"], row["sold_points"], row["net"])


def search(squad: list[Held], offers: list[Offer], budget: int | None, max_squad: int, max_club: int) -> list[dict]:
    base = _eleven(squad)
    single = {o.player_id: _eleven([*squad, o]) - base for o in offers}
    pool = sorted((o for o in offers if single[o.player_id] > 0), key=lambda o: (-single[o.player_id], o.price, o.player_id))[:TOP_OFFERS]
    sellable = sorted((h for h in squad if not h.locked), key=lambda h: (h.expected, -h.sale_value, h.player_id))[:TOP_SALES]

    best_per_buy: dict[tuple[str, ...], dict] = {}
    for n_buys in range(1, MAX_BUYS + 1):
        for buys in combinations(pool, n_buys):
            for n_sells in range(0, MAX_SELLS + 1):
                for sells in combinations(sellable, n_sells):
                    sold = {h.player_id for h in sells}
                    after = [h for h in squad if h.player_id not in sold]
                    gain = round(_eleven([*after, *buys]) - base, 1)
                    if gain <= 0:
                        continue
                    cost = sum(o.price for o in buys)
                    proceeds = sum(h.sale_value for h in sells)
                    clubs: dict[str | None, int] = {}
                    for p in [*after, *buys]:
                        if p.team_id is not None:
                            clubs[p.team_id] = clubs.get(p.team_id, 0) + 1
                    blocked = []
                    if len(after) + len(buys) > max_squad:
                        blocked.append(SQUAD_FULL)
                    if any(count > max_club for team, count in clubs.items() if team in {o.team_id for o in buys}):
                        blocked.append(CLUB_LIMIT)
                    if budget is None:
                        blocked.append(BUDGET_UNKNOWN)
                    elif budget - cost + proceeds < 0:
                        blocked.append(BUDGET)
                    row = {
                        "buys": [o.player_id for o in buys], "sells": [h.player_id for h in sells], "points_gain": gain,
                        "cost": cost, "proceeds": proceeds, "net": cost - proceeds,
                        "budget_after": None if budget is None else budget - cost + proceeds,
                        "feasible": not blocked, "blocked": blocked,
                        "sold_points": round(sum(h.expected for h in sells), 1),
                    }
                    key = tuple(sorted(row["buys"]))
                    current = best_per_buy.get(key)
                    if current is None or _rank(row) < _rank(current):
                        best_per_buy[key] = row
    rows = sorted(best_per_buy.values(), key=lambda r: (not r["feasible"], -r["points_gain"], r["net"], r["buys"]))
    return rows[:LIMIT]
