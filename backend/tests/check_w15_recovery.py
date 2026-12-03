"""W15.29: failure and recovery. Rate limits, server errors and outages never send a money write twice and
end as clear errors; reads retry within bounds; missing fields fail closed; the daily update logic is
right across both DST switches; a new season re-reads every transfer from its start.

All HTTP goes through httpx.MockTransport. Run from backend/: python tests/check_w15_recovery.py
"""

from __future__ import annotations

import asyncio
import random
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from api.routes import ask_kickbase  # noqa: E402
from auth.accounts import Viewer  # noqa: E402
from core import analytics, coach, data_quality  # noqa: E402
from core import trader as t  # noqa: E402
from db import init_db  # noqa: E402
from kickbase import (  # noqa: E402
    KickbaseAuthError,
    KickbaseClient,
    KickbaseError,
    models,  # noqa: E402
)
from sync.service import SyncService, TransferState  # noqa: E402

PASSED = 0
BERLIN = analytics.MARKET_VALUE_TIMEZONE


def check(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def client_with(responses) -> tuple[KickbaseClient, list]:
    """A client whose requests get `responses` in turn (the last one repeats)"""
    calls = []

    def handle(request):
        calls.append(request)
        answer = responses[min(len(calls) - 1, len(responses) - 1)]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return KickbaseClient(token="test", token_expiry=datetime.now(UTC) + timedelta(hours=1), transport=httpx.MockTransport(handle)), calls


async def http_failures() -> None:
    sleeps = []

    async def no_sleep(delay):
        sleeps.append(delay)

    with patch("kickbase.client.asyncio.sleep", no_sleep):
        ### Money writes: 429, 5xx and a lost connection are sent exactly once
        for answer, label in ((httpx.Response(429, headers={"Retry-After": "2"}), "429"), (httpx.Response(503), "503"),
                              (httpx.ConnectError("down"), "connection lost")):
            for name, call in (("offer", lambda c: c.place_offer("1", "2", 100_000)), ("withdraw", lambda c: c.withdraw_offer("1", "2", "o")),
                               ("sale", lambda c: c.sell_to_kickbase("1", "2"))):
                client, calls = client_with([answer, httpx.Response(200, json={})])
                async with client:
                    try:
                        await call(client)
                        check(False, f"{name} after {label} raises")
                    except KickbaseError:
                        pass
                check(len(calls) == 1, f"{name} after {label}: sent once, never repeated ({len(calls)})")

        ### Reads: 429 waits as long as Retry-After says, at most 30 s, then succeeds
        sleeps.clear()
        client, calls = client_with([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json={"it": []})])
        async with client:
            market = await client.market("1")
        check(market.players == [] and len(calls) == 2 and sleeps and sleeps[0] >= 7, f"read retries after 429 with Retry-After ({sleeps})")
        sleeps.clear()
        client, calls = client_with([httpx.Response(429, headers={"Retry-After": "3600"}), httpx.Response(200, json={"it": []})])
        async with client:
            await client.market("1")
        check(sleeps and sleeps[0] <= 30, f"Retry-After is capped at 30 s ({sleeps})")

        ### Reads: a lasting outage ends as an error with its status after the retries, not as empty data
        client, calls = client_with([httpx.Response(502)])
        async with client:
            try:
                await client.market("1")
                check(False, "outage raises")
            except KickbaseError as e:
                check(e.status_code == 502 and len(calls) == 4, f"5xx: 1 + 3 retries, then the error ({len(calls)}, {e.status_code})")
        client, calls = client_with([httpx.ConnectError("down"), httpx.Response(200, json={"it": []})])
        async with client:
            check((await client.market("1")).players == [], "a dropped connection on a read is retried")

        ### Missing fields: a market without a player list is an error, never an empty market
        client, _ = client_with([httpx.Response(200, json={"day": 3})])
        async with client:
            try:
                await client.market("1")
                check(False, "missing list raises")
            except KickbaseError:
                check(True, "missing player list is an error, not an empty market")


async def api_mapping() -> None:
    """What the pages get: an outage is 502, a refusal 400, an expired session 401 and forgotten"""
    forgotten = []
    for error, status in ((KickbaseError("down", 503), 502), (KickbaseError("lost", None), 502), (KickbaseError("no", 404, "Not allowed"), 400),
                          (KickbaseError("slow down", 429), 502), (KickbaseAuthError("gone", 401), 401)):
        state = SimpleNamespace(accounts=SimpleNamespace(client_for_viewer=lambda v: object(), forget_client=forgotten.append))

        async def call(client, error=error):
            raise error

        try:
            await ask_kickbase(state, Viewer("1", "One", None, ("10",), "s"), call)
            check(False, f"{error} raises")
        except HTTPException as e:
            check(e.status_code == status, f"{type(error).__name__} {error.status_code}: HTTP {e.status_code} (expected {status})")
    check(len(forgotten) == 1, "only an expired session forgets the client")
    state = SimpleNamespace(accounts=SimpleNamespace(client_for_viewer=lambda v: None))
    try:
        await ask_kickbase(state, Viewer("1", "One", None, ("10",), "s"), None)
    except HTTPException as e:
        check(e.status_code == 401, "no client: 401")


def missing_fields() -> None:
    bare = models.Market.model_validate({"it": [{"i": 7}]}).players[0]
    check(bare.id == "7" and bare.price is None and bare.market_value == 0 and bare.expires_in is None, "missing fields get neutral defaults")
    check(models.LeagueOverview.model_validate({"dt": "not a date"}).started_at is None, "unreadable season start is unknown, not a crash")
    nothing = t.Candidate("p", 3, 0, None, None, None, True, 0, 0, 0, 0)
    check(t.bid_for(nothing, 0.5, None) is None, "no price and no value: no bid (fail closed)")
    now = datetime(2026, 12, 3, 12, tzinfo=UTC)
    check(data_quality.deadline_stale(now, None), "never synced: the schedule counts as stale")


def dst() -> None:
    rng = random.Random(29)
    ### Both switches of 2026 (29 March, 25 October) and the days around them
    days = [date(2026, 3, 27) + timedelta(days=i) for i in range(5)] + [date(2026, 10, 23) + timedelta(days=i) for i in range(5)]
    for _ in range(4000):
        day = rng.choice(days)
        now = datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(minutes=rng.randrange(0, 24 * 60))
        deadline = now + timedelta(minutes=rng.randrange(1, 4 * 24 * 60))
        ### By hand: every 22:00 in Berlin strictly between now and the deadline
        updates = 0
        d = now.astimezone(BERLIN).date() - timedelta(days=1)
        while d <= deadline.astimezone(BERLIN).date():
            update = datetime(d.year, d.month, d.day, 22, tzinfo=BERLIN)
            updates += now < update < deadline
            d += timedelta(days=1)
        got = coach.updates_until(deadline, now)
        if got != updates:
            check(False, f"updates until the deadline across DST: {now} -> {deadline}: {got} vs {updates}")
        local = now.astimezone(BERLIN)
        in_force = local.date() if local.hour >= 22 else local.date() - timedelta(days=1)
        if analytics.market_value_day(now) != analytics.day_number(in_force):
            check(False, f"market value day across DST: {now}")
    check(True, "4000 random moments around both DST switches: update count and value day right")
    ### The two switch evenings themselves: the 22:00 update is one hour apart in UTC
    spring = datetime(2026, 3, 29, 19, 59, tzinfo=UTC) # 21:59 CEST
    autumn = datetime(2026, 10, 25, 20, 59, tzinfo=UTC) # 21:59 CET
    check(coach.updates_until(spring + timedelta(minutes=2), spring) == 1 and coach.updates_until(autumn + timedelta(minutes=2), autumn) == 1,
          "the update right after 22:00 local on both switch days")
    ### Freshness is measured in UTC: a sync 11 h 59 min ago is fresh, also over the switch night
    check(not data_quality.deadline_stale(datetime(2026, 10, 25, 11, 0, tzinfo=UTC), datetime(2026, 10, 24, 23, 1, tzinfo=UTC)),
          "freshness over the switch night")


async def season_change() -> None:
    old_start, new_start = datetime(2025, 8, 1, tzinfo=UTC), datetime(2026, 8, 1, tzinfo=UTC)
    known = {"m1": {("p1", datetime(2026, 1, 3, tzinfo=UTC))}}
    asked = []

    class Client:
        async def manager_transfers(self, league_id, manager_id, since, known_entries):
            asked.append((manager_id, since, set(known_entries)))
            return []

    service = SyncService.__new__(SyncService)
    overview = models.LeagueOverview.model_validate({"dt": new_start.isoformat(), "us": [{"i": "m1", "n": "A"}, {"i": "m2", "n": "B"}]})
    await service._manager_transfers("L", Client(), overview, TransferState(known, old_start, old_start), [])
    check([(m, s) for m, s, _ in asked] == [("m1", new_start), ("m2", new_start)] and all(not k for _, _, k in asked),
          f"new season: every list read again from the new start, nothing taken as known ({asked})")
    asked.clear()
    await service._manager_transfers("L", Client(), overview, TransferState(known, new_start, new_start), [])
    check(asked[0][2] == known["m1"], "same season and complete: known transfers are skipped")
    asked.clear()
    blank = models.LeagueOverview.model_validate({"us": [{"i": "m1", "n": "A"}]})
    check(await service._manager_transfers("L", Client(), blank, TransferState({}, None, None), []) == {} and not asked,
          "no season start at all: nothing read rather than mixing seasons")
    records = [analytics.TransferRecord(i, at, "p", "P", "t", "m1", None, 1_000_000) for i, at in
               enumerate([old_start + timedelta(days=30), new_start - timedelta(seconds=1), new_start, new_start + timedelta(days=2)])]
    kept = analytics.transfers_since(records, new_start)
    check([r.date for r in kept] == [new_start, new_start + timedelta(days=2)], "balances count transfers from the new start on (inclusive)")


def rollback() -> None:
    """W15.30: after going back to the previous release, it still adds rows to a database this release
    created; its INSERT does not know the new columns"""
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/kbi.db")
        init_db(engine)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO userautomation (user_id, league_id, auto_scout, scout_threshold, scout_limit, auto_lineup, deadline_alerts, "
                "listing_alerts, sell_alerts, trader, trader_live, trader_profit, updated_at) "
                "VALUES ('u', 'l', 0, 250000, 30, 0, 1, 1, 1, 0, 0, 1, '2026-12-03 12:00:00')")
            revision = connection.execute(text("SELECT settings_revision FROM userautomation")).scalar()
        engine.dispose()
    check(revision == 0, "an older release can add settings to a database created by this one (revision 0)")


def main() -> None:
    rollback()
    asyncio.run(http_failures())
    asyncio.run(api_mapping())
    missing_fields()
    dst()
    asyncio.run(season_change())
    print(f"W15 recovery checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
