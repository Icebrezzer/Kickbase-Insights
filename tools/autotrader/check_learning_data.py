"""Checks of tools/autotrader/learning_data.py on synthetic exports.

    python -I tools/autotrader/check_learning_data.py
"""

from __future__ import annotations

import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import learning_data as ld

START = datetime(2026, 9, 1, 12, tzinfo=UTC)
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def bids(rates: list[tuple[int, float]], per_day: int = 2, seed: int = 1) -> list[dict]:
    """Real decided bids: (days, win rate) blocks one after the other."""
    rng = random.Random(seed)
    out, day = [], 0
    for days, rate in rates:
        for _ in range(days):
            for k in range(per_day):
                out.append({"kind": "bid", "status": "won" if rng.random() < rate else "lost", "player_id": f"p{day}-{k}",
                            "at": (START + timedelta(days=day, hours=k)).isoformat()})
            day += 1
    return out


def snapshot(day: int, i: int, net: int, outcome: str, proceeds: int | None, bid: int = 5_000_000, cap: int = 9_000_000) -> dict:
    return {"player_id": f"s{day}-{i}", "first_seen": (START + timedelta(days=day, minutes=i)).isoformat(), "net_at_min": net,
            "min_bid": 5_000_000, "analysis": {"inputs": {"bids": {"standard": bid}, "cap": cap},
                                               "result": {"outcomes": {"standard": outcome}, "exits": {"hold_2": proceeds}}}}


def main() -> None:
    ### Coverage of an export from before the W14 follow-up
    old = {"league_id": "1", "rounds": [{"at": START.isoformat()}, {"at": (START + timedelta(days=2)).isoformat()}],
           "trades": bids([(2, 0.5)]), "shadows": []}
    cov = ld.coverage(old)
    ok(not cov["learning_data"] and "missing" in cov and cov["round_days"] == 2.0 and cov["decided_real_bids"] == 4, f"old export: what is missing ({cov})")
    ok(ld.backtest(old)["verdict"].startswith("zu wenig Daten"), "old export: no backtest")

    ### Age calibration: too few outcomes, a regime change, a stable market
    few = ld.calibrate_half_life(ld.auction_outcomes({"trades": bids([(5, 0.5)])}))
    ok(not few["ready"] and few["verdict"].startswith("zu wenig Daten"), f"too few: no recommendation ({few['verdict']})")
    shift = ld.calibrate_half_life(ld.auction_outcomes({"trades": bids([(40, 0.85), (30, 0.15)], seed=3)}))
    ok(shift["ready"] and shift["best"] not in ("none", None) and int(shift["best"]) <= 30 and shift["gain_vs_none"] >= ld.AGE_MIN_GAIN,
       f"a changed market: a short half-life wins ({shift['brier']})")
    ok("empfohlen" in shift["verdict"] and "Freigabe durch den Nutzer" in shift["verdict"], "recommended, never applied")
    stable = ld.calibrate_half_life(ld.auction_outcomes({"trades": bids([(70, 0.5)], seed=5)}))
    ok(stable["ready"] and "empfohlen" not in stable["verdict"],
       f"a stable market: no clear gain from age weighting ({stable['brier']}, {stable['verdict']})")
    again = ld.calibrate_half_life(ld.auction_outcomes({"trades": bids([(40, 0.85), (30, 0.15)], seed=3)}))
    ok(again == shift, "reproducible")
    ### One auction counts once: a snapshot of a real bid's player that day is the same auction
    mixed = {"trades": bids([(1, 1.0)], per_day=1), "learning_data": {"snapshots": [
        {**snapshot(0, 0, 1, "lost", None), "player_id": "p0-0"}, snapshot(1, 0, 1, "won", 1)]}}
    events = ld.auction_outcomes(mixed)
    ok(len(events) == 2 and [e[2] for e in events] == ["real", "snapshot"], f"the real bid wins over its snapshot ({events})")

    ### Backtest (E11.01) on snapshots as market state
    snaps = []
    for day in range(20):
        for i in range(10):
            good = i < 5 # Half the candidates had a high expected net and gained; half a low one and lost money
            net = 600_000 if good else 100_000
            outcome = "won" if i % 5 != 4 else "lost"
            proceeds = 5_400_000 if good else 4_900_000
            snaps.append(snapshot(day, i, net, outcome, proceeds))
        snaps.append(snapshot(day, 99, 900_000, "won", 9_000_000, bid=9_500_000, cap=9_000_000)) # Not financeable
        snaps.append(snapshot(day, 98, 900_000, "unknown", None)) # Outcome unknown
    export = {"options": {"min_roi": 5.0}, "learned_effective": {"min_margin": 150_000}, "learning_data": {"snapshots": snaps}}
    result = ld.backtest(export)
    ok(result["days"] == 20 and result["decided"] == 220, f"settled snapshots counted ({result['decided']})")
    current = next(r for r in result["second_half"] if r["strategy"] == "aktuell")
    ### 10 days x 5 good candidates: 4 won (+400,000 each), 1 lost (0); the low ones fail 5 % / 150,000
    ok(current["bids"] == 50 and current["won"] == 40 and current["net_hypothetical"] == 40 * 400_000, f"the league's strategy ({current})")
    ok(current["unknown_left_out"] == 10, "unknown outcomes left out, not counted")
    no_roi = next(r for r in result["second_half"] if r["strategy"] == "Rendite ×0.0")
    ok(no_roi["bids"] == 50, "without a minimum return the minimum margin still filters")
    second = [x for x in snaps if x["first_seen"] >= (START + timedelta(days=10)).isoformat()]
    loose = ld._run(second, {"name": "alles", "min_roi_pct": 0, "min_margin": 0})
    ok(loose["bids"] == 100 and loose["net_hypothetical"] == 40 * 400_000 + 40 * -100_000, f"no filter at all also takes the losers ({loose})")
    ok(result["chosen_on_first_half"] in ("aktuell", "Marge ×0,5", "Rendite ×0.5") and result["chosen_on_second_half"]["net_hypothetical"] == 40 * 400_000,
       f"chosen on the first half, judged on the second ({result['chosen_on_first_half']})")
    ok(current["ci_per_day"][0] <= current["per_day"] <= current["ci_per_day"][1], "the daily mean lies in its interval")
    ok(ld.backtest(export) == result, "reproducible (fixed seed)")
    short = {**export, "learning_data": {"snapshots": snaps[:60]}}
    ok(ld.backtest(short)["verdict"].startswith("zu wenig Daten"), "five days: no verdict")
    print(f"All {passed} learning data checks passed.")


if __name__ == "__main__":
    main()
