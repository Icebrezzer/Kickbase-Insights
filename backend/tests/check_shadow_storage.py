"""Offline end-to-end checks through planning persistence, local settlement, reporting and archive."""

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from sqlmodel import Session, select

from core import analytics
from core.trader import Options
from db import create_db_engine, init_db
from db.models import (
    DecisionSnapshot,
    MarketValueHistory,
    ShadowAnalysis,
    ShadowDaily,
    TradeLog,
    Transfer,
    UserAutomation,
    utcnow,
)
from sync.shadow_analysis import settle_due
from sync.shadow_report import shadow_report
from sync.shadow_retention import archive_batch
from sync.trader import TraderService


class ShadowStorage(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.url = f"sqlite:///{Path(self.folder.name) / 'demo.db'}"
        self.engine = create_db_engine(self.url)
        ### Cleanups run last in, first out: the engine of the moment is closed before the folder goes
        ### (Windows cannot delete an open database file)
        self.addCleanup(lambda: self.engine.dispose())
        init_db(self.engine)
        self.service = TraderService.__new__(TraderService)
        self.service.engine = self.engine
        self.service._snapshots_pruned = {}
        self.at = utcnow() - timedelta(days=4)
        self.end = self.at + timedelta(hours=2)
        self.row = UserAutomation(user_id="viewer", league_id="L", trader_flags={"decision_snapshots": "shadow"})
        self.debug = {"market": [], "sell_ratio": 1.0}
        self.listed = {}
        self.extra = {}
        for i in range(200):
            pid = str(i)
            value = (1, 6, 16)[i % 3] * 1000000
            self.debug["market"].append({"id": pid, "value": value, "reason": f"R{i % 4}",
                                         "expires_at": self.end.isoformat()})
            self.listed[pid] = SimpleNamespace(id=pid, listed_at=self.at, seller=None, expires_in=7200, offer_count=1)
            self.extra[pid] = {"hypothetical_bid": value + 10000, "cap": value + 20000, "ev": value + 20000}

    def snapshot(self):
        self.service._snapshot("L", self.row, self.debug, self.listed, self.extra, self.at, Options(snapshot_limit=3))

    def test_sampling_restart_settlement_and_archive(self):
        for _ in range(4):
            self.snapshot()
        with Session(self.engine) as db:
            rows = db.exec(select(DecisionSnapshot)).all()
            self.assertEqual(len(rows), 12)
            self.assertEqual(len({(r.reason, r.value) for r in rows}), 12)
            r = rows[0]
            pid, price = r.player_id, r.value
            start = analytics.market_value_day(self.end)
            db.add(Transfer(id="sale", league_id="L", player_id=pid, buyer_id="rival", price=price, date=self.end))
            db.add(MarketValueHistory(player_id=pid, points=[[start+i, price+i*20000] for i in range(4)]))
            db.add(TradeLog(user_id="viewer", league_id="L", player_id=pid, kind="sell", status="sold",
                            purpose="exit", profit=-7, details={"received_known": True}))
            db.add(TradeLog(user_id="other", league_id="L", player_id=pid, kind="sell", status="sold",
                            purpose="exit", profit=800, details={"received_known": True}))
            db.commit()
        self.engine.dispose()
        self.engine = create_db_engine(self.url)
        with Session(self.engine) as db:
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
        report = shadow_report(self.engine, "viewer", "L")
        self.assertEqual(report["bids"]["standard"]["won"], 1)
        self.assertEqual(report["bids"]["minimum"]["unknown"], 12)
        self.assertEqual(report["learning"]["samples"], 1)
        self.assertEqual(report["sales"]["hold_2"]["median"], 30000)
        self.assertEqual(report["realized"]["sum"], -7)
        for scope in (("other", "L"), ("viewer", "other")):
            self.assertEqual(shadow_report(self.engine, *scope)["observed"], 0)
        with Session(self.engine) as db:
            self.assertEqual(archive_batch(db, "other", "L", utcnow()), 0)
            self.assertEqual(archive_batch(db, "viewer", "L", utcnow()), 12)
            db.rollback()
            self.assertEqual(len(db.exec(select(ShadowAnalysis)).all()), 12)
            self.assertEqual(archive_batch(db, "viewer", "L", utcnow()), 12)
            db.commit()
            self.assertEqual(archive_batch(db, "viewer", "L", utcnow()), 0)
            self.assertEqual(sum(r.count for r in db.exec(select(ShadowDaily))), 12)
            self.assertFalse(db.exec(select(ShadowAnalysis)).all())

    def test_real_purchase_and_unrelated_transfers(self):
        self.snapshot()
        with Session(self.engine) as db:
            rows = db.exec(select(ShadowAnalysis).order_by(ShadowAnalysis.player_id)).all()
            for i, row in enumerate(rows):
                db.add(Transfer(id=str(i), league_id="foreign" if i == 0 else "L", player_id=row.player_id,
                       date=self.end + timedelta(days=1 if i == 1 else 0), buyer_id="viewer", price=1000000))
            db.commit()
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
        report = shadow_report(self.engine, "viewer", "L")
        self.assertEqual(report["categories"], {"unknown": 2, "purchased": 1})
        self.assertEqual(report["learning"]["samples"], 1)
        self.assertEqual(report["bids"]["aggressive"]["unknown"], 3)

    def test_final_empty_listing_and_ambiguous_evidence(self):
        self.snapshot()
        self.listed = {pid: obj for pid, obj in self.listed.items() if pid in ("0",)}
        for obj in self.listed.values():
            obj.expires_in, obj.offer_count = 0, 0
        from sync.shadow_analysis import record_closed_listings
        with Session(self.engine) as db:
            rows = db.exec(select(ShadowAnalysis).order_by(ShadowAnalysis.player_id)).all()
            pid = rows[-1].player_id
            for i in range(2):
                db.add(Transfer(id=str(i), league_id="L", player_id=pid, buyer_id="rival", price=10000, date=self.end))
            record_closed_listings(db, "viewer", "L", self.listed)
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
            self.assertTrue(rows[0].result["no_buyer"])
            self.assertIsNone(rows[-1].result["winner_price"])

    def test_confirmed_loss_precedes_alternative_win(self):
        self.snapshot()
        with Session(self.engine) as db:
            row = db.exec(select(ShadowAnalysis)).first()
            price = row.inputs["bids"]["standard"] - 10_000
            db.add(Transfer(id="sale", league_id="L", player_id=row.player_id, date=self.end,
                            buyer_id="rival", price=price))
            db.add(TradeLog(user_id="viewer", league_id="L", player_id=row.player_id, kind="bid",
                            purpose="profit", status="lost", at=self.at, resolved_at=self.end,
                            details={"winner_id": "rival", "winner_price": price}))
            db.commit()
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
        report = shadow_report(self.engine, "viewer", "L")
        self.assertEqual(report["bids"]["standard"]["won"], 1)
        self.assertEqual(report["learning"]["samples"], 1)
        self.assertEqual(report["learning"]["rate"], 0)

    def test_two_overlapping_listings_never_share_a_transfer(self):
        self.snapshot()
        with Session(self.engine) as db:
            row = db.exec(select(DecisionSnapshot)).first()
            db.add(DecisionSnapshot(**{**row.model_dump(), "auction": "relisted",
                "listed_at": self.at + timedelta(minutes=1), "expires_at": self.end + timedelta(minutes=15)}))
            db.add(Transfer(id="sale", league_id="L", player_id=row.player_id,
                            buyer_id="rival", price=1000, date=self.end))
            db.commit()
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
            self.assertTrue(all(r.result["winner_price"] is None for r in db.exec(select(ShadowAnalysis))))

    def test_computed_end_matches_a_transfer_seconds_away(self):
        """Exports 2026-12-01: the end is round time + expires_in (microseconds), Kickbase stores whole seconds
        after its own processing. One second of tolerance settled 0 of 57 ended auctions."""
        self.snapshot()
        with Session(self.engine) as db:
            row = db.exec(select(ShadowAnalysis).order_by(ShadowAnalysis.player_id)).first()
            price = row.inputs["bids"]["standard"] - 10_000
            db.add(Transfer(id="sale", league_id="L", player_id=row.player_id, buyer_id="rival", price=price,
                            date=self.end.replace(microsecond=0) + timedelta(seconds=41)))
            db.commit()
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
            db.refresh(row)
            self.assertEqual(row.result["winner_price"], price)
            self.assertEqual(row.result["outcomes"]["standard"], "won")
            self.assertEqual(row.result["match"], 2)

    def test_rows_closed_by_version_one_are_settled_again_once(self):
        self.snapshot()
        with Session(self.engine) as db:
            rows = db.exec(select(ShadowAnalysis).order_by(ShadowAnalysis.player_id)).all()
            for row in rows: ### What version 1 left: final, everything unknown, no marker
                row.result = {"outcomes": {k: "unknown" for k in row.inputs["bids"]}, "winner_price": None,
                              "own": False, "no_buyer": False}
                row.next_check = None
            rows[-1].result = {**rows[-1].result, "no_buyer": True}
            price = rows[0].inputs["bids"]["standard"] + 10_000
            for i, row in enumerate(rows):
                db.add(Transfer(id=str(i), league_id="L", player_id=row.player_id, buyer_id="rival", price=price,
                                date=self.end + timedelta(minutes=3)))
            db.commit()
            ### The round that made the snapshots already used this process's reopening: simulate a restart
            from sync import shadow_analysis
            shadow_analysis._reopened.clear()
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
            for row in rows:
                db.refresh(row)
            self.assertEqual(rows[0].result["outcomes"]["standard"], "lost")
            self.assertEqual(rows[0].result["match"], 2)
            self.assertNotIn("match", rows[-1].result, "confirmed no buyer stays as it was")
            ### Only once per process: a row closed again without evidence is not reopened every round
            rows[1].result = {k: v for k, v in rows[1].result.items() if k != "match"}
            rows[1].result = {**rows[1].result, "winner_price": None}
            rows[1].next_check = None
            db.add(rows[1])
            db.commit()
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
            db.refresh(rows[1])
            ### W15.08: its transfer is there, so the closed row is corrected (once) instead of staying without evidence
            self.assertEqual(rows[1].result["evidence"], "confirmed_transfer")
            self.assertEqual(rows[1].result["correction"]["why"], "late_transfer")
            corrected = dict(rows[1].result)
            settle_due(db, "viewer", "L", utcnow())
            db.commit()
            db.refresh(rows[1])
            self.assertIsNone(rows[1].next_check)
            self.assertEqual(rows[1].result, corrected, "nothing changes again without new evidence")

    def _settle(self, infer, synced_after_end=timedelta(hours=2), transfer_after_end=None):
        from db.models import League
        from sync import shadow_analysis
        shadow_analysis._reopened.clear()
        with Session(self.engine) as db:
            league = db.get(League, "L") or League(id="L", name="L")
            league.synced_at = self.end + synced_after_end
            db.add(league)
            ### W15.08: the inference rests on a complete read of the transfers, not on the league sync
            from db.models import LeagueSeason
            season = db.get(LeagueSeason, "L") or LeagueSeason(league_id="L")
            season.transfers_synced_at = self.end + synced_after_end
            db.add(season)
            row = db.exec(select(ShadowAnalysis).order_by(ShadowAnalysis.player_id)).first()
            start = analytics.market_value_day(self.end)
            if db.get(MarketValueHistory, row.player_id) is None:
                db.add(MarketValueHistory(player_id=row.player_id, points=[[start + i, row.inputs["bids"]["standard"] + i * 300_000] for i in range(4)]))
            if transfer_after_end is not None:
                db.add(Transfer(id="later", league_id="L", player_id=row.player_id, buyer_id="rival", price=1,
                                date=self.end + transfer_after_end))
            db.commit()
            shadow_analysis.settle_due(db, "viewer", "L", utcnow(), infer)
            db.commit()
            db.refresh(row)
            return row.player_id, row.result

    def test_no_buyer_is_not_inferred_with_the_flag_off(self):
        self.snapshot()
        _, result = self._settle("off")
        self.assertEqual(set(result["outcomes"].values()), {"unknown"})
        self.assertNotIn("no_buyer_inferred", result)
        self.assertNotIn("inferred", result)

    def test_no_buyer_inferred_wins_every_variant_and_counts_as_learning_data(self):
        """W14.30: a Kickbase listing without any transfer until two days after its end had no buyer."""
        self.snapshot()
        _, result = self._settle("dry_run")
        self.assertTrue(result["no_buyer_inferred"])
        self.assertEqual(set(result["outcomes"].values()), {"won"})
        self.assertIsNone(result["winner_price"])
        self.assertIn("hold_2", result["exits"])
        report = shadow_report(self.engine, "viewer", "L")
        self.assertEqual(report["categories"].get("missed"), 1)
        self.assertEqual(report["learning"]["samples"], 0, "inferred auctions never enter the win rate")

    def test_no_buyer_needs_a_covering_sync_and_no_later_transfer(self):
        self.snapshot()
        _, result = self._settle("dry_run", synced_after_end=timedelta(minutes=5))
        self.assertNotIn("no_buyer_inferred", result, "the sync did not cover the end")
        _, result = self._settle("live", transfer_after_end=timedelta(hours=3))
        self.assertNotIn("no_buyer_inferred", result, "a later transfer of the player: no conclusion")

    def test_shadow_only_notes_the_candidate_and_a_stage_change_reopens(self):
        self.snapshot()
        _, result = self._settle("shadow")
        self.assertTrue(result["no_buyer_candidate"])
        self.assertEqual(set(result["outcomes"].values()), {"unknown"})
        self.assertEqual(result["inferred"], "shadow")
        _, result = self._settle("dry_run")
        self.assertTrue(result["no_buyer_inferred"], "rows closed under shadow are looked at again under dry_run")
