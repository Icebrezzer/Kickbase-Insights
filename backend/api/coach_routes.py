"""REST API of the manager tools: matchday, best eleven, instant sales, automation and push."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlmodel import Session

from api.routes import (
    LeagueDep,
    LeagueIdDep,
    PlayerIdPath,
    SessionDep,
    StateDep,
    ViewerDep,
    ask_kickbase,
    cached,
    forget_private,
    forget_scouted,
    insights,
    refresh_after_action,
    shows_balances,
    trade_lock,
)
from api.schemas import (
    AutomationEventOut,
    AutomationSettingsOut,
    AutomationSettingsPut,
    BuyOptionOut,
    CoachOut,
    ForecastQualityOut,
    LearningOut,
    LineupApplyOut,
    ManagerDetailOut,
    PushKeyOut,
    PushSubscriptionIn,
    RivalsOut,
    ScoutRunOut,
    SellOut,
    TraderImportIn,
    TraderImportOut,
    TraderOptionsIn,
    TraderOut,
)
from core import flags as feature_flags
from core import strategy_config, strategy_health
from core.trader import PLAYER_RULES, PROFILES, Learned, Options, check_player_rules
from core.trader import profile as profile_options
from db.models import UserAutomation, utcnow
from kickbase import KickbaseClient
from sync.automation import SettingsConflict
from sync.shadow_report import shadow_report
from sync.strategy import ConfigConflict

router = APIRouter(prefix="/api")

### A manual scouting run at most this often per user
SCOUT_COOLDOWN = timedelta(minutes=2)
_last_scout: dict[tuple[str, str], datetime] = {}


def _automation(state):
    if state.automation is None:
        raise HTTPException(503, "Die Automatik ist nicht gestartet.")
    return state.automation


@router.get("/coach", response_model=CoachOut)
async def coach(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> CoachOut:
    """The viewer's next matchday: deadline, checks, expected points, best eleven, budget rescue."""
    automation = _automation(state)
    return await ask_kickbase(state, viewer, lambda client: automation.coach_view(league, viewer.user_id, client))


@router.post("/coach/lineup", response_model=LineupApplyOut)
async def apply_lineup(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> LineupApplyOut:
    """Saves the best eleven at Kickbase."""
    automation = _automation(state)
    async with automation._lock(viewer.user_id, league.id):
        result = await ask_kickbase(
            state, viewer, lambda client: automation.apply_lineup(league, viewer.user_id, client)
        )
    state.live._lineups.pop(league.id, None)
    return result


@router.post("/squad/{player_id}/sell", response_model=SellOut)
async def sell(
    state: StateDep, league: LeagueDep, league_id: LeagueIdDep, viewer: ViewerDep, player_id: PlayerIdPath
) -> SellOut:
    """Sells one of the viewer's players to Kickbase right away. Cannot be undone."""
    automation = _automation(state)

    async def call(client: KickbaseClient) -> SellOut:
        result = await automation.sell(league, viewer.user_id, client, player_id)
        await refresh_after_action(state, league_id, viewer.user_id, client)
        ### The squads of the league changed, a sync brings the stored data up to date
        state.spawn(state.sync.run(league_id, client, "manual", viewer.name))
        return result

    async with automation._lock(viewer.user_id, league_id), trade_lock(state, viewer.user_id, league_id):
        result = await ask_kickbase(state, viewer, call)
        forget_private(state, league_id, viewer)
    return result


@router.get("/rivals", response_model=RivalsOut)
def rivals(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep) -> RivalsOut:
    """Every manager as a bidder: habits, needs, weaknesses, money and the auctions he won against you."""
    allowed = shows_balances(state.settings, viewer)
    return cached(state, league, ("rivals",), lambda: insights(state, session, league, viewer).rival_profiles(allowed), viewer)


@router.get("/managers/{manager_id}/detail", response_model=ManagerDetailOut)
async def manager_detail(
    state: StateDep,
    league: LeagueDep,
    viewer: ViewerDep,
    manager_id: Annotated[str, Path(pattern=r"^\d+$")],
    day: Annotated[int | None, Query(ge=1, le=60)] = None,
) -> ManagerDetailOut:
    """Everything about one manager: squad, lineup, values, clubs, transfers, achievements, season."""
    current: list[str] | None = None
    if day is None:
        try:
            lineups = await ask_kickbase(state, viewer, lambda client: state.live.lineups(league, client))
            current = lineups.lineups.get(manager_id)
        except HTTPException:
            current = None
    allowed = shows_balances(state.settings, viewer)

    def build() -> ManagerDetailOut | None:
        with Session(state.engine) as session:
            return insights(state, session, league, viewer).manager_detail(manager_id, allowed, current, day)

    result = await asyncio.to_thread(build)
    if result is None:
        raise HTTPException(404, "Diesen Manager gibt es in der Liga nicht.")
    return result


@router.get("/planner/buys", response_model=list[BuyOptionOut])
def buy_planner(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep) -> list[BuyOptionOut]:
    """Market players worth buying now, by value gain until the deadline and expected points."""
    return cached(state, league, ("buys",), lambda: insights(state, session, league, viewer).buy_options(), viewer)


@router.get("/learning", response_model=LearningOut)
async def learning_status(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> LearningOut:
    """What the app learned: expected points weights, bidder model, achievement counting, sell ratio,
    balance correction, and the viewer's achievements next to Kickbase's own counters."""
    automation = _automation(state)

    def build() -> LearningOut:
        status = automation.learning.status(league)
        with Session(state.engine) as session:
            return insights(state, session, league, viewer).learning_view(status)

    return await asyncio.to_thread(build)


@router.get("/odds/sample")
async def odds_sample(state: StateDep, viewer: ViewerDep) -> list[dict]:
    """The latest stored answers of the odds sources, to check Kickbase's undocumented bet link."""
    automation = _automation(state)
    if automation.odds is None:
        return []
    return await asyncio.to_thread(automation.odds.sample)


### ===============================================================================
### Automation settings
### ===============================================================================

def _settings_out(state, viewer, row) -> AutomationSettingsOut:
    automation = state.automation
    return AutomationSettingsOut(
        auto_scout=row.auto_scout,
        scout_threshold=row.scout_threshold,
        scout_limit=row.scout_limit,
        auto_lineup=row.auto_lineup,
        deadline_alerts=row.deadline_alerts,
        listing_alerts=row.listing_alerts,
        sell_alerts=row.sell_alerts,
        trader=row.trader,
        trader_live=row.trader_live,
        trader_profit=row.trader_profit,
        trader_options=Options.load(row.trader_options).__dict__,
        revision=row.settings_revision or 0,
        trader_on_server=state.settings.automation.trader,
        session_expires_at=automation.session_expiry(viewer.user_id),
        uses_service_account=automation.accounts.service_user_id == viewer.user_id,
    )


@router.get("/automation/settings", response_model=AutomationSettingsOut)
async def get_automation(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> AutomationSettingsOut:
    automation = _automation(state)
    row = await asyncio.to_thread(automation.get_settings, viewer.user_id, league_id)
    return await asyncio.to_thread(_settings_out, state, viewer, row)


@router.put("/automation/settings", response_model=AutomationSettingsOut)
async def put_automation(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: AutomationSettingsPut
) -> AutomationSettingsOut:
    automation = _automation(state)
    values = body.model_dump(exclude={"expected_revision"})

    ### A changed option is a new version of the stored configuration (E02.03), in the order of the saves
    def follow(row) -> None:
        automation.trader.configs.follow_options(viewer.user_id, league_id, Options.load(row.trader_options), "settings")

    try:
        row = await asyncio.to_thread(automation.update_settings, viewer.user_id, league_id, values, body.expected_revision, follow)
    except SettingsConflict as error:
        raise HTTPException(
            409,
            "Die Einstellungen wurden inzwischen an anderer Stelle geändert. Die aktuelle Fassung ist geladen, bitte die Änderung prüfen.",
        ) from error
    return await asyncio.to_thread(_settings_out, state, viewer, row)


@router.get("/automation/events", response_model=list[AutomationEventOut])
async def automation_events(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep):
    automation = _automation(state)
    return await asyncio.to_thread(automation.events, viewer.user_id, league_id)


@router.get("/automation/trader", response_model=TraderOut)
async def trader_view(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> TraderOut:
    """The autotrader's bids and sales, the weekly statistics and what it learned (shared by all leagues)."""
    automation = _automation(state)
    return TraderOut.model_validate(await asyncio.to_thread(automation.trader.view, viewer.user_id, league_id))


@router.get("/automation/trader/export")
async def trader_export(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, days: Annotated[int, Query(ge=1, le=60)] = 7
) -> dict:
    """Settings, learned values, trades, paper trades, events and every round's decisions as one JSON,
    to review and tune the trader with an AI."""
    automation = _automation(state)
    return await asyncio.to_thread(automation.trader.export, viewer.user_id, league_id, days)


@router.post("/automation/trader/import", response_model=TraderImportOut)
async def trader_import(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: TraderImportIn) -> TraderImportOut:
    """Changes the given options of this league and the given learned values (all leagues), clamped.
    No rebuild needed."""
    automation = _automation(state)
    if body.learned is not None and not state.settings.automation.may_tune_learning(viewer.user_id, viewer.name):
        raise HTTPException(403, "Gelernte Werte gelten für alle Ligen und dürfen nur von KBI_AUTOMATION__TRADER_ADMINS geändert werden.")
    known_options, known_learned = set(Options.__dataclass_fields__), set(Learned.__dataclass_fields__)
    ignored = [f"options.{k}" for k in body.options or {} if k not in known_options]
    ignored += [f"learned.{k}" for k in body.learned or {} if k not in known_learned]
    await asyncio.to_thread(automation.trader.import_tuning, viewer.user_id, league_id, body.options, body.learned)
    export = await asyncio.to_thread(automation.trader.export, viewer.user_id, league_id, 1)
    return TraderImportOut(options=export["options"], learned=export["learned"], ignored=ignored)


@router.get("/automation/trader/dashboard")
async def trader_dashboard(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """The trader's state from its latest round (money, credit, worst case, phase, eleven, positions,
    protections, the candidates with their reasons) and its statistics."""
    automation = _automation(state)
    return await asyncio.to_thread(automation.trader.dashboard, viewer.user_id, league_id)


@router.get("/automation/trader/shadow-intelligence")
async def shadow_intelligence(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    return await asyncio.to_thread(shadow_report, state.engine, viewer.user_id, league_id)


@router.get("/automation/trader/profiles", response_model=dict[str, TraderOptionsIn])
async def trader_profiles(viewer: ViewerDep) -> dict:
    """The strategy profiles as complete options: a starting point to apply and adjust."""
    return {name: TraderOptionsIn(**profile_options(name).__dict__) for name in PROFILES}


@router.get("/automation/trader/schema")
async def trader_schema(viewer: ViewerDep) -> dict:
    """The strategy configuration schema (E02.01): every setting with path, type, unit, bounds, default
    and explanation; fixed rules are marked read-only. The same for every league."""
    return strategy_config.schema()


@router.get("/automation/trader/rule-templates")
async def trader_rule_templates(viewer: ViewerDep) -> dict:
    """E08.01-E08.03: the metrics and settings rules may use, and ready rules to copy into the
    configuration (season phase, team value, credit near the deadline, diagnosis without bids)."""
    from core import rules as strategy_rules

    return {"metrics": strategy_rules.METRICS, "targets": strategy_rules.targets(), "operators": list(strategy_rules.OPS),
            "templates": strategy_rules.TEMPLATES}


@router.get("/automation/trader/learning")
async def trader_learning(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """E10.01/E10.03/E10.06: how far each learned value is trusted, the proposals with their data and a
    ready configuration patch (for the preview), the bounded mode and the latest model versions."""
    from sync import learning_assist

    trader = _automation(state).trader
    row = await asyncio.to_thread(trader.automation.get_settings, viewer.user_id, league_id)
    return await asyncio.to_thread(learning_assist.overview, trader, league_id, viewer.user_id, row.trader_flags)


@router.post("/automation/trader/learning/accept")
async def trader_learning_accept(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """E10.04: a proposal becomes a new configuration version (created_by "learning"), only on the
    version the user saw."""
    from sync import learning_assist

    trader = _automation(state).trader
    expected = body.get("expected_version")
    try:
        row = await asyncio.to_thread(learning_assist.accept, trader, league_id, viewer.user_id, str(body.get("id")),
                                      expected if isinstance(expected, int) else None)
    except KeyError as error:
        raise HTTPException(404, "Dieser Vorschlag liegt nicht mehr vor") from error
    except ValueError as error:
        raise HTTPException(422, {"errors": error.args[0]}) from error
    except ConfigConflict as error:
        raise HTTPException(409, str(error)) from error
    return {"version": row.version, "created_by": row.created_by}


@router.post("/automation/trader/learning/release-hold")
async def trader_learning_release(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """W14.04: after an experiment that could not be judged, allow further bounded steps again."""
    from sync import learning_assist

    released = await asyncio.to_thread(learning_assist.release_hold, _automation(state).trader, league_id, viewer.user_id)
    return {"released": released}


@router.get("/automation/trader/portfolios")
async def trader_portfolios(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """E09.05/E09.06: the shadow portfolios of this league with their figures, the comparison with the
    real account (bootstrap interval, no ranking before the minimum period) and what a simulation cannot know."""
    from sqlmodel import Session

    from core.trader import sell_ratio
    from sync import shadow_portfolios

    trader = _automation(state).trader
    opts = (await asyncio.to_thread(trader.configs.options, viewer.user_id, league_id))[1]
    row = await asyncio.to_thread(trader.automation.get_settings, viewer.user_id, league_id)

    def load() -> dict:
        with Session(trader.engine) as session:
            return shadow_portfolios.overview(session, viewer.user_id, league_id, sell_ratio(opts, None))

    answer = await asyncio.to_thread(load)
    return {**answer, "flag": feature_flags.load(row.trader_flags)["shadow_portfolios"]}


@router.post("/automation/trader/portfolios")
async def trader_portfolio_create(state: StateDep, league: LeagueDep, viewer: ViewerDep, body: dict) -> dict:
    """E09.01/E09.04: a new shadow portfolio as a copy of the squad and balance of the latest round, with
    a preset and/or a partial configuration on top of the active one, and flags of its own."""
    from sqlmodel import Session

    from core import portfolios as pf
    from sync import shadow_portfolios

    trader = _automation(state).trader
    preset = pf.PRESETS.get(body.get("preset")) if body.get("preset") else {"config": {}, "flags": {}}
    if preset is None:
        raise HTTPException(422, {"errors": [{"path": "preset", "message": f"erlaubt: {', '.join(pf.PRESETS)}"}]})
    name = str(body.get("name") or body.get("preset") or "Portfolio")[:60]
    active = await asyncio.to_thread(trader.configs.active, viewer.user_id, league.id)
    merged = strategy_config.validate({"schema_version": 1, **preset["config"]}, active.data)[0] or active.data
    config, errors = strategy_config.validate({"schema_version": 1, **(body.get("config") or {})}, merged)
    chosen, flag_errors = feature_flags.validate({**preset["flags"], **(body.get("flags") or {})})
    if errors or flag_errors:
        raise HTTPException(422, {"errors": [*errors, *flag_errors]})
    inputs = trader._last_inputs.get((league.id, viewer.user_id))
    if inputs is None:
        raise HTTPException(409, "Seit dem Start lief noch keine Trader-Runde in dieser Liga – bitte die nächste Runde abwarten")
    squad, budget, _, _, _ = inputs

    def make() -> dict:
        with Session(trader.engine) as session:
            created = shadow_portfolios.create(session, viewer.user_id, league.id, name, config, chosen, squad, budget, utcnow())
            session.commit()
            return {"id": created.id, "name": created.name}

    try:
        return await asyncio.to_thread(make)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/automation/trader/portfolios/{portfolio_id}/stop")
async def trader_portfolio_stop(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, portfolio_id: int) -> dict:
    """Stops a shadow portfolio; its figures stay."""
    from sqlmodel import Session

    from db.models import ShadowPortfolio

    trader = _automation(state).trader

    def stop() -> bool:
        with Session(trader.engine) as session:
            row = session.get(ShadowPortfolio, portfolio_id)
            if row is None or row.user_id != viewer.user_id or row.league_id != league_id or row.kind != "shadow":
                return False
            row.active = False
            session.add(row)
            session.commit()
            return True

    if not await asyncio.to_thread(stop):
        raise HTTPException(404, "Portfolio nicht gefunden")
    return {"stopped": portfolio_id}


@router.get("/automation/trader/auction-stats")
async def trader_auction_stats(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> dict:
    """E07.01: the markups other managers paid to win auctions in this league, by price class, position,
    weekday and part of the day, and the time-split check of the chance models (E07.02)."""
    return await asyncio.to_thread(_automation(state).trader.auction_stats, league, viewer.user_id)


@router.get("/automation/trader/player-rules")
async def trader_player_rules(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """E05.03: the user's rules per player in this league (never_sell, rescue_only)."""
    rules = await asyncio.to_thread(_automation(state).trader.player_rules, viewer.user_id, league_id)
    return {"rules": rules, "choices": PLAYER_RULES}


@router.put("/automation/trader/player-rules")
async def put_trader_player_rules(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """Sets rules ({player id: rule}) or removes them ({player id: null}); strict, logged, under the
    round's lock. A rule only makes the trader more careful, it never allows more."""
    changes, errors = check_player_rules(body.get("rules"))
    if errors:
        raise HTTPException(422, {"errors": errors})
    automation = _automation(state)
    async with automation._lock(viewer.user_id, league_id): # Never in the middle of a trading round
        rules = await asyncio.to_thread(automation.trader.set_player_rules, viewer.user_id, league_id, changes)
    return {"rules": rules, "choices": PLAYER_RULES}


@router.get("/automation/trader/flags")
async def trader_flags(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """The feature flags of new trading functions in this league (E02.08), all off until switched on."""
    return await asyncio.to_thread(_automation(state).trader.flags, viewer.user_id, league_id)


@router.put("/automation/trader/flags")
async def put_trader_flags(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """Changes flags of this league. Strict: an unknown flag or stage changes nothing. `live` needs
    "confirm_live": true, and takes effect only while the league trades live."""
    changes, errors = feature_flags.validate(body.get("flags"))
    if errors:
        raise HTTPException(422, {"errors": errors})
    if any(stage == feature_flags.LIVE for stage in changes.values()) and body.get("confirm_live") is not True:
        raise HTTPException(400, "Ein Feature Flag auf live braucht die Bestätigung confirm_live.")
    automation = _automation(state)
    async with automation._lock(viewer.user_id, league_id): # Never in the middle of a trading round
        return await asyncio.to_thread(automation.trader.set_flags, viewer.user_id, league_id, changes)


@router.get("/automation/trader/combinations")
def trader_combinations(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep) -> dict:
    """W15.23: transfer combinations as a What-if, behind the flag `transfer_combinations` (off: nothing
    computed). Every stage only shows; nothing here is planned or sent to Kickbase."""
    row = session.get(UserAutomation, (viewer.user_id, league.id))
    stage = feature_flags.load(row.trader_flags if row else {})["transfer_combinations"]
    if stage == feature_flags.OFF:
        return {"stage": stage, "combinations": [], "names": {}}
    locked = {pid for pid, rule in ((row.trader_player_rules or {}) if row else {}).items() if rule in PLAYER_RULES}
    return {"stage": stage, **insights(state, session, league, viewer).transfer_combinations(locked)}


@router.get("/automation/trader/capital")
def trader_capital(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep) -> dict:
    """W15.24: capital efficiency as a What-if, behind the flag `capital_efficiency` (off: nothing computed)."""
    row = session.get(UserAutomation, (viewer.user_id, league.id))
    stage = feature_flags.load(row.trader_flags if row else {})["capital_efficiency"]
    if stage == feature_flags.OFF:
        return {"stage": stage}
    realized = _automation(state).trader._stats(viewer.user_id, league.id)["return_per_euro_day"]
    return {"stage": stage, **insights(state, session, league, viewer).capital_view(realized)}


@router.get("/automation/trader/exits")
async def trader_exits(state: StateDep, session: SessionDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """W15.25: roles and exit strategies as a What-if, behind the flag `exit_strategies` (off: nothing computed)."""
    row = session.get(UserAutomation, (viewer.user_id, league_id))
    stage = feature_flags.load(row.trader_flags if row else {})["exit_strategies"]
    if stage == feature_flags.OFF:
        return {"stage": stage}
    return {"stage": stage, **await asyncio.to_thread(_automation(state).trader.exit_plans, viewer.user_id, league_id)}


@router.get("/automation/trader/health")
async def trader_health(state: StateDep, session: SessionDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """W15.26: strategy health check, behind the flag `strategy_health` (off: nothing computed). Findings
    only; no setting is changed and no safety limit is ever suggested to be loosened."""
    row = session.get(UserAutomation, (viewer.user_id, league_id))
    stage = feature_flags.load(row.trader_flags if row else {})["strategy_health"]
    if stage == feature_flags.OFF:
        return {"stage": stage}
    stats = await asyncio.to_thread(_automation(state).trader._stats, viewer.user_id, league_id)
    return {"stage": stage, **strategy_health.assess(stats), "stats": stats}


def _config_out(row) -> dict:
    return {"version": row.version, "active": row.active, "created_at": row.created_at.isoformat(), "created_by": row.created_by,
            "note": row.note, "schema_version": row.schema_version}


@router.get("/automation/trader/config")
async def trader_config(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> dict:
    """The active strategy configuration of this league and its history, newest first (E02.05/E02.06)."""
    configs = _automation(state).trader.configs
    active = await asyncio.to_thread(configs.active, viewer.user_id, league_id)
    history = await asyncio.to_thread(configs.history, viewer.user_id, league_id)
    return {"active": {**_config_out(active), "data": active.data}, "history": [_config_out(r) for r in history]}


@router.post("/automation/trader/config/preview")
async def trader_config_preview(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """What a configuration would change, checked strictly against the active one. Writes nothing.
    Accepts a complete or partial configuration, or the flat options of a 2.0 export."""
    active = await asyncio.to_thread(_automation(state).trader.configs.active, viewer.user_id, league_id)
    result, errors = strategy_config.validate(body.get("config"), active.data)
    return {"base_version": active.version, "valid": not errors, "errors": errors,
            "changes": strategy_config.diff(active.data, result) if result else []}


@router.post("/automation/trader/config/activate")
async def trader_config_activate(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """Takes a configuration over as the new active version: only valid (422 otherwise, nothing
    changes) and only on top of `expected_version`, the version the preview was made against (409 if
    another change came first). Effective from the next trader round, logged with every change."""
    automation = _automation(state)
    configs = automation.trader.configs
    expected = body.get("expected_version")
    if isinstance(expected, bool) or not isinstance(expected, int):
        raise HTTPException(422, "expected_version fehlt: erst die Vorschau abrufen")
    active = await asyncio.to_thread(configs.active, viewer.user_id, league_id)
    result, errors = strategy_config.validate(body.get("config"), active.data)
    if errors:
        raise HTTPException(422, {"errors": errors})
    note = str(body.get("note") or "")[:200]
    async with automation._lock(viewer.user_id, league_id): # Never in the middle of a trading round
        try:
            row = await asyncio.to_thread(configs.activate, viewer.user_id, league_id, result, "config", note, expected)
        except ConfigConflict as e:
            raise HTTPException(409, str(e)) from e
    changes = strategy_config.diff(active.data, result)
    await asyncio.to_thread(
        automation.record, viewer.user_id, league_id, "trader-config",
        f"Konfiguration Version {row.version} aktiviert: {len(changes)} Änderung(en)" + (f" – {note}" if note else ""),
        details={"version": row.version, "previous": expected, "changes": changes},
    )
    return {**_config_out(row), "data": row.data, "changes": changes}


@router.post("/automation/trader/whatif")
async def trader_whatif(state: StateDep, league: LeagueDep, viewer: ViewerDep, body: dict) -> dict:
    """E01.06: what the latest round would have done with another configuration (checked strictly, on top
    of the active one), next to what it does with the active one. Nothing is stored, sent or pushed."""
    automation = _automation(state)
    active = await asyncio.to_thread(automation.trader.configs.active, viewer.user_id, league.id)
    result, errors = strategy_config.validate(body.get("config"), active.data)
    if errors:
        raise HTTPException(422, {"errors": errors})
    answer = await asyncio.to_thread(automation.trader.whatif, league, viewer.user_id, strategy_config.to_options(result), result.get("rules"))
    if answer is None:
        raise HTTPException(409, "Seit dem Start lief noch keine Trader-Runde in dieser Liga – bitte die nächste Runde abwarten")
    return {**answer, "changes": strategy_config.diff(active.data, result)}


@router.get("/automation/trader/config/diff")
async def trader_config_diff(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep,
                             from_version: Annotated[int, Query(ge=1)], to_version: Annotated[int, Query(ge=1)]) -> dict:
    """E02.06: every setting that differs between two stored versions of this league."""
    configs = _automation(state).trader.configs
    old = await asyncio.to_thread(configs.version, viewer.user_id, league_id, from_version)
    new = await asyncio.to_thread(configs.version, viewer.user_id, league_id, to_version)
    if old is None or new is None:
        raise HTTPException(404, "Version nicht gefunden")
    return {"from": _config_out(old), "to": _config_out(new), "changes": strategy_config.diff(old.data, new.data)}


@router.post("/automation/trader/config/rollback")
async def trader_config_rollback(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, body: dict) -> dict:
    """E02.07: an older version becomes active again, as a new version (the history stays linear).
    Checked like any import: a version whose values the current rules refuse is not taken (422), and
    only on top of `expected_version` (409 if another change came first)."""
    automation = _automation(state)
    configs = automation.trader.configs
    version, expected = body.get("version"), body.get("expected_version")
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (version, expected)):
        raise HTTPException(422, "version und expected_version als Zahlen angeben")
    old = await asyncio.to_thread(configs.version, viewer.user_id, league_id, version)
    if old is None:
        raise HTTPException(404, "Version nicht gefunden")
    active = await asyncio.to_thread(configs.active, viewer.user_id, league_id)
    result, errors = strategy_config.validate(old.data, active.data)
    if errors:
        raise HTTPException(422, {"errors": errors})
    note = f"Zurück zu Version {version}" + (f" – {str(body.get('note'))[:150]}" if body.get("note") else "")
    async with automation._lock(viewer.user_id, league_id): # Never in the middle of a trading round
        try:
            row = await asyncio.to_thread(configs.activate, viewer.user_id, league_id, result, "rollback", note, expected)
        except ConfigConflict as e:
            raise HTTPException(409, str(e)) from e
    changes = strategy_config.diff(active.data, result)
    await asyncio.to_thread(
        automation.record, viewer.user_id, league_id, "trader-config",
        f"Konfiguration Version {row.version}: zurück zu Version {version}, {len(changes)} Änderung(en)",
        details={"version": row.version, "previous": expected, "rollback_to": version, "changes": changes},
    )
    return {**_config_out(row), "data": row.data, "changes": changes}


@router.get("/automation/trader/backtest")
async def trader_backtest(
    state: StateDep,
    league: LeagueDep,
    viewer: ViewerDep,
    capital: Annotated[int, Query(ge=1_000_000, le=500_000_000)] = 20_000_000,
    folds: Annotated[int, Query(ge=1, le=6)] = 3,
) -> dict:
    """Profit trading strategies (none, reference, conservative, balanced, aggressive) replayed on the
    league's real auctions, walk-forward. Takes a few seconds."""
    automation = _automation(state)
    return await asyncio.to_thread(automation.trader.backtest, league, viewer.user_id, capital, folds)


@router.post("/automation/trader/reset")
async def trader_reset(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, scope: Annotated[str, Query(pattern="^(global|league)$")]
) -> dict:
    """Resets this user's model for the selected league. `global` remains a legacy alias; other users
    and leagues are never affected. The old values are in the log and can be imported back."""
    automation = _automation(state)
    if not state.settings.automation.may_tune_learning(viewer.user_id, viewer.name):
        raise HTTPException(403, "Gelernte Werte dürfen nur von KBI_AUTOMATION__TRADER_ADMINS zurückgesetzt werden.")
    return {"before": await asyncio.to_thread(automation.trader.reset_learning, viewer.user_id, league_id, scope)}


@router.post("/automation/scout", response_model=ScoutRunOut)
async def run_scouting(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> ScoutRunOut:
    """Compares the scouting list with the forecasts now, e.g. when the market page opens."""
    automation = _automation(state)
    setting = await asyncio.to_thread(automation.get_settings, viewer.user_id, league.id)
    if not setting.auto_scout:
        return ScoutRunOut()
    key = (viewer.user_id, league.id)
    last = _last_scout.get(key)
    now = utcnow()
    if last is not None and now - last < SCOUT_COOLDOWN:
        return ScoutRunOut()
    _last_scout[key] = now
    try:
        return await ask_kickbase(
            state, viewer, lambda client: automation.reconcile_scouting(league, viewer.user_id, client)
        )
    finally:
        forget_scouted(state, viewer.user_id, league.id) # W15.27: the list may have changed


@router.get("/automation/forecast", response_model=ForecastQualityOut)
async def forecast_quality(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep) -> ForecastQualityOut:
    automation = _automation(state)
    setting = await asyncio.to_thread(automation.get_settings, viewer.user_id, league_id)
    return await asyncio.to_thread(automation.forecast_quality, setting.scout_threshold)


### ===============================================================================
### Push messages
### ===============================================================================

@router.get("/push/key", response_model=PushKeyOut)
async def push_key(state: StateDep, viewer: ViewerDep) -> PushKeyOut:
    push = state.push
    if push is None or not push.enabled:
        return PushKeyOut()
    return PushKeyOut(public_key=push.public_key, subscribed=await asyncio.to_thread(push.count, viewer.user_id))


@router.post("/push/subscribe", response_model=PushKeyOut)
async def push_subscribe(state: StateDep, viewer: ViewerDep, body: PushSubscriptionIn) -> PushKeyOut:
    push = state.push
    if push is None or not push.enabled:
        raise HTTPException(503, "Push ist auf dem Server nicht eingerichtet (KBI_PUSH__SUBJECT).")
    await asyncio.to_thread(push.subscribe, viewer.user_id, body.endpoint, body.p256dh, body.auth)
    return PushKeyOut(public_key=push.public_key, subscribed=await asyncio.to_thread(push.count, viewer.user_id))


@router.post("/push/unsubscribe", response_model=PushKeyOut)
async def push_unsubscribe(state: StateDep, viewer: ViewerDep, body: PushSubscriptionIn) -> PushKeyOut:
    push = state.push
    if push is None or not push.enabled:
        return PushKeyOut()
    await asyncio.to_thread(push.unsubscribe, viewer.user_id, body.endpoint)
    return PushKeyOut(public_key=push.public_key, subscribed=await asyncio.to_thread(push.count, viewer.user_id))


@router.post("/push/test", response_model=PushKeyOut)
async def push_test(state: StateDep, viewer: ViewerDep) -> PushKeyOut:
    push = state.push
    if push is None or not push.enabled:
        raise HTTPException(503, "Push ist auf dem Server nicht eingerichtet (KBI_PUSH__SUBJECT).")
    delivered = await push.send(viewer.user_id, "Kickbase Insights", "Push funktioniert. ⚽", "/spieltag")
    if delivered == 0:
        raise HTTPException(400, "Keine Nachricht zugestellt. Ist die App auf dem Homebildschirm und Push erlaubt?")
    return PushKeyOut(public_key=push.public_key, subscribed=await asyncio.to_thread(push.count, viewer.user_id))
