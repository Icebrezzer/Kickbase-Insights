"""W15.04: one auction identity for the trader's own bids.

A bid remembers its listing (seller, listing time, end). A relisting of the same player, a manual bid,
several transfers, a late transfer and older entries are each settled as they really happened.
Run from backend/: python tests/check_w15_auctions.py
"""

from __future__ import annotations

import sys
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, select  # noqa: E402

from core import trader as t  # noqa: E402
from db import create_db_engine, init_db  # noqa: E402
from db.models import League, ModelState, TradeLog, Transfer, utcnow  # noqa: E402
from kickbase import models as kb  # noqa: E402
from sync.trader import Action, TraderService, _auction_log, _listing_key, _state_key  # noqa: E402

NOW = utcnow()
LISTED = NOW - timedelta(hours=30)
END = NOW - timedelta(hours=6)


def listing(pid: str, listed_at=LISTED, seller: str | None = None, own: int | None = None, expires_in: int | None = None):
    offers = [kb.MarketOffer(user_id="u", price=own)] if own is not None else []
    return kb.MarketPlayer(id=pid, market_value=1_000_000, listed_at=listed_at, expires_in=expires_in,
                           seller=kb.MarketSeller(id=seller) if seller else None, offers=offers)


def bid(pid: str, status: str = "open", with_listing: bool = True, at=None, end=END) -> TradeLog:
    action = Action("bid", "profit", pid, pid, 1_000_000, 1_000_000,
                    listing=_listing_key(listing(pid), end) if with_listing else ())
    return TradeLog(user_id="u", league_id="l", player_id=pid, kind="bid", purpose="profit", status=status, price=1_000_000,
                    market_value=1_000_000, at=at or LISTED + timedelta(hours=2), details={"reason": "x", **_auction_log(action)})


def sale(pid: str, when, buyer="other", price=1_200_000, tid=None) -> Transfer:
    return Transfer(id=tid or f"{pid}-{when.isoformat()}", league_id="l", player_id=pid, date=when, price=price, buyer_id=buyer, seller_id=None)


class Settle(unittest.TestCase):
    def run_settle(self, entries, market=(), squad=(), transfers=(), now=NOW):
        engine = create_db_engine("sqlite://")
        init_db(engine)
        with Session(engine) as session:
            session.add_all([*entries, *transfers])
            session.commit()
        trader = TraderService(SimpleNamespace(engine=engine, settings=None))
        trader._settle(League(id="l", name="L"), "u", kb.ManagerSquad(players=list(squad)), kb.Market(players=list(market)), now)
        with Session(engine) as session:
            rows = {r.player_id: (r.status, r.details) for r in session.exec(select(TradeLog)).all()}
            state = session.get(ModelState, _state_key("u", "l"))
            learned = t.Learned.load(state.data if state else None)
        engine.dispose()
        return rows, learned

    def test_relisting_is_not_the_old_auction(self):
        ### The bid's auction ended at END and went to another manager; the player is listed again since
        rows, _ = self.run_settle([bid("p")], market=[listing("p", listed_at=NOW - timedelta(hours=1))], transfers=[sale("p", END + timedelta(minutes=2))])
        self.assertEqual(rows["p"][0], "lost", "settled from the transfer, not taken for a withdrawal")
        self.assertEqual(rows["p"][1]["winner_price"], 1_200_000)

    def test_same_listing_without_own_bid_is_a_withdrawal(self):
        rows, _ = self.run_settle([bid("p", end=NOW + timedelta(hours=3))], market=[listing("p")])
        self.assertEqual(rows["p"][0], "expired")

    def test_manual_bid_is_kept_apart_and_teaches_nothing(self):
        entry = bid("p", end=NOW + timedelta(hours=3))
        rows, before = self.run_settle([entry], market=[listing("p", own=1_500_000)])
        self.assertEqual(rows["p"], ("open", rows["p"][1]))
        self.assertEqual(rows["p"][1]["manual_bid"], 1_500_000, "the manual change is noted")
        entry = bid("p")
        entry.details = {**entry.details, "manual_bid": 1_500_000}
        rows, after = self.run_settle([entry], squad=[kb.SquadPlayer(id="p", market_value=1_000_000, purchase_price=1_500_000)])
        self.assertEqual(rows["p"][0], "won")
        self.assertEqual(after.won, t.Learned().won, "a win of the manual bid is not learned as the trader's")

    def test_several_transfers_are_ambiguous_and_never_guessed(self):
        def transfers():  # Fresh rows for every database
            return [sale("p", END - timedelta(minutes=3), tid="a"), sale("p", END + timedelta(minutes=4), tid="b")]
        rows, _ = self.run_settle([bid("p")], transfers=transfers())
        self.assertEqual(rows["p"][0], "open", "within a day after the end it waits")
        rows, _ = self.run_settle([bid("p")], transfers=transfers(), now=END + timedelta(days=2))
        self.assertEqual(rows["p"][0], "expired")
        self.assertEqual(rows["p"][1].get("resolution"), "ambiguous")
        self.assertNotIn("winner_price", rows["p"][1], "no winner price is invented")

    def test_end_picks_the_right_transfer_of_several_auctions(self):
        ### The same player sold in this auction and again after a relisting a day later
        def transfers():
            return [sale("p", END + timedelta(minutes=1), price=1_100_000, tid="a"), sale("p", END + timedelta(hours=26), price=2_000_000, tid="b")]
        rows, _ = self.run_settle([bid("p")], transfers=transfers(), now=END + timedelta(hours=27))
        self.assertEqual((rows["p"][0], rows["p"][1]["winner_price"]), ("lost", 1_100_000))
        ### An older entry without its listing cannot tell them apart: no guess
        rows, _ = self.run_settle([bid("p", with_listing=False)], transfers=transfers(), now=END + timedelta(hours=27))
        self.assertNotEqual(rows["p"][0], "lost")

    def test_late_transfer_waits_then_settles(self):
        rows, _ = self.run_settle([bid("p")], now=END + timedelta(hours=3))
        self.assertEqual(rows["p"][0], "open", "the sync has not stored the transfer yet")
        rows, _ = self.run_settle([bid("p")], transfers=[sale("p", END + timedelta(minutes=1))], now=END + timedelta(hours=20))
        self.assertEqual(rows["p"][0], "lost")

    def test_older_entries_keep_their_old_answers(self):
        rows, _ = self.run_settle([bid("p", with_listing=False)], market=[listing("p", listed_at=NOW - timedelta(hours=1))])
        self.assertEqual(rows["p"][0], "expired", "without a stored listing a listing without own bid is a withdrawal, as before")

    def test_unclear_call_on_a_relisted_player_is_settled_from_its_transfer(self):
        entry = bid("p", status="unknown")
        rows, _ = self.run_settle([entry], market=[listing("p", listed_at=NOW - timedelta(hours=1))], transfers=[sale("p", END)])
        self.assertEqual(rows["p"][0], "lost", "the new listing does not make the unclear call 'failed'")

    def test_seller_of_another_listing_is_another_auction(self):
        rows, _ = self.run_settle([bid("p", end=NOW + timedelta(hours=3))], market=[listing("p", seller="m2")],
                                  transfers=[sale("p", NOW - timedelta(hours=1))], now=NOW + timedelta(hours=5))
        self.assertNotEqual(rows["p"][0], "expired", "a manager's listing of the player is not the Kickbase one the bid was on")


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=1).result
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("W15 auction identity checks passed.")
