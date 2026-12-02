"""W15.08: late transfers correct closed analyses; an incomplete transfer read never infers "no buyer".

Run from backend/: python tests/check_w15_late_transfers.py
"""

from __future__ import annotations

import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_shadow_storage as storage  # noqa: E402
from sqlmodel import Session, select  # noqa: E402

from db.models import League, ShadowAnalysis, Transfer, utcnow  # noqa: E402
from sync import learning_assist as la  # noqa: E402
from sync import shadow_analysis  # noqa: E402


class LateTransfers(unittest.TestCase):
    ### The fixture of the shadow storage checks, without running those checks again
    setUp = storage.ShadowStorage.setUp
    snapshot = storage.ShadowStorage.snapshot
    _settle = storage.ShadowStorage._settle

    def settle(self, infer: str, restart: bool = False):
        if restart:
            shadow_analysis._reopened.clear()
        with Session(self.engine) as db:
            shadow_analysis.settle_due(db, "viewer", "L", utcnow(), infer)
            db.commit()
            row = db.exec(select(ShadowAnalysis).order_by(ShadowAnalysis.player_id)).first()
            return dict(row.result)

    def test_api_outage_no_inference_without_a_complete_transfer_read(self):
        self.snapshot()
        with Session(self.engine) as db:
            league = League(id="L", name="L", synced_at=self.end + timedelta(hours=5))  # The league synced, the transfers did not
            db.add(league)
            db.commit()
        result = self.settle("dry_run", restart=True)
        self.assertNotIn("no_buyer_inferred", result)

    def test_late_transfer_corrects_an_inferred_outcome_once(self):
        self.snapshot()
        player, result = self._settle("dry_run")
        self.assertTrue(result["no_buyer_inferred"])
        self.assertEqual(result["evidence"], "inferred")
        with Session(self.engine) as db:
            row = db.exec(select(ShadowAnalysis).where(ShadowAnalysis.player_id == player)).first()
            price = row.inputs["bids"]["standard"] + 10_000
            ### The sync was down: the transfer at the auction's end is stored only now
            db.add(Transfer(id="late", league_id="L", player_id=player, buyer_id="rival", price=price, date=self.end + timedelta(minutes=2)))
            db.commit()
        corrected = self.settle("dry_run")
        self.assertEqual(corrected["evidence"], "confirmed_transfer")
        self.assertEqual(corrected["winner_price"], price)
        self.assertNotIn("no_buyer_inferred", corrected)
        self.assertEqual(corrected["outcomes"]["standard"], "lost", "the standard bid was below the real winner")
        self.assertEqual((corrected["correction"]["from"], corrected["correction"]["why"]), ("inferred", "late_transfer"))
        with Session(self.engine) as db:
            seen = {o["key"].split("@")[0]: o for o in la.observations(db, "L", "viewer", utcnow() - timedelta(days=60))}
        self.assertEqual(seen[player]["evidence"], "confirmed_transfer", "the learning observation follows the correction")
        ### A restart and another settlement change nothing more
        self.assertEqual(self.settle("dry_run", restart=True), corrected)
        self.assertEqual(self.settle("dry_run"), corrected)

    def test_switching_the_flag_off_takes_inferred_outcomes_back(self):
        self.snapshot()
        _, result = self._settle("dry_run")
        self.assertTrue(result["no_buyer_inferred"])
        off = self.settle("off")
        self.assertNotIn("no_buyer_inferred", off)
        self.assertEqual(off["evidence"], "unknown")
        self.assertEqual(off["correction"]["why"], "flag_off")
        self.assertEqual(self.settle("off", restart=True), off, "idempotent")

    def test_without_new_evidence_nothing_is_reopened(self):
        self.snapshot()
        _, closed = self._settle("off")
        self.assertEqual(closed["evidence"], "unknown")
        self.assertEqual(self.settle("off", restart=True), closed)
        self.assertNotIn("correction", closed)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=1).result
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("W15 late transfer checks passed.")
