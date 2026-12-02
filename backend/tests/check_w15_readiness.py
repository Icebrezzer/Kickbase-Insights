"""W15.19: matchday readiness; a hard risk is never hidden behind a good score.

Run from backend/: python tests/check_w15_readiness.py
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import readiness as r  # noqa: E402

PASSED = 0


def ok(condition: bool, message: str) -> None:
    global PASSED
    if not condition:
        raise SystemExit(f"FAILED: {message}")
    PASSED += 1


def main() -> None:
    fine = r.Facts(fielded=11, out=[], doubtful=[], budget=2_000_000, bids_due=1_000_000, lineup_known=True, schedule_stale=False)
    ready = r.assess(fine)
    ok(ready == {"state": r.READY, "score": 100, "hard": [], "soft": []}, f"all fine: ready, 100 ({ready})")
    ok(r.assess(fine) == ready, "deterministic")

    soft = r.assess(replace(fine, doubtful=["Meier"], better_by=12.4))
    ok(soft["state"] == r.LIMITED and soft["score"] == 70 and [s["code"] for s in soft["soft"]] == ["STARTER_DOUBTFUL", "BETTER_ELEVEN"], f"soft risks lower the score ({soft})")

    ### Every hard risk on its own: critical, no score, whatever else is fine
    for facts, code in [
        (replace(fine, fielded=10), "ELEVEN_INCOMPLETE"),
        (replace(fine, out=["Pohl"]), "STARTER_OUT"),
        (replace(fine, budget=-300_000), "BALANCE_NEGATIVE"),
        (replace(fine, budget=None), "BALANCE_UNKNOWN"),
        (replace(fine, bids_due=2_500_000), "BIDS_OVER_BALANCE"),
    ]:
        result = r.assess(facts)
        ok(result["state"] == r.CRITICAL and result["score"] is None and [h["code"] for h in result["hard"]] == [code], f"{code}: critical, no score ({result})")
    ok(r.assess(replace(fine, bids_due=2_500_000))["hard"][0]["text"] == "Gewinnen alle Gebote vor der Deadline, steht der Kontostand bei -500.000 €.",
       "the balance after every bid in euros, the sentence intact")

    ### Unknown is not zero: unreadable bids are a risk, not 0 €
    unknown = r.assess(replace(fine, bids_due=None))
    ok(unknown["state"] == r.LIMITED and unknown["soft"][0]["code"] == "BIDS_UNKNOWN", "unknown bids: limited, not ready")
    many = r.assess(replace(fine, doubtful=["a"], lineup_known=False, schedule_stale=True, better_by=30, bids_due=None, fielded=10))
    ok(many["state"] == r.CRITICAL and many["score"] is None and len(many["soft"]) == 5, "hard and soft apart, soft risks still listed")
    ok(r.assess(replace(fine, doubtful=["a"], lineup_known=False, schedule_stale=True, better_by=30, bids_due=None, budget=10**9))["score"] == 25, "score floor works on soft risks only")
    print(f"W15 readiness checks passed ({PASSED}).")


if __name__ == "__main__":
    main()
