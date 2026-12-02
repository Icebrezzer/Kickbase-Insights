"""W15.26: the strategy health check names problems from the statistics, treats little data as little
data, never changes a setting and never suggests loosening a safety limit."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import flags
from core.strategy_health import NOTE, OK, WARN, assess

FAILED = []
ROOT = Path(__file__).resolve().parent.parent


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def stats(**overrides) -> dict:
    base = {"realized": 2_000_000, "sales": 12, "unknown_profits": 0, "data_completeness": 1.0, "auctions_won": 10, "auctions_lost": 10,
            "win_rate": 0.5, "avg_markup": 0.05, "avg_hold_days": 3.0, "return_per_euro_day": 0.01, "blocked_this_week": 2,
            "matchdays_at_risk": 0, "matchdays_rescued": 0}
    return {**base, **overrides}


def codes(result: dict) -> set[str]:
    return {f["code"] for f in result["findings"]}


def main() -> None:
    healthy = assess(stats())
    check(healthy == {"state": OK, "findings": []}, "healthy statistics: no finding")
    little = assess(stats(auctions_won=1, auctions_lost=2, sales=1, win_rate=0.0, realized=-5_000_000))
    check(codes(little) == {"LITTLE_DATA"} and little["state"] == NOTE, f"little data: no verdict from rates ({codes(little)})")
    check("LOW_WIN_RATE" in codes(assess(stats(win_rate=0.1))), "low win rate")
    check("OVERPAYING" in codes(assess(stats(win_rate=0.9, avg_markup=0.2))), "overpaying")
    bad = assess(stats(realized=-1_000_000))
    check("NEGATIVE_RESULT" in codes(bad) and bad["state"] == WARN, "negative result warns")
    check("UNKNOWN_PROFITS" in codes(assess(stats(data_completeness=0.5))), "unknown profits named")
    check("DEBT_RISK" in codes(assess(stats(matchdays_at_risk=2))), "debt risk")
    check("OFTEN_BLOCKED" in codes(assess(stats(blocked_this_week=15))), "often blocked")
    check("SLOW_CAPITAL" in codes(assess(stats(avg_hold_days=8, return_per_euro_day=0.0005))), "slow capital")
    check(assess(stats(win_rate=None, avg_markup=None, data_completeness=None, avg_hold_days=None, return_per_euro_day=None)) == {"state": OK, "findings": []},
          "missing statistics: no finding invented")

    everything = assess(stats(win_rate=0.1, realized=-1, data_completeness=0.1, matchdays_at_risk=1, blocked_this_week=50,
                              avg_hold_days=9, return_per_euro_day=0.0))
    check(all(set(f) == {"code", "severity", "text", "check", "metric"} for f in everything["findings"]), "findings only, no setting to apply")
    loosening = re.compile(r"(Reserve|Stop|Grenze|Limit)[^.;]*(erhöh|senk|lockern|aufweich|abschalt)", re.I)
    unsafe = [f["check"] for f in everything["findings"] if loosening.search(f["check"]) and not re.search(r"\bnicht\b", f["check"])]
    check(not unsafe, f"no finding suggests loosening a safety limit ({unsafe})")
    check("strategy_health" in flags.FLAGS and flags.load({})["strategy_health"] == flags.OFF, "flag exists, default off")
    readers = [p.name for p in (ROOT / "sync").glob("*.py") if "strategy_health" in p.read_text()]
    check(not readers, f"the trader never reads it ({readers})")

    print(f"\n{'All' if not FAILED else len(FAILED)} health checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
