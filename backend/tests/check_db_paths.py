"""Migration and recovery (E11.06): a SQLite backup restores with every Auto-Trader 3.0 table, and the
same storage works on PostgreSQL.

    python tests/check_db_paths.py
    KBI_TEST_POSTGRES_URL=postgresql+psycopg://user:pw@localhost/db python tests/check_db_paths.py

Without KBI_TEST_POSTGRES_URL the PostgreSQL part is reported as not run (CI runs it in a service
container).
"""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, select  # noqa: E402

from core import strategy_config as sc  # noqa: E402
from db import create_db_engine, exclusive, init_db  # noqa: E402
from db.models import (  # noqa: E402
    DecisionSnapshot,
    ForecastObservation,
    ModelState,
    ModelStateVersion,
    ShadowPortfolio,
    ShadowPosition,
    StrategyConfig,
    UserAutomation,
)
from kickbase import models as kb  # noqa: E402
from sync import shadow_portfolios  # noqa: E402
from sync.learning import record_version  # noqa: E402
from sync.strategy import StrategyStore  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def write(engine) -> None:
    """Rows in every table Auto-Trader 3.0 added, through the code that writes them."""
    with Session(engine) as s:
        s.add(UserAutomation(user_id="u1", league_id="l1", trader=True, trader_flags={"shadow_portfolios": "shadow"},
                             trader_player_rules={"p1": "never_sell"}))
        s.commit()
    store = StrategyStore(engine)
    active = store.active("u1", "l1")
    data, errors = sc.validate({"schema_version": 1, "finance": {"reserve": 1_000_000}}, active.data)
    assert not errors
    store.activate("u1", "l1", data, "config", expected=active.version)
    squad = kb.ManagerSquad(players=[kb.SquadPlayer(id="p1", position=3, market_value=5_000_000)])
    with Session(engine) as s:
        shadow_portfolios.create(s, "u1", "l1", "Test", data, {}, squad, 10_000_000, NOW)
        row = ModelState(key="trader", data={"min_margin": 1})
        record_version(s, "trader", {}, row.data)
        s.add(row)
        s.add(ForecastObservation(league_id="l1", player_id="p1", day=20000, value=5_000_000, forecast_1=10, forecast_2=20))
        s.commit()
    with exclusive(engine, "check-db-paths"):
        pass


def concurrent_logins(engine, label: str) -> None:
    """W14.21 (KI-29): login and background sync store the same user and leagues at the same moment."""
    import threading
    from types import SimpleNamespace

    from auth.accounts import Accounts as AccountService
    from db.models import League, User, UserLeague

    user = kb.LoginUser(id="race", name="Race")
    leagues = [kb.LeagueInfo(id=f"race-{i}", name=f"Liga {i}") for i in range(3)]
    errors: list[Exception] = []
    start = threading.Barrier(8)

    def store() -> None:
        try:
            start.wait()
            AccountService._ensure_rows(SimpleNamespace(engine=engine), user, leagues)
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=store) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    ok(not errors, f"{label}: eight simultaneous stores, no error ({errors[:1]})")
    with Session(engine) as s:
        ok(len(s.exec(select(User).where(User.id == "race")).all()) == 1, f"{label}: the user once")
        ok(len(s.exec(select(UserLeague).where(UserLeague.user_id == "race")).all()) == 3, f"{label}: each membership once")
        ok(len(s.exec(select(League).where(League.id.like("race-%"))).all()) == 3, f"{label}: each league once")


def indexes_and_archive(engine, label: str) -> None:
    """W14.20: indexes added to the models later exist after a start; stopped portfolios are archived."""
    from sqlalchemy import inspect, text

    with engine.begin() as connection:
        connection.execute(text("DROP INDEX IF EXISTS ix_tradelog_user_league_at"))
    init_db(engine)
    ok("ix_tradelog_user_league_at" in {i["name"] for i in inspect(engine).get_indexes("tradelog")}, f"{label}: a missing index is created at the start")
    with Session(engine) as s:
        portfolio = s.exec(select(ShadowPortfolio).where(ShadowPortfolio.kind == "shadow")).first()
        portfolio.active = False
        portfolio.last_run_at = NOW - timedelta(days=100)
        s.add(portfolio)
        s.commit()
        ok(shadow_portfolios.archive(s, "u1", "l1", NOW) == 1, f"{label}: a portfolio stopped 100 days ago is archived")
        s.commit()
        ok(s.exec(select(ShadowPosition).where(ShadowPosition.portfolio_id == portfolio.id)).all() == [], f"{label}: its positions are gone")
        ok("_final_metrics" in s.get(ShadowPortfolio, portfolio.id).flags, f"{label}: its final figures are kept")
        ok(shadow_portfolios.archive(s, "u1", "l1", NOW) == 0, f"{label}: archived once")
        overview = shadow_portfolios.overview(s, "u1", "l1", 1.0)
        ok(overview["portfolios"] and all(p["metrics"] for p in overview["portfolios"]), f"{label}: the overview still shows its figures")


def concurrent_portfolios(engine, label: str) -> None:
    """W14.21: six requests create a portfolio at the same moment; the limit of three still holds."""
    import threading

    squad = kb.ManagerSquad(players=[kb.SquadPlayer(id="p9", position=3, market_value=1_000_000)])
    results: list[str] = []
    start = threading.Barrier(6)

    def make(i: int) -> None:
        start.wait()
        try:
            with Session(engine) as s:
                shadow_portfolios.create(s, "u2", "l2", f"P{i}", {}, {}, squad, 1_000_000, NOW)
            results.append("made")
        except ValueError:
            results.append("limit")
        except Exception as error:  # noqa: BLE001
            results.append(f"error {error}")

    threads = [threading.Thread(target=make, args=(i,)) for i in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with Session(engine) as s:
        active = s.exec(select(ShadowPortfolio).where(ShadowPortfolio.user_id == "u2", ShadowPortfolio.kind == "shadow",
                                                      ShadowPortfolio.active.is_(True))).all()
    ok(len(active) == 3 and results.count("made") == 3 and results.count("limit") == 3, f"{label}: three made, three refused ({results})")


def read(engine, label: str) -> None:
    init_db(engine) # A second start on the same data changes nothing
    with Session(engine) as s:
        settings = s.get(UserAutomation, ("u1", "l1"))
        ok(settings is not None and settings.trader_flags == {"shadow_portfolios": "shadow"} and settings.trader_player_rules == {"p1": "never_sell"},
           f"{label}: flags and player rules")
        versions = s.exec(select(StrategyConfig).where(StrategyConfig.user_id == "u1")).all()
        ok(len(versions) == 2 and sum(v.active for v in versions) == 1, f"{label}: configuration versions, one active")
        portfolio = s.exec(select(ShadowPortfolio).where(ShadowPortfolio.kind == "shadow")).one()
        ok(portfolio.budget == 10_000_000 and portfolio.history and portfolio.config["finance"]["reserve"] == 1_000_000, f"{label}: shadow portfolio")
        ok(len(s.exec(select(ShadowPosition)).all()) == 1, f"{label}: its positions")
        ok(len(s.exec(select(ModelStateVersion)).all()) == 1, f"{label}: model state versions")
        ok(len(s.exec(select(ForecastObservation)).all()) == 1 and s.exec(select(DecisionSnapshot)).all() == [], f"{label}: observations, snapshots")


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        source = Path(folder) / "live.db"
        copy = Path(folder) / "backup.db"
        engine = create_db_engine(f"sqlite:///{source}")
        init_db(engine)
        write(engine)
        engine.dispose()
        ### The online backup SQLite offers (what a running server can do), then a start on the copy
        with sqlite3.connect(source) as live, sqlite3.connect(copy) as backup:
            live.backup(backup)
        restored = create_db_engine(f"sqlite:///{copy}")
        read(restored, "SQLite restored")
        concurrent_logins(restored, "SQLite")
        indexes_and_archive(restored, "SQLite")
        concurrent_portfolios(restored, "SQLite")
        restored.dispose()

    url = os.environ.get("KBI_TEST_POSTGRES_URL")
    if not url:
        print("PostgreSQL: nicht ausgeführt (KBI_TEST_POSTGRES_URL fehlt)")
    else:
        engine = create_db_engine(url)
        init_db(engine)
        write(engine)
        read(engine, "PostgreSQL")
        concurrent_logins(engine, "PostgreSQL")
        indexes_and_archive(engine, "PostgreSQL")
        concurrent_portfolios(engine, "PostgreSQL")
        engine.dispose()
    print(f"All {passed} database path checks passed.")


if __name__ == "__main__":
    main()
