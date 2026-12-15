"""Financing of the autotrader (E04): what selling players brings in different scenarios, and which
open bid may count on which future sale. Pure functions; the planning (sync/trader.py) and the risk
engine (core/risk.py) both use them, so the risk engine checks a financing plan on its own.

Scenarios of a sale value (E04.03):
- optimistic: the forecast as it is,
- realistic: the forecast scaled by the learned confidence,
- pessimistic: the forecast falls short by STRESS_RISING (rising forecast) or STRESS_FALLING (falling or no
  forecast) of the value per market value update until the sale, plus one update of buffer (a sale that
  slips past an update, e.g. while Kickbase is down). Starting values from the real exports
  (docs/autotrader/MASTERPLAN.md 9.2), to be calibrated with the forecast quality of E10.00.

Credit is only released on the pessimistic scenario. A conditional collateral (E04.04, E04.05) is a sale
that only becomes possible when the bid is won: the target itself after its holding time (profit), or
the starter it pushes out of the eleven (lineup). Each player backs at most one bid (S2).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from core import analytics
from core import trader as t

### Pessimistic shortfall per market value update, as a share of the value
STRESS_RISING = 0.02
STRESS_FALLING = 0.04
### Updates of buffer a sale may slip
BUFFER_UPDATES = 1
### A conditional sale must be possible this long before the repay phase starts (Kickbase down, retries)
SAFETY_MARGIN = timedelta(hours=6)

SCENARIOS = ("optimistic", "realistic", "pessimistic")
### W14.13: forecast errors needed per direction before the league's own stress counts; and its ceiling
STRESS_MIN_N = 100
STRESS_MAX = 0.25


def stress_rates(quality: dict) -> dict:
    """W14.13: the stress per market value update from the league's forecast errors (E10.00): the 5 %
    quantile of how far the value fell short of a rising or falling forecast, over one update and, spread,
    over two. Never below the starting values STRESS_RISING/STRESS_FALLING: the data may only make it more
    careful, and with fewer than STRESS_MIN_N errors per direction the starting values hold. A better fit
    to the past is no promise about the next updates."""
    out = {"rising": STRESS_RISING, "falling": STRESS_FALLING, "empirical": False, "basis": {}}
    for side, start in (("rising", STRESS_RISING), ("falling", STRESS_FALLING)):
        found = []
        for horizon, updates in (("h1", 1), ("h2", 2)):
            stats = (quality.get(horizon) or {}).get(side) or {}
            p5 = stats.get("error_pct_p5")
            if p5 is not None and (stats.get("n") or 0) >= STRESS_MIN_N:
                found.append(max(-p5 / 100, 0.0) / updates)
                out["basis"][f"{horizon}_{side}"] = {"n": stats["n"], "p5_pct": p5}
        if found:
            out[side] = round(min(max(start, *found), STRESS_MAX), 4)
            out["empirical"] = True
    return out



def updates_between(start: datetime, end: datetime) -> int:
    """Market value updates (22:00 Berlin) after `start` up to `end`."""
    return max(analytics.market_value_day(end) - analytics.market_value_day(start), 0)


def sale_value(c: t.Candidate, ratio: float, scenario: str, updates: int = 0, confidence: float = 1.0,
               stress: dict | None = None) -> int:
    """What selling `c` brings after `updates` market value updates, in a scenario. The forecast of the
    next update (`c.forecast`) is spread over the updates; never below zero. "current" is the valuation of
    2.0 (core.trader.liquidation_value): the value after a falling forecast, no stress."""
    if scenario == "current":
        value = c.value + min(c.forecast, 0)
    elif scenario == "optimistic":
        value = c.value + c.forecast * max(updates, 1)
    elif scenario == "realistic":
        value = c.value + c.forecast * max(updates, 1) * confidence
    else:
        rates = stress or {"rising": STRESS_RISING, "falling": STRESS_FALLING}
        rate = rates["rising"] if c.forecast > 0 else rates["falling"]
        value = (c.value + min(c.forecast, 0)) * (1 - rate * (updates + BUFFER_UPDATES))
    return int(max(value, 0) * ratio)


def liquidation(squad: Sequence[t.Candidate], ratio: float, max_sales: int, bench: int, scenario: str,
                updates: int = 0, confidence: float = 1.0, stress: dict | None = None) -> int:
    """The liquidation of core.trader.liquidation_value (same players, same order, same limits), each sale
    valued in a scenario."""
    remaining = list(squad)
    total = sales = 0
    for p in t.sell_order(squad, 1.0):
        if sales >= max_sales:
            break
        if p.locked or p.in_best or not t.keeps_cover(remaining, p, bench):
            continue
        total += sale_value(p, ratio, scenario, updates, confidence, stress)
        remaining.remove(p)
        sales += 1
    return total


@dataclass(frozen=True)
class Collateral:
    """A sale that pays back the bid on `bid_for` once it is won."""
    bid_for: str # The player bid on
    player_id: str # The player sold: the target itself (profit) or the starter pushed out (lineup)
    kind: str # "self" (E04.04), "replaced" (E04.05) or "rotate" (E06.03)
    value: int # Pessimistic proceeds
    sell_from: datetime # Earliest sale
    sell_until: datetime # Latest sale: the start of the repay phase


def self_collateral(target: t.Candidate, ratio: float, now: datetime, repay_from: datetime | None, stress: dict | None = None) -> Collateral | None:
    """E04.04: a profit target pays back its own bid. It can be sold after the auction ends and the holding
    time of own buys is over; that has to be well before the repay phase."""
    if repay_from is None or target.expires_at is None or not target.fit or target.forecast <= 0:
        return None
    sell_from = target.expires_at + t.MIN_HOLD
    if sell_from + SAFETY_MARGIN > repay_from:
        return None
    value = sale_value(target, ratio, "pessimistic", updates_between(now, repay_from), stress=stress)
    return Collateral(target.player_id, target.player_id, "self", value, sell_from, repay_from) if value > 0 else None


def replaced_collateral(own: Sequence[t.Candidate], target: t.Candidate, replaced_id: str | None, ratio: float, bench: int,
                        now: datetime, repay_from: datetime | None, stress: dict | None = None) -> Collateral | None:
    """E04.05: the starter the target pushes out pays back a lineup bid. Only a player who may be sold once
    the target is there: not locked, and his sale leaves the cover and the eleven as they are with the
    target. Until the auction is won he stays a starter and stays protected."""
    if repay_from is None or target.expires_at is None or replaced_id is None:
        return None
    replaced = next((p for p in own if p.player_id == replaced_id), None)
    if replaced is None or replaced.locked:
        return None
    if target.expires_at + SAFETY_MARGIN > repay_from:
        return None
    with_target = [*own, target]
    without = [p for p in with_target if p.player_id != replaced_id]
    if not t.keeps_cover(with_target, replaced, bench) or t.best_of(without).empty_slots > t.best_of(with_target).empty_slots:
        return None
    value = sale_value(replaced, ratio, "pessimistic", updates_between(now, repay_from), stress=stress)
    return Collateral(target.player_id, replaced_id, "replaced", value, target.expires_at, repay_from) if value > 0 else None


def rotation_collateral(own: Sequence[t.Candidate], target: t.Candidate, held_id: str, ratio: float, bench: int,
                        now: datetime, repay_from: datetime | None, stress: dict | None = None) -> Collateral | None:
    """E06.03: a held profit position pays back a better profit bid. Sold only once the auction is won,
    well before the repay phase; never a locked player, one of the best eleven or the last cover."""
    if repay_from is None or target.expires_at is None or target.expires_at + SAFETY_MARGIN > repay_from:
        return None
    held = next((p for p in own if p.player_id == held_id), None)
    if held is None or held.locked or held.in_best or not t.keeps_cover(own, held, bench):
        return None
    value = sale_value(held, ratio, "pessimistic", updates_between(now, repay_from), stress=stress)
    return Collateral(target.player_id, held_id, "rotate", value, target.expires_at, repay_from) if value > 0 else None


def check_collateral(c: Collateral, own: Sequence[t.Candidate], target: t.Candidate | None, ratio: float, bench: int,
                     now: datetime, repay_from: datetime | None) -> str | None:
    """The risk engine's own check of a claimed collateral (E04.10): rebuilt from the confirmed squad and
    the listing, it must exist and be worth at least what the plan counts on. None when it holds."""
    if target is None or target.player_id != c.bid_for:
        return "FINANCE_PLAN_INVALID"
    if c.kind == "self":
        again = self_collateral(target, ratio, now, repay_from)
    elif c.kind == "replaced":
        again = replaced_collateral(own, target, c.player_id, ratio, bench, now, repay_from)
    elif c.kind == "rotate":
        again = rotation_collateral(own, target, c.player_id, ratio, bench, now, repay_from)
    else:
        return "FINANCE_PLAN_INVALID"
    if again is None or again.player_id != c.player_id or again.value < c.value:
        return "FINANCE_PLAN_INVALID"
    return None


### ===============================================================================
### Balance at the deadline (E04.08)
### ===============================================================================


def sales_until(now: datetime, repay_from: datetime, sales_left_today: int, daily_sales: int) -> int:
    """Sales possible before the repay phase starts: what is left today, then the daily limit of every
    further Berlin day up to that day (rescue sales in the repay phase come on top, no limit)."""
    tz = analytics.MARKET_VALUE_TIMEZONE
    days = max((repay_from.astimezone(tz).date() - now.astimezone(tz).date()).days, 0)
    return max(sales_left_today, 0) + days * max(daily_sales, 0)


def deadline_forecast(budget: int, due_bids: dict[str, int], p_win: dict[str, float | None], reserve: int,
                      capacity: int | None) -> dict:
    """The balance at kick-off. worst: every open bid that ends before the deadline is won; expected: each
    weighted by its chance (unknown chance: won); after_sales: worst plus what pessimistically valued sales
    bring before the repay phase. ok: worst is fine; needs_sales: sales cover it; short: they do not
    (or the capacity is unknown)."""
    worst = budget - sum(due_bids.values())
    expected = budget - int(sum(bid * (p_win.get(pid) if p_win.get(pid) is not None else 1.0) for pid, bid in due_bids.items()))
    after = None if capacity is None else worst + capacity
    status = "ok" if worst >= reserve else "needs_sales" if after is not None and after >= reserve else "short"
    return {"worst": worst, "expected": expected, "capacity": capacity, "after_sales": after, "status": status}


### ===============================================================================
### Repayment over several days (W14.15)
### ===============================================================================


def repayment_plan(squad: Sequence[t.Candidate], ratio: float, bench: int, now: datetime, repay_from: datetime,
                   sales_left_today: int, daily_sales: int, need: int, stress: dict | None = None) -> dict:
    """W14.15: how a minus at kick-off (`need`: what the worst case lacks to the reserve) would be paid back
    before the repay phase, day by day, with the players the liquidation may sell (same order and limits
    as core.trader.liquidation_value) and the daily sales limit. Per sale: the earliest day, the
    recommended one (a falling player at once, a rising one as late as safely possible), the latest safe
    one (SAFETY_MARGIN before the repay phase), its pessimistic and expected proceeds and the debt left.
    `covered` False is the early warning: even every planned sale does not pay it back."""
    tz = analytics.MARKET_VALUE_TIMEZONE
    first_day = now.astimezone(tz).date()
    last_safe = repay_from - SAFETY_MARGIN
    days = (last_safe.astimezone(tz).date() - first_day).days + 1 if last_safe >= now else 0
    capacity = [max(sales_left_today, 0)] + [max(daily_sales, 0)] * max(days - 1, 0) if days > 0 else []
    remaining = list(squad)
    candidates = []
    for p in t.sell_order(squad, 1.0):
        if p.locked or p.in_best or not t.keeps_cover(remaining, p, bench):
            continue
        candidates.append(p)
        remaining.remove(p)
    steps: list[dict] = []
    debt = max(need, 0)
    day_index = 0
    # Prefer repayment with less foregone appreciation when one sale covers the debt.
    eligible = [p for p in candidates if sale_value(p, ratio, "pessimistic", max(days - 1, 0), stress=stress) >= debt]
    if eligible and debt > 0:
        first = min(eligible, key=lambda p: max(p.forecast, 0))
        candidates.remove(first)
        candidates.insert(0, first)
    for p in candidates:
        if debt <= 0:
            break
        while day_index < len(capacity) and capacity[day_index] <= 0:
            day_index += 1
        if day_index >= len(capacity):
            break
        rising = p.forecast > 0
        sale_day = (len(capacity) - 1) if rising else day_index
        while capacity[sale_day] <= 0:
            sale_day -= 1
        capacity[sale_day] -= 1
        when = datetime.combine(first_day + timedelta(days=sale_day), datetime.min.time(), tz)
        updates = updates_between(now, when) if sale_day else 0
        pessimistic = sale_value(p, ratio, "pessimistic", updates, stress=stress)
        expected = sale_value(p, ratio, "realistic", max(updates, 1))
        debt -= pessimistic
        steps.append({"player_id": p.player_id, "earliest": (first_day + timedelta(days=day_index)).isoformat(),
                      "recommended": (first_day + timedelta(days=sale_day)).isoformat(), "latest_safe": last_safe.isoformat(),
                      "pessimistic": pessimistic, "expected": expected, "rising": rising})
    steps.sort(key=lambda s: s["recommended"])
    debt = need
    for step in steps:
        debt -= step["pessimistic"]
        step["debt_after"] = max(debt, 0)
    return {"need": max(need, 0), "covered": debt <= 0, "shortfall": max(debt, 0), "steps": steps,
            "latest_safe": last_safe.isoformat(), "sales_possible": max(sales_left_today, 0) + max(daily_sales, 0) * max(days - 1, 0) if days > 0 else 0}
