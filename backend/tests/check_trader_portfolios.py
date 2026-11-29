"""Shadow portfolios (E09.04-E09.06): presets, figures, comparison with the real account; no client (S12).

    python tests/check_trader_portfolios.py
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import flags  # noqa: E402
from core import portfolios as pf  # noqa: E402
from core import strategy_config as sc  # noqa: E402
from sync import shadow_portfolios  # noqa: E402

passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def day(d: int, worth: int, worst: int = 0, points: float = 600.0) -> dict:
    return {"day": d, "budget": worth // 10, "team_value": worth - worth // 10, "net_worth": worth, "worst_case": worst, "points": points}


def main() -> None:
    ### E09.04: every preset is a valid partial configuration with valid flags
    for name, preset in pf.PRESETS.items():
        config, errors = sc.validate({"schema_version": 1, **preset["config"]}, sc.default())
        ok(config is not None and not errors, f"preset {name}: valid configuration ({errors})")
        chosen, flag_errors = flags.validate(preset["flags"])
        ok(chosen is not None and not flag_errors, f"preset {name}: valid flags ({flag_errors})")
    ok(sc.to_options(sc.validate({"schema_version": 1, **pf.PRESETS["conservative"]["config"]}, sc.default())[0]).credit_utilization == 0, "conservative: no credit")
    ok("shadow_portfolios" not in {k for p in pf.PRESETS.values() for k in p["flags"]}, "no preset switches portfolios themselves")

    ### E09.05: figures
    ok(pf.metrics([], [], 1.0) == {"days": 0}, "no history, no figures")
    history = [day(100, 100_000_000), day(101, 104_000_000), day(102, 99_000_000, worst=-1), day(103, 106_000_000)]
    positions = [
        {"status": "sold", "paid": 5_000_000, "proceeds": 5_600_000, "value": 5_600_000},
        {"status": "owned", "paid": 4_000_000, "proceeds": None, "value": 4_500_000},
        {"status": "owned", "paid": None, "proceeds": None, "value": 9_000_000}, # In the squad from the start
        {"status": "lost", "paid": None, "proceeds": None, "value": 3_000_000},
        {"status": "expired", "paid": None, "proceeds": None, "value": 3_000_000},
    ]
    m = pf.metrics(history, positions, 0.9)
    ok(m["days"] == 4 and m["net_worth"] == 106_000_000 and m["change"] == 6_000_000 and m["change_pct"] == 6.0, f"net worth and change ({m})")
    ok(m["per_day"] == 2_000_000, "change per day")
    ok(m["realized"] == 600_000, "realized: proceeds minus paid of sold trades")
    ok(m["book"] == int(4_500_000 * 0.9) - 4_000_000, "book profit with the sale ratio, start players left out")
    ok(m["capital_tied"] == 4_000_000, "capital tied in bought positions")
    ok(m["max_drawdown"] == 5_000_000, "largest fall from a peak")
    ok(m["days_in_minus"] == 1, "days with a minus in the worst case")
    ok(m["win_rate"] == round(2 / 3, 3), "won of won and lost (expired counts neither)")
    ok(m["turnover"] == 9_000_000 + 5_600_000, "turnover: buys and sales")

    ### E09.06: comparison, no ranking before the minimum period
    real = [day(100 + i, 100_000_000 + i * 100_000) for i in range(30)]
    better = [day(100 + i, 100_000_000 + i * 300_000 + (i % 3) * 50_000) for i in range(30)]
    worse = [day(100 + i, 100_000_000 - i * 200_000) for i in range(30)]
    same = [day(100 + i, 100_000_000 + i * 100_000 + (40_000 if i % 2 else -40_000)) for i in range(30)]
    c = pf.compare(real, better)
    ok(c["days"] == 29 and c["ci_low"] > 0 and c["ranked"] and c["verdict"] == "besser als echt", f"a clearly better challenger ({c})")
    ok(pf.compare(real, worse)["verdict"] == "schlechter als echt", "a clearly worse one")
    ok(pf.compare(real, same)["verdict"] == "kein klarer Unterschied" and not pf.compare(real, same)["ranked"], "noise is no difference")
    short = pf.compare(real[:5], better[:5])
    ok(not short["ranked"] and short["verdict"].startswith("zu wenig Daten") and short["mean_daily"] > 0, "too few days: shown, not judged")
    ok(pf.compare(real, [])["verdict"] == "zu wenig Daten" and pf.compare([], better)["days"] == 0, "nothing to compare")
    ok(pf.compare(real, better) == pf.compare(real, better), "the bootstrap is reproducible")
    gaps = [h for h in better if h["day"] % 2 == 0]
    ok(pf.compare(real, gaps)["days"] <= 14, "only days both have count")

    ### W14.11: more money alone is not better; safety, points and outside money count
    risky = [{**h, "worst_case": -1 if i % 3 == 0 else 0} for i, h in enumerate(better)]
    c_risky = pf.compare(real, risky)
    ok(c_risky["verdict"] == "mehr Vermögen, aber mehr Tage im Minus" and not c_risky["ranked"], f"richer but in the minus more often: not better ({c_risky['verdict']})")
    weaker = [{**h, "points": 500.0} for h in better]
    ok(pf.compare(real, weaker)["verdict"] == "mehr Vermögen, aber weniger erwartete Punkte", "richer but a weaker eleven: not better")
    slightly = [{**h, "points": 590.0} for h in better]
    ok(pf.compare(real, slightly)["verdict"] == "besser als echt", "a point less within the tolerance: still better")
    moved = pf.compare(real, better, external_moves=2)
    ok(moved["verdict"] == "nicht vergleichbar" and not moved["ranked"] and moved["limits"], "manual transfers in the window: not comparable")
    ok(c["days_in_minus"] == {"real": 0, "challenger": 0} and c["points_mean"]["real"] == 600.0, "safety and points are reported")
    ### The block bootstrap: a run of good days in a row widens the interval against an independent draw
    clustered = [day(100 + i, 100_000_000 + (i // 10) * 2_000_000) for i in range(30)]
    blocky = pf.compare(real, clustered)
    ok(blocky["ci_low"] <= blocky["mean_daily"] <= blocky["ci_high"], "the mean lies inside its interval")

    ### One entry per market value day
    h = pf.record_day([], day(5, 1))
    h = pf.record_day(h, day(5, 2))
    h = pf.record_day(h, day(4, 3))
    ok([e["day"] for e in h] == [4, 5] and h[-1]["net_worth"] == 2, "the latest round of a day wins, sorted")
    long = []
    for i in range(pf.HISTORY_DAYS + 10):
        long = pf.record_day(long, day(i, i))
    ok(len(long) == pf.HISTORY_DAYS and long[0]["day"] == 10, "old days drop")

    ### S12: the runner gets no Kickbase client
    for fn in (shadow_portfolios.run, shadow_portfolios.schedule, shadow_portfolios._run_one,
               shadow_portfolios._settle, shadow_portfolios.create):
        params = inspect.signature(fn).parameters
        ok(not any("client" in p.lower() for p in params), f"{fn.__name__} takes no client")
    ok(shadow_portfolios.virtual_user(3) == "shadow-portfolio:3", "a virtual user id of its own")
    ok("shadow_portfolios" in flags.FLAGS, "flag shadow_portfolios exists")
    print(f"All {passed} shadow portfolio checks passed.")


if __name__ == "__main__":
    main()
