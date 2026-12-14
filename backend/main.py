"""CLI entrypoint.

python main.py start        start the web server (API, frontend and scheduler)
python main.py sync         run a single sync and exit
python main.py healthcheck  exit 0 if the local server answers, used by Docker
"""

from __future__ import annotations

import sys


def _start() -> None:
    import uvicorn

    from api.app import create_app
    from core.config import get_settings

    settings = get_settings()
    uvicorn.run(
        create_app(settings),
        host=settings.api.host,
        port=settings.api.port,
        proxy_headers=True,
        forwarded_allow_ips=settings.api.forwarded_allow_ips,
    )


def _sync() -> int:
    """Sync every league of the account from the environment once, then exit."""
    import asyncio

    from api.app import configure_logging, database_url
    from auth.accounts import Accounts
    from auth.security import TokenCipher
    from core.config import get_settings
    from db import create_db_engine, init_db
    from kickbase import KickbaseHttp, PicturePool
    from sync.service import SyncService

    settings = get_settings()
    configure_logging(settings.debug)
    if not settings.demo and not settings.kickbase.has_credentials:
        print(
            "No Kickbase credentials configured (KBI_KICKBASE__EMAIL / KBI_KICKBASE__PASSWORD).",
            file=sys.stderr,
        )
        return 2

    async def run() -> int:
        engine = create_db_engine(database_url(settings))
        init_db(engine)
        transport = None
        if settings.demo:
            from kickbase.demo import DemoWorld

            transport = DemoWorld().transport()
        http = KickbaseHttp(concurrency=settings.sync.concurrency, transport=transport)
        pictures = None if settings.demo else PicturePool()
        secret = settings.auth.secret_key.get_secret_value() if settings.auth.secret_key else None
        accounts = Accounts(settings, engine, http, TokenCipher.from_settings(secret, settings.data_dir))
        try:
            await accounts.setup_service()
            runs = await SyncService(settings, engine, accounts, pictures).run_all("manual")
        finally:
            await http.aclose()
            if pictures:
                await pictures.aclose()
            engine.dispose()
        return 0 if runs and all(run.status == "success" for run in runs) else 1

    return asyncio.run(run())


def _health_port() -> int:
    import json
    import os
    from pathlib import Path

    # Same precedence as Settings: process environment, working directory, backend.
    def port(values):
        if "kbi_api__port" in values:
            return int(values["kbi_api__port"])
        if "kbi_api" in values:
            api = json.loads(values["kbi_api"])
            if "port" in api:
                return int(api["port"])
        return None

    value = port({k.lower(): v for k, v in os.environ.items() if k.lower() in ("kbi_api", "kbi_api__port")})
    if value is not None:
        return value
    for path in dict.fromkeys((Path.cwd() / ".env", Path(__file__).resolve().with_name(".env"))):
        if path.is_file():
            values = {}
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                key, _, raw = line.strip().removeprefix("export ").partition("=")
                if key.strip().lower() in ("kbi_api", "kbi_api__port"):
                    values[key.strip().lower()] = raw.split(" #", 1)[0].strip().strip("\"'")
            value = port(values)
            if value is not None:
                return value
    return 8000


def _healthcheck() -> int:
    from http.client import HTTPConnection, HTTPException

    try:
        port = _health_port()
        if not 1 <= port <= 65535:
            return 1
        connection = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            connection.request("GET", "/api/health", headers={"Connection": "close"})
            with connection.getresponse() as response:
                return 0 if response.status == 200 else 1
        finally:
            connection.close()
    except (OSError, HTTPException, ValueError, TypeError, OverflowError):
        return 1


### ======================================================================================================

def main() -> None:
    if sys.argv[1:] == ["healthcheck"]:
        sys.exit(_healthcheck())

    import argparse

    from core.version import __version__

    parser = argparse.ArgumentParser(prog="main.py", description=f"Kickbase Insights {__version__}")
    parser.add_argument("command", nargs="?", default="start", choices=["start", "sync", "healthcheck"])

    args = parser.parse_args()

    if args.command == "sync":
        sys.exit(_sync())
    if args.command == "healthcheck":
        sys.exit(_healthcheck())
    ### Default: start the web server
    _start()


if __name__ == "__main__":
    main()
