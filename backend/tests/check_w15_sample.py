"""W15.09: the learning sample is reproducible and keeps every day, price class and decision.

Run from backend/: python tests/check_w15_sample.py
With KBI_TEST_POSTGRES_URL set, the same rows are also read from PostgreSQL.
"""

from __future__ import annotations

import os
import random
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, SQLModel  # noqa: E402

from core import analytics, coach  # noqa: E402
from db import create_db_engine, init_db  # noqa: E402
from db.models import DecisionSnapshot, ShadowAnalysis, ShadowTrade, utcnow  # noqa: E402
from sync import learning_assist as la  # noqa: E402

NOW = utcnow().replace(microsecond=0)
PASSED = 0
REASONS = ("ROI_BELOW_MIN", "BUDGET", "BID_PLANNED")
VALUES = (2_000_000, 9_000_000, 30_000_000)


def ok(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def rows(n: int) -> list[tuple]:
    """n auctions over 30 days; the first day has few (a quiet day must not vanish)"""
    out = []
    for i in range(n):
        day = 0 if i < 12 else 1 + i % 29
        seen = NOW - timedelta(days=30 - day, minutes=i % 600)
        out.append((f"p{i}", seen.isoformat(), seen, VALUES[i % 3], REASONS[(i // 3) % 3]))
    return out


def fill(engine, data, order_seed: int) -> None:
    shuffled = list(data)
    random.Random(order_seed).shuffle(shuffled)
    with Session(engine) as session:
        for pid, auction, seen, value, reason in shuffled:
            session.add(DecisionSnapshot(user_id="u", league_id="l", player_id=pid, auction=auction, first_seen=seen, listed_at=seen,
                                         expires_at=seen + timedelta(hours=8), value=value, reason=reason))
            session.add(ShadowAnalysis(user_id="u", league_id="l", player_id=pid, auction=auction, inputs={"bids": {"standard": value}},
                                       result={"outcomes": {"standard": "lost"}}))
        ### A paper trade of a sampled-out auction is still covered by its analysis, not counted twice
        session.add(ShadowTrade(league_id="l", user_id="u", player_id="p0", at=data[0][2] + timedelta(minutes=30), kind="buy",
                                purpose="near", status="done", bid=1, result=5))
        session.commit()


def keys_of(url: str, data, seed: int) -> list[str]:
    engine = create_db_engine(url)
    SQLModel.metadata.drop_all(engine)
    init_db(engine)
    fill(engine, data, seed)
    with Session(engine) as session:
        seen = la.observations(session, "l", "u", NOW - timedelta(days=60))
    engine.dispose()
    return [o["key"] for o in seen]


def main() -> None:
    import tempfile

    folder = tempfile.mkdtemp()
    small = rows(300)
    ok(len(la.sample_keys(small)) == 300, "below the limit every auction is used")
    data = rows(6200)
    picked = la.sample_keys(data)
    ok(len(picked) == la.SAMPLE_LIMIT, "above the limit exactly the limit")
    ok(picked == la.sample_keys(list(reversed(data))), "the same choice for any order of the rows")
    by_key = {(r[0], r[1]): r for r in data}
    days = Counter(analytics.market_value_day(by_key[k][2]) for k in picked)
    all_days = {analytics.market_value_day(r[2]) for r in data}
    ok(set(days) == all_days, f"every market value day stays ({len(days)} of {len(all_days)})")
    quiet = min(all_days)
    ok(days[quiet] == sum(1 for r in data if analytics.market_value_day(r[2]) == quiet), "a quiet day keeps all its auctions")
    classes = Counter(coach.price_class(by_key[k][3]) for k in picked)
    ok(len(classes) == 3 and min(classes.values()) > 0.25 * la.SAMPLE_LIMIT, f"every price class keeps a share ({dict(classes)})")
    reasons = Counter(by_key[k][4] for k in picked)
    ok(len(reasons) == 3 and min(reasons.values()) > 0.25 * la.SAMPLE_LIMIT, f"every decision keeps a share ({dict(reasons)})")
    newest = max(r[2] for r in data)
    ok(sum(1 for k in picked if by_key[k][2] == newest) <= 1, "not simply the newest auctions")

    first = keys_of(f"sqlite:///{folder}/a.db", data, 1)
    second = keys_of(f"sqlite:///{folder}/b.db", data, 2)
    ok(first == second, "two insert orders, one sample, one order of observations")
    ok(len(first) == la.SAMPLE_LIMIT, "only the analysed sample, the covered paper trade is not added")
    if os.environ.get("KBI_TEST_POSTGRES_URL"):
        ok(keys_of(os.environ["KBI_TEST_POSTGRES_URL"], data, 3) == first, "PostgreSQL chooses the same sample as SQLite")
        print("(also on PostgreSQL)")
    print(f"W15 learning sample checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
