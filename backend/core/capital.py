"""W15.24: capital efficiency of one manager, as a What-if view. Where the money is (eleven, needed reserves,
surplus bench, profit positions, open bids, cash) and how hard each profit position works compared with
the realized return per euro and day. Shown only: nothing here sells or bids, the trader does not read it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from core import coach
from core.squad_plan import MIN_ROW, RESERVE

ELEVEN, RESERVES, SURPLUS, PROFIT = "eleven", "reserves", "surplus", "profit"


@dataclass(frozen=True)
class Holding:
    player_id: str
    position: int
    expected: float
    market_value: int
    ### A profit position of the trader: what it paid and since when; None for every other player
    paid: int | None = None
    since: datetime | None = None


def assess(now: datetime, squad: list[Holding], budget: int | None, open_bids: int, realized_per_euro_day: float | None) -> dict:
    eleven = set(coach.best_eleven([coach.LineupCandidate(h.player_id, h.position, h.expected, h.market_value) for h in squad]).player_ids)
    bucket: dict[str, str] = {}
    for h in squad:
        if h.player_id in eleven:
            bucket[h.player_id] = ELEVEN
        elif h.paid is not None:
            bucket[h.player_id] = PROFIT
    ### Bench players fill the reserve of their row first (best expected first), the rest is surplus
    for position, minimum in MIN_ROW.items():
        row = sorted((h for h in squad if h.position == position and h.player_id not in bucket), key=lambda h: (-h.expected, h.player_id))
        room = max(minimum + RESERVE - sum(1 for h in squad if h.position == position and bucket.get(h.player_id) == ELEVEN), 0)
        for i, h in enumerate(row):
            bucket[h.player_id] = RESERVES if i < room else SURPLUS
    for h in squad:
        bucket.setdefault(h.player_id, SURPLUS) # Unknown position

    sums = {key: sum(h.market_value for h in squad if bucket[h.player_id] == key) for key in (ELEVEN, RESERVES, SURPLUS, PROFIT)}
    cash = None if budget is None else budget - open_bids
    total = sum(sums.values()) + open_bids + max(cash or 0, 0)
    buckets = [{"key": key, "value": value, "share": round(value / total, 3) if total else None} for key, value in sums.items()]
    buckets.append({"key": "bids", "value": open_bids, "share": round(open_bids / total, 3) if total else None})
    buckets.append({"key": "cash", "value": cash, "share": round(max(cash, 0) / total, 3) if total and cash is not None else None})

    positions = []
    for h in squad:
        ### W15.28: every open profit position, also one that moved into the eleven (its money still works);
        ### its value is counted in the eleven's bucket, so the buckets stay disjoint
        if h.paid is None or h.since is None:
            continue
        days = max((now - h.since).total_seconds() / 86_400, 1.0)
        unrealized = h.market_value - h.paid
        rate = unrealized / (h.paid * days) if h.paid > 0 else None
        ### Slower than the trader's own realized return: capital that may work better elsewhere
        slow = rate is not None and (rate < 0 if realized_per_euro_day is None else rate < realized_per_euro_day)
        positions.append({"player_id": h.player_id, "paid": h.paid, "market_value": h.market_value, "unrealized": unrealized,
                          "days": round(days, 1), "per_euro_day": round(rate, 6) if rate is not None else None, "slow": slow,
                          "in_eleven": bucket[h.player_id] == ELEVEN})
    positions.sort(key=lambda p: (p["per_euro_day"] is None, p["per_euro_day"] or 0, p["player_id"]))
    surplus = sorted((h.player_id for h in squad if bucket[h.player_id] == SURPLUS), key=lambda pid: -next(h.market_value for h in squad if h.player_id == pid))
    return {"buckets": buckets, "total": total, "realized_per_euro_day": realized_per_euro_day, "positions": positions, "surplus": surplus}


def allocation_efficiency(plan: dict) -> dict[str, object]:
    """W18.02: summarize the return and utilization of a W18.01 capital plan."""
    available = plan.get("available")
    allocated = plan.get("allocated")
    points = plan.get("risk_adjusted_points")
    if available is None or allocated is None or points is None:
        return {"status": "unknown", "risk_adjusted_points_per_million": None,
                "capital_utilization": None, "unallocated": None}
    if (type(available) is not int or available < 0 or type(allocated) is not int or allocated < 0
            or allocated > available or type(points) not in (int, float) or not math.isfinite(points) or points < 0):
        raise ValueError("invalid capital allocation plan")

    return {
        "status": plan.get("status", "unknown"),
        "risk_adjusted_points_per_million": round(points / (allocated / 1_000_000), 2) if allocated else None,
        "capital_utilization": round(allocated / available, 3) if available else None,
        "unallocated": available - allocated,
    }
