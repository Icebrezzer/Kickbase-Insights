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
import uuid
import zlib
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
from sync.strategy import ConfigConflict

if TYPE_CHECKING:
    from db.models import League, UserAutomation
    from sync.trader import TraderService

log = logging.getLogger(__name__)
FLAG = "bounded_learning"
SHADOW_DAYS = 60


def _state_key(league_id: str, user_id: str) -> str:
    return f"learning-auto:{league_id}:{user_id}"


### W15.09: at most this many analysed auctions feed one evaluation
SAMPLE_LIMIT = 5000


def sample_keys(rows: list[tuple[str, str, datetime, int, str]], limit: int = SAMPLE_LIMIT) -> list[tuple[str, str]]:
    """W15.09: a reproducible choice of at most `limit` auctions from `(player, auction, first seen, value,
    reason)`. The same rows give the same choice in any insert order and on any database. Above the limit
    every market value day, price class and decision (reason) keeps its share: strata are served in turn,
    and within one the order is a stable hash of the auction, not the newest or the oldest."""
    keys = sorted({(r[0], r[1]): r for r in rows}.values(), key=lambda r: (r[0], r[1]))
    if len(keys) <= limit:
        return [(r[0], r[1]) for r in keys]
    from core import coach

    strata: dict[tuple, list[tuple[str, str]]] = {}
    for player, auction, seen, value, reason in keys:
        stratum = (analytics.market_value_day(seen), coach.price_class(value or 0), reason or "")
        strata.setdefault(stratum, []).append((player, auction))
    queues = [sorted(members, key=lambda k: (zlib.crc32(f"{k[0]}@{k[1]}".encode()), k)) for _, members in sorted(strata.items())]
    chosen: list[tuple[str, str]] = []
    depth = 0
    while len(chosen) < limit:
        for queue in queues:
            if depth < len(queue):
                chosen.append(queue[depth])
                if len(chosen) == limit:
                    break
        depth += 1
    return sorted(chosen)


def observations(session: Session, league_id: str, user_id: str, since: datetime) -> list[dict]:
    """W14.08: one learning observation per auction. Shadow intelligence 2.0 (snapshot and its analysis)
    first; an older paper trade only when no analysed snapshot covers the same player and listing. Real
    outcomes (own purchase, real lost bid) are marked as such; hypothetical gains are never realized ones.
    W15.09: above SAMPLE_LIMIT analysed auctions a reproducible, stratified sample (`sample_keys`); every
    analysed auction still covers its paper trades, sampled or not."""
    from core.shadow_intelligence import CONFIRMED_TRANSFER, classify, evidence_class
    from db.models import DecisionSnapshot, ShadowAnalysis

    out: list[dict] = []
    covered: dict[str, list[tuple[datetime | None, datetime | None]]] = {}
    joined = (DecisionSnapshot.user_id == ShadowAnalysis.user_id) & (DecisionSnapshot.league_id == ShadowAnalysis.league_id) \
        & (DecisionSnapshot.player_id == ShadowAnalysis.player_id) & (DecisionSnapshot.auction == ShadowAnalysis.auction)
    scope = (DecisionSnapshot.user_id == user_id, DecisionSnapshot.league_id == league_id, DecisionSnapshot.first_seen >= since)
    light = session.exec(select(DecisionSnapshot.player_id, DecisionSnapshot.auction, DecisionSnapshot.first_seen, DecisionSnapshot.value,
                                DecisionSnapshot.reason, DecisionSnapshot.listed_at, DecisionSnapshot.expires_at)
                         .join(ShadowAnalysis, joined).where(*scope)).all()
    for player, _, seen, _, _, listed_at, expires_at in light:
        covered.setdefault(player, []).append((listed_at or seen, expires_at))
    chosen = set(sample_keys([(r[0], r[1], r[2], r[3], r[4]) for r in light]))
    statement = select(DecisionSnapshot, ShadowAnalysis).join(ShadowAnalysis, joined).where(*scope) \
        .order_by(DecisionSnapshot.first_seen, DecisionSnapshot.player_id, DecisionSnapshot.auction)
    for snap, record in session.exec(statement.execution_options(yield_per=500)):
        if (snap.player_id, snap.auction) not in chosen:
            continue
        kind, net, finance = classify(snap.reason, record.inputs, record.result)
        out.append({"key": f"{snap.player_id}@{snap.auction}", "source": "analysis", "reason": snap.reason, "kind": kind, "net": net,
                    "finance": finance, "real": bool(record.result.get("own") or record.result.get("real_lost")), "at": snap.first_seen,
                    "evidence": evidence_class(record.result)})
    for s in session.exec(select(ShadowTrade).where(ShadowTrade.league_id == league_id, ShadowTrade.user_id == user_id,
                                                    ShadowTrade.kind == "buy", ShadowTrade.status == "done", ShadowTrade.at >= since)
                          .order_by(ShadowTrade.at, ShadowTrade.player_id, ShadowTrade.id)).all():
        if any((start is None or start - timedelta(hours=1) <= s.at) and (end is None or s.at <= end + timedelta(hours=1))
               for start, end in covered.get(s.player_id, [])):
            continue # The same auction, already in the shadow intelligence
        out.append({"key": f"{s.player_id}@{s.at.isoformat()}", "source": "paper",
                    ### "near": the rules passed on it for return or margin; "profit": the trader would have bought it
                    "reason": "ROI_BELOW_MIN" if s.purpose == "near" else "BID_PLANNED", "purpose": s.purpose,
                    "kind": "missed" if (s.result or 0) > 0 else "avoided", "net": s.result, "finance": "unknown", "real": False, "at": s.at,
                    ### A finished paper trade was settled against the winner's price of a real transfer
                    "evidence": CONFIRMED_TRANSFER})
    return out


def inputs(trader: TraderService, league_id: str, user_id: str, autonomous: bool = False) -> dict:
    """The data behind the proposals: one observation per auction (W14.08), instant sales, forecast.
    W15.07: for an autonomous step only confirmed evidence counts; inferred outcomes need a person's look."""
    from core.shadow_intelligence import INFERRED

    since = utcnow() - timedelta(days=SHADOW_DAYS)
    with Session(trader.engine) as session:
        seen = observations(session, league_id, user_id, since)
        if autonomous:
            seen = [o for o in seen if o.get("evidence") != INFERRED]
        sales = load_state(session, "sell_ratio")
        ratio = learned_sell_ratio(session)
    paper = [o for o in seen if o["source"] == "paper"]
    return {
        "near": [o["net"] for o in paper if o.get("purpose") == "near"], "profit": [o["net"] for o in paper if o.get("purpose") == "profit"],
        "evidence": adaptive.evidence(seen), "observed": {"analysis": sum(1 for o in seen if o["source"] == "analysis"), "paper": len(paper)},
        "learned_sell_ratio": ratio, "sales": sales.get("sales"),
        "forecast": (trader.forecast_quality(league_id).get("h1") or {}),
    }


def _patch(proposal: dict) -> dict:
    section, key = proposal["path"].split(".", 1)
    return {"schema_version": sc.SCHEMA_VERSION, section: {key: proposal["after"]}}


def current(trader: TraderService, league_id: str, user_id: str, autonomous: bool = False) -> tuple[list[dict], dict]:
    version, opts = trader.configs.options(user_id, league_id)
    state = trader.learned_for(user_id, league_id)
    data = inputs(trader, league_id, user_id, autonomous)
    found = adaptive.proposals(opts, state, data)
    for p in found:
        p["config"] = _patch(p)
    return found, {"version": version, "opts": opts, "state": state, "evidence": data["evidence"], "observed": data["observed"]}


def overview(trader: TraderService, league_id: str, user_id: str, trader_flags: object) -> dict:
    found, ctx = current(trader, league_id, user_id)
    days = trader.forecast_quality(league_id).get("days")
    from sync.trader import _state_key as trader_state_key

    with Session(trader.engine) as session:
        auto = load_state(session, _state_key(league_id, user_id))
        versions = session.exec(select(ModelStateVersion).where(
            ModelStateVersion.key == trader_state_key(user_id, league_id)).order_by(ModelStateVersion.id)).all()
    stored = flags.load(trader_flags)
    return {
        "days": days, "min_days": adaptive.MIN_DAYS, "config_version": ctx["version"],
        "confidence": adaptive.confidence(ctx["state"], days),
        "age_weighted_shadow": adaptive.age_weighted_shadow([(v.created_at, v.data) for v in versions], utcnow()),
        "margin_bias": adaptive.margin_bias(ctx["state"], ctx["opts"]),
        "proposals": found,
        ### W14.08: what the proposals rest on, per cause, and how many auctions from which source
        "evidence": ctx["evidence"], "observed": ctx["observed"],
        "auto": {"flag": stored[FLAG], "parameters": list(adaptive.AUTO_PARAMETERS), "step_share": adaptive.STEP_SHARE,
                 "cooldown_days": adaptive.COOLDOWN_DAYS, "watch_days": adaptive.WATCH_DAYS,
                 "active": auto.get("active"), "pending": auto.get("pending"), "hold": auto.get("hold"), "log": (auto.get("log") or [])[-10:]},
        "flags": {name: stored[name] for name in ("learning_confidence", "variable_hold", FLAG)},
        "model_versions": [{"key": v.key, "at": v.created_at.isoformat(), "min_margin": v.data.get("min_margin"),
                            "gain_ratio": v.data.get("gain_ratio"), "version": v.data.get("version")} for v in versions[-10:]],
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


def _persist(trader: TraderService, key: str, auto: dict) -> None:
    """W14.04: the experiment's state after every step that writes elsewhere, so a restart in between finds it."""
    with Session(trader.engine) as session:
        _save(session, key, auto)
        session.commit()


def _log(auto: dict, now: datetime, text: str) -> None:
    auto["log"] = [*(auto.get("log") or []), {"at": now.isoformat(), "text": text}][-50:]


def _stop_reference(trader: TraderService, portfolio_id: int | None) -> None:
    if portfolio_id is None:
        return
    with Session(trader.engine) as session:
        ref = session.get(ShadowPortfolio, portfolio_id)
        if ref is not None and ref.active:
            ref.active = False
            session.add(ref)
            session.commit()


def _versions_with(trader: TraderService, row: UserAutomation, league_id: str, marker: str) -> list:
    return [v for v in trader.configs.history(row.user_id, league_id, 200) if marker in (v.note or "")]


def run(trader: TraderService, league: League, row: UserAutomation, now: datetime) -> str | None:
    """Once a day after a round: finish an interrupted step, watch a running one, or take a new one.
    Returns what happened. Switched off while a step runs: the step ends unjudged, nothing is rolled back."""
    stored = flags.load(row.trader_flags)
    stage = flags.effective(stored, FLAG, row.trader_live)
    key = _state_key(league.id, row.user_id)
    with Session(trader.engine) as session:
        auto = dict(load_state(session, key))
    if stage == flags.OFF:
        if not (auto.get("active") or auto.get("pending")):
            return None
        step = auto.get("active") or auto.get("pending") or {}
        _stop_reference(trader, step.get("portfolio_id"))
        auto["active"] = auto["pending"] = None
        text = f"Lernschritt {step.get('path')} beendet, weil der Lernmodus ausgeschaltet wurde: nicht bewertet, nichts zurückgenommen"
        _log(auto, now, text)
        _persist(trader, key, auto)
        _event(trader, row, league.id, text)
        return "aborted"
    today = analytics.market_value_day(now)
    if auto.get("checked_day") == today:
        return None
    auto["checked_day"] = today
    if auto.get("pending"):
        outcome = _recover(trader, league, row, auto, now)
    elif auto.get("active"):
        outcome = _monitor(trader, league, row, auto, now)
    else:
        outcome = _step(trader, league, row, auto, stage, now)
    _persist(trader, key, auto)
    return outcome


def _recover(trader: TraderService, league: League, row: UserAutomation, auto: dict, now: datetime) -> str:
    """W14.04: a step interrupted between the reference and the activation. The activation carries the
    step's marker in its note: found, the step runs on; not found, the orphaned reference is stopped."""
    pending = auto["pending"]
    found = _versions_with(trader, row, league.id, pending["marker"])
    if found:
        auto["active"] = {**pending, "to_version": found[0].version}
        text = f"Unterbrochener Lernschritt {pending['path']} wiedergefunden (Version {found[0].version}), Beobachtung läuft"
    else:
        _stop_reference(trader, pending.get("portfolio_id"))
        text = f"Unterbrochener Lernschritt {pending['path']} war nicht aktiviert: Referenzportfolio gestoppt"
    auto["pending"] = None
    _log(auto, now, text)
    return "recovered"


def _step(trader: TraderService, league: League, row: UserAutomation, auto: dict, stage: str, now: datetime) -> str | None:
    """E10.05: one bounded step, only live (the league trades live and the flag is live). Never while an
    earlier experiment could not be judged (`hold`): that needs a look by the user first."""
    if auto.get("hold"):
        return None
    last = auto.get("last_step_at")
    if last and now - datetime.fromisoformat(last) < timedelta(days=adaptive.COOLDOWN_DAYS):
        return None
    found, _ = current(trader, league.id, row.user_id, autonomous=True)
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
    data, errors = sc.validate(_patch({**candidate, "after": value}), active.data)
    if inputs_now is None or errors:
        return None
    squad, budget = inputs_now[0], inputs_now[1]
    marker = f"[lern:{uuid.uuid4().hex[:10]}]"
    key = _state_key(league.id, row.user_id)
    auto["pending"] = {"marker": marker, "portfolio_id": None, "from_version": active.version, "at": now.isoformat(),
                       "day": analytics.market_value_day(now), "path": candidate["path"], "before": candidate["before"], "after": value}
    _persist(trader, key, auto)
    ### E10.07: the reference keeps the old configuration and the flags of now (frozen); without a place for it there is no step
    try:
        with Session(trader.engine) as session:
            reference = shadow_portfolios.create(session, row.user_id, league.id, f"Referenz vor Lernschritt (v{active.version})",
                                                 active.data, flags.load(row.trader_flags), squad, budget, now)
            session.commit()
            auto["pending"]["portfolio_id"] = reference.id
    except ValueError:
        auto["pending"] = None
        _log(auto, now, f"Kein Lernschritt: kein Platz für ein Referenzportfolio (höchstens {pf.MAX_PORTFOLIOS})")
        return "no_room"
    _persist(trader, key, auto)
    try:
        new = trader.configs.activate(row.user_id, league.id, data, "learning",
                                      f"Lernschritt {candidate['path']}: {candidate['before']} → {value} {marker}", active.version)
    except ConfigConflict:
        _stop_reference(trader, auto["pending"]["portfolio_id"])
        auto["pending"] = None
        _log(auto, now, "Kein Lernschritt: die Konfiguration wurde gerade geändert")
        return "conflict"
    auto["active"] = {**auto["pending"], "to_version": new.version}
    auto["pending"] = None
    auto["last_step_at"] = now.isoformat()
    text = f"Lernschritt: {candidate['path']} {candidate['before']} → {value} (Version {new.version}); beobachtet {adaptive.WATCH_DAYS} Tage gegen ein Referenzportfolio"
    _log(auto, now, text)
    _event(trader, row, league.id, text)
    return "step"


def _finish(trader: TraderService, row: UserAutomation, league_id: str, auto: dict, now: datetime, text: str, hold: bool = False) -> None:
    _stop_reference(trader, auto["active"].get("portfolio_id"))
    auto["active"] = None
    if hold:
        auto["hold"] = text
    _log(auto, now, text)
    _event(trader, row, league_id, text)


def _monitor(trader: TraderService, league: League, row: UserAutomation, auto: dict, now: datetime) -> str:
    """E10.07 with W14.04: after the window the step stays or only its own parameter goes back, on the
    version seen (compare and swap). A parameter the user changed since is never touched; an experiment
    without a usable reference or comparison is not judged and holds further steps."""
    step = auto["active"]
    marker = step.get("rollback_marker")
    if marker and _versions_with(trader, row, league.id, marker):
        _finish(trader, row, league.id, auto, now, f"Lernschritt {step['path']} zurückgenommen (nach Neustart bestätigt)")
        return "rollback"
    with Session(trader.engine) as session:
        reference = session.get(ShadowPortfolio, step["portfolio_id"]) if step.get("portfolio_id") else None
        real = session.exec(select(ShadowPortfolio).where(ShadowPortfolio.user_id == row.user_id, ShadowPortfolio.league_id == league.id,
                                                          ShadowPortfolio.kind == "real")).first()
        since = step.get("day", 0)
        real_history = [h for h in (real.history if real else []) if h["day"] >= since]
        ref_history = [h for h in (reference.history if reference else []) if h["day"] >= since]
        reference_active = reference is not None and reference.active
        ### W14.11: manual transfers of the real account in the window make the comparison not comparable
        moves = shadow_portfolios.external_moves(session, row.user_id, league.id, datetime.fromisoformat(step["at"]))
    if not reference_active:
        _finish(trader, row, league.id, auto, now, f"Lernschritt {step['path']} nicht bewertbar: Referenzportfolio fehlt oder wurde gestoppt", hold=True)
        return "unassessable"
    comparison = pf.compare(real_history, ref_history, external_moves=moves)
    days = (now - datetime.fromisoformat(step["at"])).days
    verdict = adaptive.judge(comparison, days)
    if verdict == "watch":
        return "watch"
    if verdict == "unassessable":
        _finish(trader, row, league.id, auto, now, f"Lernschritt {step['path']} nicht bewertbar: zu wenig vergleichbare Tage ({comparison.get('days', 0)})", hold=True)
        return "unassessable"
    if verdict == "keep":
        _finish(trader, row, league.id, auto, now, f"Lernschritt {step['path']} bleibt nach {days} Tagen ({comparison.get('verdict')})")
        return "keep"
    ### Roll back only this parameter, and only when it still has the learned value
    active = trader.configs.active(row.user_id, league.id)
    now_value = sc.get(active.data, step["path"])
    if now_value != step["after"]:
        _finish(trader, row, league.id, auto, now,
                f"Rücknahme von {step['path']} blockiert: manuell auf {now_value} geändert (gelernt {step['after']}); deine Einstellung bleibt")
        return "blocked"
    data, errors = sc.validate(_patch({"path": step["path"], "after": step["before"]}), active.data)
    if errors:
        _log(auto, now, f"Rücknahme von {step['path']} nicht möglich: {errors[0]['message']}")
        return "failed"
    step["rollback_marker"] = f"[rueck:{uuid.uuid4().hex[:10]}]"
    _persist(trader, _state_key(league.id, row.user_id), auto)
    try:
        trader.configs.activate(row.user_id, league.id, data, "rollback",
                                f"Lernschritt {step['path']} zurückgenommen: Referenz besser {step['rollback_marker']}", active.version)
    except ConfigConflict:
        step.pop("rollback_marker", None)
        _log(auto, now, f"Rücknahme von {step['path']} verschoben: die Konfiguration wurde gerade geändert")
        return "conflict"
    except Exception:
        step.pop("rollback_marker", None)
        log.exception("Rollback of a learning step failed")
        _log(auto, now, f"Rücknahme von {step['path']} fehlgeschlagen; nächster Versuch morgen")
        return "failed"
    _finish(trader, row, league.id, auto, now, f"Lernschritt {step['path']} zurückgenommen ({step['after']} → {step['before']}): das Referenzportfolio war klar besser")
    return "rollback"


def release_hold(trader: TraderService, league_id: str, user_id: str) -> bool:
    """The user looked at an experiment that could not be judged: further steps are allowed again."""
    key = _state_key(league_id, user_id)
    with Session(trader.engine) as session:
        auto = dict(load_state(session, key))
        if not auto.get("hold"):
            return False
        auto["hold"] = None
        _save(session, key, auto)
        session.commit()
    return True
