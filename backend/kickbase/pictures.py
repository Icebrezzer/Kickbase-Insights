"""Async client for the Kickbase CDN."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from core.version import __version__

log = logging.getLogger(__name__)

CDN_URL = "https://kickbase.b-cdn.net"

WEEK = 7 * 86400
MAX_FILE = 32 * 1024
MAX_TOTAL = 10 * 1024 * 1024


@dataclass(frozen=True)
class Probe:
    ok: bool | None
    until: float
    modified: int = 0
    revision: str = ""


def cdn_path(path: str) -> str | None:
    try:
        url = urlsplit(path)
    except ValueError:
        return None
    if url.netloc and (url.scheme != "https" or url.netloc != "kickbase.b-cdn.net"):
        return None
    if (url.scheme and not url.netloc) or not url.path or url.query or url.fragment or ":" in url.path or "\\" in url.path:
        return None
    return url.path.lstrip("/")


def local_portraits(folder: Path, players) -> dict[str, tuple[Path, str, int]]:
    """Only opt-in, exact identity matches. Never remove the operator's files."""
    result = {}
    remaining = MAX_TOTAL
    try:
        if not folder.is_dir() or folder.is_symlink():
            return {}
        names = {f"{pid}-{team}-{first} {last}.webp": pid for pid, team, first, last in players
                 if pid.isdigit() and team and team.isdigit() and first and last}
        for path in sorted(folder.glob("*.webp")):
            pid = names.get(path.name)
            if not pid or path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            if 20 <= stat.st_size <= min(remaining, MAX_FILE):
                with path.open("rb") as stream:
                    header = stream.read(16)
                if header[:4] == b"RIFF" and header[8:12] == b"WEBP" and header[12:] in (b"VP8 ", b"VP8L", b"VP8X"):
                    result[pid] = (path, str(stat.st_mtime_ns), stat.st_size)
                    remaining -= stat.st_size
    except OSError:
        log.warning("Local portrait directory unavailable")
    return result


### Players without a pool picture are asked about again after this long, they may have got one
MISSING_RECHECK_SECONDS = 3 * 24 * 3600
### A slow CDN must not hold up the sync, whatever is not answered by then is asked next time
LOOKUP_TIMEOUT_SECONDS = 10


def pool_path(player_id: str) -> str:
    return f"pool/playersbig/{player_id}.png"


class PicturePool:
    def __init__(
        self,
        *,
        concurrency: int = 8,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._semaphore = asyncio.Semaphore(concurrency)
        ### Its own client: the CDN never gets to see a Kickbase token
        self._client = httpx.AsyncClient(
            base_url=CDN_URL,
            timeout=timeout,
            transport=transport,
            headers={"User-Agent": f"KickbaseInsights/{__version__}"},
        )
        self.checks: dict[str, Probe] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _probe(self, path: str) -> Probe:
        async with self._semaphore:
            now = time.monotonic()
            cached = self.checks.get(path)
            if cached and cached.until > now:
                return cached
            result = Probe(None, now + 3600)
            try:
                response = await self._client.head("/" + path)
                if response.status_code == 200 and response.headers.get("content-type", "").lower().startswith("image/"):
                    stamp = response.headers.get("last-modified", "")
                    try:
                        modified = int(parsedate_to_datetime(stamp).timestamp())
                    except (ValueError, TypeError, OverflowError, OSError):
                        modified = 0
                    tag = response.headers.get("etag") or stamp
                    rev = hashlib.sha256(tag.encode()).hexdigest()[:12] if tag else ""
                    result = Probe(True, now + WEEK, modified, rev)
                elif response.status_code in (403, 404, 410):
                    result = Probe(False, now + MISSING_RECHECK_SECONDS)
            except (httpx.HTTPError, httpx.InvalidURL):
                pass
            if result.ok is None and cached and cached.ok:
                result = Probe(True, now + 3600, cached.modified, cached.revision)
            if len(self.checks) >= 4096:
                self.checks.pop(next(iter(self.checks)))
            self.checks[path] = result
            return result

    async def inspect(self, paths: Iterable[str]) -> None:
        # Use only relative paths on the fixed CDN. Never send credentials or follow redirects.
        keys = {key for path in paths if (key := cdn_path(path))}
        due = [key for key in sorted(keys) if key not in self.checks or self.checks[key].until <= time.monotonic()]
        if not due:
            return
        tasks = [asyncio.create_task(self._probe(key)) for key in due]
        try:
            await asyncio.wait(tasks, timeout=LOOKUP_TIMEOUT_SECONDS)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def lookup(self, path: str) -> Probe:
        return self.checks.get(cdn_path(path) or "", Probe(None, 0))

    async def find(self, player_ids: Iterable[str]) -> dict[str, str]:
        ids = sorted({pid for pid in player_ids if pid.isdigit()})
        await self.inspect(pool_path(pid) for pid in ids)
        found = {pid: pool_path(pid) for pid in ids if self.lookup(pool_path(pid)).ok}
        missing = {pid: f"pool/players/{pid}.png" for pid in ids if pid not in found}
        await self.inspect(missing.values())
        found.update({pid: path for pid, path in missing.items() if self.lookup(path).ok})
        return found
