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
        "points_mean": round(sum(h.get("points") or 0 for h in history) / days, 1),
    }


def _daily(history: Sequence[dict]) -> dict[int, int]:
    """The change of the net worth per market value day."""
    return {b["day"]: b["net_worth"] - a["net_worth"] for a, b in zip(history, history[1:], strict=False)}


def compare(champion: Sequence[dict], challenger: Sequence[dict], seed: int = 7) -> dict:
    """E09.06: the challenger's daily change minus the real account's, on the days both have, with a
    bootstrap interval (95 %) of the mean. A ranking only from MIN_DAYS on and only when the interval
    leaves out zero; before that the difference is shown, not judged."""
    real, other = _daily(champion), _daily(challenger)
    days = sorted(set(real) & set(other))
    diffs = [other[d] - real[d] for d in days]
    if not diffs:
        return {"days": 0, "ranked": False, "verdict": "zu wenig Daten"}
    mean = sum(diffs) / len(diffs)
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(BOOTSTRAP_SAMPLES))
    low, high = means[int(BOOTSTRAP_SAMPLES * 0.025)], means[int(BOOTSTRAP_SAMPLES * 0.975) - 1]
    if len(diffs) + 1 < MIN_DAYS:
        verdict = f"zu wenig Daten (mindestens {MIN_DAYS} Tage)"
    elif low > 0:
        verdict = "besser als echt"
    elif high < 0:
        verdict = "schlechter als echt"
    else:
        verdict = "kein klarer Unterschied"
    return {"days": len(diffs), "mean_daily": int(mean), "ci_low": int(low), "ci_high": int(high),
            "total": sum(diffs), "ranked": len(diffs) + 1 >= MIN_DAYS and (low > 0 or high < 0), "verdict": verdict}


def record_day(history: list[dict], entry: dict) -> list[dict]:
    """One entry per market value day: the latest round of a day replaces the earlier one; old days drop."""
    kept = [h for h in history if h["day"] != entry["day"]]
    kept.append(entry)
    kept.sort(key=lambda h: h["day"])
    return kept[-HISTORY_DAYS:]
