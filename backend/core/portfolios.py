"""Shadow portfolios (E09): what other strategies would have made, from virtual money and squads.

Pure functions only: the starting presets (E09.04), the figures of one portfolio (E09.05) and the
comparison of a challenger with the real account over many days (E09.06). The planning, the virtual
execution and the storage are in sync.shadow_portfolios; nothing here talks to Kickbase (S12).
"""

from __future__ import annotations

import random
from collections.abc import Sequence

### Resources (simulation_intensity): portfolios per user and league, and how often each one plans
MAX_PORTFOLIOS = 3
RUN_EVERY_MINUTES = 60
MAX_RUNS_PER_TICK = 2
MAX_PARALLEL_RUNS = 2
TICK_BUDGET_SECONDS = 0.025
### No ranking before this many days with figures; the confidence interval needs them (E09.06)
MIN_DAYS = 14
BOOTSTRAP_SAMPLES = 1000
HISTORY_DAYS = 180

### E09.04: starting points from conservative to the most credit the trader may use under control.
### Each one is a partial strategy configuration on top of the active one, plus flags of its own
PRESETS: dict[str, dict] = {
    "conservative": {"text": "Konservativ: kein Kredit, 2 Mio. Reserve",
                     "config": {"finance": {"max_utilization_pct": 0, "reserve": 2_000_000}}, "flags": {}},
    "balanced": {"text": "Ausgewogen: die Hälfte des freigegebenen Kredits",
                 "config": {"finance": {"max_utilization_pct": 50}}, "flags": {}},
    "max_controlled": {"text": "Maximal kontrolliert: voller Kredit auf pessimistischen Erlösen, bedingte Finanzierung",
                       "config": {"finance": {"max_utilization_pct": 100}},
                       "flags": {"scenario_credit": "live", "conditional_repayment": "live", "upgrade_financing": "live"}},
    "rotation": {"text": "Kapitalrotation und flexible Ersatzbank",
                 "config": {"bench": {"strategy": 1}},
                 "flags": {"capital_rotation": "live", "flexible_bench": "live"}},
}

### What a simulation cannot know, shown next to every figure (E09.05)
LIMITS = [
    "Virtuelle Gebote beeinflussen keine Auktion: Andere Manager hätten anders geboten.",
    "Gewonnen ist ein virtuelles Gebot nur, wenn der bekannte Transferpreis darunter lag; ohne Transfer gilt es als verfallen.",
    "Verkäufe gehen sofort zum Marktwert mal Verkaufsquote, wie beim echten Trader.",
    "Punkte sind die erwarteten Punkte der besten Elf, keine erzielten.",
]


def metrics(history: Sequence[dict], positions: Sequence[dict], ratio: float) -> dict:
    """The figures of one portfolio. `history`: one entry per market value day, oldest first, with
    budget, team_value, net_worth, worst_case and points. `positions`: the virtual trades with status,
    paid, proceeds and value."""
    if not history:
        return {"days": 0}
    start, last = history[0], history[-1]
    worths = [h["net_worth"] for h in history]
    peak, drawdown = worths[0], 0
    for w in worths:
        peak = max(peak, w)
        drawdown = max(drawdown, peak - w)
    sold = [p for p in positions if p["status"] == "sold" and p.get("paid") is not None]
    owned = [p for p in positions if p["status"] == "owned" and p.get("paid") is not None]
    won = sum(1 for p in positions if p["status"] in ("owned", "sold") and p.get("paid") is not None)
    lost = sum(1 for p in positions if p["status"] == "lost")
    days = len(history)
    change = last["net_worth"] - start["net_worth"]
    return {
        "days": days,
        "net_worth": last["net_worth"],
        "change": change,
        "change_pct": round(change / start["net_worth"] * 100, 2) if start["net_worth"] > 0 else None,
        "per_day": int(change / max(days - 1, 1)),
        "realized": sum((p.get("proceeds") or 0) - p["paid"] for p in sold),
        "book": sum(int((p.get("value") or 0) * ratio) - p["paid"] for p in owned),
        "capital_tied": sum(p["paid"] for p in owned),
        "max_drawdown": drawdown,
        "days_in_minus": sum(1 for h in history if h.get("worst_case", 0) < 0),
        "win_rate": round(won / (won + lost), 3) if won + lost else None,
        "turnover": sum(p["paid"] for p in positions if p["status"] in ("owned", "sold") and p.get("paid") is not None)
        + sum(p.get("proceeds") or 0 for p in sold),
        "points": last.get("points"),
        ### W14.23: auctions whose outcome is unknown (tie, unclear transfer): neither won nor lost
        "unknown": sum(1 for p in positions if p["status"] == "unknown"),
        "points_mean": round(sum(h.get("points") or 0 for h in history) / days, 1),
    }


def _daily(history: Sequence[dict]) -> dict[int, int]:
    """The change of the net worth per market value day."""
    return {b["day"]: b["net_worth"] - a["net_worth"] for a, b in zip(history, history[1:], strict=False)}


### W14.11: consecutive days depend on each other (a player held for days); the bootstrap draws blocks
BLOCK_DAYS = 3
### A challenger whose eleven expects this much fewer points is not better, whatever it earns
POINTS_TOLERANCE = 0.03


def _block_means(diffs: list[int], rng: random.Random) -> list[float]:
    """Moving block bootstrap of the mean (blocks of BLOCK_DAYS days, as many as the days need)."""
    n = len(diffs)
    block = min(BLOCK_DAYS, n)
    starts = n - block + 1
    means = []
    for _ in range(BOOTSTRAP_SAMPLES):
        drawn: list[int] = []
        while len(drawn) < n:
            start = rng.randrange(starts)
            drawn.extend(diffs[start:start + block])
        means.append(sum(drawn[:n]) / n)
    return sorted(means)


def compare(champion: Sequence[dict], challenger: Sequence[dict], seed: int = 7, external_moves: int = 0) -> dict:
    """E09.06 with W14.11: the challenger's daily change minus the real account's, on the days both have,
    with a block bootstrap interval (95 %) of the mean, which respects that neighbouring days depend on each
    other. A ranking only from MIN_DAYS on and only when the interval leaves out zero.

    More money alone is not better: the challenger must also have no more days in the minus at kick-off
    risk (worst case below zero) and its eleven must not expect more than POINTS_TOLERANCE fewer points.
    Money the real account got or spent outside the trader (manual transfers, `external_moves`) makes the
    comparison not comparable: shown, never ranked."""
    real, other = _daily(champion), _daily(challenger)
    days = sorted(set(real) & set(other))
    diffs = [other[d] - real[d] for d in days]
    if not diffs:
        return {"days": 0, "ranked": False, "verdict": "zu wenig Daten"}
    mean = sum(diffs) / len(diffs)
    means = _block_means(diffs, random.Random(seed))
    low, high = means[int(BOOTSTRAP_SAMPLES * 0.025)], means[int(BOOTSTRAP_SAMPLES * 0.975) - 1]
    by_day_real = {h["day"]: h for h in champion}
    by_day_other = {h["day"]: h for h in challenger}
    shared = [d for d in days if d in by_day_real and d in by_day_other]
    minus_real = sum(1 for d in shared if by_day_real[d].get("worst_case", 0) < 0)
    minus_other = sum(1 for d in shared if by_day_other[d].get("worst_case", 0) < 0)
    points_real = sum(by_day_real[d].get("points") or 0 for d in shared) / max(len(shared), 1)
    points_other = sum(by_day_other[d].get("points") or 0 for d in shared) / max(len(shared), 1)
    safer = minus_other <= minus_real
    points_ok = points_real <= 0 or points_other >= points_real * (1 - POINTS_TOLERANCE)
    limits: list[str] = []
    if external_moves:
        limits.append(f"{external_moves} Transfers des echten Kontos außerhalb des Traders im Zeitraum")
    if len(diffs) + 1 < MIN_DAYS:
        verdict = f"zu wenig Daten (mindestens {MIN_DAYS} Tage)"
    elif external_moves:
        verdict = "nicht vergleichbar"
    elif low > 0 and safer and points_ok:
        verdict = "besser als echt"
    elif low > 0:
        verdict = "mehr Vermögen, aber " + ("mehr Tage im Minus" if not safer else "weniger erwartete Punkte")
    elif high < 0:
        verdict = "schlechter als echt"
    else:
        verdict = "kein klarer Unterschied"
    return {"days": len(diffs), "mean_daily": int(mean), "ci_low": int(low), "ci_high": int(high), "total": sum(diffs),
            "ranked": verdict in ("besser als echt", "schlechter als echt"), "verdict": verdict,
            "days_in_minus": {"real": minus_real, "challenger": minus_other},
            "points_mean": {"real": round(points_real, 1), "challenger": round(points_other, 1)}, "limits": limits}


def record_day(history: list[dict], entry: dict) -> list[dict]:
    """One entry per market value day: the latest round of a day replaces the earlier one; old days drop."""
    kept = [h for h in history if h["day"] != entry["day"]]
    kept.append(entry)
    kept.sort(key=lambda h: h["day"])
    return kept[-HISTORY_DAYS:]
