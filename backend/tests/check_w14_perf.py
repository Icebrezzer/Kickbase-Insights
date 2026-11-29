"""Wave 14E performance (W14.17, W14.18): the faster paths give the same answers; timings are printed.

    python tests/check_w14_perf.py
"""

from __future__ import annotations

import random
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import auctions, coach  # noqa: E402
from core import trader as t  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def main() -> None:
    rng = random.Random(17)
    ### W14.17: prepared auctions give the probabilities of p_win_v2
    for size in (0, 5, 8, 40, 400):
        rows = [auctions.Auction(NOW - timedelta(days=rng.uniform(0, 120)), rng.randrange(500_000, 40_000_000, 10_000),
                                 rng.choice((0.0, 0.01, 0.05, 0.1, rng.uniform(-0.02, 0.4))), 3) for _ in range(size)]
        prepared = auctions.prepare(rows, NOW)
        for _ in range(200):
            value = rng.randrange(500_000, 40_000_000, 10_000)
            share = rng.choice((0.0, 0.01, 0.05, 0.1, rng.uniform(-0.05, 0.5)))
            old, new = auctions.p_win_v2(rows, value, share, NOW), prepared.p_win(value, share)
            ok((old is None and new is None) or (old is not None and new is not None and abs(old - new) < 1e-12),
               f"{size} auctions: the same probability ({old} vs {new})")
    rows = [auctions.Auction(NOW - timedelta(days=rng.uniform(0, 120)), rng.randrange(500_000, 40_000_000, 10_000), rng.uniform(0, 0.3)) for _ in range(500)]
    grid = [(rng.randrange(1_000_000, 30_000_000, 10_000), i / 100) for i in range(40)] * 25
    start = time.perf_counter()
    for value, share in grid:
        auctions.p_win_v2(rows, value, share, NOW)
    before = time.perf_counter() - start
    start = time.perf_counter()
    prepared = auctions.prepare(rows, NOW)
    for value, share in grid:
        prepared.p_win(value, share)
    after = time.perf_counter() - start
    print(f"    p_win_v2, 500 auctions, 1000 bids: {before * 1000:.1f} ms -> {after * 1000:.1f} ms")
    ok(after < before, "the prepared model is faster")

    ### W14.18: the cached best eleven is the uncached one
    def squad(n: int) -> list[t.Candidate]:
        return [t.Candidate(f"p{i}", rng.randint(1, 4), round(rng.uniform(0, 90), 1), None, None, None, True, 0, 0, 0,
                            rng.randrange(500_000, 30_000_000, 10_000)) for i in range(n)]

    for _ in range(300):
        players = squad(rng.randint(0, 25))
        direct = coach.best_eleven([coach.LineupCandidate(p.player_id, p.position, p.expected, p.value) for p in players])
        ok(t.best_of(players) == direct and t.best_of(players) == direct, "cached best eleven equals the direct one, twice")
    same = squad(18)
    t._best_of.cache_clear()
    start = time.perf_counter()
    for _ in range(200):
        coach.best_eleven([coach.LineupCandidate(p.player_id, p.position, p.expected, p.value) for p in same])
    uncached = time.perf_counter() - start
    start = time.perf_counter()
    for _ in range(200):
        t.best_of(same)
    cached = time.perf_counter() - start
    print(f"    best eleven, 18 players, 200 times: {uncached * 1000:.1f} ms -> {cached * 1000:.1f} ms")
    ok(cached < uncached, "the cache is faster for a repeated squad")
    ok(t._best_of.cache_info().maxsize == 4096, "the cache is bounded")
    ### W14.18: the shared purchases follow every new transfer and every new market value sync
    import tempfile

    from sqlmodel import Session

    from api.insights import _PURCHASES, Insights
    from db import create_db_engine, init_db
    from db.models import League, MarketValueHistory, Transfer

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        engine = create_db_engine(f"sqlite:///{Path(tmp) / 'p.db'}")
        init_db(engine)
        day = (NOW - timedelta(days=3)).date().toordinal() - datetime(1970, 1, 1).date().toordinal()
        with Session(engine) as s:
            s.add(League(id="L", name="Liga"))
            s.add(MarketValueHistory(player_id="p1", points=[[day - 1, 1_000_000], [day, 1_000_000]]))
            s.add(Transfer(id="t1", league_id="L", date=NOW - timedelta(days=3), player_id="p1", price=1_050_000, buyer_id="m1", seller_id=None))
            s.commit()

        def purchases() -> list:
            with Session(engine) as s:
                return Insights(s, s.get(League, "L"))._purchases()

        _PURCHASES.clear()
        first = purchases()
        ok(purchases() is first, "the same data state: shared, not rebuilt")
        with Session(engine) as s:
            s.add(MarketValueHistory(player_id="p2", points=[[day - 1, 2_000_000], [day, 2_000_000]]))
            s.add(Transfer(id="t2", league_id="L", date=NOW - timedelta(days=2), player_id="p2", price=2_100_000, buyer_id="m2", seller_id=None))
            s.commit()
        second = purchases()
        ok(second is not first and len(second) == len(first) + 1, f"a new transfer: rebuilt ({len(first)} -> {len(second)})")
        with Session(engine) as s:
            row = s.get(MarketValueHistory, "p1")
            row.points = [[day - 1, 900_000], [day, 900_000]]
            row.synced_at = datetime.now(UTC) + timedelta(minutes=1)
            s.add(row)
            s.commit()
        ok(purchases() is not second, "a new market value sync: rebuilt")
        for i in range(40):
            _PURCHASES[("other", i)] = []
        with Session(engine) as s:
            s.add(Transfer(id="t3", league_id="L", date=NOW - timedelta(days=1), player_id="p1", price=1, buyer_id="m3", seller_id=None))
            s.commit()
        purchases()
        ok(len(_PURCHASES) <= 16, "the shared purchases stay bounded")
        engine.dispose()
    print(f"All {passed} wave 14E performance checks passed.")


if __name__ == "__main__":
    main()
