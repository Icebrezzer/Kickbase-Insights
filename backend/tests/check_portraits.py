"""Offline portrait tests. Never call the real CDN."""
import asyncio
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from core.config import Settings
from kickbase import models as kb
from kickbase.pictures import MAX_FILE, PicturePool, local_portraits
from sync.service import PlayerState, SyncService


async def check():
    calls = []

    def handler(request):
        assert request.method == "HEAD" and request.url.host == "kickbase.b-cdn.net"
        assert "authorization" not in request.headers
        path = request.url.path
        calls.append(path)
        if path == "/timeout":
            raise httpx.ReadTimeout("test")
        if path in ["/broken.png", "/pool/playersbig/2.png"] or path.endswith("/3.png"):
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "image/png", "etag": "abc",
                                            "last-modified": "Wed, 23 Oct 2024 09:07:32 GMT"})

    pool = PicturePool(transport=httpx.MockTransport(handler))
    try:
        await pool.inspect(["https://example.org/a", "//evil.test/a", "timeout"])
        assert calls == ["/timeout"] and pool.lookup("timeout").ok is None
        sync = SyncService(Settings(demo=True), None, None, pool)
        profile = kb.TeamProfile(id="8", players=[kb.TeamProfilePlayer(id=pid, image="same.png")
                                                  for pid in ("1", "2", "3")])
        details = {"1": kb.PlayerDetails(id="1", image="broken.png", shirt_number=17)}
        state = {"1": PlayerState(0, None, None, "good.png", "8")}
        args = ([profile], [], kb.Market(players=[]), details, state)
        result = await sync._pictures(*args)
        assert result == {"1": "good.png", "2": "pool/players/2.png", "3": None}, result
        assert sync.portraits["1"]["number"] == 17 and sync.portraits["1"]["stale"]
        assert sync.portraits["3"]["missing"] and sync.portraits["2"]["pool"]
        before = len(calls)
        assert await sync._pictures(*args) == result and len(calls) == before
        with patch("kickbase.pictures.time.monotonic", return_value=10**12):
            await pool.inspect(["good.png"])
        assert len(calls) == before + 1
        state["1"].team_id = "7"
        await sync._pictures(*args)
        assert calls.count("/broken.png") == 2
        market = kb.Market(players=[kb.MarketPlayer(id="1", image="market.png")])
        assert (await sync._pictures([profile], [], market, details, {}))["1"] == "market.png"
    finally:
        await pool.aclose()


def files():
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        players = [("1", "2", "Test", "Person"), ("3", "2", "Test", "Person")]
        sample = b"RIFF0000WEBPVP8 " + bytes(8)
        (folder / "1-2-Test Person.webp").write_bytes(sample)
        (folder / "3-2-Test Person.webp").write_bytes(sample + bytes(MAX_FILE))
        assert list(local_portraits(folder, players)) == ["1"]
        assert not local_portraits(folder, [("1", "9", "Test", "Person")])
        assert not local_portraits(folder, [("1", "2", "Other", "Person")])
        with patch("kickbase.pictures.MAX_TOTAL", 10):
            assert not local_portraits(folder, players)
        (folder / "1-2-Test Person.webp").write_bytes(b"invalid" * 10)
        assert not local_portraits(folder, players)


if __name__ == "__main__":
    asyncio.run(check())
    files()
    print("Portrait checks passed")
