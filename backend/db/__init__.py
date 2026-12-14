"""Module for DB access."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import sqlite3
import threading
import time
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from db import models  # noqa: F401  - registers the tables on the metadata
from db.models import SCHEMA_VERSION, SchemaInfo

try:
    import fcntl
except ImportError: # Windows, where the app is only developed
    fcntl = None
    import msvcrt

log = logging.getLogger(__name__)


SQLITE_WAIT_MS = 5000
_metrics_lock = threading.Lock()
_counts = {"sqlite_locks": 0, "touch_deferred": 0, "trade_write_retries": 0, "slow_writes": 0}


def count_db_event(key: str) -> int:
    with _metrics_lock:
        _counts[key] += 1
        return _counts[key]


def db_metrics() -> dict:
    with _metrics_lock:
        return _counts.copy()


def sqlite_busy(error: Exception) -> bool:
    cause = getattr(error, "orig", error)
    return isinstance(cause, sqlite3.OperationalError) and (
        getattr(cause, "sqlite_errorcode", 0) & 255
    ) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


def create_db_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        in_memory = ":memory:" in url or url == "sqlite://"
        if not in_memory:
            Path(url.split("///", 1)[1]).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": SQLITE_WAIT_MS / 1000},
            ### An in-memory database exists per connection, so every thread has to share one
            poolclass=StaticPool if in_memory else None,
        )

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            ### WAL lets the API keep reading while a sync writes
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

        @event.listens_for(engine, "handle_error")
        def _contention(context):
            if sqlite_busy(context.original_exception):
                count_db_event("sqlite_locks")

        @event.listens_for(engine, "before_cursor_execute")
        def _write_started(conn, cursor, statement, params, context, many):
            if "write_start" not in conn.info and statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "REPLACE")):
                conn.info["write_start"] = (time.monotonic(), statement.split()[0].upper())

        @event.listens_for(engine, "checkin")
        def _write_finished(connection, record):
            started = record.info.pop("write_start", None)
            if started and (elapsed := time.monotonic() - started[0]) >= 1:
                count_db_event("slow_writes")
                log.warning("SQLite %s to connection return %.3fs (includes lock wait)", started[1], elapsed)

        return engine

    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


def _add_missing_indexes(engine: Engine) -> None:
    """W14.20: an index added to a model later exists only in new databases (create_all skips existing
    tables). Every index of the models is created when it is missing, in SQLite and PostgreSQL alike."""
    for table in SQLModel.metadata.sorted_tables:
        for index in table.indexes:
            index.create(engine, checkfirst=True)


def init_db(engine: Engine) -> None:
    """Create tables and apply additive changes; never discard existing user data."""
    tables = set(inspect(engine).get_table_names())
    stored: int | None = None
    if "schemainfo" in tables:
        with Session(engine) as session:
            row = session.get(SchemaInfo, 1)
            stored = row.version if row else None
    elif tables & set(SQLModel.metadata.tables):
        ### Tables from before the schema was versioned
        stored = 1

    if stored is not None and stored > SCHEMA_VERSION:
        raise RuntimeError(
            f"The database was created by a newer Kickbase Insights "
            f"(schema {stored}, this is {SCHEMA_VERSION})."
        )
    pending = range(stored, SCHEMA_VERSION) if stored is not None else range(0)
    if any(version not in _MIGRATIONS for version in pending):
        raise RuntimeError(
            f"Database schema {stored} needs a migration to {SCHEMA_VERSION}. "
            "No data was changed. Back up the database and use a supported migration before upgrading."
        )

    SQLModel.metadata.create_all(engine)
    _add_transfer_ids(engine)
    _add_missing_columns(engine)
    _add_missing_indexes(engine)
    ### Migrations run on the current tables, after the additive steps above
    for version in pending:
        log.warning("Migrating the database from schema %s to %s", version, version + 1)
        _MIGRATIONS[version](engine)
    with Session(engine) as session:
        session.merge(SchemaInfo(id=1, version=SCHEMA_VERSION))
        session.commit()
    log.info("Database ready (%s)", engine.url.render_as_string(hide_password=True))


def _add_transfer_ids(engine: Engine) -> None:
    """Add the manager ids to transfers of a database that only has their names.

    The names give the ids of the current managers right away, so nothing looks wrong until the next
    sync. That sync then reads every transfer list again, which also finds what a rename had cut off.
    """
    if "buyer_id" in {column["name"] for column in inspect(engine).get_columns("transfer")}:
        return
    log.info("Adding the manager ids to the stored transfers")
    with engine.begin() as connection:
        for side in ("buyer", "seller"):
            connection.exec_driver_sql(f"ALTER TABLE transfer ADD COLUMN {side}_id VARCHAR")
            ### MIN because two managers can share a name, the next sync sorts that out
            connection.exec_driver_sql(
                f"UPDATE transfer SET {side}_id = (SELECT MIN(manager.id) FROM manager "
                f"WHERE manager.league_id = transfer.league_id AND manager.name = transfer.{side})"
            )
        connection.exec_driver_sql("UPDATE leagueseason SET transfers_complete_since = NULL")


def _migrate_1_to_2(engine: Engine) -> None:
    """Schema 2 stopped storing leagues in another game mode than Classic.

    The database does not know a league's game mode, so the stored sessions end instead: memberships
    are only synced with a session, and the next login keeps only the Classic leagues. Everything
    synced, learned or set by the users stays.
    """
    with engine.begin() as connection:
        connection.exec_driver_sql("DELETE FROM usersession")


### Schema version -> step that brings a database of that version to the next one
_MIGRATIONS = {1: _migrate_1_to_2}


### Columns added to tables after they were first created: table -> column -> SQL type and default
_LATER_COLUMNS = {
    "userleague": {
        "inactive": "BOOLEAN NOT NULL DEFAULT FALSE",
        ### NULL: the server's setting applies
        "analysis_squad_limit": "INTEGER",
        "analysis_club_limit": "INTEGER",
    },
    "userautomation": {
        "listing_alerts": "BOOLEAN DEFAULT TRUE",
        "sell_alerts": "BOOLEAN DEFAULT TRUE",
        "trader": "BOOLEAN NOT NULL DEFAULT FALSE",
        "trader_live": "BOOLEAN NOT NULL DEFAULT FALSE",
        "trader_profit": "BOOLEAN NOT NULL DEFAULT TRUE",
        "trader_options": "JSON NOT NULL DEFAULT '{}'",
        "trader_flags": "JSON NOT NULL DEFAULT '{}'",
        "trader_player_rules": "JSON NOT NULL DEFAULT '{}'",
        "settings_revision": "INTEGER NOT NULL DEFAULT 0",
    },
    "shadowtrade": {
        "user_id": "VARCHAR NOT NULL DEFAULT ''",
    },
    ### W15.08: completeness of the transfers, apart from the league's general sync time
    "leagueseason": {
        "transfers_synced_at": "TIMESTAMP",
    },
    ### W14.07: shadow positions keep the sale apart from the purchase, and a bid's collateral
    "shadowposition": {
        "sold_at": "TIMESTAMP",
        "details": "JSON NOT NULL DEFAULT '{}'",
    },
}


def _add_missing_columns(engine: Engine) -> None:
    """Adds columns of the manager tools that came after their table, keeping the stored rows."""
    inspector = inspect(engine)
    for table, columns in _LATER_COLUMNS.items():
        if table not in inspector.get_table_names():
            continue
        present = {column["name"] for column in inspector.get_columns(table)}
        with engine.begin() as connection:
            for name, definition in columns.items():
                if name not in present:
                    log.info("Adding column %s.%s", table, name)
                    connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


def session_scope(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


class Lease:
    """A lock one process holds for as long as it lives, shared by every process on this database,
    taken without waiting. Released by `release()` or when the process dies (the OS closes the file,
    PostgreSQL ends the session), so another process can take over."""

    def __init__(self, handle=None, connection=None, key: int | None = None):
        self._handle, self._connection, self._key = handle, connection, key

    def alive(self) -> bool:
        """W15.05: is the lock still ours? A PostgreSQL advisory lock ends with its connection (database
        restart, network cut, idle timeout) and another process may hold it by now. A file lock and an
        in-memory database cannot be lost while this process lives."""
        if self._connection is None:
            return self._handle is not None or self._key is None
        try:
            held = self._connection.execute(
                text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND granted AND pid = pg_backend_pid() AND objid = :key"),
                {"key": self._key & 0xFFFFFFFF},
            ).scalar()
            self._connection.commit()
        except Exception:  # noqa: BLE001 - a dead connection is a lost lock
            return False
        return bool(held)

    def release(self) -> None:
        if self._handle is not None:
            with contextlib.suppress(OSError):
                if fcntl is not None:
                    fcntl.flock(self._handle, fcntl.LOCK_UN)
                else:
                    self._handle.seek(0)
                    msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
            self._handle.close()
            self._handle = None
        if self._connection is not None:
            self._connection.close()
            self._connection = None


def try_lease(engine: Engine, name: str) -> Lease | None:
    """The lease `name` if no other process holds it, else None (never waits)."""
    if engine.dialect.name == "postgresql":
        connection = engine.connect()
        held = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": zlib.crc32(name.encode())}).scalar()
        connection.commit()
        if held:
            return Lease(connection=connection, key=zlib.crc32(name.encode()))
        connection.close()
        return None
    path = engine.url.database
    if engine.dialect.name != "sqlite" or not path or path == ":memory:":
        return Lease()
    handle = open(f"{path}.{name}.lock", "a+b")  # noqa: SIM115 - held for the lease's lifetime
    try:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return Lease(handle=handle)


async def hold(engine: Engine, name: str, wait: float) -> Lease | None:
    """W15.05: the lease `name`, waiting at most `wait` seconds for another holder, in this or another
    process (S8). None when it stayed taken: the caller then does nothing (fail closed)."""
    deadline = time.monotonic() + wait
    while True:
        lease = await asyncio.to_thread(try_lease, engine, name)
        if lease is not None:
            return lease
        if time.monotonic() >= deadline:
            return None
        await asyncio.sleep(0.05)


def trade_lock_name(user_id: str, league_id: str) -> str:
    """One lock per user and league for every write to Kickbase: the trader's actions and manual bids"""
    return f"trade-{zlib.crc32(f'{user_id}:{league_id}'.encode()):08x}"


@contextmanager
def exclusive(engine: Engine, name: str) -> Iterator[None]:
    """Hold a lock that every process using this database shares, e.g. the server and `main.py sync`.

    PostgreSQL: a transaction advisory lock, released with the transaction even if the process dies.
    SQLite: an flock on a file next to the database. An in-memory database has only one process.
    """
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": zlib.crc32(name.encode())})
            yield
        return
    path = engine.url.database
    if engine.dialect.name != "sqlite" or not path or path == ":memory:":
        yield
        return
    with open(f"{path}.{name}.lock", "a+b") as handle:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        else:
            # Lock the same byte in every process, including an initially empty file.
            import errno

            handle.seek(0)
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as e:
                    if e.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    time.sleep(0.05)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(handle, fcntl.LOCK_UN)
            else:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
