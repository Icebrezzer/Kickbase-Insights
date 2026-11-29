"""Adaptive learning (E10.01-E10.07, E06.01): confidence, proposals, bounded steps, rollback verdict,
walk-forward validation and the holding time.

    python tests/check_trader_adaptive.py
"""

from __future__ import annotations

import random
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import (
    adaptive,  # noqa: E402
    rules,  # noqa: E402
)
from core import learning as ln  # noqa: E402
from core import strategy_config as sc  # noqa: E402
from core import trader as t  # noqa: E402

passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def main() -> None:
    fresh = t.Learned()
    seasoned = replace(fresh, won=8, lost=12, shadow_won=4, shadow_lost=6, gain_samples=40, gain_ratio=0.8,
                       regret_samples=3, min_margin=400_000, extra=(0.5,) * len(fresh.extra), swap_edge=300_000,
                       class_n=(12.0,) * len(fresh.extra))

    ### E10.01: confidence and the gate
    c = adaptive.confidence(seasoned, 20)
    ok(c["extra"]["n"] == 20 and c["extra"]["effective_n"] == 20 + t.SHADOW_WEIGHT * 10, "auctions count, paper ones half")
    ok(c["extra"]["trusted"] and c["gain_scale"]["trusted"] and not c["swap_edge"]["trusted"], "trusted with enough samples only")
    ok(0 < c["swap_edge"]["confidence"] < c["extra"]["confidence"] < 1, "confidence grows with the sample")
    ok(not any(v["trusted"] for v in adaptive.confidence(seasoned, 5).values()), "before 14 days nothing is trusted")
    ok(not any(v["trusted"] for v in adaptive.confidence(seasoned, None).values()), "unknown duration: nothing trusted")
    early = adaptive.gated(seasoned, 5)
    ok(early.min_margin == t.START_MARGIN and early.extra == (t.START_EXTRA,) * len(fresh.extra) and early.swap_edge == t.START_SWAP_EDGE,
       "too early: the starting values are used")
    later = adaptive.gated(seasoned, 20)
    ok(later.min_margin == 400_000 and later.extra == seasoned.extra and later.swap_edge == t.START_SWAP_EDGE,
       "trusted values stay, the thin swap edge is reset")
    ok(adaptive.gated(seasoned, 20).gain_samples == 40 and later.won == seasoned.won, "the counts themselves are kept")
    ### W14.12: the bid height per price class, each on its own sample
    one_class = replace(seasoned, class_n=(12.0, 2.0, 0.0))
    gated_classes = adaptive.gated(one_class, 20)
    ok(gated_classes.extra == (0.5, t.START_EXTRA, t.START_EXTRA), f"only the class with enough auctions keeps its markup ({gated_classes.extra})")
    ok([c["trusted"] for c in adaptive.confidence(one_class, 20)["extra"]["classes"]] == [True, False, False], "trust shown per class")
    counted = t.after_auction(fresh, 3_000_000, True, 3_000_000, None)
    counted = t.after_auction(counted, 3_000_000, False, 3_000_000, 3_500_000, t.SHADOW_WEIGHT)
    ok(counted.class_n[0] == 1.5 and sum(counted.class_n) == 1.5, "auctions counted in their class, paper ones half")
    ok(t.Learned.load(counted.dump()).class_n == counted.class_n, "the counts survive a dump and load")
    ok(t.Learned.load({"class_n": [-1, "x", 3]}).class_n == fresh.class_n, "junk counts are dropped")
    ### W14.12: proposals in opposite directions on one setting are a contradiction, never automatic
    contra = adaptive.proposals(t.Options(min_roi=5.0), fresh, {"evidence": adaptive.evidence(
        [{"reason": "ROI_BELOW_MIN", "kind": "missed", "net": 300_000, "finance": "feasible", "real": True, "source": "analysis"}] * 12),
        "forecast": {"hit_rate": 0.5, "direction_n": 40}})
    roi_now = next(p for p in contra if p["path"] == "profit.min_roi_pct")
    ok(roi_now["conflict"] and not roi_now["auto_allowed"] and "Gegenrichtung" in roi_now["risk"], "a contradiction is shown, never applied by itself")
    ok(adaptive.margin_bias(seasoned, t.Options(sell_ratio=100)) is not None, "a margin learned at 90 % is flagged at 100 %")
    ok(adaptive.margin_bias(seasoned, t.Options(sell_ratio=90)) is None and adaptive.margin_bias(fresh, t.Options(sell_ratio=100)) is None,
       "no bias at 90 % or with the starting margin")

    ### E10.03: proposals with their data
    opts = t.Options(min_roi=5.0, sell_ratio=90)
    ok(adaptive.proposals(opts, fresh, {}) == [], "no data, no proposal")
    ratio = adaptive.proposals(opts, fresh, {"learned_sell_ratio": 1.0, "sales": 12})
    ok(len(ratio) == 1 and ratio[0]["path"] == "finance.sell_ratio_pct" and ratio[0]["after"] == 100 and not ratio[0]["auto_allowed"],
       "instant sales at 100 %: propose the sale ratio, never automatically")
    ok(adaptive.proposals(opts, fresh, {"learned_sell_ratio": 1.0, "sales": 2}) == [], "too few sales: no proposal")
    near = adaptive.proposals(opts, fresh, {"near": [50_000] * 8 + [-10_000] * 4})
    ok(len(near) == 1 and near[0]["id"] == "roi-lower" and near[0]["after"] == 4.0 and near[0]["basis"]["n"] == 12 and near[0]["auto_allowed"],
       f"missed chances: a lower minimum return ({near})")
    ok(adaptive.proposals(opts, fresh, {"near": [50_000] * 5}) == [], "too few missed chances")
    ok(adaptive.proposals(opts, fresh, {"near": [50_000] * 5 + [-10_000] * 7}) == [], "mostly losers: no proposal")
    weak = adaptive.proposals(opts, fresh, {"forecast": {"hit_rate": 0.5, "direction_n": 40}})
    ok(len(weak) == 1 and weak[0]["after"] == 7.0, "a weak forecast: a higher minimum return")
    both = adaptive.proposals(opts, fresh, {"near": [50_000] * 12, "forecast": {"hit_rate": 0.5, "direction_n": 40}})
    ok(len(both) == 1 and both[0]["after"] == 7.0, "two proposals on one setting: the cautious one wins")
    for p in [*ratio, *near, *weak]:
        ok(p["path"] in sc.BY_PATH and not sc.BY_PATH[p["path"]].fixed and p["benefit"] and p["risk"], f"{p['id']}: an editable setting with benefit and risk")

    ### E10.05: bounded steps, only on AUTO_PARAMETERS (S14)
    ok(set(adaptive.AUTO_PARAMETERS) <= set(rules.targets()), "auto parameters are editable, unprotected settings")
    ok("finance.sell_ratio_pct" not in adaptive.AUTO_PARAMETERS and not any(p.startswith(("matchday.", "limits.", "learning.")) for p in adaptive.AUTO_PARAMETERS),
       "never the sale ratio, the matchday rules, the limits or learning")
    ok(adaptive.bounded("finance.sell_ratio_pct", 90, 100) is None, "a setting outside the list: no step")
    ok(adaptive.bounded("profit.min_roi_pct", 5.0, 4.0) == 4.5, "at most 10 % per step (at least the smallest step)")
    ok(adaptive.bounded("profit.min_roi_pct", 5.0, 7.0) == 5.5, "upwards too")
    ok(adaptive.bounded("profit.min_roi_pct", 0.0, 2.0) == 0.5, "from zero: the smallest step")
    ok(adaptive.bounded("finance.max_utilization_pct", 100, 50) == 90, "integer settings: 10 % of the old value")
    ok(adaptive.bounded("finance.max_utilization_pct", 100, 98) == 98, "never past the target")
    ok(adaptive.bounded("profit.min_roi_pct", 5.0, 5.0) is None, "no change, no step")
    for _ in range(200):
        before = random.uniform(0, 50)
        after = random.uniform(0, 50)
        step = adaptive.bounded("profit.min_roi_pct", before, after)
        ok(step is None or abs(step - before) <= max(before * adaptive.STEP_SHARE, 0.5) + 1e-9, "every step within its bound")

    ### E10.07: the verdict after the window
    ok(adaptive.judge({"verdict": "besser als echt"}, 5) == "watch", "inside the window: watch")
    ok(adaptive.judge({"verdict": "besser als echt"}, 14) == "rollback", "the reference clearly better: roll back")
    ok(adaptive.judge({"verdict": "kein klarer Unterschied"}, 14) == "keep", "no clear difference: keep")
    ok(adaptive.judge({"verdict": "schlechter als echt"}, 30) == "keep", "the step did better: keep")

    ### E06.01: the holding time
    ok(adaptive.choose_hold((100, 300, 330, 340, 350), 5) == (2, 300), "the best gain per update")
    ok(adaptive.choose_hold((100, 300, 900, 1000, 1100), 5) == (3, 900), "a later jump wins when it pays per update")
    ok(adaptive.choose_hold((100, 300, 900, 1000, 1100), 2) == (2, 300), "never past the repay phase")
    ok(adaptive.choose_hold((-100, -50), 5) is None and adaptive.choose_hold((100, 200), 0) is None, "no rising forecast or no time: none")

    ### W14.09: the league's own model, by its own samples, only with the flag
    glob = replace(fresh, min_margin=200_000, gain_ratio=0.9, gain_samples=50, swap_edge=150_000, sales=40, regret_samples=20)
    league = replace(fresh, min_margin=600_000, gain_ratio=0.5, gain_samples=30, swap_edge=300_000, sales=30, regret_samples=0,
                     forecast_pause=1)
    plain = t.blend(glob, league)
    ok(plain.min_margin == 200_000 and plain.gain_ratio == 0.9 and plain.forecast_pause == 0, "without the flag: the global values as before")
    mixed = t.blend(glob, league, local=True)
    ok(mixed.min_margin == int(30 / 40 * 600_000 + 10 / 40 * 200_000), f"the margin by the league's sales ({mixed.min_margin})")
    ok(mixed.gain_ratio == round(30 / 40 * 0.5 + 10 / 40 * 0.9, 4), "the forecast trust by the league's forecasts")
    ok(mixed.swap_edge == 150_000, "no league regrets yet: the global swap edge")
    ok(mixed.forecast_pause == 1, "enough league forecasts: its pause counts")
    new_league = t.blend(glob, fresh, local=True)
    ok(new_league.min_margin == 200_000 and new_league.gain_ratio == 0.9, "a new league starts with the global experience")
    ok(t.after_sale(fresh, 100_000).sales == 1, "a settled sale is counted")

    ### W14.10: rates per update use the candidate's own holding time
    c2 = t.Candidate('h', 3, 5, 5, 5, 1.0, True, 0, 100_000, 400_000, 5_000_000)
    c1 = replace(c2, hold=1, gain=300_000)
    ok(c2.hold == t.PROFIT_HOLD, 'without a choice the fixed holding time')
    ok(t.profit_rank(c1, 5_000_000, 1.0) == t.expected_profit(c1, 5_000_000, 1.0) / 5_000_000 / 1, 'profit per update over one update')
    ok(t.profit_rank(c2, 5_000_000, 1.0) == t.expected_profit(c2, 5_000_000, 1.0) / 5_000_000 / 2, 'and over two')
    ok(t.hold_rank(c1, 1.0) == 300_000 / 5_000_000 and t.hold_rank(c2, 1.0) == 400_000 / 5_000_000 / 2, 'holding rates per update too')

    ### E10.02: walk-forward validation
    rng = random.Random(3)
    rows = [ln.ExpectationRow(rng.random() * 8, rng.random() * 8, 1.0, None, 0.0, None, rng.randint(0, 15), day, f"p{p}")
            for day in range(1, 21) for p in range(40)]
    train, test = ln.walk_forward_split(rows)
    ok(test and all(r.day >= 17 for r in test) and all(r.day < 17 for r in train), "the latest fifth of the matchdays validates")
    ok(not ({(r.player_id, r.day) for r in train} & {(r.player_id, r.day) for r in test}), "no player and matchday in both")
    ok(len(train) + len(test) == len(rows), "every row used once")
    ok(ln.walk_forward_split(rows[:40])[1] == [], "one matchday: no validation")
    undated = [replace(r, day=None) for r in rows[:50]]
    ok(ln.walk_forward_split(undated + rows)[0][:50] == undated, "rows without a matchday only train")
    timed = ln.fit_expectation(rows, "time")
    holdout = ln.fit_expectation(rows)
    ok(timed.default_error is not None and holdout.default_error is not None, "both validations judge against the defaults")
    ok(ln.fit_expectation(rows) == holdout, "the default validation is unchanged")
    print(f"All {passed} adaptive learning checks passed.")


if __name__ == "__main__":
    main()
