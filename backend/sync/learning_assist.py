"""Assisted and bounded learning (E10.03-E10.07) on top of core.adaptive.

- overview: how far each learned value is trusted, the proposals with their data, the model versions;
- accept (E10.04): a proposal becomes a new configuration version with created_by "learning";
- run (E10.05/E10.07, flag bounded_learning, live only): at most one small step per COOLDOWN_DAYS on
  the few AUTO_PARAMETERS, always with a reference portfolio that keeps the old configuration; after
  WATCH_DAYS the step is rolled back when the reference did clearly better. No reference, no step.

Never a safety rule, a flag or the sale ratio (S14); never a Kickbase call (S12).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlmodel import Session, select

from core import adaptive, analytics, flags
from core import portfolios as pf
from core import strategy_config as sc
from db.models import ModelState, ModelStateVersion, ShadowPortfolio, ShadowTrade, utcnow
from sync import shadow_portfolios
from sync.learning import load_state, record_version
from sync.learning import sell_ratio as learned_sell_ratio

if TYPE_CHECKING:
    from db.models import League, UserAutomation
    from sync.trader import TraderService

log = logging.getLogger(__name__)
FLAG = "bounded_learning"
SHADOW_DAYS = 60


def _state_key(league_id: str, user_id: str) -> str:
    return f"learning-auto:{league_id}:{user_id}"


def inputs(trader: TraderService, league_id: str, user_id: str) -> dict:
    """The data behind the proposals: paper trades of this user and league, instant sales, forecast."""
    since = utcnow() - timedelta(days=SHADOW_DAYS)
    with Session(trader.engine) as session:
        rows = session.exec(select(ShadowTrade.purpose, ShadowTrade.result).where(
            ShadowTrade.league_id == league_id, ShadowTrade.user_id == user_id, ShadowTrade.kind == "buy",
            ShadowTrade.status == "done", ShadowTrade.at >= since)).all()
        sales = load_state(session, "sell_ratio")
        ratio = learned_sell_ratio(session)
    return {
        "near": [r for p, r in rows if p == "near"], "profit": [r for p, r in rows if p == "profit"],
        "learned_sell_ratio": ratio, "sales": sales.get("sales"),
        "forecast": (trader.forecast_quality(league_id).get("h1") or {}),
    }


def _patch(proposal: dict) -> dict:
    section, key = proposal["path"].split(".", 1)
    return {"schema_version": sc.SCHEMA_VERSION, section: {key: proposal["after"]}}


def current(trader: TraderService, league_id: str, user_id: str) -> tuple[list[dict], dict]:
    version, opts = trader.configs.options(user_id, league_id)
    state = trader.learned_for(league_id)
    found = adaptive.proposals(opts, state, inputs(trader, league_id, user_id))
    for p in found:
        p["config"] = _patch(p)
    return found, {"version": version, "opts": opts, "state": state}


def overview(trader: TraderService, league_id: str, user_id: str, trader_flags: object) -> dict:
    found, ctx = current(trader, league_id, user_id)
    days = trader.forecast_quality(league_id).get("days")
    with Session(trader.engine) as session:
        auto = load_state(session, _state_key(league_id, user_id))
        versions = session.exec(select(ModelStateVersion).where(
            ModelStateVersion.key.in_(["trader", f"trader:{league_id}"])).order_by(ModelStateVersion.id.desc()).limit(10)).all()
    stored = flags.load(trader_flags)
    return {
        "days": days, "min_days": adaptive.MIN_DAYS, "config_version": ctx["version"],
        "confidence": adaptive.confidence(ctx["state"], days),
        "margin_bias": adaptive.margin_bias(ctx["state"], ctx["opts"]),
        "proposals": found,
        "auto": {"flag": stored[FLAG], "parameters": list(adaptive.AUTO_PARAMETERS), "step_share": adaptive.STEP_SHARE,
                 "cooldown_days": adaptive.COOLDOWN_DAYS, "watch_days": adaptive.WATCH_DAYS,
                 "active": auto.get("active"), "log": (auto.get("log") or [])[-10:]},
        "flags": {name: stored[name] for name in ("learning_confidence", "variable_hold", FLAG)},
        "model_versions": [{"key": v.key, "at": v.created_at.isoformat(), "min_margin": v.data.get("min_margin"),
                            "gain_ratio": v.data.get("gain_ratio"), "version": v.data.get("version")} for v in versions],
    }


def accept(trader: TraderService, league_id: str, user_id: str, proposal_id: str, expected: int | None):
    """E10.04: the proposal as a new configuration version. KeyError when it is no longer proposed,
    ValueError when the configuration is invalid, ConfigConflict when another version is active."""
    found, _ = current(trader, league_id, user_id)
    proposal = next((p for p in found if p["id"] == proposal_id), None)
    if proposal is None:
        raise KeyError(proposal_id)
    active = trader.configs.active(user_id, league_id)
    data, errors = sc.validate(proposal["config"], active.data)
    if errors:
        raise ValueError(errors)
    return trader.configs.activate(user_id, league_id, data, "learning", f"Lernvorschlag {proposal_id}: {proposal['benefit']}"[:200], expected)


def _save(session: Session, key: str, data: dict) -> None:
    row = session.get(ModelState, key) or ModelState(key=key)
    record_version(session, key, row.data, data)
    row.data, row.updated_at = data, utcnow()
    session.add(row)


def _event(trader: TraderService, row: UserAutomation, league_id: str, text: str, push: bool = True) -> None:
    trader.automation.record(row.user_id, league_id, "trader-learning", text)
    if push:
        trader._pushes.append((row.user_id, "Autotrader: Lernen", text, f"trader-learning-{league_id}"))


def run(trader: TraderService, league: League, row: UserAutomation, now: datetime) -> str | None:
    """Once a day after a round: watch an earlier step, or take a new one. Returns what happened."""
    stored = flags.load(row.trader_flags)
    stage = flags.effective(stored, FLAG, row.trader_live)
    if stage == flags.OFF:
        return None
    key = _state_key(league.id, row.user_id)
    today = analytics.market_value_day(now)
    with Session(trader.engine) as session:
        auto = dict(load_state(session, key))
    if auto.get("checked_day") == today:
        return None
    auto["checked_day"] = today
    outcome = _monitor(trader, league, row, auto, now) if auto.get("active") else _step(trader, league, row, auto, stage, now)
    with Session(trader.engine) as session:
        _save(session, key, auto)
        session.commit()
    return outcome


def _log(auto: dict, now: datetime, text: str) -> None:
    auto["log"] = [*(auto.get("log") or []), {"at": now.isoformat(), "text": text}][-50:]


def _step(trader: TraderService, league: League, row: UserAutomation, auto: dict, stage: str, now: datetime) -> str | None:
    """E10.05: one bounded step, only live (the league trades live and the flag is live)."""
    last = auto.get("last_step_at")
    if last and now - datetime.fromisoformat(last) < timedelta(days=adaptive.COOLDOWN_DAYS):
        return None
    found, ctx = current(trader, league.id, row.user_id)
    candidate = next((p for p in found if p["auto_allowed"]), None)
    if candidate is None:
        return None
    value = adaptive.bounded(candidate["path"], candidate["before"], candidate["after"])
    if value is None:
        return None
    if stage != flags.LIVE:
        _log(auto, now, f"Würde {candidate['path']} von {candidate['before']} auf {value} ändern (Flag nicht live)")
        return "logged"
    inputs_now = trader._last_inputs.get((league.id, row.user_id))
    active = trader.configs.active(row.user_id, league.id)
    data, errors = sc.validate({**_patch({**candidate, "after": value})}, active.data)
    if inputs_now is None or errors:
        return None
    squad, budget = inputs_now[0], inputs_now[1]
    ### E10.07: the reference keeps the old configuration; without a place for it there is no step
    try:
        with Session(trader.engine) as session:
            reference = shadow_portfolios.create(session, row.user_id, league.id, f"Referenz vor Lernschritt (v{active.version})",
                                                 active.data, {}, squad, budget, now)
            session.commit()
            reference_id = reference.id
    except ValueError:
        _log(auto, now, f"Kein Lernschritt: kein Platz für ein Referenzportfolio (höchstens {pf.MAX_PORTFOLIOS})")
        return "no_room"
    new = trader.configs.activate(row.user_id, league.id, data, "learning",
                                  f"Lernschritt {candidate['path']}: {candidate['before']} → {value}")
    auto["last_step_at"] = now.isoformat()
    auto["active"] = {"portfolio_id": reference_id, "from_version": active.version, "to_version": new.version,
                      "at": now.isoformat(), "day": analytics.market_value_day(now), "path": candidate["path"],
                      "before": candidate["before"], "after": value}
    text = f"Lernschritt: {candidate['path']} {candidate['before']} → {value} (Version {new.version}); beobachtet {adaptive.WATCH_DAYS} Tage gegen ein Referenzportfolio"
    _log(auto, now, text)
    _event(trader, row, league.id, text)
    return "step"


def _monitor(trader: TraderService, league: League, row: UserAutomation, auto: dict, now: datetime) -> str:
    """E10.07: after the window the step stays, or is rolled back when the reference did clearly better."""
    step = auto["active"]
    with Session(trader.engine) as session:
        reference = session.get(ShadowPortfolio, step["portfolio_id"])
        real = session.exec(select(ShadowPortfolio).where(ShadowPortfolio.user_id == row.user_id, ShadowPortfolio.league_id == league.id,
                                                          ShadowPortfolio.kind == "real")).first()
        since = step.get("day", 0)
        real_history = [h for h in (real.history if real else []) if h["day"] >= since]
        ref_history = [h for h in (reference.history if reference else []) if h["day"] >= since]
    comparison = pf.compare(real_history, ref_history)
    days = (now - datetime.fromisoformat(step["at"])).days
    verdict = adaptive.judge(comparison, days)
    if reference is None:
        verdict = "keep" # Reference gone (stopped by hand): nothing to compare with, the step stays
    if verdict == "watch":
        return "watch"
    if verdict == "rollback":
        old = trader.configs.version(row.user_id, league.id, step["from_version"])
        if old is not None:
            data, errors = sc.validate(old.data)
            if not errors:
                trader.configs.activate(row.user_id, league.id, data, "rollback",
                                        f"Lernschritt {step['path']} zurückgenommen: Referenz besser ({comparison.get('verdict')})")
        text = f"Lernschritt {step['path']} zurückgenommen: das Referenzportfolio war klar besser"
    else:
        text = f"Lernschritt {step['path']} bleibt nach {days} Tagen ({comparison.get('verdict')})"
    with Session(trader.engine) as session:
        ref = session.get(ShadowPortfolio, step["portfolio_id"])
        if ref is not None:
            ref.active = False
            session.add(ref)
            session.commit()
    auto["active"] = None
    _log(auto, now, text)
    _event(trader, row, league.id, text)
    return verdict

