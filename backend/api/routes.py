"""REST API consumed by the frontend.

Every data endpoint needs a logged in user (the `kbi_session` cookie). A user only gets to see the
leagues their Kickbase account is in, chosen with the `league` query parameter.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path as FilePath
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlmodel import Session, func, select

from api.insights import Insights
from api.live import LiveService
from api.schemas import (
    BattleOut,
    BidIn,
    BidOut,
    ChartOut,
    FairValuesOut,
    FixturesOut,
    LeagueOut,
    LeaguePreferenceIn,
    LineupsOut,
    LiveOut,
    LivePlayerOut,
    LoginIn,
    ManagerOut,
    MarketPlayerOut,
    MatchdayChartsOut,
    MeOut,
    OverpayOut,
    PlayerDetailOut,
    PlayerMatchesOut,
    PlayerOut,
    SquadPlanOut,
    StatusOut,
    SyncRunOut,
    SyncStatus,
    SyncTriggerOut,
    TargetPriorityIn,
    TeamOut,
    TransferOut,
    TurnoverOut,
    UserOut,
    WatchedPlayerOut,
    WatchOut,
)
from auth.accounts import Accounts, LoginError, Viewer
from core import analytics, coach, data_quality, manager_dna, recommendation
from core.cockpit import row as cockpit_row
from core.config import Settings
from core.trader import UNSETTLED
from db import db_metrics, hold, trade_lock_name
from db.models import (
    SCHEMA_VERSION,
    Fixture,
    League,
    LeagueSeason,
    MarketBid,
    Player,
    SchemaInfo,
    StrategyConfig,
    SyncRun,
    Team,
    TradeLog,
    TransferTarget,
    UserAutomation,
    UserLeague,
    utcnow,
)
from kickbase import KickbaseAuthError, KickbaseClient, KickbaseError
from kickbase.pictures import MAX_FILE, local_portraits
from sync import manager_dna as manager_dna_store
from sync.scheduler import Scheduler
from sync.service import SyncService
from sync.trader import TRADE_LOCK_WAIT

COOKIE = "kbi_session"
PlayerIdPath = Annotated[str, Path(pattern=r"^\d+$")]


@dataclass
class AppState:
    settings: Settings
    engine: Engine
    accounts: Accounts
    sync: SyncService
    live: LiveService
    scheduler: Scheduler
    portrait_files: dict[int, dict[str, tuple[FilePath, str, int]]] = field(default_factory=dict)
    automation: Any = None # sync.automation.AutomationService, set up in api.app
    push: Any = None # sync.push.PushService
    ### Computed responses, valid until the league is synced again
    cache: dict[tuple, Any] = field(default_factory=dict)
    cache_lock: Any = field(default_factory=threading.Lock)
    cache_generation: int = 0
    tasks: set[asyncio.Task] = field(default_factory=set)
    ### W15.27: the Kickbase watchlist per (user, league), shared by the pages that open together
    scouted: dict[tuple[str, str], tuple[datetime, asyncio.Future]] = field(default_factory=dict)

    def spawn(self, coro: Coroutine) -> None:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def invalidate_private(self, league_id: str, user_id: str) -> None:
        with self.cache_lock:
            self.cache_generation += 1
            for key in [key for key in self.cache if key[-1] == user_id and key[-3] == league_id]:
                del self.cache[key]


def get_state(request: Request) -> AppState:
    return request.app.state.kbi


def get_session(state: Annotated[AppState, Depends(get_state)]) -> Iterator[Session]:
    with Session(state.engine) as session:
        yield session


StateDep = Annotated[AppState, Depends(get_state)]
SessionDep = Annotated[Session, Depends(get_session)]


def get_optional_viewer(request: Request, state: StateDep) -> Viewer | None:
    cookie = request.cookies.get(COOKIE)
    try:
        return state.accounts.resolve(cookie) if cookie else None
    except OperationalError as error:
        raise HTTPException(503, "Sitzung derzeit nicht prüfbar") from error


OptionalViewerDep = Annotated[Viewer | None, Depends(get_optional_viewer)]


def get_viewer(viewer: OptionalViewerDep) -> Viewer:
    if viewer is None:
        raise HTTPException(401, "Nicht angemeldet.")
    return viewer


ViewerDep = Annotated[Viewer, Depends(get_viewer)]


def get_league_id(
    viewer: ViewerDep,
    league: Annotated[
        str | None, Query(description="League id, defaults to the viewer's preferred league")
    ] = None,
) -> str:
    league_id = league or (viewer.league_ids[0] if viewer.league_ids else None)
    if league_id is None or league_id not in viewer.league_ids:
        raise HTTPException(404, "Diese Liga gibt es nicht oder du bist kein Mitglied.")
    return league_id


LeagueIdDep = Annotated[str, Depends(get_league_id)]


def get_league(session: SessionDep, league_id: LeagueIdDep) -> League:
    found = session.get(League, league_id)
    if found is None or found.synced_at is None:
        raise HTTPException(503, "No data yet. The first sync has not finished.")
    return found


LeagueDep = Annotated[League, Depends(get_league)]

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)


def cached(
    state: AppState, league: League, key: tuple, build: Callable[[], Any], viewer: Viewer | None = None
) -> Any:
    """Reuse a computed response until the next sync of the league changes `synced_at`.

    Responses with private data pass the viewer, so every user gets their own copy.
    """
    if key[0] in ("market", "buys") and state.automation:
        key = (*key, state.automation.market_revision(league.id))
    full_key = (*key, league.id, league.synced_at, viewer.user_id if viewer else None)
    with state.cache_lock:
        if full_key in state.cache:
            return state.cache[full_key]
        generation = state.cache_generation
    result = build()
    with state.cache_lock:
        if generation != state.cache_generation:
            return result # An action invalidated this snapshot while it was being built.
        if len(state.cache) >= 512:
            state.cache.clear()
        state.cache[full_key] = result
    return result


def analysis_limits(settings: Settings, membership: UserLeague | None) -> tuple[int, int]:
    """Squad and club limit for a viewer's analyses: their own setting, else the server's."""
    squad = membership.analysis_squad_limit if membership else None
    club = membership.analysis_club_limit if membership else None
    return (
        squad if squad is not None else settings.automation.max_squad_size,
        club if club is not None else coach.MAX_PER_CLUB,
    )


def trade_limits(settings: Settings, membership: UserLeague | None) -> tuple[int, int]:
    """W15.06 (S1): squad and club limit for real trading. A personal analysis limit can only make them
    stricter, never lift them above the hard ones: the server's squad size and Kickbase's club rule.
    A hard limit that is unknown (not a positive number) allows nothing."""
    hard_squad = settings.automation.max_squad_size if isinstance(settings.automation.max_squad_size, int) else 0
    hard_squad, hard_club = max(hard_squad, 0), coach.MAX_PER_CLUB
    squad, club = analysis_limits(settings, membership)
    return min(squad, hard_squad), min(club, hard_club)


def insights(state: AppState, session: Session, league: League, viewer: Viewer | None = None) -> Insights:
    model = state.automation.model if state.automation is not None else None
    membership = session.get(UserLeague, (viewer.user_id, league.id)) if viewer else None
    squad, club = analysis_limits(state.settings, membership)
    return Insights(session, league, viewer.user_id if viewer else None, model, squad, club)


### ===============================================================================
### Accounts
### ===============================================================================

def shows_balances(settings: Settings, viewer: Viewer) -> bool:
    return settings.allow.shows_balances(viewer.user_id, viewer.name)


def _me(session: Session, viewer: Viewer, settings: Settings) -> MeOut:
    leagues = {
        league.id: league for league in session.exec(select(League).where(League.id.in_(viewer.league_ids)))
    }
    memberships = {
        row.league_id: row
        for row in session.exec(select(UserLeague).where(UserLeague.user_id == viewer.user_id))
    }
    return MeOut(
        user=UserOut(id=viewer.user_id, name=viewer.name, image=viewer.image),
        leagues=[
            _league_out(leagues[lid], memberships.get(lid), settings)
            for lid in viewer.league_ids
            if lid in leagues
        ],
        balances=shows_balances(settings, viewer),
    )


def _league_out(league: League, membership: UserLeague | None, settings: Settings) -> LeagueOut:
    squad, club = analysis_limits(settings, membership)
    return LeagueOut.model_validate(league).model_copy(
        update={
            "inactive": membership.inactive if membership else False,
            "analysis_squad_limit": squad,
            "analysis_club_limit": club,
        }
    )


@router.put("/leagues/preference", response_model=MeOut)
def set_league_preference(
    body: LeaguePreferenceIn, league_id: LeagueIdDep, viewer: ViewerDep, session: SessionDep, state: StateDep,
) -> MeOut:
    membership = session.get(UserLeague, (viewer.user_id, league_id))
    if membership is None:
        raise HTTPException(404, "Diese Liga gibt es nicht oder du bist kein Mitglied.")
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(membership, key, value)
    session.add(membership)
    session.commit()
    ### The limits only change this viewer's answers, other users keep their cache
    forget_private(state, league_id, viewer)
    return _me(session, viewer, state.settings)


@router.post("/auth/login", response_model=MeOut)
async def login(body: LoginIn, request: Request, response: Response, state: StateDep) -> MeOut:
    ip = request.client.host if request.client else "unknown"
    try:
        cookie, viewer = await state.accounts.login(body.email, body.password, ip)
    except LoginError as e:
        raise HTTPException(e.status_code, str(e)) from e

    response.set_cookie(
        COOKIE,
        cookie,
        max_age=state.settings.auth.session_days * 86_400,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    ### Bring the user's leagues up to date in the background, the frontend polls the status
    client = state.accounts.client_for_viewer(viewer)
    if client is not None:
        state.spawn(state.sync.sync_for_viewer(viewer, client))

    def me() -> MeOut:
        with Session(state.engine) as session:
            return _me(session, viewer, state.settings)

    return await asyncio.to_thread(me)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, state: StateDep) -> Response:
    cookie = request.cookies.get(COOKIE)
    if cookie:
        state.accounts.logout(cookie)
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/auth/me", response_model=MeOut)
def me(state: StateDep, session: SessionDep, viewer: ViewerDep) -> MeOut:
    return _me(session, viewer, state.settings)


### ===============================================================================
### Status and sync
### ===============================================================================

@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


def _portrait_files(state: AppState, session: Session, league: League):
    players = session.exec(select(Player.id, Player.team_id, Player.first_name, Player.last_name)
                           .join(Team, Team.id == Player.team_id)
                           .where(Team.competition_id == league.competition_id, Player.active)).all()
    return players, local_portraits(state.settings.data_dir / "portraits", players)


@router.get("/portraits")
def portrait_status(state: StateDep, session: SessionDep, league: LeagueDep) -> dict:
    players, local = _portrait_files(state, session, league)
    state.portrait_files[league.competition_id] = local
    rows = {}
    for pid, team, _, _ in players:
        row = dict(state.sync.portraits.get(pid, {}))
        if pid in local:
            row["local"] = local[pid][1]
        if row:
            rows[pid] = {**row, "team": team}
    return {"players": rows, "total": len(players), "demo": state.settings.demo,
            "bytes": sum(item[2] for item in local.values())}


@router.get("/portraits/{player_id}")
def portrait_file(player_id: str, v: str, state: StateDep, session: SessionDep, league: LeagueDep) -> Response:
    entry = state.portrait_files.get(league.competition_id, {}).get(player_id)
    if entry and entry[1] == v:
        player = session.get(Player, player_id)
        if not player or not player.active or entry[0].name != f"{player.id}-{player.team_id}-{player.first_name} {player.last_name}.webp":
            raise HTTPException(404, "Spielerzuordnung hat sich geändert")
        try:
            if entry[0].is_symlink() or entry[0].parent.is_symlink() or str(entry[0].stat().st_mtime_ns) != v:
                raise HTTPException(404, "Datei hat sich geändert")
            with entry[0].open("rb") as stream:
                data = stream.read(MAX_FILE + 1)
            if len(data) == entry[2]:
                return Response(data, media_type="image/webp", headers={
                    "Cache-Control": "private, max-age=604800", "X-Content-Type-Options": "nosniff"})
        except OSError:
            pass
    raise HTTPException(404, "Kein lokales Spielerbild")


@router.get("/ready")
def ready(session: SessionDep) -> dict:
    try:
        schema = session.get(SchemaInfo, 1)
        if schema and schema.version == SCHEMA_VERSION:
            return {"status": "ready"}
    except SQLAlchemyError:
        pass  # The request-scoped session closes and rolls back on exit.
    raise HTTPException(503, "Datenbank nicht bereit")


@router.get("/monitoring")
def monitoring(state: StateDep, session: SessionDep, viewer: ViewerDep, league_id: LeagueIdDep) -> dict:
    now = utcnow()
    league = session.get(League, league_id)
    synced = league.synced_at if league else None
    opts = session.get(UserAutomation, (viewer.user_id, league_id))
    member = session.get(UserLeague, (viewer.user_id, league_id))
    enabled = bool(state.settings.automation.trader and opts and opts.trader and member and not member.inactive)
    last = state.automation.trader.last_round_at(session, league_id, viewer.user_id)
    limit = timedelta(minutes=max(1, state.settings.automation.interval_minutes) * 3)

    def freshness(at: datetime | None, age: timedelta) -> str:
        if at is None:
            return "missing"
        return "stale" if now - at > age else "fresh"

    return {
        "sync": {"at": synced, "status": freshness(synced, data_quality.LEAGUE_MAX_AGE)},
        "trader": {"at": last, "status": freshness(last, limit) if enabled else "disabled",
                   "live_configured": bool(opts and opts.trader_live)},
        "database": db_metrics(),
    }


@router.get("/status", response_model=StatusOut)
def status(
    state: StateDep,
    session: SessionDep,
    viewer: OptionalViewerDep,
    league: Annotated[str | None, Query()] = None,
) -> StatusOut:
    settings = state.settings
    league_row: League | None = None
    if viewer is not None and viewer.league_ids:
        league_id = league if league in viewer.league_ids else viewer.league_ids[0]
        league_row = session.get(League, league_id)

    last_run = last_success = season = None
    if league_row is not None:
        season = session.get(LeagueSeason, league_row.id)
        last_run = session.exec(
            select(SyncRun).where(SyncRun.league_id == league_row.id).order_by(SyncRun.id.desc()).limit(1)
        ).first()
        last_success = session.exec(
            select(SyncRun.finished_at)
            .where(SyncRun.league_id == league_row.id, SyncRun.status == "success")
            .order_by(SyncRun.id.desc())
            .limit(1)
        ).first()

    warnings = []
    if league_row is not None and not (season and season.started_at):
        warnings.append(
            "Der Saisonstart dieser Liga ist noch nicht bekannt und wird geschätzt. "
            "Erlöse von Startspielern können ungenau sein."
        )
    if last_run and last_run.status == "failed":
        warnings.append(f"Der letzte Sync ist fehlgeschlagen: {last_run.error}")

    live_now = state.live.match_running(league_row) if league_row else False

    return StatusOut(
        version=settings.version,
        demo=settings.demo,
        authenticated=viewer is not None,
        league=LeagueOut.model_validate(league_row) if league_row else None,
        own_manager_id=viewer.user_id if viewer else None,
        start_date=season.started_at if season else None,
        start_money=season.start_money if season and season.start_money is not None else analytics.DEFAULT_START_MONEY,
        sync=SyncStatus(
            running=state.sync.running(league_row.id) if league_row else False,
            next_run=state.scheduler.next_run if viewer else None,
            last_run=SyncRunOut.model_validate(last_run) if last_run else None,
            last_success_at=last_success,
        ),
        live_now=live_now,
        warnings=warnings,
    )


@router.get("/sync/runs", response_model=list[SyncRunOut])
def sync_runs(
    session: SessionDep, league_id: LeagueIdDep, limit: Annotated[int, Query(ge=1, le=200)] = 25
) -> list[SyncRun]:
    return list(
        session.exec(
            select(SyncRun).where(SyncRun.league_id == league_id).order_by(SyncRun.id.desc()).limit(limit)
        )
    )


@router.post("/sync", status_code=202, response_model=SyncTriggerOut)
async def trigger_sync(
    state: StateDep,
    viewer: ViewerDep,
    league_id: LeagueIdDep,
) -> SyncTriggerOut:
    client = state.accounts.client_for_viewer(viewer)
    if client is None:
        raise HTTPException(401, "Deine Sitzung ist abgelaufen. Bitte melde dich erneut an.")
    if state.sync.running(league_id):
        return SyncTriggerOut(started=False, reason="Es läuft bereits ein Sync.")

    cooldown = timedelta(seconds=state.settings.sync.manual_cooldown_seconds)
    last = state.sync.last_manual_trigger.get(league_id)
    if last and utcnow() - last < cooldown:
        wait = int((cooldown - (utcnow() - last)).total_seconds()) + 1
        return SyncTriggerOut(started=False, reason=f"Bitte warte noch {wait} Sekunden.")

    state.sync.last_manual_trigger[league_id] = utcnow()
    state.spawn(state.sync.run(league_id, client, "manual", viewer.name))
    return SyncTriggerOut(started=True)


### ===============================================================================
### League data
### ===============================================================================

@router.get("/leagues", response_model=list[LeagueOut])
def leagues(state: StateDep, session: SessionDep, viewer: ViewerDep) -> list[LeagueOut]:
    return _me(session, viewer, state.settings).leagues


def league_quality(session: Session, league: League, user_id: str | None, now: datetime) -> dict:
    """W15.10: freshness, completeness and source of every data area of this league for this user"""
    season = session.get(LeagueSeason, league.id)
    member = session.get(UserLeague, (user_id, league.id)) if user_id else None
    transfers_at = season.transfers_synced_at if season else None
    seen = {
        "squad": league.synced_at, "market": league.synced_at, "deadline": league.synced_at,
        "budget": member.budget_updated_at if member else None,
        "transfers": transfers_at,
        "forecasts": league.market_values_updated_at,
    }
    ### The transfers are complete when the last league sync also read every transfer list
    complete = {"transfers": None if transfers_at is None or league.synced_at is None else transfers_at >= league.synced_at}
    return data_quality.assess(now, seen, complete)


@router.get("/data-quality")
def data_quality_view(session: SessionDep, league: LeagueDep, viewer: ViewerDep) -> dict:
    return league_quality(session, league, viewer.user_id, utcnow())


def league_overview(state: AppState, session: Session, viewer: Viewer, league: League, now: datetime) -> tuple[dict, list]:
    """W15.22/W16: one league's cockpit row and its recommendations (W16.04), every value read for
    exactly this user and league. Read only: nothing is seeded or switched."""
    member = session.get(UserLeague, (viewer.user_id, league.id))
    settings = session.get(UserAutomation, (viewer.user_id, league.id))
    bids = session.exec(select(MarketBid).where(MarketBid.user_id == viewer.user_id, MarketBid.league_id == league.id)).all()
    unsettled = session.exec(select(func.count()).select_from(TradeLog).where(
        TradeLog.user_id == viewer.user_id, TradeLog.league_id == league.id, TradeLog.status.in_(UNSETTLED))).one()
    fixtures = [coach.FixtureInfo(f.day, f.kickoff, f.status, f.team1_id, f.team2_id, f.id)
                for f in session.exec(select(Fixture).where(Fixture.competition_id == league.competition_id))]
    upcoming = coach.next_matchday(fixtures, now)
    quality = league_quality(session, league, viewer.user_id, now)
    row = cockpit_row(
        now=now, league_id=league.id, name=league.name, inactive=bool(member and member.inactive),
        server_on=state.settings.automation.trader, trader=bool(settings and settings.trader),
        live=bool(settings and settings.trader_live), budget=member.budget if member else None,
        own_bids=len(bids), own_bid_sum=sum(b.price for b in bids), unsettled=unsettled,
        data_blocking=quality["blocking"],
        data_stale=[a["label"] for a in quality["areas"] if a["status"] != "fresh"],
        deadline=upcoming.deadline if upcoming else None,
    )
    dna_version, dna, dna_stored = manager_dna_store.active(state.engine, viewer.user_id, league.id)
    config = session.exec(select(StrategyConfig).where(
        StrategyConfig.user_id == viewer.user_id, StrategyConfig.league_id == league.id, StrategyConfig.active == True,  # noqa: E712
    ).order_by(StrategyConfig.version.desc())).first()
    scope = recommendation.Scope(viewer.user_id, league.id, league.season_name)
    recs = recommendation.league_recommendations(
        now=now, scope=scope, quality=quality, cockpit_row=row, config_version=config.version if config else None,
        dna_version=dna_version, dna_stored=dna_stored, dna_conflicts=manager_dna.conflicts(dna))
    row["dna"] = {"version": dna_version, "stored": dna_stored, "label": manager_dna.label(dna), "goal": dna["goal"],
                  "goal_label": manager_dna.GOALS[dna["goal"]]}
    row["recommendations"] = {str(p): sum(1 for r in recs if r.priority == p) for p in recommendation.PRIORITIES}
    return row, recs


@router.get("/cockpit")
def cockpit(state: StateDep, session: SessionDep, viewer: ViewerDep) -> list[dict]:
    """W15.22: one row per league of the viewer. Every value is read for exactly this user and league;
    read only, the live switch stays per league in the trader settings. W16.07: with the Manager DNA and
    the number of open recommendations per priority."""
    now = utcnow()
    result = []
    for league_id in viewer.league_ids:
        league = session.get(League, league_id)
        if league is None:
            continue
        result.append(league_overview(state, session, viewer, league, now)[0])
    return result


@router.get("/recommendations")
def recommendations(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep) -> list[dict]:
    """W16.04: this league's recommendations as decision objects (docs/intelligence/CONTRACTS.md)"""
    return [r.out() for r in league_overview(state, session, viewer, league, utcnow())[1]]


@router.get("/teams", response_model=list[TeamOut])
def teams(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("teams",), lambda: insights(state, session, league).teams())


@router.get("/players", response_model=list[PlayerOut])
def players(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("players",), lambda: insights(state, session, league).players())


@router.get("/players/{player_id}", response_model=PlayerDetailOut)
def player(player_id: str, state: StateDep, session: SessionDep, league: LeagueDep):
    result = insights(state, session, league).player(player_id)
    if result is None:
        raise HTTPException(404, "Unknown player")
    return result


@router.get("/market", response_model=list[MarketPlayerOut])
def market(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep):
    def build():
        checked = state.automation.market_revision(league.id) if state.automation else None
        rows = insights(state, session, league, viewer).market(shows_balances(state.settings, viewer))
        for row in rows:
            row.market_checked_at = max(filter(None, (league.synced_at, checked)), default=None)
        return rows

    return cached(state, league, ("market",), build, viewer)


@router.get("/managers", response_model=list[ManagerOut])
def managers(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep):
    def build() -> list[ManagerOut]:
        return insights(state, session, league, viewer).managers(shows_balances(state.settings, viewer))

    return cached(state, league, ("managers",), build, viewer)


@router.get("/battles", response_model=list[BattleOut])
def battles(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("battles",), lambda: insights(state, session, league).battles())


@router.get("/transfers", response_model=list[TransferOut])
def transfers(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("transfers",), lambda: insights(state, session, league).transfers())


@router.get("/turnovers", response_model=list[TurnoverOut])
def turnovers(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("turnovers",), lambda: insights(state, session, league).turnovers())


@router.get("/overpay", response_model=OverpayOut)
def overpay(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("overpay",), lambda: insights(state, session, league).overpay())


@router.get("/fair-value", response_model=FairValuesOut)
def fair_value(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("fair-value",), lambda: insights(state, session, league).fair_values())


@router.get("/charts/revenue", response_model=ChartOut)
def revenue_chart(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("revenue",), lambda: insights(state, session, league).revenue_chart())


@router.get("/charts/wealth", response_model=ChartOut)
def wealth_chart(state: StateDep, session: SessionDep, league: LeagueDep, viewer: ViewerDep):
    def build() -> ChartOut:
        return insights(state, session, league, viewer).wealth_chart(shows_balances(state.settings, viewer))

    return cached(state, league, ("wealth",), build, viewer)


@router.get("/charts/matchdays", response_model=MatchdayChartsOut)
def matchday_charts(state: StateDep, session: SessionDep, league: LeagueDep):
    return cached(state, league, ("matchdays",), lambda: insights(state, session, league).matchday_charts())


@router.get("/fixtures", response_model=FixturesOut)
def fixtures(
    state: StateDep,
    session: SessionDep,
    league: LeagueDep,
    day: Annotated[int | None, Query(ge=1, le=60)] = None,
):
    return cached(state, league, ("fixtures", day), lambda: insights(state, session, league).fixtures(day))


async def ask_kickbase[T](
    state: AppState, viewer: Viewer, call: Callable[[KickbaseClient], Awaitable[T]]
) -> T:
    """Runs a request with the viewer's own Kickbase session, its failures become HTTP errors."""
    client = state.accounts.client_for_viewer(viewer)
    if client is None:
        raise HTTPException(401, "Deine Sitzung ist abgelaufen. Bitte melde dich erneut an.")
    try:
        return await call(client)
    except KickbaseAuthError as e:
        await asyncio.to_thread(state.accounts.forget_client, client)
        raise HTTPException(401, "Deine Kickbase-Sitzung ist abgelaufen. Bitte melde dich erneut an.") from e
    except KickbaseError as e:
        ### W15.29: a rate limit is temporary like an outage, not a refusal (reads may try again, writes never do)
        if e.status_code == 429:
            raise HTTPException(502, "Kickbase begrenzt gerade die Anfragen. Bitte gleich noch einmal versuchen.") from e
        if e.status_code and 400 <= e.status_code < 500:
            raise HTTPException(400, f"Error: {e.reason or e}") from e
        raise HTTPException(502, f"Kickbase ist gerade nicht erreichbar: {e}") from e


@asynccontextmanager
async def trade_lock(state: AppState, user_id: str, league_id: str) -> AsyncIterator[None]:
    """W15.05 (S8): a manual bid or withdrawal never runs at the same time as a trader action of the same
    user and league, also not one of another process on this database. Busy for too long: 409, nothing sent."""
    lease = await hold(state.engine, trade_lock_name(user_id, league_id), TRADE_LOCK_WAIT)
    if lease is None:
        raise HTTPException(409, "Der Autotrader handelt in dieser Liga gerade. Bitte gleich noch einmal versuchen.")
    try:
        yield
    finally:
        lease.release()


def forget_private(state: AppState, league_id: str, viewer: Viewer) -> None:
    """Drops the cached answers with the viewer's private data, e.g. after they placed a bid."""
    state.invalidate_private(league_id, viewer.user_id)


async def refresh_after_action(state: AppState, league_id: str, user_id: str, client: KickbaseClient) -> None:
    """A failed follow-up read must not turn a confirmed write into an apparent failed transaction."""
    try:
        await state.sync.refresh_personal(league_id, client)
    except KickbaseError as e:
        log.warning("Action confirmed, personal refresh of %s failed: %s", league_id, e)
        if isinstance(e, KickbaseAuthError):
            await asyncio.to_thread(state.accounts.forget_client, client)
    finally:
        state.invalidate_private(league_id, user_id)


@router.get("/lineups", response_model=LineupsOut)
async def lineups(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> LineupsOut:
    return await ask_kickbase(state, viewer, lambda client: state.live.lineups(league, client))


@router.get("/live", response_model=LiveOut)
async def live(
    state: StateDep,
    league: LeagueDep,
    viewer: ViewerDep,
    refresh: Annotated[
        bool, Query(description="Ask Kickbase even though no match runs, at most every live_cache_seconds")
    ] = False,
) -> LiveOut:
    try:
        return await ask_kickbase(
            state, viewer, lambda client: state.live.get(league, client, viewer.user_id, refresh)
        )
    except HTTPException as e:
        ### The viewer's Kickbase session ended mid-match: the league's other access still shows live points
        if e.status_code != 401:
            raise
        fallback = await asyncio.to_thread(state.accounts.client_for_league, league.id)
        if fallback is None:
            raise
        try:
            return await state.live.get(league, fallback, viewer.user_id, refresh)
        except KickbaseError as inner:
            raise e from inner


@router.get("/players/{player_id}/matches", response_model=PlayerMatchesOut)
async def player_matches(
    state: StateDep, league: LeagueDep, viewer: ViewerDep, player_id: PlayerIdPath
) -> PlayerMatchesOut:
    """The player's matches of the current season, played and still to come."""
    return await ask_kickbase(state, viewer, lambda client: state.live.matches(league, client, player_id))


@router.post("/market/{player_id}/bid", response_model=BidOut)
async def place_bid(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, player_id: PlayerIdPath, body: BidIn
) -> BidOut:
    """Places or changes the viewer's offer for a player on the market, in their name at Kickbase."""

    async def call(client: KickbaseClient) -> None:
        await client.place_offer(league_id, player_id, body.price)
        ### The market and the budget show the new offer right away, not only after the next sync
        await refresh_after_action(state, league_id, viewer.user_id, client)

    async with state.automation._lock(viewer.user_id, league_id), trade_lock(state, viewer.user_id, league_id):
        await ask_kickbase(state, viewer, call)
        forget_private(state, league_id, viewer)
    return BidOut(own_bid=body.price)


@router.delete("/market/{player_id}/bid", response_model=BidOut)
async def withdraw_bid(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, player_id: PlayerIdPath
) -> BidOut:
    """Withdraws the viewer's offer for a player."""

    async def call(client: KickbaseClient) -> None:
        user = await client.ensure_login()
        market = await client.market(league_id)
        entry = next((player for player in market.players if player.id == player_id), None)
        ### Kickbase shows no own bid (any more): the stored one was stale, nothing to withdraw
        if entry is None or entry.own_bid(user.id) is None:
            await state.sync.refresh_personal(league_id, client)
            return
        offer_id = entry.own_offer_id(user.id)
        if offer_id is None:
            log.warning("No offer id to withdraw %s, Kickbase's item: %s", player_id, await _raw_market_item(client, league_id, player_id))
            raise HTTPException(404, "Für diesen Spieler findet die App bei Kickbase kein eigenes Gebot mit Angebots-ID.")
        await client.withdraw_offer(league_id, player_id, offer_id)
        ### Checked, not assumed: Kickbase answers OK also when nothing was deleted
        after = await client.market(league_id)
        still = next((p for p in after.players if p.id == player_id), None)
        if still is not None and still.own_bid(user.id) is not None:
            log.warning("Withdrawal of %s not taken, Kickbase's item: %s", player_id, await _raw_market_item(client, league_id, player_id))
            raise HTTPException(502, "Kickbase hat das Zurückziehen bestätigt, das Gebot steht aber noch.")
        await refresh_after_action(state, league_id, viewer.user_id, client)

    async with state.automation._lock(viewer.user_id, league_id), trade_lock(state, viewer.user_id, league_id):
        await ask_kickbase(state, viewer, call)
        forget_private(state, league_id, viewer)
    return BidOut(own_bid=None)


async def _raw_market_item(client: KickbaseClient, league_id: str, player_id: str) -> dict | None:
    """Kickbase's market entry of one player exactly as sent, to check the field names."""
    raw = await client.request("GET", f"/v4/leagues/{league_id}/market")
    return next((item for item in (raw or {}).get("it", []) if str(item.get("i")) == player_id), None)


@router.get("/market/{player_id}/raw")
async def market_raw(state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, player_id: PlayerIdPath) -> dict:
    """The viewer's own view of one market entry as Kickbase sends it (no other user's data, no
    token): to check how Kickbase reports the own offer and its id."""
    user_id = viewer.user_id

    async def call(client: KickbaseClient) -> dict:
        item = await _raw_market_item(client, league_id, player_id)
        return {"viewer_id": user_id, "item": item}

    return await ask_kickbase(state, viewer, call)


### W15.27: the watchlist page asks for the list twice at once (list and squad plan); one Kickbase request
### serves both. Short, because the background scouting can change the list; every own change drops it
SCOUTED_TTL = timedelta(seconds=30)


async def scouted_list(state: AppState, viewer: Viewer, league_id: str):
    key = (viewer.user_id, league_id)
    entry = state.scouted.get(key)
    if entry is not None:
        at, future = entry
        failed = future.done() and (future.cancelled() or future.exception() is not None)
        if failed or utcnow() - at >= SCOUTED_TTL:
            entry = None
    if entry is None:
        future = asyncio.ensure_future(ask_kickbase(state, viewer, lambda client: client.scouted_players(league_id)))
        ### Read a failure even when every caller has gone, so asyncio does not log it as never retrieved
        future.add_done_callback(lambda f: f.cancelled() or f.exception())
        entry = (utcnow(), future)
        state.scouted[key] = entry
    ### Shielded: a request that is cancelled does not cancel the one the other page waits for
    return await asyncio.shield(entry[1])


def forget_scouted(state: AppState, user_id: str, league_id: str) -> None:
    state.scouted.pop((user_id, league_id), None)


@router.get("/watchlist", response_model=list[WatchedPlayerOut])
async def watchlist(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> list[WatchedPlayerOut]:
    """The viewer's watchlist. Same as the app, data retrieved by Kickbase API."""
    scouted = await scouted_list(state, viewer, league.id)

    def build() -> list[WatchedPlayerOut]:
        with Session(state.engine) as session:
            return insights(state, session, league, viewer).watchlist(scouted.players)

    return await asyncio.to_thread(build)


@router.put("/watchlist/{player_id}", response_model=WatchOut)
async def watch(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, player_id: PlayerIdPath
) -> WatchOut:
    """Adds a player to the viewer's watchlist at Kickbase."""
    forget_scouted(state, viewer.user_id, league_id)
    await ask_kickbase(state, viewer, lambda client: client.add_scouted_player(league_id, player_id))
    forget_scouted(state, viewer.user_id, league_id)
    return WatchOut(watched=True)


@router.delete("/watchlist/{player_id}", response_model=WatchOut)
async def unwatch(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, player_id: PlayerIdPath
) -> WatchOut:
    """Removes a player from the viewer's watchlist at Kickbase."""
    forget_scouted(state, viewer.user_id, league_id)
    await ask_kickbase(state, viewer, lambda client: client.remove_scouted_player(league_id, player_id))
    forget_scouted(state, viewer.user_id, league_id)
    ### W15.21: the priority goes with the wish player
    with Session(state.engine) as session:
        if (target := session.get(TransferTarget, (viewer.user_id, league_id, player_id))) is not None:
            session.delete(target)
            session.commit()
    if state.automation is not None:
        await asyncio.to_thread(state.automation.dismiss_scout, viewer.user_id, league_id, player_id)
    return WatchOut(watched=False)


@router.get("/squad-plan", response_model=SquadPlanOut)
async def squad_plan(state: StateDep, league: LeagueDep, viewer: ViewerDep) -> dict:
    """W15.21: target positions, wish players (the Kickbase watchlist) by priority, capital need and
    replacements. Analytic only."""
    scouted = await scouted_list(state, viewer, league.id)

    def build() -> dict:
        with Session(state.engine) as session:
            return insights(state, session, league, viewer).squad_plan(scouted.players)

    return await asyncio.to_thread(build)


@router.put("/squad-plan/targets/{player_id}", response_model=TargetPriorityIn)
def set_target_priority(
    state: StateDep, league_id: LeagueIdDep, viewer: ViewerDep, player_id: PlayerIdPath, body: TargetPriorityIn
) -> TargetPriorityIn:
    """W15.21: the personal priority of a wish player. Stored here only, idempotent."""
    with Session(state.engine) as session:
        row = session.get(TransferTarget, (viewer.user_id, league_id, player_id))
        if row is None:
            row = TransferTarget(user_id=viewer.user_id, league_id=league_id, player_id=player_id)
        row.priority = body.priority
        row.updated_at = utcnow()
        session.add(row)
        session.commit()
    return body


@router.get("/live/players/{player_id}", response_model=LivePlayerOut)
async def live_player(
    state: StateDep,
    league: LeagueDep,
    viewer: ViewerDep,
    player_id: PlayerIdPath,
) -> LivePlayerOut:
    """Live points and events of any player of the current matchday, for the search on the live page."""
    return await ask_kickbase(state, viewer, lambda client: state.live.player(league, client, player_id))
