"""Auctions of a league: statistics (E07.01) and a calibrated chance to win (E07.02).

Data: every purchase from Kickbase another manager of the league won, with the market value when the
auction started and the markup the winner paid (price / value - 1). Auctions nobody bid on and the bids
that lost are not in the data, so every number here describes winners only; nothing about the rivals'
balances or intentions is assumed.

Model v1 (2.0, core.trader.win_probability): the share of won auctions whose markup was below the bid's,
in the player's price class when it has 8 auctions, else in the whole league, every auction alike.
Model v2: the same idea, but recent auctions count more (half-life 30 days), and the price class is mixed
with the league by how much data it has instead of an all-or-nothing switch. v2 is only used when it
predicts the later auctions of the league better than v1 (time-split check, Brier score).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from core import analytics, coach
from core import trader as t

HALF_LIFE_DAYS = 30
CLASS_PRIOR = 10 # Auctions of the price class that weigh as much as the whole league
THIN = 8 # Fewer auctions than this in a cell: shown, marked thin
GRID = tuple(i / 100 for i in range(0, 31, 2)) # Markups the check asks about: 0 % to 30 %
DAYPARTS = ((0, "nachts"), (6, "morgens"), (12, "mittags"), (18, "abends"))


@dataclass(frozen=True)
class Auction:
    date: datetime # When the auction ended (the transfer)
    value: int # Market value when it started
    markup: float # What the winner paid on top, as a share of the value
    position: int | None = None


def _quantile(values: Sequence[float], share: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(int(len(ordered) * share), len(ordered) - 1)], 4)


def _cell(markups: Sequence[float]) -> dict:
    return {
        "n": len(markups), "thin": len(markups) < THIN, "median": _quantile(markups, 0.5), "p25": _quantile(markups, 0.25),
        "p75": _quantile(markups, 0.75), "p90": _quantile(markups, 0.9),
        "at_value": round(sum(1 for m in markups if m <= 0.001) / len(markups), 3) if markups else None,
    }


def daypart(moment: datetime) -> str:
    hour = moment.astimezone(analytics.MARKET_VALUE_TIMEZONE).hour
    return [name for start, name in DAYPARTS if hour >= start][-1]


def stats(rows: Sequence[Auction], now: datetime) -> dict:
    """E07.01: the markups winners paid, overall and per price class, position, weekday and part of the day
    (Berlin), and the last 45 days next to the time before."""
    def group(key: Callable[[Auction], object]) -> dict:
        found: dict[str, list[float]] = {}
        for a in rows:
            found.setdefault(str(key(a)), []).append(a.markup)
        return {k: _cell(v) for k, v in sorted(found.items())}

    tz = analytics.MARKET_VALUE_TIMEZONE
    recent = now - timedelta(days=45)
    return {
        "all": _cell([a.markup for a in rows]),
        "price_class": group(lambda a: coach.price_class(a.value)),
        "position": group(lambda a: a.position if a.position is not None else "unbekannt"),
        "weekday": group(lambda a: ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[a.date.astimezone(tz).weekday()]),
        "daypart": group(lambda a: daypart(a.date)),
        "recent_45_days": _cell([a.markup for a in rows if a.date >= recent]),
        "before": _cell([a.markup for a in rows if a.date < recent]),
    }


### ===============================================================================
### Chance to win (E07.02)
### ===============================================================================


def p_win_v1(rows: Sequence[Auction], value: int, share: float) -> float | None:
    """Model v1, exactly as 2.0 (price class with 8 auctions, else the league; a tie is lost)."""
    markups = t.winning_markups([(a.value, a.markup) for a in rows], value)
    if len(markups) < t.MIN_AUCTIONS:
        return None
    return sum(1 for m in markups if m < share - 1e-9) / len(markups)


def p_win_v2(rows: Sequence[Auction], value: int, share: float, now: datetime) -> float | None:
    """Model v2: weighted by age (half-life HALF_LIFE_DAYS), the price class mixed with the league by its
    weight (w / (w + CLASS_PRIOR)). None with fewer than 8 auctions in the league."""
    if len(rows) < t.MIN_AUCTIONS:
        return None
    klass = coach.price_class(value)

    def weight(a: Auction) -> float:
        return 0.5 ** (max((now - a.date).total_seconds(), 0) / 86_400 / HALF_LIFE_DAYS)

    def cdf(sample: Sequence[Auction]) -> tuple[float, float]:
        total = sum(weight(a) for a in sample)
        below = sum(weight(a) for a in sample if a.markup < share - 1e-9)
        return (below / total if total else 0.0), total

    league, _ = cdf(rows)
    same = [a for a in rows if coach.price_class(a.value) == klass]
    in_class, w = cdf(same) if same else (0.0, 0.0)
    mix = w / (w + CLASS_PRIOR)
    return mix * in_class + (1 - mix) * league


def evaluate(rows: Sequence[Auction], test_share: float = 0.3) -> dict:
    """The time-split check: both models learn from the older auctions and predict the newer ones; for
    every newer auction and every markup of GRID, "would a bid with that markup have won" (the winner
    paid less). Brier score, lower is better. Too few auctions: no verdict."""
    ordered = sorted(rows, key=lambda a: a.date)
    cut = int(len(ordered) * (1 - test_share))
    train, test = ordered[:cut], ordered[cut:]
    result = {"n_train": len(train), "n_test": len(test), "brier_v1": None, "brier_v2": None, "v2_better": False}
    if len(train) < t.MIN_AUCTIONS or len(test) < 5:
        return result
    scores = {"v1": [], "v2": []}
    for a in test:
        for share in GRID:
            outcome = 1.0 if a.markup < share - 1e-9 else 0.0
            for name, p in (("v1", p_win_v1(train, a.value, share)), ("v2", p_win_v2(train, a.value, share, a.date))):
                scores[name].append(((p if p is not None else 0.0) - outcome) ** 2)
    result["brier_v1"] = round(sum(scores["v1"]) / len(scores["v1"]), 5)
    result["brier_v2"] = round(sum(scores["v2"]) / len(scores["v2"]), 5)
    result["v2_better"] = result["brier_v2"] < result["brier_v1"]
    return result
