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

import bisect
import random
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
    buyer: str | None = None # Manager id (or name for old transfers) of the winner, for the profiles (E07.03)
    buyer_name: str | None = None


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


@dataclass(frozen=True)
class Prepared:
    """W14.17: the auctions of a league at one moment, sorted by markup with cumulative age weights, for
    the league and per price class. p_win_v2 asks it once per bid of the grid: a binary search instead of
    weighing every auction again."""
    league: tuple[tuple[float, ...], tuple[float, ...]]
    classes: dict[int, tuple[tuple[float, ...], tuple[float, ...]]]
    count: int

    def p_win(self, value: int, share: float) -> float | None:
        if self.count < t.MIN_AUCTIONS:
            return None
        league, _ = _below(self.league, share)
        in_class, w = _below(self.classes.get(coach.price_class(value), ((), ())), share)
        mix = w / (w + CLASS_PRIOR)
        return mix * in_class + (1 - mix) * league


def _cumulative(pairs: list[tuple[float, float]]) -> tuple[tuple[float, ...], tuple[float, ...]]:
    pairs.sort()
    markups, sums, total = [], [], 0.0
    for markup, weight in pairs:
        total += weight
        markups.append(markup)
        sums.append(total)
    return tuple(markups), tuple(sums)


def _below(prepared: tuple[tuple[float, ...], tuple[float, ...]], share: float) -> tuple[float, float]:
    markups, sums = prepared
    if not sums:
        return 0.0, 0.0
    index = bisect.bisect_left(markups, share - 1e-9)
    total = sums[-1]
    return ((sums[index - 1] if index else 0.0) / total if total else 0.0), total


def prepare(rows: Sequence[Auction], now: datetime) -> Prepared:
    """W14.17: the age weights of every auction once per round."""
    weighted = [(a.markup, 0.5 ** (max((now - a.date).total_seconds(), 0) / 86_400 / HALF_LIFE_DAYS), coach.price_class(a.value)) for a in rows]
    classes: dict[int, list[tuple[float, float]]] = {}
    for markup, weight, klass in weighted:
        classes.setdefault(klass, []).append((markup, weight))
    return Prepared(_cumulative([(m, w) for m, w, _ in weighted]), {k: _cumulative(v) for k, v in classes.items()}, len(rows))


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


### ===============================================================================
### Opponents (E07.03) and timing (E07.05): only what the league's transfers show
### ===============================================================================

PROFILE_MIN = 5 # Purchases before a manager gets a profile
SIGNIFICANCE_SAMPLES = 1000


def profiles(rows: Sequence[Auction], now: datetime) -> list[dict]:
    """E07.03: per rival manager what he did, from the won auctions only: how often he bought, how much
    he paid on top (median, upper quartile), in which price classes, and when last. No balances and no
    intentions are guessed. Below PROFILE_MIN purchases only the count is shown."""
    by_buyer: dict[str, list[Auction]] = {}
    for a in rows:
        if a.buyer:
            by_buyer.setdefault(a.buyer, []).append(a)
    total = sum(len(v) for v in by_buyer.values()) or 1
    out = []
    for buyer, bought in by_buyer.items():
        markups = sorted(a.markup for a in bought)
        last = max(a.date for a in bought)
        entry = {"buyer": buyer, "name": next((a.buyer_name for a in bought if a.buyer_name), None), "n": len(bought),
                 "share": round(len(bought) / total, 3), "last": last.isoformat(),
                 "recent_30_days": sum(1 for a in bought if a.date >= now - timedelta(days=30)), "profile": len(bought) >= PROFILE_MIN}
        if entry["profile"]:
            classes: dict[int, int] = {}
            for a in bought:
                classes[coach.price_class(a.value)] = classes.get(coach.price_class(a.value), 0) + 1
            entry.update(median=round(_quantile(markups, 0.5) or 0, 4), p75=round(_quantile(markups, 0.75) or 0, 4),
                         price_classes=classes)
        out.append(entry)
    return sorted(out, key=lambda e: -e["n"])


def _median_gap_interval(inside: Sequence[float], outside: Sequence[float], seed: int) -> tuple[float, float, float]:
    rng = random.Random(seed)
    gaps = []
    for _ in range(SIGNIFICANCE_SAMPLES):
        a = sorted(rng.choice(inside) for _ in inside)
        b = sorted(rng.choice(outside) for _ in outside)
        gaps.append(a[len(a) // 2] - b[len(b) // 2])
    gaps.sort()
    point = sorted(inside)[len(inside) // 2] - sorted(outside)[len(outside) // 2]
    return point, gaps[int(SIGNIFICANCE_SAMPLES * 0.025)], gaps[int(SIGNIFICANCE_SAMPLES * 0.975) - 1]


def timing(rows: Sequence[Auction]) -> dict:
    """E07.05: does the part of the day or the weekday an auction ends change what winners pay on top?
    Per group the median markup against all other auctions, with a bootstrap interval (95 %); a group
    is only called cheaper or dearer when the interval leaves out zero and both sides have THIN auctions.
    The remaining time when others bid is not in the transfers, so it is not judged."""
    tz = analytics.MARKET_VALUE_TIMEZONE
    keys = {"daypart": lambda a: daypart(a.date),
            "weekday": lambda a: ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[a.date.astimezone(tz).weekday()]}
    out: dict[str, dict] = {}
    recommendations = []
    for name, key in keys.items():
        groups: dict[str, list[float]] = {}
        for a in rows:
            groups.setdefault(key(a), []).append(a.markup)
        cells = {}
        for index, (label, inside) in enumerate(sorted(groups.items())):
            outside = [a.markup for a in rows if key(a) != label]
            if len(inside) < THIN or len(outside) < THIN:
                cells[label] = {"n": len(inside), "verdict": "zu wenig Daten"}
                continue
            point, low, high = _median_gap_interval(inside, outside, seed=index + 1)
            verdict = "günstiger" if high < 0 else "teurer" if low > 0 else "kein klarer Unterschied"
            cells[label] = {"n": len(inside), "gap": round(point, 4), "low": round(low, 4), "high": round(high, 4), "verdict": verdict}
            if verdict == "günstiger":
                recommendations.append(f"{label}: Gewinner zahlten {abs(point):.1%} weniger Aufschlag")
        out[name] = cells
    return {**out, "recommendations": recommendations,
            "note": "Nur Endzeitpunkte der Auktionen sind bekannt; wann andere geboten haben, zeigen die Transfers nicht."}
