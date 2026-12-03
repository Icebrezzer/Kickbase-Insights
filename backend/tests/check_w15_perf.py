"""W15.27: the watchlist page's two requests share one Kickbase call; the shared list stays apart per user
and league, expires, is dropped on every own change and never keeps a failure."""

import asyncio
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import HTTPException

from api import routes
from auth.accounts import Viewer
from kickbase import KickbaseError

FAILED = []


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


class Client:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail = False

    async def scouted_players(self, league_id: str):
        self.calls.append(league_id)
        await asyncio.sleep(0.01)
        if self.fail:
            raise KickbaseError("down", status_code=503)
        return SimpleNamespace(players=[f"{league_id}-{len(self.calls)}"])


async def scenario() -> None:
    client = Client()
    state = SimpleNamespace(scouted={}, accounts=SimpleNamespace(client_for_viewer=lambda viewer: client, forget_client=lambda c: None))
    one = Viewer("1", "One", None, ("10", "20"), "s1")
    two = Viewer("2", "Two", None, ("10",), "s2")

    a, b = await asyncio.gather(routes.scouted_list(state, one, "10"), routes.scouted_list(state, one, "10"))
    check(len(client.calls) == 1 and a is b, f"two requests at once: one Kickbase call ({client.calls})")
    await routes.scouted_list(state, one, "10")
    check(len(client.calls) == 1, "within the TTL: no new call")

    other_user = await routes.scouted_list(state, two, "10")
    other_league = await routes.scouted_list(state, one, "20")
    check(len(client.calls) == 3 and other_user is not a and other_league is not a, "separate per user and per league")

    routes.forget_scouted(state, "1", "10")
    await routes.scouted_list(state, one, "10")
    check(len(client.calls) == 4, "an own change drops the list")

    at, future = state.scouted[("1", "10")]
    state.scouted[("1", "10")] = (at - routes.SCOUTED_TTL - timedelta(seconds=1), future)
    await routes.scouted_list(state, one, "10")
    check(len(client.calls) == 5, "expired: asked again")

    routes.forget_scouted(state, "1", "10")
    client.fail = True
    try:
        await routes.scouted_list(state, one, "10")
        check(False, "failure is raised")
    except HTTPException as e:
        check(e.status_code == 502, f"failure is raised as before ({e.status_code})")
    client.fail = False
    fresh = await routes.scouted_list(state, one, "10")
    check(len(client.calls) == 7 and fresh.players, "a failure is never kept")

    ### A cancelled caller does not cancel the shared call for the other one
    routes.forget_scouted(state, "1", "10")
    first = asyncio.ensure_future(routes.scouted_list(state, one, "10"))
    second = asyncio.ensure_future(routes.scouted_list(state, one, "10"))
    await asyncio.sleep(0)
    first.cancel()
    result = await second
    check(result.players and len(client.calls) == 8, "cancelling one request keeps the other's answer")


def main() -> None:
    asyncio.run(scenario())
    print(f"\n{'All' if not FAILED else len(FAILED)} perf checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
