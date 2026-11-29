"""Offline: data coverage, age calibration and the strategy backtest (E11.01) from an autotrader export.

    python -I tools/autotrader/learning_data.py export.json [export2.json ...]

Reads only the JSON export (no database, no Kickbase, nothing written). Needs the section "learning_data"
of exports from the W14 follow-up on; older exports give a coverage report that says what is missing.

1. coverage: days of rounds, decision snapshots and how many are settled, learned-state versions, forecast
   observations, decided real and paper auctions.
2. age calibration (W14.28): which half-life of the age weighting predicts the next auction outcomes best,
   walk-forward (each outcome predicted only from earlier ones), Brier score per candidate. A recommendation
   only with at least AGE_MIN_EVENTS outcomes over AGE_MIN_DAYS days and a clear gain over no weighting.
   It is never applied by this tool.
3. backtest (E11.01): whole strategies (minimum return, minimum margin) replayed on the decision snapshots
   as market state; the outcome of a bid is the settled analysis (standard bid won or lost, proceeds after
   two updates). The strategy is chosen on the first half of the days and judged on the second half, so the
   choice is not fitted to what it is judged on. Reproducible (fixed seed). With fewer than
   BACKTEST_MIN_DAYS days or BACKTEST_MIN_DECIDED settled snapshots it reports "zu wenig Daten".

Paper outcomes are hypothetical: they show what a bid would have brought, never realized money.
"""

from __future__ import annotations

import json
import random
import sys
from datetime import datetime

AGE_CANDIDATES = (7, 14, 30, 60, None) # Half-lives in days; None: no age weighting
AGE_MIN_EVENTS = 50
AGE_MIN_DAYS = 14
AGE_MIN_GAIN = 0.005 # Brier points the best half-life must beat no weighting by
AGE_WARMUP = 10
BACKTEST_MIN_DAYS = 14
BACKTEST_MIN_DECIDED = 100
BOOTSTRAP = 1000
SEED = 7


def _time(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value) # Python 3.11+ reads a trailing "Z"


def _span_days(times: list[datetime]) -> float:
    return (max(times) - min(times)).total_seconds() / 86400 if len(times) > 1 else 0.0


def _settled(snapshot: dict) -> str | None:
    analysis = snapshot.get("analysis") or {}
    return ((analysis.get("result") or {}).get("outcomes") or {}).get("standard")


def coverage(export: dict) -> dict:
    data = export.get("learning_data")
    rounds = [t for t in (_time(r.get("at")) for r in export.get("rounds") or []) if t]
    out = {
        "league_id": export.get("league_id"),
        "rounds": len(rounds), "round_days": round(_span_days(rounds), 1) if rounds else 0,
        "decided_real_bids": sum(1 for t in export.get("trades") or [] if t.get("kind") == "bid" and t.get("status") in ("won", "lost")),
        "decided_paper_buys": sum(1 for s in export.get("shadows") or [] if s.get("kind") == "buy" and s.get("status") in ("holding", "done", "lost")),
        "learning_data": data is not None,
    }
    if data is None:
        out["missing"] = "Export ohne learning_data (vor dem W14-Nachtrag): keine Snapshots, Lernversionen oder Prognose-Beobachtungen"
        return out
    snaps = data.get("snapshots") or []
    seen = [t for t in (_time(s.get("first_seen")) for s in snaps) if t]
    settled = [s for s in snaps if _settled(s) in ("won", "lost", "no_buyer")]
    out.update({
        "snapshots": len(snaps), "snapshots_settled": len(settled),
        "snapshot_days": len({t.date() for t in seen}),
        "model_versions": len(data.get("model_versions") or []),
        "forecast_observations": len(data.get("forecast_observations") or []),
        "capped": {k: len(data.get(k) or []) >= v for k, v in (data.get("limits") or {}).items()},
    })
    return out


def auction_outcomes(export: dict) -> list[tuple[datetime, int, str]]:
    """Every decided auction once, oldest first: real bids, else the settled snapshot of that auction, else
    the paper buy. (time, won 1 / lost 0, source)."""
    out: list[tuple[datetime, int, str]] = []
    real_keys = set()
    for t in export.get("trades") or []:
        at = _time(t.get("at"))
        if t.get("kind") == "bid" and t.get("status") in ("won", "lost") and at:
            out.append((at, 1 if t["status"] == "won" else 0, "real"))
            real_keys.add((t.get("player_id"), at.date()))
    for s in (export.get("learning_data") or {}).get("snapshots") or []:
        at, outcome = _time(s.get("first_seen")), _settled(s)
        if at and outcome in ("won", "lost") and (s.get("player_id"), at.date()) not in real_keys:
            out.append((at, 1 if outcome == "won" else 0, "snapshot"))
            real_keys.add((s.get("player_id"), at.date()))
    for s in export.get("shadows") or []:
        at = _time(s.get("at"))
        if s.get("kind") == "buy" and s.get("status") in ("holding", "done", "lost") and at and (s.get("player_id"), at.date()) not in real_keys:
            out.append((at, 0 if s["status"] == "lost" else 1, "paper"))
    return sorted(out)


def calibrate_half_life(events: list[tuple[datetime, int, str]]) -> dict:
    """Walk-forward Brier score of the age-weighted win rate per half-life (prior 0.5 with weight 1)."""
    scores = {}
    for half in AGE_CANDIDATES:
        errors = []
        for i in range(AGE_WARMUP, len(events)):
            at = events[i][0]
            weight = total = 0.0
            for past_at, won, _ in events[:i]:
                w = 1.0 if half is None else 0.5 ** ((at - past_at).total_seconds() / 86400 / half)
                weight += w
                total += w * won
            p = (0.5 + total) / (1.0 + weight)
            errors.append((p - events[i][1]) ** 2)
        scores["none" if half is None else str(half)] = round(sum(errors) / len(errors), 4) if errors else None
    times = [e[0] for e in events]
    scored = len(events) - AGE_WARMUP if len(events) > AGE_WARMUP else 0
    ready = scored >= AGE_MIN_EVENTS and _span_days(times) >= AGE_MIN_DAYS
    best = min((k for k in scores if scores[k] is not None), key=lambda k: scores[k], default=None)
    gain = round(scores["none"] - scores[best], 4) if best and scores.get("none") is not None else None
    if not ready:
        verdict = f"zu wenig Daten: {scored} bewertbare Ausgänge über {_span_days(times):.1f} Tage (nötig {AGE_MIN_EVENTS} über {AGE_MIN_DAYS})"
    elif best == "none" or (gain or 0) < AGE_MIN_GAIN:
        verdict = "keine Altersgewichtung: kein klarer Vorteil"
    else:
        verdict = f"Halbwertszeit {best} Tage empfohlen (Brier −{gain}); Freigabe durch den Nutzer"
    return {"events": len(events), "scored": scored, "days": round(_span_days(times), 1),
            "sources": {s: sum(1 for e in events if e[2] == s) for s in ("real", "snapshot", "paper")},
            "brier": scores, "best": best, "gain_vs_none": gain, "ready": ready, "verdict": verdict}


def _decide(snapshot: dict, strategy: dict) -> bool:
    """Would the strategy have bid? Only on what the snapshot knew: the net at the minimum bid, the minimum
    bid and whether the money was there (cap)."""
    net, low = snapshot.get("net_at_min"), snapshot.get("min_bid")
    inputs = (snapshot.get("analysis") or {}).get("inputs") or {}
    bid, cap = (inputs.get("bids") or {}).get("standard"), inputs.get("cap")
    if net is None or not low or bid is None:
        return False
    if strategy.get("financeable", True) and (cap is None or bid > cap):
        return False
    return net >= strategy["min_margin"] and net / low * 100 >= strategy["min_roi_pct"]


def _result(snapshot: dict) -> int | None:
    """Hypothetical net of the standard bid: won -> proceeds after two updates minus the bid; lost or no
    buyer -> 0; unknown -> None (left out, never counted as a gain or a loss)."""
    analysis = snapshot.get("analysis") or {}
    outcome = _settled(snapshot)
    if outcome in ("lost", "no_buyer"):
        return 0
    bid = ((analysis.get("inputs") or {}).get("bids") or {}).get("standard")
    proceeds = ((analysis.get("result") or {}).get("exits") or {}).get("hold_2")
    if outcome == "won" and bid is not None and proceeds is not None:
        return proceeds - bid
    return None


def _run(snapshots: list[dict], strategy: dict) -> dict:
    per_day: dict[str, int] = {}
    bids = won = unknown = 0
    for s in snapshots:
        if not _decide(s, strategy):
            continue
        result = _result(s)
        if result is None:
            unknown += 1
            continue
        bids += 1
        won += 1 if _settled(s) == "won" else 0
        day = (_time(s.get("first_seen")) or datetime.min).date().isoformat()
        per_day[day] = per_day.get(day, 0) + result
    days = sorted(per_day)
    values = [per_day[d] for d in days]
    rng = random.Random(SEED)
    means = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(BOOTSTRAP)) if values else []
    return {"strategy": strategy["name"], "bids": bids, "won": won, "unknown_left_out": unknown, "net_hypothetical": sum(values),
            "per_day": round(sum(values) / len(values)) if values else None,
            "ci_per_day": [round(means[int(BOOTSTRAP * 0.025)]), round(means[int(BOOTSTRAP * 0.975) - 1])] if means else None}


def strategies(export: dict) -> list[dict]:
    """The league's own settings and variants around them."""
    roi = float((export.get("options") or {}).get("min_roi", 5.0))
    margin = int((export.get("learned_effective") or export.get("learned") or {}).get("min_margin", 150_000))
    out = [{"name": "aktuell", "min_roi_pct": roi, "min_margin": margin}]
    for factor in (0.5, 0.0):
        out.append({"name": f"Rendite ×{factor}", "min_roi_pct": roi * factor, "min_margin": margin})
    out.append({"name": "Marge ×0,5", "min_roi_pct": roi, "min_margin": margin // 2})
    out.append({"name": "Rendite +2", "min_roi_pct": roi + 2, "min_margin": margin})
    return out


def backtest(export: dict) -> dict:
    snaps = sorted([s for s in (export.get("learning_data") or {}).get("snapshots") or [] if _time(s.get("first_seen"))],
                   key=lambda s: s["first_seen"])
    decided = [s for s in snaps if _result(s) is not None]
    days = sorted({_time(s["first_seen"]).date() for s in decided})
    if len(days) < BACKTEST_MIN_DAYS or len(decided) < BACKTEST_MIN_DECIDED:
        return {"verdict": f"zu wenig Daten: {len(decided)} abgerechnete Snapshots an {len(days)} Tagen "
                           f"(nötig {BACKTEST_MIN_DECIDED} an {BACKTEST_MIN_DAYS})", "decided": len(decided), "days": len(days)}
    cut = days[len(days) // 2]
    ### Every snapshot of each half, so unknown outcomes are counted as left out
    first = [s for s in snaps if _time(s["first_seen"]).date() < cut]
    second = [s for s in snaps if _time(s["first_seen"]).date() >= cut]
    plans = strategies(export)
    chosen_on_first = max(plans, key=lambda p: _run(first, p)["net_hypothetical"])
    return {"decided": len(decided), "days": len(days), "split_at": cut.isoformat(),
            "first_half": [_run(first, p) for p in plans], "second_half": [_run(second, p) for p in plans],
            "chosen_on_first_half": chosen_on_first["name"],
            "chosen_on_second_half": _run(second, chosen_on_first),
            "verdict": "hypothetische Nettoergebnisse; kein realisiertes Geld, Auktionsverhalten anderer unverändert angenommen"}


def report(export: dict) -> dict:
    events = auction_outcomes(export)
    return {"coverage": coverage(export), "age_calibration": calibrate_half_life(events), "backtest": backtest(export)}


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = []
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as handle:
            out.append(report(json.load(handle)))
    print(json.dumps(out if len(out) > 1 else out[0], indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
