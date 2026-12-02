"""Adaptive learning (E10.01, E10.03, E10.05, E10.07): how far to trust what was learned, what to change
in the strategy, and how a learning step is bounded and judged.

Pure functions. The service (sync.learning_assist) gathers the data, shows the proposals, activates an
accepted one as a new configuration version (created_by "learning") and watches it. Nothing here
touches a safety rule or a flag (S14): proposals only name editable schema settings, and the bounded
mode only the few in AUTO_PARAMETERS.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import datetime
from statistics import median

from core import trader as t
from core.shadow_intelligence import EVIDENCE_CLASSES

MIN_DAYS = 14 # Learned values count only after this long (MASTERPLAN §9.3)
MIN_NEAR = 10 # Settled rejected candidates before a proposal about the minimum return
MIN_PROFIT = 10 # Settled paper profit trades
MIN_DIRECTION = 30 # Forecast direction checks
STEP_SHARE = 0.10 # E10.05: at most this share of the old value per automatic step
COOLDOWN_DAYS = 7 # E10.05: between two automatic steps
WATCH_DAYS = 14 # E10.07: observation window after an automatic step
AGE_HALF_LIFE_DAYS = 30
AGE_MIN_SAMPLES = t.MIN_SAMPLES

### E10.05: the only settings the bounded mode may change, and the smallest step of each
AUTO_PARAMETERS: dict[str, float] = {
    "profit.min_roi_pct": 0.5,
    "profit.max_total_share_pct": 1,
    "finance.max_utilization_pct": 1,
}


def _conf(n: float) -> float:
    return round(n / (n + t.MIN_SAMPLES), 3) if n > 0 else 0.0


def age_weighted_n(versions: list[tuple[datetime, dict]], now: datetime, half_life_days: int = AGE_HALF_LIFE_DAYS) -> float:
    """Shadow-only effective sample count from cumulative model snapshots; never gates live behavior."""
    if half_life_days <= 0:
        raise ValueError("half_life_days must be positive")
    previous: float | None = None
    effective = 0.0
    for at, data in sorted(versions, key=lambda item: item[0]):
        count = max(0.0, float(data.get("sample_count", 0)))
        ### Without a prior snapshot the old cumulative baseline is unknown; count only observed deltas.
        delta = 0.0 if previous is None else max(0.0, count - previous)
        previous = count
        age_days = max(0.0, (now - at).total_seconds() / 86400)
        effective += delta * (0.5 ** (age_days / half_life_days))
    return round(effective, 3)


def age_weighted_shadow(versions: list[tuple[datetime, dict]], now: datetime) -> dict[str, object]:
    """Report age-weighted sample counts for shadow comparison; current confidence stays authoritative."""
    def samples(*metrics: str) -> float:
        return age_weighted_n([(at, {"sample_count": sum(float(data.get(metric, 0) or 0) for metric in metrics)})
                               for at, data in versions], now)

    real_auctions = samples("won", "lost")
    paper_auctions = samples("shadow_won", "shadow_lost")
    values = {
        "auctions": round(real_auctions + t.SHADOW_WEIGHT * paper_auctions, 3),
        "forecast": samples("gain_samples"),
        "regret": samples("regret_samples"),
    }
    return {"half_life_days": AGE_HALF_LIFE_DAYS, "minimum_samples": AGE_MIN_SAMPLES,
            "effective_n": values, "trusted": {key: value >= AGE_MIN_SAMPLES for key, value in values.items()},
            "mode": "shadow_only"}


def confidence(state: t.Learned, days: int | None) -> dict[str, dict]:
    """E10.01: per learned value its sample, effective sample (paper trades weigh SHADOW_WEIGHT), a
    confidence 0-1 and whether it is trusted (enough samples and MIN_DAYS of data)."""
    auctions = state.won + state.lost
    effective_auctions = auctions + t.SHADOW_WEIGHT * (state.shadow_won + state.shadow_lost)
    long_enough = days is not None and days >= MIN_DAYS
    out = {
        "extra": {"value": [round(x, 3) for x in state.extra], "n": auctions, "effective_n": effective_auctions,
                  "text": "Gebotsaufschlag je Preisklasse"},
        "min_margin": {"value": state.min_margin, "n": auctions, "effective_n": effective_auctions,
                       "text": "Mindestmarge eines Gewinnkaufs"},
        "gain_scale": {"value": round(state.gain_scale, 3), "n": state.gain_samples, "effective_n": state.gain_samples,
                       "text": "Vertrauen in die Marktwertprognose"},
        "swap_edge": {"value": state.swap_edge, "n": state.regret_samples, "effective_n": state.regret_samples,
                      "text": "Vorsprung für einen Platz-Tausch"},
    }
    for entry in out.values():
        entry["confidence"] = _conf(entry["effective_n"])
        entry["trusted"] = entry["effective_n"] >= t.MIN_SAMPLES and long_enough
    ### W14.12: the bid height is learned per price class, so it is trusted per class
    out["extra"]["classes"] = [{"n": n, "confidence": _conf(n), "trusted": n >= t.MIN_SAMPLES and long_enough} for n in state.class_n]
    return out


def gated(state: t.Learned, days: int | None) -> t.Learned:
    """E10.01 (flag learning_confidence): a value below its minimum sample or before MIN_DAYS is shown
    but not used; the trader plans with its starting value instead. The forecast trust is gated already."""
    trust = confidence(state, days)
    classes = trust["extra"]["classes"]
    return replace(
        state,
        ### W14.12: each price class on its own sample; a class without one keeps the starting markup
        extra=tuple(x if classes[i]["trusted"] else t.START_EXTRA for i, x in enumerate(state.extra)),
        min_margin=state.min_margin if trust["min_margin"]["trusted"] else t.START_MARGIN,
        swap_edge=state.swap_edge if trust["swap_edge"]["trusted"] else t.START_SWAP_EDGE,
    )


def margin_bias(state: t.Learned, opts: t.Options) -> dict | None:
    """E10.01: the learned minimum margin was learned while sales were counted at 90 %. With a higher
    sale ratio now it may be too high; then a reset is proposed (only an admin may import learned values)."""
    if opts.sell_ratio > 90 and state.min_margin > t.START_MARGIN and state.shadow_won + state.won > 0:
        return {"value": state.min_margin, "start": t.START_MARGIN,
                "text": f"Die gelernte Mindestmarge ({state.min_margin:,} €) entstand mit einer Verkaufsquote von 90 %; "
                        f"bei {opts.sell_ratio} % ist sie vermutlich zu hoch. Vorschlag: auf {t.START_MARGIN:,} € zurücksetzen."}
    return None


### W14.08: why a candidate was passed on, grouped into what a setting could change
CAUSES: dict[str, tuple[str, ...]] = {
    "return": ("ROI_BELOW_MIN", "MARGIN_BELOW_MIN"),
    "money": ("BUDGET", "PROFIT_ROOM"),
    "forecast": ("NO_RISING_FORECAST", "FORECAST_PAUSE"),
}
REAL_WEIGHT, HYPOTHETICAL_WEIGHT = 1.0, 0.5


def evidence(observations: list[dict]) -> dict[str, dict]:
    """W14.08: per cause what the passed-on candidates did afterwards. An observation is one auction
    (already deduplicated by the caller): `kind` missed (it would have made money), avoided (it would have
    lost), or anything else (unknown, lost, no buyer: not counted); `real` outcomes weigh 1, hypothetical
    ones 0.5; only financeable ones (finance "feasible", or "unknown" for older paper trades) count as
    chances the setting could have taken. Correlations, not causes: the text says so."""
    out: dict[str, dict] = {}
    for cause, codes in CAUSES.items():
        rows = [o for o in observations if o.get("reason") in codes and o.get("kind") in ("missed", "avoided")
                and o.get("finance") in ("feasible", "unknown") and o.get("net") is not None]
        weight = sum(REAL_WEIGHT if o.get("real") else HYPOTHETICAL_WEIGHT for o in rows)
        missed = sum(REAL_WEIGHT if o.get("real") else HYPOTHETICAL_WEIGHT for o in rows if o["kind"] == "missed")
        out[cause] = {
            "n": len(rows), "effective_n": round(weight, 1), "missed_share": round(missed / weight, 3) if weight else None,
            "median_net": median([o["net"] for o in rows]) if rows else None,
            "sources": {s: sum(1 for o in rows if o.get("source") == s) for s in ("analysis", "paper")},
            ### W15.07: what the counted outcomes rest on
            "evidence": {e: sum(1 for o in rows if o.get("evidence", "unknown") == e) for e in EVIDENCE_CLASSES},
            "unfinanceable": sum(1 for o in observations if o.get("reason") in codes and o.get("finance") == "infeasible"),
        }
    return out


def proposals(opts: t.Options, state: t.Learned, inputs: dict) -> list[dict]:
    """E10.03: proposed changes, each with the setting, old -> new, the expected benefit, the risk and
    the data behind it. `inputs`: learned_sell_ratio, sales (instant sales seen), near (results of
    rejected candidates followed on paper), profit (results of paper profit trades), forecast (h1 quality)."""
    found: list[dict] = []
    roi = opts.min_roi
    near = [r for r in inputs.get("near") or [] if r is not None]
    profit = [r for r in inputs.get("profit") or [] if r is not None]
    forecast = inputs.get("forecast") or {}
    ratio = inputs.get("learned_sell_ratio")
    if ratio is not None and ratio >= 0.99 and opts.sell_ratio < 100 and (inputs.get("sales") or 0) >= 5:
        found.append({
            "id": "sell-ratio", "path": "finance.sell_ratio_pct", "before": opts.sell_ratio, "after": 100,
            "benefit": f"Sofortverkäufe brachten {ratio:.0%} des Marktwerts; mit {opts.sell_ratio} % rechnet der Trader Gewinne kleiner als sie sind.",
            "risk": "Fallen Verkaufserlöse künftig unter den Marktwert, wird ein Gewinn überschätzt.",
            "basis": {"n": inputs.get("sales")},
        })
    returns = (inputs.get("evidence") or {}).get("return")
    if returns is not None:
        ### W14.08: shadow intelligence 2.0 and the older paper trades, one observation per auction
        if returns["effective_n"] >= MIN_NEAR and (returns["missed_share"] or 0) >= 0.6 and (returns["median_net"] or 0) > 0 and roi > 0:
            found.append({
                "id": "roi-lower", "path": "profit.min_roi_pct", "before": roi, "after": max(0.0, round(roi - 1.0, 1)),
                "benefit": (f"Wegen Rendite oder Marge abgelehnt und finanzierbar: {returns['n']} Auktionen, davon {returns['missed_share']:.0%} "
                            f"(gewichtet) später mit Gewinn, Median {returns['median_net']:+,.0f} €. Ein Zusammenhang, kein Beweis."),
                "risk": "Mehr Käufe mit kleinerem Puffer; ein schwächerer Markt trifft sie zuerst.",
                "basis": {"n": returns["n"], "effective_n": returns["effective_n"], "sources": returns["sources"]},
            })
    elif len(near) >= MIN_NEAR:
        good = [r for r in near if r > 0]
        if len(good) / len(near) >= 0.6 and median(near) > 0 and roi > 0:
            after = max(0.0, round(roi - 1.0, 1))
            found.append({
                "id": "roi-lower", "path": "profit.min_roi_pct", "before": roi, "after": after,
                "benefit": f"{len(good)} von {len(near)} abgelehnten Kandidaten hätten im Median {median(near):+,.0f} € gebracht.",
                "risk": "Mehr Käufe mit kleinerem Puffer; ein schwächerer Markt trifft sie zuerst.",
                "basis": {"n": len(near)},
            })
    money = (inputs.get("evidence") or {}).get("money")
    if money is not None and money["unfinanceable"] >= MIN_NEAR and opts.credit_utilization < 100:
        ### Not financeable is no chance the trader could have taken; at most a hint that more credit was wanted
        found.append({
            "id": "credit-hint", "path": "finance.max_utilization_pct", "before": opts.credit_utilization,
            "after": min(100, opts.credit_utilization + 10),
            "benefit": f"{money['unfinanceable']} Kandidaten scheiterten am Geld. Ob mehr Kredit sie wert gewesen wäre, zeigen die Daten nicht.",
            "risk": "Mehr Kredit heißt mehr Verkäufe vor dem Spieltag, wenn Gebote gewinnen.",
            "basis": {"n": money["unfinanceable"]}, "hint": True,
        })
    if len(profit) >= MIN_PROFIT and median(profit) < 0:
        found.append({
            "id": "roi-higher-paper", "path": "profit.min_roi_pct", "before": roi, "after": round(roi + 2.0, 1),
            "benefit": f"Die Gewinnkäufe auf Papier verloren im Median {median(profit):,.0f} € ({len(profit)} abgerechnet).",
            "risk": "Weniger Gewinnkäufe.", "basis": {"n": len(profit)},
        })
    rate, n = forecast.get("hit_rate"), forecast.get("direction_n") or 0
    if rate is not None and n >= MIN_DIRECTION and rate < 0.6:
        found.append({
            "id": "roi-higher-forecast", "path": "profit.min_roi_pct", "before": roi, "after": round(roi + 2.0, 1),
            "benefit": f"Die Prognose traf die Richtung nur in {rate:.0%} von {n} Fällen; ein höherer Puffer schützt vor Fehlkäufen.",
            "risk": "Weniger Gewinnkäufe.", "basis": {"n": n},
        })
    ### Two proposals on the same setting: the more cautious one (higher minimum return) wins. W14.12: when
    ### they point in opposite directions the data contradict each other; shown, never applied automatically
    by_path: dict[str, dict] = {}
    conflicts: set[str] = set()
    for p in found:
        current = by_path.get(p["path"])
        if current is not None and (p["after"] - p["before"]) * (current["after"] - current["before"]) < 0:
            conflicts.add(p["path"])
        if current is None or (p["path"] == "profit.min_roi_pct" and p["after"] > current["after"]):
            by_path[p["path"]] = p
    out = list(by_path.values())
    for p in out:
        p["conflict"] = p["path"] in conflicts
        if p["conflict"]:
            p["risk"] += " Andere Daten sprechen für die Gegenrichtung."
        p["auto_allowed"] = p["path"] in AUTO_PARAMETERS and not p.get("hint") and not p["conflict"]
    return out


def bounded(path: str, before: float, after: float) -> float | None:
    """E10.05: one automatic step towards `after`, at most STEP_SHARE of the old value (at least the
    setting's smallest step). None for a setting the bounded mode may not change or no change."""
    unit = AUTO_PARAMETERS.get(path)
    if unit is None or after == before:
        return None
    limit = max(abs(before) * STEP_SHARE, unit)
    step = max(-limit, min(limit, after - before))
    value = before + step
    ### On the setting's grid, never past the target
    value = math.floor(value / unit) * unit if step > 0 else math.ceil(value / unit) * unit
    value = min(value, after) if step > 0 else max(value, after)
    if isinstance(before, int) and float(unit).is_integer():
        value = int(value)
    return None if value == before else round(value, 3)


def judge(comparison: dict, days: int) -> str:
    """E10.07: after an automatic step the real account (with the change) is compared with a reference
    portfolio that kept the old configuration. "rollback" when the reference is clearly better after
    the window, "keep" when the window passed without that, else "watch"."""
    if days < WATCH_DAYS:
        return "watch"
    ### W14.04: without enough comparable days the step is neither good nor bad
    verdict = str(comparison.get("verdict", ""))
    if verdict.startswith("zu wenig Daten") or verdict == "nicht vergleichbar":
        return "unassessable"
    return "rollback" if comparison.get("verdict") == "besser als echt" else "keep"


def choose_hold(projection: tuple[int, ...] | list[int], max_updates: int) -> tuple[int, int] | None:
    """E06.01: the holding time (market value updates) with the best forecast gain per update, at most
    `max_updates` (the updates left before the repay phase). None without a rising forecast."""
    best: tuple[int, int] | None = None
    for h, gain in enumerate(projection[:max(max_updates, 0)], start=1):
        if gain > 0 and (best is None or gain / h > best[1] / best[0]):
            best = (h, gain)
    return best
