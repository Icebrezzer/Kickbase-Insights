"""W14.08: one learning observation per auction from shadow intelligence 2.0 and the older paper trades,
and proposals that say what they rest on.

    python tests/check_w14_pipeline.py
"""

from __future__ import annotations

import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session  # noqa: E402

from core import adaptive  # noqa: E402
from core import trader as t  # noqa: E402
from db import create_db_engine, init_db  # noqa: E402
from db.models import DecisionSnapshot, ShadowAnalysis, ShadowTrade  # noqa: E402
from sync import learning_assist as la  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def analysed(session: Session, pid: str, reason: str, standard: str, hold_2: int | None, cap: int = 9_000_000, own: bool = False,
             listed: datetime | None = None) -> None:
    listed = listed or NOW - timedelta(days=5)
    auction = listed.isoformat()
    session.add(DecisionSnapshot(user_id="u1", league_id="l1", player_id=pid, auction=auction, first_seen=listed, listed_at=listed,
                                 expires_at=listed + timedelta(hours=10), reason=reason))
    result = {"outcomes": {"standard": standard}, "own": own}
    if hold_2 is not None:
        result["exits"] = {"hold_2": hold_2}
    session.add(ShadowAnalysis(user_id="u1", league_id="l1", player_id=pid, auction=auction,
                               inputs={"bids": {"standard": 5_000_000}, "cap": cap}, result=result))


def main() -> None:
    ### Evidence per cause: one auction once, real outcomes first, unfinanceable ones no chance
    obs = [
        {"reason": "ROI_BELOW_MIN", "kind": "missed", "net": 400_000, "finance": "feasible", "real": False, "source": "analysis"},
        {"reason": "ROI_BELOW_MIN", "kind": "avoided", "net": -200_000, "finance": "feasible", "real": True, "source": "analysis"},
        {"reason": "MARGIN_BELOW_MIN", "kind": "missed", "net": 100_000, "finance": "unknown", "real": False, "source": "paper"},
        {"reason": "ROI_BELOW_MIN", "kind": "missed", "net": 900_000, "finance": "infeasible", "real": False, "source": "analysis"},
        {"reason": "ROI_BELOW_MIN", "kind": "unknown", "net": None, "finance": "feasible", "real": False, "source": "analysis"},
        {"reason": "BUDGET", "kind": "missed", "net": 500_000, "finance": "infeasible", "real": False, "source": "analysis"},
    ]
    ev = adaptive.evidence(obs)
    ok(ev["return"]["n"] == 3 and ev["return"]["effective_n"] == 2.0, f"three decided, financeable auctions; real ones weigh double ({ev['return']})")
    ok(ev["return"]["missed_share"] == 0.5, "missed share weighted: 1.0 of 2.0")
    ok(ev["return"]["sources"] == {"analysis": 2, "paper": 1}, "sources counted")
    ok(ev["money"]["n"] == 0 and ev["money"]["unfinanceable"] == 1, "a missed chance nobody could pay is no chance, only counted")

    ### Proposals rest on the evidence and say so
    opts = t.Options(min_roi=5.0, credit_utilization=50)
    strong = [{"reason": "ROI_BELOW_MIN", "kind": "missed", "net": 300_000, "finance": "feasible", "real": True, "source": "analysis"}] * 12
    found = adaptive.proposals(opts, t.Learned(), {"evidence": adaptive.evidence(strong)})
    roi = next(p for p in found if p["id"] == "roi-lower")
    ok(roi["after"] == 4.0 and roi["basis"]["sources"]["analysis"] == 12 and "kein Beweis" in roi["benefit"], f"a lower minimum return, with its basis ({roi})")
    few = [{**o, "real": False} for o in strong[:12]]
    ok(not any(p["id"] == "roi-lower" for p in adaptive.proposals(opts, t.Learned(), {"evidence": adaptive.evidence(few)})),
       "12 hypothetical observations weigh only 6: no proposal")
    mixed = [{**o, "kind": "avoided", "net": -300_000} for o in strong[:8]] + strong[:6]
    ok(not any(p["id"] == "roi-lower" for p in adaptive.proposals(opts, t.Learned(), {"evidence": adaptive.evidence(mixed)})),
       "mostly avoided losses: no proposal")
    money = [{"reason": "BUDGET", "kind": "missed", "net": 1, "finance": "infeasible", "real": False, "source": "analysis"}] * 10
    hint = next(p for p in adaptive.proposals(opts, t.Learned(), {"evidence": adaptive.evidence(money)}) if p["id"] == "credit-hint")
    ok(hint.get("hint") and not hint["auto_allowed"] and hint["after"] == 60, "money as the cause: only a hint, never automatic")
    ok(not any(p["id"] == "credit-hint" for p in adaptive.proposals(t.Options(credit_utilization=100), t.Learned(), {"evidence": adaptive.evidence(money)})),
       "already all credit: no hint")

    ### The pipeline: one observation per auction, shadow intelligence first
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        engine = create_db_engine(f"sqlite:///{Path(tmp) / 'p.db'}")
        init_db(engine)
        listed = NOW - timedelta(days=5)
        with Session(engine) as s:
            analysed(s, "a", "ROI_BELOW_MIN", "won", 5_600_000)
            analysed(s, "b", "ROI_BELOW_MIN", "lost", None)
            analysed(s, "c", "BUDGET", "won", 5_900_000, cap=4_000_000)
            analysed(s, "d", "BID_PLANNED", "won", 5_000_000, own=True)
            ### The same auction of a as an older paper trade, and another one only on paper
            s.add(ShadowTrade(league_id="l1", user_id="u1", player_id="a", at=listed + timedelta(hours=2), kind="buy", purpose="near",
                              status="done", bid=5_000_000, result=600_000))
            s.add(ShadowTrade(league_id="l1", user_id="u1", player_id="e", at=listed, kind="buy", purpose="near", status="done",
                              bid=5_000_000, result=-100_000))
            s.add(ShadowTrade(league_id="l2", user_id="u1", player_id="f", at=listed, kind="buy", purpose="near", status="done", result=1))
            s.commit()
        with Session(engine) as s:
            seen = la.observations(s, "l1", "u1", NOW - timedelta(days=60))
        keys = [o["key"] for o in seen]
        ok(len(keys) == len(set(keys)) == 5, f"one observation per auction: a, b, c, d from the analysis, e from paper ({keys})")
        ok(sum(1 for o in seen if o["key"].startswith("a@")) == 1 and next(o for o in seen if o["key"].startswith("a@"))["source"] == "analysis",
           "a is counted once, from the shadow intelligence")
        ok(not any(o["key"].startswith("f@") for o in seen), "another league's paper trade is not mixed in")
        by = {o["key"].split("@")[0]: o for o in seen}
        ok(by["a"]["kind"] == "missed" and by["a"]["net"] == 600_000 and by["a"]["finance"] == "feasible", "a: a financeable missed chance")
        ok(by["b"]["kind"] == "lost" and by["c"]["finance"] == "infeasible", "b lost (no evidence), c not financeable")
        ok(by["d"]["real"] and by["d"]["kind"] == "purchased", "d: a real purchase, not a hypothetical gain")
        ok(by["e"]["source"] == "paper" and by["e"]["kind"] == "avoided", "e: only on paper, a loss avoided")
        engine.dispose()
    print(f"All {passed} learning pipeline checks passed.")


if __name__ == "__main__":
    main()
