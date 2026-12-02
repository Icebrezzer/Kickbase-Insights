"""W15.22: one league's row of the multi-league cockpit, for one user. Pure: the caller reads every input
for exactly this user and league, nothing is shared between rows. Nothing here switches anything; the
live switch stays per league in the trader settings.
"""

from __future__ import annotations

from datetime import datetime, timedelta

OFF, DRY, LIVE = "off", "dry_run", "live"
DEADLINE_SOON = timedelta(hours=24)


def mode(server_on: bool, trader: bool, live: bool) -> str:
    """The trader's mode in this league: off unless the server and the league switch are both on"""
    if not (server_on and trader):
        return OFF
    return LIVE if live else DRY


def row(*, now: datetime, league_id: str, name: str, inactive: bool, server_on: bool, trader: bool, live: bool,
        budget: int | None, own_bids: int, own_bid_sum: int, unsettled: int, data_blocking: list[str],
        data_stale: list[str], deadline: datetime | None) -> dict:
    attention = []
    if unsettled:
        attention.append(f"{unsettled} unbestätigte Aktion{'en' if unsettled > 1 else ''}: Handel wartet auf Abgleich")
    if data_blocking:
        attention.append("Daten blockieren den Handel")
    if budget is None:
        attention.append("Kontostand unbekannt")
    elif budget < 0:
        attention.append("Kontostand negativ")
    elif own_bids and budget - own_bid_sum < 0:
        attention.append("Gebote übersteigen den Kontostand")
    soon = deadline is not None and now <= deadline <= now + DEADLINE_SOON
    return {
        "league_id": league_id, "name": name, "inactive": inactive, "mode": mode(server_on, trader, live),
        "budget": budget, "own_bids": own_bids, "own_bid_sum": own_bid_sum, "unsettled": unsettled,
        "data_blocking": data_blocking, "data_stale": data_stale, "deadline": deadline, "deadline_soon": soon,
        ### An inactive league is listed and marked, but asks for nothing
        "attention": [] if inactive else attention,
    }
