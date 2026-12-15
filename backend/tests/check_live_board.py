"""Offline matchday rollovers, scoring fallback and player search isolation."""

import asyncio
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.live import LiveService  # noqa: E402
from api.schemas import LivePlayerOut  # noqa: E402


async def run():
    service = LiveService(SimpleNamespace(sync=SimpleNamespace(live_cache_seconds=45)), None)
    league = SimpleNamespace(id="league", competition_id=1, current_day=8)
    client = SimpleNamespace(matchdays=AsyncMock(return_value=SimpleNamespace(current_day=8, days=[])))
    service._load_db = Mock(return_value=({}, {}))
    service._load_event_types = AsyncMock()
    service._add_minutes = AsyncMock()
    service._load_player = Mock(return_value=None)

    def manager(uid, lineup):
        return SimpleNamespace(id=uid, lineup=lineup, name=uid, image=None, matchday_points=61,
                               season_points=161, season_placement=None)

    users = [manager("a", ["1", "1", "2", "3"]), manager("b", []), manager("c", ["4"])]
    service._ranking = AsyncMock(return_value=SimpleNamespace(users=users))

    async def center(client, competition, pid, day, league_id):
        return None if pid == "4" else SimpleNamespace(match_status=1, match_minute="29")

    service._player_center = AsyncMock(side_effect=center)
    service._live_player = lambda pid, *_: LivePlayerOut(
        id=pid, last_name=pid, points=30, role="start" if pid == "1" else "bench",
        minute=10 if pid == "3" else None, match_state="finished",
    )
    result = await service._build(league, client)
    a, b, c = result.managers
    assert (a.lineup_size, a.players_started, a.matchday_points, a.season_points) == (3, 2, 90, 190)
    assert b.matchday_points == c.matchday_points == 61 and result.missing_players == 1
    service._cache[league.id] = (time.monotonic() - 60, result)
    service.match_running = Mock(return_value=False)
    assert not await service._outdated(league, False)
    key = ("league", 8, "1")
    final = SimpleNamespace(match_status=2, match_minute="90")
    start = datetime.now(UTC) - timedelta(minutes=31)
    service._remember_center(key, start, final)
    assert not service._needs_fetch(key, "finished", start + timedelta(minutes=29))
    assert service._needs_fetch(key, "finished", start + timedelta(minutes=30))
    assert await service._outdated(league, False)
    service._player_center = AsyncMock(return_value=None)
    retry = await service._build(league, client)
    assert retry.stale_players >= 1 and await service._outdated(league, False)
    service._remember_center(key, datetime.now(UTC), final)
    assert not service._needs_fetch(key, "finished", start + timedelta(hours=2))
    assert not await service._outdated(league, False)
    first = await service.player(league, client, "1")
    assert await service.player(league, client, "1") is first
    league.current_day = 9
    assert await service._outdated(league, False)
    assert await service.player(league, client, "1") is not first
    assert service._player_center.call_args.args[3] == 9
    print("Matchday totals, bench, missing data and search cache OK")


if __name__ == "__main__":
    asyncio.run(run())
