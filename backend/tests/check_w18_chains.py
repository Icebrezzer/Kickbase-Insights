"""Regression cases for room sales, fresh auctions and shadow estimates."""
from datetime import timedelta
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from check_trader_safety import NOW, ctx, p, squad
from core import risk
from sync.trader import Action, _same_target
from core import learning
from db.models import League, MarketListing, Player
from kickbase import models as kb
from sqlmodel import SQLModel, Session, create_engine
from sync.service import update_listings
from sync.automation import AutomationService


class Chains(unittest.TestCase):
    def setUp(self):
        self.target = p("new", 3, 70, gain=2_000_000, forecast=500_000, expires_at=NOW + timedelta(minutes=10))
        self.sale = Action("sell", "room", "m5", "Uno", 5_000_000, 5_000_000, for_player="new")
        self.bid = Action("bid", "profit", "new", "Claude-Maurice", 5_000_000, 5_000_000)

    def verify(self, **kw):
        return risk.validate([self.sale, self.bid], ctx(listings={"new": self.target}, **kw))

    def test_budget(self):
        self.assertEqual(self.verify(budget=1), ["TARGET_BLOCKED", risk.OVER_BUDGET])

    def test_club_limit(self):
        self.assertEqual(self.verify(club_of={"new": "club", "m0": "club"}, max_club=1),
                         ["TARGET_BLOCKED", risk.CLUB_FULL])

    def test_valid(self):
        self.assertEqual(self.verify(max_squad=len(squad())), [None, None])

    def test_missing_target(self):
        self.assertEqual(risk.validate([self.sale], ctx()), ["TARGET_MISSING"])

    def test_recheck_slot(self):
        later = Action("bid", "lineup", "later", "Later", 5_000_000, 5_000_000)
        context = ctx(budget=5_000_000, max_squad=len(squad()), listings={"later": p("later", 3, 50)})
        self.assertEqual(risk.validate([self.sale, self.bid, later], context),
                         ["TARGET_BLOCKED", risk.NOT_LISTED, risk.SQUAD_FULL])


    def test_relisting(self):
        original = (None, None, NOW.isoformat())
        self.assertFalse(_same_target(original, ("rival", None, NOW.isoformat())))
        self.assertFalse(_same_target(original, (None, None, (NOW + timedelta(days=1)).isoformat())))
        self.assertTrue(_same_target(original, (None, None, (NOW + timedelta(seconds=3)).isoformat())))

    def test_market_without_full_sync(self):
        engine = create_engine("sqlite://")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(League(id="l", name="Test"))
            session.commit()
        feed = kb.Market.model_validate({"it": [{"i": "123", "n": "Neu", "mv": 1000000, "pos": 2, "exs": 3600}]})
        self.assertEqual(update_listings(engine, "l", feed, NOW), ["123"])
        update_listings(engine, "l", feed, NOW)
        with Session(engine) as session:
            self.assertEqual(session.get(Player, "123").last_name, "Neu")
            self.assertEqual(session.get(MarketListing, ("l", "123")).expires_at, NOW + timedelta(hours=1))

        self.assertIsNone(update_listings(engine, "l", kb.Market(), NOW))
        with Session(engine) as session:
            self.assertIsNotNone(session.get(MarketListing, ("l", "123")))
        update_listings(engine, "l", kb.Market.model_validate({"it": []}), NOW)
        with Session(engine) as session:
            self.assertIsNone(session.get(MarketListing, ("l", "123")))

    def test_shadow(self):
        quality = learning.forecast_quality([(1_000_000, 100000, 200000, 80000, 140000)] * 30)
        self.assertEqual(learning.shadow_estimate(quality, 200000, 2, 1_000_000)["gain"], 140000)
        self.assertIsNone(learning.shadow_estimate(quality, -200000, 2, 1_000_000))
        self.assertIsNone(learning.shadow_estimate(quality, 200000, 5, 1_000_000))


class Lineup(unittest.IsolatedAsyncioTestCase):
    async def test_unconfirmed_waits_unless_squad_changes(self):
        service = SimpleNamespace(_lineup_failures={}, apply_lineup=AsyncMock(return_value=SimpleNamespace(confirmed=False)))
        league, row = SimpleNamespace(id="l"), SimpleNamespace(user_id="u")
        view = SimpleNamespace(best_formation="4-3-3", best_lineup=["1"], saved_lineup=[], squad=[])
        for minute in [0, 5, 61]:
            await AutomationService._auto_lineup(service, league, row, None, view, NOW + timedelta(minutes=minute))
        self.assertEqual(service.apply_lineup.await_count, 2)
        view.squad.append(SimpleNamespace(id="2"))
        await AutomationService._auto_lineup(service, league, row, None, view, NOW + timedelta(minutes=62))
        self.assertEqual(service.apply_lineup.await_count, 3)


if __name__ == "__main__":
    unittest.main()
