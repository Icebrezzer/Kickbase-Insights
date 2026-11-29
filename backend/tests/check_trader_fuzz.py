"""Security checks (E11.04): fuzzing every import, rules without code, exports without secrets; and the
auction intelligence of wave 13 (E07.03 opponents, E07.04 marginal bids, E07.05 timing).

    python tests/check_trader_fuzz.py
"""

from __future__ import annotations

import json
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auctions, flags, rules  # noqa: E402
from core import strategy_config as sc  # noqa: E402
from core import trader as t  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


ATOMS = [None, True, False, 0, -1, 1, 10**12, -10**12, 0.5, float("nan"), float("inf"), "", "x", "__import__('os')",
         "eval(1)", "rules", "finance", "live", "off", [], {}, [1, 2], {"a": 1}]
KEYS = ["schema_version", "finance", "profit", "sport", "bench", "rules", "flags", "id", "when", "then", "set", "value",
        "notify", "metric", "op", "enabled", "__class__", "reserve", "max_utilization_pct", "sell_ratio_pct", "decision_snapshots"]


def junk(rng: random.Random, depth: int = 0):
    roll = rng.random()
    if depth > 3 or roll < 0.4:
        return rng.choice(ATOMS)
    if roll < 0.7:
        return [junk(rng, depth + 1) for _ in range(rng.randint(0, 4))]
    return {rng.choice(KEYS): junk(rng, depth + 1) for _ in range(rng.randint(0, 5))}


def main() -> None:
    rng = random.Random(29)
    ### Every import path takes junk without an exception and either refuses it or returns clean data
    for _ in range(3000):
        raw = junk(rng)
        config, errors = sc.validate(raw)
        ok((config is None) == bool(errors), "strategy config: refused with errors or valid without")
        if config is not None:
            ok(sc.validate(config) == (config, []), "a valid configuration validates again unchanged")
            ok(json.loads(json.dumps(config)) == config, "a valid configuration is plain JSON")
        checked, rule_errors = rules.validate(raw)
        ok((checked is None) == bool(rule_errors), "rules: refused with errors or valid without")
        chosen, flag_errors = flags.validate(raw)
        ok((chosen is None) == bool(flag_errors) and (chosen is None or set(chosen) <= set(flags.FLAGS)), "flags: only known flags")
        ok(set(flags.load(raw)) == set(flags.FLAGS), "stored flags always load to every flag")
        player_rules, rule_errs = t.check_player_rules(raw)
        ok((player_rules is None) == bool(rule_errs), "player rules: refused with errors or valid without")
        opts = t.Options.load(raw if isinstance(raw, dict) else None)
        ok(isinstance(opts, t.Options), "options always load")
        learned = t.Learned.load(raw if isinstance(raw, dict) else None)
        ok(all(0 <= x <= 1 for x in learned.extra), "learned values always clamped")
    ### Rules are data: nothing in them is ever run
    marker = {"ran": False}
    evil = [{"id": "x", "when": [{"metric": "balance", "op": "<", "value": 0}], "then": [{"notify": "__import__('os').system('echo hi')"}]}]
    checked, _ = rules.validate(evil)
    outcome = rules.apply(checked, {"balance": -1}, t.Options())
    ok(outcome.notes == [("x", evil[0]["then"][0]["notify"])] and not marker["ran"], "a note is text, never code")
    ok(rules.validate([{"id": "x", "when": [{"metric": "balance", "op": "lambda", "value": 0}], "then": [{"notify": "a"}]}])[0] is None,
       "operators are a closed list")

    ### E07.03: opponent profiles only from what the transfers show
    rows = []
    for i in range(40):
        buyer = "m1" if i < 25 else "m2" if i < 37 else "m3"
        rows.append(auctions.Auction(NOW - timedelta(days=i), 5_000_000 + i * 100_000, 0.05 + (0.1 if buyer == "m1" else 0.0) + (i % 3) * 0.01,
                                     3, buyer, f"Name {buyer}"))
    profiles = auctions.profiles(rows, NOW)
    ok([p["buyer"] for p in profiles] == ["m1", "m2", "m3"], "sorted by purchases")
    ok(profiles[0]["profile"] and profiles[0]["median"] > profiles[1]["median"], "medians of paid markups per manager")
    ok(not profiles[2]["profile"] and "median" not in profiles[2], "below the minimum sample: only the count")
    ok(abs(sum(p["share"] for p in profiles) - 1) < 0.01 and profiles[0]["recent_30_days"] == 25, "shares and recent purchases")
    ok(not any(k in p for p in profiles for k in ("balance", "budget", "intention")), "no balances or intentions are guessed")
    ok(auctions.profiles([auctions.Auction(NOW, 1, 0.1)], NOW) == [], "auctions without a buyer make no profile")

    ### E07.05: timing only judged when the data says so
    noise = random.Random(5)
    flat = [auctions.Auction(NOW - timedelta(hours=6 * i + noise.randint(0, 5)), 5_000_000, noise.uniform(0.03, 0.07)) for i in range(80)]
    flat_timing = auctions.timing(flat)
    ok(not flat_timing["recommendations"] and flat_timing["note"], "no real difference: no recommendation")
    cheap = [auctions.Auction(NOW.replace(hour=3) - timedelta(days=i), 5_000_000, 0.01) for i in range(20)]
    dear = [auctions.Auction(NOW.replace(hour=19) - timedelta(days=i), 5_000_000, 0.12) for i in range(40)]
    clear = auctions.timing(cheap + dear)
    ok(clear["daypart"]["nachts"]["verdict"] == "günstiger" and clear["recommendations"], f"a clear cheap part of the day is named ({clear['daypart']})")
    ok(auctions.timing(cheap[:3] + dear[:3])["daypart"]["nachts"]["verdict"] == "zu wenig Daten", "too few auctions: no verdict")
    ok(auctions.timing(cheap + dear) == clear, "the bootstrap is reproducible")

    ### E07.04: the lowest bid with nearly the best expected value
    target = t.Candidate("p", 3, 50, 50, 50, 1.0, True, 0, 100_000, 400_000, 5_000_000, price=5_000_000, bid_low=5_000_000)
    markups = [0.0, 0.01, 0.02, 0.03, 0.05, 0.08, 0.1, 0.12, 0.15, 0.2]
    best = t.best_bid(target, 6_500_000, 6_500_000, markups)
    lean = t.best_bid(target, 6_500_000, 6_500_000, markups, marginal=True)
    ok(best is not None and lean is not None and lean[0] <= best[0], f"never a higher bid ({lean[0]:,} <= {best[0]:,})")
    ok(lean[2] >= best[2] * (1 - t.MARGINAL_TOLERANCE), "within the tolerance of the best expected value")
    ok(t.best_bid(target, 6_500_000, 6_500_000, markups, marginal=False) == best, "without the flag: the 2.0 bid")
    for _ in range(300):
        worth = rng.randrange(5_000_000, 9_000_000, 10_000)
        cap = rng.randrange(5_000_000, 9_000_000, 10_000)
        b, m = t.best_bid(target, worth, cap, markups), t.best_bid(target, worth, cap, markups, marginal=True)
        ok((b is None) == (m is None) and (b is None or (m[0] <= b[0] and m[2] >= b[2] * (1 - t.MARGINAL_TOLERANCE))), "marginal bids: never higher, nearly as good")
    print(f"All {passed} security and auction checks passed.")


if __name__ == "__main__":
    main()
