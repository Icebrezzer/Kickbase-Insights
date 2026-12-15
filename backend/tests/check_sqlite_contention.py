"""File-backed WAL, parallel API requests and interrupted demo trades. No external transport."""
import asyncio
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from api.app import create_app
from auth.security import hash_session_token
from core.config import Settings
from db import create_db_engine, init_db
from db.models import League, TradeLog, User, UserAutomation, UserLeague, UserSession, utcnow
from kickbase import models as kb
from sync.trader import Action

COOKIE = "fixture-only"
SID = hash_session_token(COOKIE)
LEAGUE = League(id="l", name="Fixture")
ACTION = Action("bid", "profit", "123", "Fixture", 1000000, 1000000)


def seed(path):
    engine = create_db_engine(f"sqlite:///{path.as_posix()}")
    init_db(engine)
    with Session(engine) as session:
        now = utcnow()
        session.add_all([LEAGUE, User(id="u", name="Fixture"), UserLeague(user_id="u", league_id="l"),
                         UserAutomation(user_id="u", league_id="l", trader_options={"reserve": 123456}),
                         UserSession(id=SID, user_id="u", token_encrypted="fixture", last_seen_at=now - timedelta(hours=2),
                                     expires_at=now + timedelta(hours=2), token_expires_at=now + timedelta(hours=2))])
        session.commit()
    engine.dispose()


def crash(folder):
    app = create_app(Settings(demo=True, data_dir=folder), start_scheduler=False)
    with TestClient(app):
        trader = app.state.kbi.automation.trader
        fake = AsyncMock()
        async def accepted(*args):
            (folder / "mock-receipt").write_text("one")
        fake.place_offer.side_effect = accepted
        # Simulate process death at the first local write after the remote response.
        with patch.object(trader, "_finish_entry", side_effect=lambda *args: os._exit(77)):
            asyncio.run(trader._execute(LEAGUE, "u", fake, ACTION))
    raise AssertionError("crash point not reached")


def check(folder):
    from db import db_metrics
    source, target = folder / "existing.db", folder / "demo.db"
    previous = os.environ.get("KBI_TEST_PREVIOUS_BACKEND")
    if previous:
        seed_script = folder / "seed.py"
        seed_script.write_text(Path(__file__).read_text(encoding="utf-8"), encoding="utf-8")
        subprocess.run([sys.executable, str(seed_script), "seed", str(source)], check=True,
                       env={**os.environ, "PYTHONPATH": previous + os.pathsep + os.environ.get("PYTHONPATH", "")})
    else:
        seed(source)
    src, dest = sqlite3.connect(source), sqlite3.connect(target)
    try:
        src.backup(dest)
    finally:
        src.close()
        dest.close()
    result = subprocess.run([sys.executable, __file__, "crash", str(folder)], timeout=45)
    assert result.returncode == 77 and (folder / "mock-receipt").exists()
    app = create_app(Settings(demo=True, data_dir=folder), start_scheduler=False)
    with TestClient(app) as client:
        state = app.state.kbi
        trader = state.automation.trader
        assert client.get("/api/ready").status_code == 200
        with patch.object(Session, "get", side_effect=OperationalError("read", {}, Exception())):
            assert client.get("/api/ready").status_code == 503
            assert client.get("/api/health").status_code == 200
        assert client.get("/api/monitoring").status_code == 401
        client.cookies.set("kbi_session", COOKIE)

        timings = []

        def request(_):
            start = time.monotonic()
            status = client.get("/api/auth/me").status_code
            timings.append(time.monotonic() - start)
            return status

        with Session(state.engine) as session:
            assert session.exec(select(TradeLog)).one().status == "pending"
            assert session.get(UserAutomation, ("u", "l")).trader_options == {"reserve": 123456}
        fake = AsyncMock()
        assert asyncio.run(trader._execute(LEAGUE, "u", fake, ACTION)) == "skipped"
        fake.place_offer.assert_not_awaited()
        listing = kb.MarketPlayer(id="123", offers=[kb.MarketOffer(user_id="u", price=1000000)])
        def settle():
            trader._settle(LEAGUE, "u", kb.ManagerSquad(players=[]), kb.Market(players=[listing]), utcnow())

        writer = sqlite3.connect(target)
        try:
            assert writer.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("UPDATE league SET name='Sync' WHERE id='l'")
            with ThreadPoolExecutor(8) as pool:
                assert list(pool.map(request, range(100))) == [200] * 100
            assert db_metrics()["touch_deferred"] and db_metrics()["sqlite_locks"]
            assert state.accounts.resolve("missing") is None
            writer.rollback()
            with ThreadPoolExecutor(8) as pool:
                sync = pool.submit(state.sync._store_personal, "l", "u", 1234567, kb.Market(players=[listing]))
                work = pool.submit(settle)
                assert list(pool.map(request, range(100))) == [200] * 100
                work.result()
                sync.result()
            with Session(state.engine) as session:
                assert session.exec(select(TradeLog)).one().status == "open"
                assert session.get(UserLeague, ("u", "l")).budget == 1234567
                assert utcnow() - session.get(UserSession, SID).last_seen_at < timedelta(minutes=1)
            with state.engine.connect() as conn:
                assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
            print(f"SQLite load: {len(timings)} requests, p95 {sorted(timings)[189] * 1000:.1f} ms")
            assert client.get("/api/monitoring?league=other").status_code == 404
            report = client.get("/api/monitoring?league=l").json()
            assert report["database"]["touch_deferred"] and report["trader"]["status"] == "disabled"
            with Session(state.engine) as session:
                session.get(UserAutomation, ("u", "l")).trader = True
                session.get(League, "l").synced_at = utcnow() - timedelta(days=1)
                session.commit()
            trader._latest[("l", "u")] = (utcnow(), {})
            report = client.get("/api/monitoring?league=l").json()
            assert report["sync"]["status"] == "stale" and report["trader"]["status"] == "fresh", report
            trader._latest[("l", "u")] = (utcnow() - timedelta(days=1), {})
            assert client.get("/api/monitoring?league=l").json()["trader"]["status"] == "stale"
            error = sqlite3.OperationalError("busy")
            error.sqlite_errorcode = sqlite3.SQLITE_BUSY
            write = AsyncMock()
            with patch("sync.trader.asyncio.to_thread", new=write):
                write.side_effect = [OperationalError("write", {}, error), None]
                assert asyncio.run(trader._persist_result(trader._finish_entry, 1, "open"))
                assert write.await_count == 2
            with patch.object(state.accounts, "_touch", side_effect=AssertionError("unnecessary update")):
                assert request(0) == 200
            with patch.object(state.accounts, "resolve", side_effect=OperationalError("read", {}, Exception())):
                assert request(0) == 503
            with Session(state.engine) as session:
                row = session.get(UserSession, SID)
                row.token_expires_at = utcnow() - timedelta(seconds=1)
                session.commit()
            writer.execute("BEGIN IMMEDIATE")
            assert request(0) == 401
            print("200 parallel API responses, rollback, expired session, crash and reconciliation OK", db_metrics())
        finally:
            writer.close()


if __name__ == "__main__":
    if len(sys.argv) == 3:
        {"seed": seed, "crash": crash}[sys.argv[1]](Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory() as directory:
            check(Path(directory))
