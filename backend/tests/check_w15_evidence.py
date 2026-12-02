"""W15.07: every auction outcome carries its evidence class; inferred outcomes never drive autonomous learning.

Run from backend/: python tests/check_w15_evidence.py
"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session  # noqa: E402

from core import adaptive  # noqa: E402
from core import shadow_intelligence as si  # noqa: E402
from db import create_db_engine, init_db  # noqa: E402
from db.models import DecisionSnapshot, ShadowAnalysis, utcnow  # noqa: E402
from sync import learning_assist as la  # noqa: E402
from sync.shadow_report import shadow_report  # noqa: E402

NOW = utcnow()
PASSED = 0


def ok(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def add(session, pid: str, result: dict) -> None:
    listed = NOW - timedelta(days=4, minutes=len(pid))
    session.add(DecisionSnapshot(user_id="u", league_id="l", player_id=pid, auction=listed.isoformat(), first_seen=listed,
                                 listed_at=listed, expires_at=listed + timedelta(hours=8), reason="ROI_BELOW_MIN", value=3_000_000))
    session.add(ShadowAnalysis(user_id="u", league_id="l", player_id=pid, auction=listed.isoformat(),
                               inputs={"bids": {"standard": 3_000_000}, "cap": 9_000_000}, result=result))


def main() -> None:
    ### The classes, also for rows settled before W15.07 (no stored "evidence")
    ok(si.evidence_class({"winner_price": 3_500_000}) == si.CONFIRMED_TRANSFER, "a matched transfer")
    ok(si.evidence_class({"own": True}) == si.CONFIRMED_TRANSFER, "an own purchase")
    ok(si.evidence_class({"no_buyer": True}) == si.CONFIRMED_NO_BUYER, "a listing seen ending without a buyer")
    ok(si.evidence_class({"no_buyer_inferred": True, "outcomes": {"standard": "won"}}) == si.INFERRED, "a W14.30 conclusion")
    ok(si.evidence_class({"no_buyer_candidate": True}) == si.UNKNOWN, "a shadow-stage candidate is still unknown")
    ok(si.evidence_class(None) == si.UNKNOWN and si.evidence_class({}) == si.UNKNOWN, "nothing settled yet")

    engine = create_db_engine("sqlite://")
    init_db(engine)
    won = {"outcomes": {"standard": "won"}, "exits": {"hold_2": 3_600_000}}
    with Session(engine) as session:
        add(session, "t1", {**won, "winner_price": 2_900_000})
        add(session, "t2", {**won, "winner_price": 2_800_000})
        add(session, "i1", {**won, "no_buyer_inferred": True})
        add(session, "i2", {**won, "no_buyer_inferred": True})
        add(session, "i3", {**won, "no_buyer_inferred": True})
        add(session, "n1", {"outcomes": {"standard": "won"}, "no_buyer": True})
        add(session, "x1", {"outcomes": {}})
        session.commit()
    with Session(engine) as session:
        seen = la.observations(session, "l", "u", NOW - timedelta(days=60))
    by = {o["key"].split("@")[0]: o["evidence"] for o in seen}
    ok(by == {"t1": si.CONFIRMED_TRANSFER, "t2": si.CONFIRMED_TRANSFER, "i1": si.INFERRED, "i2": si.INFERRED, "i3": si.INFERRED,
              "n1": si.CONFIRMED_NO_BUYER, "x1": si.UNKNOWN}, f"every observation carries its class ({by})")

    trader = SimpleNamespace(engine=engine, forecast_quality=lambda _: {})
    shown = la.inputs(trader, "l", "u")["evidence"]["return"]
    auto = la.inputs(trader, "l", "u", autonomous=True)["evidence"]["return"]
    ok(shown["evidence"][si.INFERRED] == 3 and shown["n"] == 5, "proposals for a person show the inferred cases, labelled")
    ok(auto["n"] == 2 and auto["evidence"][si.INFERRED] == 0, "an autonomous step sees only the confirmed cases")
    ok(adaptive.evidence([{"reason": "ROI_BELOW_MIN", "kind": "missed", "finance": "feasible", "net": 1}])["return"]["evidence"]["unknown"] == 1,
       "an observation without a class counts as unknown")

    report = shadow_report(engine, "u", "l")
    ok(report["evidence"][si.INFERRED] == 3 and report["evidence"][si.CONFIRMED_TRANSFER] == 2, "the report counts the classes")
    engine.dispose()
    print(f"W15 evidence checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
