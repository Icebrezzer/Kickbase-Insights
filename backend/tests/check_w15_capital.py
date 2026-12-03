"""W15.24: capital efficiency splits the money honestly (eleven, reserves, surplus, profit positions, bids,
cash), measures open profit positions against the realized return, keeps an unknown budget unknown and is
never read by the trader."""

import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import flags
from core.capital import Holding, assess

FAILED = []
ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def squad() -> list[Holding]:
    rows = [Holding("gk", 1, 50, 1_000_000), Holding("gk2", 1, 10, 500_000), Holding("gk3", 1, 5, 300_000)]
    rows += [Holding(f"d{i}", 2, 40 + i, 2_000_000) for i in range(4)]
    rows += [Holding(f"m{i}", 3, 45 + i, 3_000_000) for i in range(4)]
    rows += [Holding(f"f{i}", 4, 55 + i, 4_000_000) for i in range(3)]
    ### Two profit positions on the bench: one rising fast, one flat for ten days
    rows += [Holding("fast", 3, 1, 6_000_000, paid=5_000_000, since=NOW - timedelta(days=2)),
             Holding("flat", 2, 1, 4_000_000, paid=4_000_000, since=NOW - timedelta(days=10))]
    return rows


def main() -> None:
    result = assess(NOW, squad(), 10_000_000, 3_000_000, 0.005)
    buckets = {b["key"]: b for b in result["buckets"]}
    players = sum(h.market_value for h in squad())
    check(sum(buckets[k]["value"] for k in ("eleven", "reserves", "surplus", "profit")) == players, "every player in exactly one bucket")
    check(buckets["reserves"]["value"] >= 500_000 and "gk3" in result["surplus"] and "gk2" not in result["surplus"],
          f"second keeper is reserve, third is surplus ({result['surplus']})")
    check(buckets["profit"]["value"] == 10_000_000, "profit positions apart from the bench")
    check(buckets["bids"]["value"] == 3_000_000 and buckets["cash"]["value"] == 7_000_000, "bids committed, cash after bids")
    check(abs(sum(b["share"] for b in result["buckets"]) - 1) < 0.01, "shares add up")

    positions = {p["player_id"]: p for p in result["positions"]}
    check(positions["fast"]["unrealized"] == 1_000_000 and not positions["fast"]["slow"], f"fast position works ({positions['fast']})")
    check(positions["flat"]["slow"] and positions["flat"]["per_euro_day"] == 0, "flat position slower than realized return")
    check(result["positions"][0]["player_id"] == "flat", "slowest first")
    starter = assess(NOW, [*squad(), Holding("star", 4, 99, 8_000_000, paid=7_000_000, since=NOW - timedelta(days=3))], 10_000_000, 0, 0.005)
    star = {p["player_id"]: p for p in starter["positions"]}.get("star")
    check(star is not None and star["in_eleven"] and {b["key"]: b for b in starter["buckets"]}["profit"]["value"] == 10_000_000,
          "a profit position in the eleven is listed, its value stays in the eleven's bucket")

    unknown = assess(NOW, squad(), None, 0, None)
    cash = next(b for b in unknown["buckets"] if b["key"] == "cash")
    check(cash["value"] is None and cash["share"] is None, "unknown budget stays unknown")
    check(not {p["player_id"]: p for p in unknown["positions"]}["flat"]["slow"], "without realized return only a loss is slow")
    check(assess(NOW, squad(), 10_000_000, 3_000_000, 0.005) == result, "deterministic")

    check("capital_efficiency" in flags.FLAGS and flags.load({})["capital_efficiency"] == flags.OFF, "flag exists, default off")
    readers = [p.name for p in (ROOT / "sync").glob("*.py") if re.search(r"from core import[^\n]*\bcapital\b|import core\.capital", p.read_text())]
    check(not readers and "core.capital" not in (ROOT / "core" / "trader.py").read_text(), f"the trader never reads it ({readers})")

    print(f"\n{'All' if not FAILED else len(FAILED)} capital checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
