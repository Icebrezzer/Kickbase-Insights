"""W15.05: combinations of manual trade, trader, timeout, restart, leader change, kill switch and a
configuration change that were not covered yet. Nothing is sent twice, nothing unclear is sent at all.

Run from backend/: python tests/check_w15_emergency.py
With KBI_TEST_POSTGRES_URL set, the loss of the leader lease is also checked on PostgreSQL.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import HTTPException  # noqa: E402
from sqlalchemy import text  # noqa: E402

from api import routes  # noqa: E402
from db import create_db_engine, hold, trade_lock_name, try_lease  # noqa: E402
from sync.automation import AutomationService  # noqa: E402
from sync.trader import Action, TraderService  # noqa: E402

ACTION = Action("bid", "lineup", "p", "P", 1_000_000, 1_000_000)


def file_engine():
    return create_db_engine(f"sqlite:///{tempfile.mkdtemp()}/kbi.db")


def trader_with(settings_rows, revalidated=ACTION, leader=True):
    """A trader whose checks see the given switch states one after another"""
    automation = SimpleNamespace(engine=None, settings=None, get_settings=Mock(side_effect=list(settings_rows)),
                                 still_leader=Mock(return_value=leader))
    trader = TraderService(automation)
    trader.settings = SimpleNamespace(automation=SimpleNamespace(trader=True))
    trader._revalidate = AsyncMock(return_value=revalidated)
    trader._execute = AsyncMock(return_value="done")
    return trader


ON = SimpleNamespace(trader=True, trader_live=True)
OFF = SimpleNamespace(trader=True, trader_live=False)


class TradeLock(unittest.IsolatedAsyncioTestCase):
    async def test_second_process_waits_and_gives_up_without_sending(self):
        a, b = file_engine(), None
        b = create_db_engine(str(a.url))
        name = trade_lock_name("u", "l")
        first = await hold(a, name, 1)
        self.assertIsNotNone(first)
        self.assertIsNone(await hold(b, name, 0.2), "another process gets no second writer")
        self.assertIsNotNone(await hold(b, trade_lock_name("u", "other-league"), 0.2), "another league is not blocked")
        first.release()
        again = await hold(b, name, 0.5)
        self.assertIsNotNone(again, "free again once released")
        again.release()

    async def test_manual_bid_during_a_trader_action_of_another_process_is_refused(self):
        engine = file_engine()
        trader_side = await hold(create_db_engine(str(engine.url)), trade_lock_name("u", "l"), 1)
        state = SimpleNamespace(engine=engine)
        with patch.object(routes, "TRADE_LOCK_WAIT", 0.2), self.assertRaises(HTTPException) as refused:
            async with routes.trade_lock(state, "u", "l"):
                self.fail("the manual bid must not run")
        self.assertEqual(refused.exception.status_code, 409)
        trader_side.release()
        with patch.object(routes, "TRADE_LOCK_WAIT", 0.5):
            async with routes.trade_lock(state, "u", "l"):
                pass

    async def round_with(self, blocked: bool, actions=None, outcome='done'):
        from sync import trader as trader_module

        trader = trader_with([ON, ON])
        trader.engine = file_engine()
        trader.automation.record = Mock()
        trader.automation.refresh_listings = AsyncMock()
        trader.settings = SimpleNamespace(automation=SimpleNamespace(trader=True))
        trader._saved_lineup = AsyncMock(return_value=None)
        trader.configs = SimpleNamespace(active=Mock(return_value=SimpleNamespace(version=1, data={})))
        trader._settle = trader._settle_shadows = trader._start_shadows = Mock()
        actions = actions or [ACTION, ACTION]
        trader._plan = Mock(return_value=(actions, []))
        trader._error_pause = Mock(return_value=None)
        trader._checked_execute = AsyncMock(side_effect=[(outcome, action) for action in actions])
        client = SimpleNamespace(manager_squad=AsyncMock(), own_budget=AsyncMock(return_value=SimpleNamespace(budget=5)), market=AsyncMock())
        row = SimpleNamespace(user_id="u", trader=True, trader_live=True)
        blocker = await hold(create_db_engine(str(trader.engine.url)), trade_lock_name("u", "l"), 1) if blocked else None
        with patch.object(trader_module, "TRADE_LOCK_WAIT", 0.2), patch.object(trader_module.shadow_portfolios, "schedule"), \
                patch.object(trader_module.learning_assist, "run"), patch.object(trader_module.strategy_config, "to_options", return_value=SimpleNamespace(shadow=False)):
            await trader.round(SimpleNamespace(id="l", name="L"), row, client, None)
        if blocker:
            blocker.release()
        return trader

    async def test_confirmed_sale_only_rechecks_its_linked_bid(self):
        sale = Action("sell", "room", "old", "Old", 1, 1, for_player="p")
        actions = [sale, ACTION, ACTION]
        trader = await self.round_with(False, actions)
        self.assertEqual(trader._checked_execute.await_count, 2)
        trader = await self.round_with(False, actions, "unknown")
        self.assertEqual(trader._checked_execute.await_count, 1)

    async def test_trader_round_ends_when_the_lock_stays_taken(self):
        """A manual bid or another process holds the trade lock: the round breaks, nothing is sent"""
        trader = await self.round_with(blocked=True)
        trader._checked_execute.assert_not_called()
        self.assertIn("anderer Handel", trader.automation.record.call_args.args[3])
        free = await self.round_with(blocked=False)
        self.assertEqual(free._checked_execute.await_count, 2, "with a free lock both actions run, one after another")


class CheckedExecute(unittest.IsolatedAsyncioTestCase):
    async def run_checked(self, trader):
        row = SimpleNamespace(user_id="u")
        return await trader._checked_execute(SimpleNamespace(id="l"), row, None, ACTION, (1, None), [])

    async def test_kill_switch_while_waiting_for_the_lock(self):
        trader = trader_with([OFF])
        self.assertEqual((await self.run_checked(trader))[0], None)
        trader._revalidate.assert_not_called()
        trader._execute.assert_not_called()

    async def test_kill_switch_during_revalidation(self):
        trader = trader_with([ON, OFF])
        self.assertIsNone((await self.run_checked(trader))[0])
        trader._execute.assert_not_called()

    async def test_configuration_or_manual_change_during_the_round(self):
        ### `_revalidate` answers None for a new config version or a plan the manual trade changed
        trader = trader_with([ON, ON], revalidated=None)
        self.assertIsNone((await self.run_checked(trader))[0])
        trader._execute.assert_not_called()

    async def test_lost_leadership_sends_nothing(self):
        trader = trader_with([ON, ON], leader=False)
        self.assertIsNone((await self.run_checked(trader))[0])
        trader._execute.assert_not_called()

    async def test_everything_fine_sends_the_revalidated_action_once(self):
        fresh = Action("bid", "lineup", "p", "P", 1_000_000, 1_000_000, config_version=4)
        trader = trader_with([ON, ON], revalidated=fresh)
        outcome, sent = await self.run_checked(trader)
        self.assertEqual((outcome, sent), ("done", fresh))
        trader._execute.assert_awaited_once()

    async def test_timeout_is_unknown_and_the_round_stops(self):
        trader = trader_with([ON, ON])
        trader._execute.return_value = "unknown"
        self.assertEqual((await self.run_checked(trader))[0], "unknown")


class Leader(unittest.TestCase):
    def leader_of(self, engine):
        svc = AutomationService.__new__(AutomationService)
        svc.engine, svc._lease, svc._lease_warned = engine, None, False
        return svc

    def test_file_lease_survives_and_excludes(self):
        engine = file_engine()
        a, b = self.leader_of(engine), self.leader_of(create_db_engine(str(engine.url)))
        self.assertTrue(a._leader() and a.still_leader())
        self.assertFalse(b._leader(), "only one leader per database")
        a._lease.release()
        a._lease = None
        self.assertTrue(b._leader(), "the other process takes over")

    @unittest.skipUnless(os.environ.get("KBI_TEST_POSTGRES_URL"), "PostgreSQL not configured")
    def test_postgres_lease_lost_with_its_connection(self):
        url = os.environ["KBI_TEST_POSTGRES_URL"]
        a, b = self.leader_of(create_db_engine(url)), self.leader_of(create_db_engine(url))
        self.assertTrue(a._leader())
        self.assertTrue(a.still_leader())
        self.assertFalse(b._leader())
        ### The database ends A's session (restart, network cut): the advisory lock is gone
        pid = a._lease._connection.execute(text("SELECT pg_backend_pid()")).scalar()
        a._lease._connection.commit()
        with b.engine.connect() as other:
            other.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
            other.commit()
        self.assertFalse(a.still_leader(), "A notices before its next write")
        self.assertTrue(b._leader(), "B takes over")
        self.assertFalse(a._leader(), "A does not lead again while B holds it")
        b._lease.release()


class Restart(unittest.TestCase):
    def test_lease_of_a_dead_process_is_free(self):
        """A crashed process frees its file lock (the OS closes it); a restarted one takes over"""
        engine = file_engine()
        name = "automation-leader"
        ready, done = threading.Event(), threading.Event()

        def crashed_process():
            lease = try_lease(create_db_engine(str(engine.url)), name)
            assert lease is not None
            ready.set()
            done.wait(5)
            lease.release()  # What the OS does when the process dies

        thread = threading.Thread(target=crashed_process)
        thread.start()
        ready.wait(5)
        self.assertIsNone(try_lease(engine, name))
        done.set()
        thread.join()
        self.assertIsNotNone(try_lease(engine, name))


if __name__ == "__main__":
    asyncio.set_event_loop_policy(None)
    result = unittest.main(exit=False, verbosity=1).result
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("W15 emergency matrix checks passed.")
