"""W16.02-W16.04/W16.07: Manager DNA, its mapping onto the strategy and the recommendation contract.

- A neutral DNA proposes exactly the defaults; credit, limits and locks are never touched; every proposal
  validates against the strategy schema; riskier changes and conflicts are named.
- The DNA is stored per user and league, versioned, and a stale save is refused (409). Nothing of it
  changes the active strategy: the mapping is a preview.
- Recommendations carry scope, data time, evidence and stable codes; unknown stays unknown.
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from api.intelligence import router as intelligence_router
from api.routes import AppState, get_session, get_state, get_viewer, router
from auth.accounts import Viewer
from core import manager_dna as dna
from core import recommendation as rec
from core import strategy_config as sc
from core.config import Settings
from db import create_db_engine, init_db
from db.models import League, MarketBid, StrategyConfig, UserLeague

FAILED = []


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def pure() -> None:
    base = sc.default()
    neutral = dna.mapping(dna.default(), base)
    check(neutral["valid"] and neutral["changes"] == [], f"neutral DNA proposes exactly the defaults ({neutral['changes'][:2]})")
    for name in dna.PRESETS:
        result = dna.mapping(dna.preset(name), base)
        check(result["valid"], f"preset {name}: proposal validates ({result['errors'][:1]})")
        untouched = all(sc.get(result["config"], path) == sc.get(base, path) for path in dna.NOT_MAPPED)
        check(untouched, f"preset {name}: credit, limits and locks untouched")
    edge = {**dna.default(), "risk": 100, "points_focus": 100, "capital_growth": 100, "squad_stability": 0}
    result = dna.mapping(edge, base)
    check(result["valid"], "extreme DNA stays inside the schema bounds")
    codes = {c["code"] for c in result["conflicts"]}
    check(dna.RISK_INCREASE in codes and all(c["riskier"] for c in result["changes"]), "aggressive proposal: every change marked riskier")
    check(dna.DNA_POINTS_VS_GROWTH in codes, "points and growth both high: conflict named")
    safe = dna.mapping({**dna.default(), "risk": 0, "points_focus": 0, "capital_growth": 0, "squad_stability": 100}, base)
    check(not any(c["riskier"] for c in safe["changes"]) and dna.RISK_INCREASE not in {c["code"] for c in safe["conflicts"]},
          "cautious proposal: nothing marked riskier")
    check(sc.get(safe["config"], "finance.reserve") % dna.STEP == 0, "money rounded to the bid step")
    manual = {**base, "finance": {**base["finance"], "reserve": 750_000}}
    flagged = dna.mapping({**dna.default(), "risk": 30}, manual)
    check(dna.OVERRIDES_MANUAL in {c["code"] for c in flagged["conflicts"]}, "overwriting a manual value is named")
    check(dna.mapping(dna.default(), manual)["changes"][0]["path"] == "finance.reserve", "a neutral DNA also resets a manual value, visibly")
    _, errors = dna.validate({"risk": 101, "goal": "x", "foo": 1, "points_focus": True})
    check(len(errors) == 4, f"strict validation: range, goal, unknown field, bool ({len(errors)})")
    check(dna.validate({"risk": 10})[0]["capital_growth"] == 50, "missing fields keep the default")
    ### G review W16: a list as goal is a validation error, not a crash (was HTTP 500)
    check(dna.validate({"goal": []})[0] is None and dna.validate({"goal": {}})[1][0]["path"] == "goal", "goal of the wrong type rejected")
    check(dna.label(dna.preset("investor")) == "Investor" and dna.label({**dna.default(), "risk": 51}) == "Eigenes Profil", "labels")
    try:
        rec.Recommendation(id="x", scope=rec.Scope("1", "1", None), kind="buy", reason_code="lower", priority=1, title="", reason="", as_of=None)
        check(False, "lower-case reason code refused")
    except ValueError:
        check(True, "lower-case reason code refused")
    for bad in ({"reason_code": "BAD CODE"}, {"reason_code": "OK", "blocked_by": ["DATA-STALE"]}):
        try:
            rec.Recommendation(id="x", scope=rec.Scope("1", "1", None), kind="buy", priority=1, title="", reason="", as_of=None, **bad)
            check(False, f"G review W16: code {bad} refused")
        except ValueError:
            check(True, f"G review W16: code {bad} refused")
    scope = rec.Scope("1", "1", None)
    a = rec.Recommendation(id="balance", scope=scope, kind="sell", reason_code=rec.BALANCE_NEGATIVE, priority=2, title="A", reason="eins", as_of=None)
    b = rec.Recommendation(id="balance", scope=scope, kind="sell", reason_code=rec.BALANCE_NEGATIVE, priority=1, title="B", reason="zwei", as_of=None)
    merged = rec.dedupe([a, b])
    check(len(merged) == 1 and merged[0].priority == 1 and "eins" in merged[0].reason, "dedupe: most urgent wins, reasons kept")
    quality = {"areas": [{"key": "budget", "status": "stale", "safety": False, "at": "2026-12-01T00:00:00+00:00"},
                         {"key": "deadline", "status": "fresh", "safety": True, "at": "2026-12-02T00:00:00+00:00"}]}
    stale = rec.apply_quality(rec.Recommendation(id="x", scope=scope, kind="sell", reason_code=rec.BALANCE_NEGATIVE, priority=1, title="",
                                                 reason="", as_of=None, evidence=rec.CONFIRMED, depends_on=["budget"]), quality)
    check(stale.evidence == rec.UNKNOWN and stale.blocked_by == [rec.DATA_STALE] and stale.as_of.day == 1, "stale data: evidence unknown, data time kept")


def api() -> None:
    engine = create_db_engine("sqlite://")
    init_db(engine)
    with Session(engine) as s:
        s.add_all([
            League(id="10", name="Büro", synced_at=datetime.now(UTC), market_values_updated_at=datetime.now(UTC)),
            League(id="20", name="Familie"),
            UserLeague(user_id="1", league_id="10", budget=1_000_000, budget_updated_at=datetime.now(UTC)),
            UserLeague(user_id="1", league_id="20", budget=None),
            UserLeague(user_id="2", league_id="10", budget=-500_000),
            MarketBid(user_id="1", league_id="10", player_id="p", price=3_000_000),
        ])
        s.commit()
    app = FastAPI()
    app.include_router(router)
    app.include_router(intelligence_router)

    def sessions():
        with Session(engine) as session:
            yield session

    state = AppState(settings=Settings(), engine=engine, accounts=None, sync=None, live=None, scheduler=None)
    app.dependency_overrides[get_session] = sessions
    app.dependency_overrides[get_state] = lambda: state
    one = Viewer("1", "One", None, ("10", "20"), "s1")
    two = Viewer("2", "Two", None, ("10",), "s2")
    app.dependency_overrides[get_viewer] = lambda: one
    with TestClient(app) as client:
        first = client.get("/api/manager-dna?league=10").json()
        check(first["version"] == 0 and not first["stored"] and first["dna"] == dna.default(), "nothing saved: version 0, default DNA")
        check(client.get("/api/manager-dna/schema").json()["traits"][0]["max"] == 100, "schema carries the bounds")
        saved = client.put("/api/manager-dna?league=10", json={"dna": dna.preset("investor"), "expected_version": 0, "created_by": "preset"})
        check(saved.status_code == 200 and saved.json()["version"] == 1 and saved.json()["label"] == "Investor", "first save is version 1")
        stale = client.put("/api/manager-dna?league=10", json={"dna": dna.preset("safe"), "expected_version": 0})
        check(stale.status_code == 409, f"stale tab: 409 ({stale.status_code})")
        bad = client.put("/api/manager-dna?league=10", json={"dna": {"risk": 200}, "expected_version": 1})
        check(bad.status_code == 422 and client.get("/api/manager-dna?league=10").json()["version"] == 1, "invalid: 422, nothing stored")
        check(client.put("/api/manager-dna?league=10", json={"dna": dna.default()}).status_code == 422, "missing expected_version: 422")
        check(client.get("/api/manager-dna?league=20").json()["version"] == 0, "other league: own DNA")
        check(client.get("/api/manager-dna?league=30").status_code == 404, "foreign league: 404")
        preview = client.post("/api/manager-dna/mapping?league=10", json={}).json()
        check(preview["base_version"] == 1 and preview["valid"] and preview["changes"], "mapping of the stored DNA against strategy v1")
        with Session(engine) as s:
            configs = s.exec(select(StrategyConfig).where(StrategyConfig.user_id == "1")).all()
        check(len(configs) == 1 and configs[0].version == 1, "mapping activates nothing: strategy stays at version 1")

        rows = {r["league_id"]: r for r in client.get("/api/cockpit").json()}
        check(rows["20"]["recommendations"]["1"] == 1 and rows["20"]["recommendations"]["2"] == 1,
              f"never synced league: data blocks, unknown balance named ({rows['20']['recommendations']})")
        check(rows["10"]["dna"]["label"] == "Investor" and rows["20"]["dna"]["stored"] is False, "cockpit: DNA per league")
        recs = client.get("/api/recommendations?league=10").json()
        codes = {r["reason_code"] for r in recs}
        check(rec.BIDS_OVER_BALANCE in codes, f"bids over balance recommended ({sorted(codes)})")
        check(rec.DATA_STALE in codes and rec.DATA_BLOCKING not in codes, "fresh schedule, transfers never fully synced: a note, no block")
        check(rec.DNA_MISSING not in codes, "DNA saved: no prompt to set it")
        check(all(r["contract_version"] == 1 and r["scope"]["user_id"] == "1" and r["scope"]["league_id"] == "10" for r in recs), "scope and contract version")
        check(rows["10"]["recommendations"] == {str(p): sum(1 for r in recs if r["priority"] == p) for p in (1, 2, 3)}, "cockpit counts match")
        over = next(r for r in recs if r["reason_code"] == rec.BIDS_OVER_BALANCE)
        check(over["expected_effect"]["money"] == -2_000_000 and over["alternatives"] and over["target"]["route"] == "/markt", "effect, alternatives, deep link")
        app.dependency_overrides[get_viewer] = lambda: two
        theirs = client.get("/api/recommendations?league=10").json()
        their_codes = {r["reason_code"] for r in theirs}
        check(rec.BALANCE_NEGATIVE in their_codes and rec.DNA_MISSING in their_codes, "another user: own balance, own DNA")
        check(client.get("/api/manager-dna?league=10").json()["version"] == 0, "another user does not see user 1's DNA")
        unknown = next(r for r in client.get("/api/cockpit").json() if r["league_id"] == "10")
        check(unknown["budget"] == -500_000, "cockpit values per user")


def main() -> None:
    pure()
    api()
    print(f"\n{'All' if not FAILED else len(FAILED)} W16 manager checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
