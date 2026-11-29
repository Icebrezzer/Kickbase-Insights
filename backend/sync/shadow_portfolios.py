"""Shadow portfolios (E09.01-E09.06): virtual accounts that plan like the trader with another strategy.

Each portfolio starts as a copy of the real squad and balance. Every round (at most once per
RUN_EVERY_MINUTES) it plans with the trader's own planning and risk engine on its virtual state, and
its actions are carried out on paper:

- a bid is an open virtual position; it is won when the league's known transfer of that player went
  for less (like the paper trades, E03.04), lost when it went for more, expired without a transfer;
- a sale brings the market value times the sale ratio at once, like a real instant sale.

Nothing here gets a Kickbase client (S12). Portfolios have their own tables and a virtual user id, so
no real trade, limit, lock or learning state is read or written (E09.01). A failure never stops the
real round.
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlmodel import Session, select

from core import analytics, flags, resolver
from core import portfolios as pf
from core import strategy_config as sc
from db import exclusive
from db.models import Player, ShadowPortfolio, ShadowPosition, TradeLog, UserAutomation
from kickbase import models as kb

if TYPE_CHECKING:
    from db.models import League
    from sync.trader import TraderService

log = logging.getLogger(__name__)
_WORKERS = ThreadPoolExecutor(max_workers=pf.MAX_PARALLEL_RUNS, thread_name_prefix="shadow-portfolio")
_RUN_SLOTS = threading.BoundedSemaphore(pf.MAX_PARALLEL_RUNS)
_RUNNING: set[int] = set()
_RUNNING_LOCK = threading.Lock()
### W14.20: the positions of a portfolio stopped this long ago are archived (its final figures are kept)
ARCHIVE_AFTER = timedelta(days=90)
FLAG = "shadow_portfolios"
EXPIRE_AFTER = timedelta(days=2)


def virtual_user(portfolio_id: int) -> str:
    return f"shadow-portfolio:{portfolio_id}"


def points_of(debug: dict | None) -> float:
    """Expected points of the best eleven in a round's debug."""
    return round(sum(p.get("expected") or 0 for p in (debug or {}).get("squad", []) if p.get("in_best")), 1)


def _day_entry(now: datetime, budget: int, team_value: int, worst_case: int, points: float) -> dict:
    return {"day": analytics.market_value_day(now), "at": now.isoformat(), "budget": budget, "team_value": team_value,
            "net_worth": budget + team_value, "worst_case": worst_case, "points": points}


def create(session: Session, user_id: str, league_id: str, name: str, config: dict, portfolio_flags: dict[str, str],
           squad: kb.ManagerSquad, budget: int, now: datetime) -> ShadowPortfolio:
    """E09.01: a portfolio as a copy of the real squad and balance now. ValueError when the limit is reached.
    W14.21: counted and stored (committed) under a lock every process on the database shares, so two
    requests at once cannot both pass the limit."""
    with exclusive(session.get_bind(), f"shadow-portfolio-{user_id}-{league_id}"):
        portfolio = _create(session, user_id, league_id, name, config, portfolio_flags, squad, budget, now)
        session.commit()
    session.refresh(portfolio)
    return portfolio


def _create(session: Session, user_id: str, league_id: str, name: str, config: dict, portfolio_flags: dict[str, str],
            squad: kb.ManagerSquad, budget: int, now: datetime) -> ShadowPortfolio:
    active = session.exec(select(ShadowPortfolio).where(
        ShadowPortfolio.user_id == user_id, ShadowPortfolio.league_id == league_id,
        ShadowPortfolio.kind == "shadow", ShadowPortfolio.active.is_(True))).all()
    if len(active) >= pf.MAX_PORTFOLIOS:
        raise ValueError(f"Höchstens {pf.MAX_PORTFOLIOS} aktive Schattenportfolios je Liga")
    team_value = sum(p.market_value or 0 for p in squad.players)
    ### W14.11: the user's player rules of the start are frozen with the strategy (key "_player_rules")
    rules_now = session.get(UserAutomation, (user_id, league_id))
    portfolio_flags = {**portfolio_flags, "_player_rules": dict(rules_now.trader_player_rules or {}) if rules_now else {}}
    portfolio = ShadowPortfolio(user_id=user_id, league_id=league_id, name=name, config=config, flags=portfolio_flags,
                                budget=budget, start_budget=budget, start_value=team_value, started_at=now,
                                history=[_day_entry(now, budget, team_value, budget, 0.0)])
    session.add(portfolio)
    session.flush()
    for p in squad.players:
        session.add(ShadowPosition(portfolio_id=portfolio.id, player_id=p.id, purpose="start", status="owned",
                                   value=p.market_value or 0, at=now, resolved_at=now))
    _champion(session, user_id, league_id, now)
    return portfolio


def _champion(session: Session, user_id: str, league_id: str, now: datetime) -> ShadowPortfolio:
    """The real account's figures, one row per user and league (kind "real")."""
    row = session.exec(select(ShadowPortfolio).where(
        ShadowPortfolio.user_id == user_id, ShadowPortfolio.league_id == league_id, ShadowPortfolio.kind == "real")).first()
    if row is None:
        row = ShadowPortfolio(user_id=user_id, league_id=league_id, kind="real", name="Echtes Konto", started_at=now)
        session.add(row)
        session.flush()
    return row


def archive(session: Session, user_id: str, league_id: str, now: datetime, ratio: float = 1.0) -> int:
    """W14.20: stopped portfolios older than ARCHIVE_AFTER keep their history and final figures, their
    positions go. Active portfolios and learning references that still run are never touched."""
    done = 0
    for portfolio in session.exec(select(ShadowPortfolio).where(
            ShadowPortfolio.user_id == user_id, ShadowPortfolio.league_id == league_id, ShadowPortfolio.kind == "shadow",
            ShadowPortfolio.active.is_(False))).all():
        if (portfolio.flags or {}).get("_final_metrics") is not None:
            continue
        last = portfolio.last_run_at or portfolio.started_at
        if now - last < ARCHIVE_AFTER:
            continue
        positions = session.exec(select(ShadowPosition).where(ShadowPosition.portfolio_id == portfolio.id)).all()
        portfolio.flags = {**(portfolio.flags or {}), "_final_metrics": pf.metrics(portfolio.history or [], [p.model_dump() for p in positions], ratio)}
        session.add(portfolio)
        for p in positions:
            session.delete(p)
        done += 1
    return done


def run(trader: TraderService, league: League, row: UserAutomation, squad: kb.ManagerSquad, budget: int,
        market: kb.Market, now: datetime) -> int:
    """Run due portfolios synchronously, primarily for deterministic offline tests."""
    if flags.load(row.trader_flags)[FLAG] == flags.OFF:
        return 0
    portfolios = _prepare_tick(trader, league, row, squad, budget, now)
    ran = 0
    with Session(trader.engine) as session:
        for portfolio_id in portfolios:
            portfolio = session.get(ShadowPortfolio, portfolio_id)
            if portfolio is None or not _due(portfolio, now):
                continue
            try:
                _run_one(trader, session, league, row, portfolio, squad, market, now)
                session.commit()
                ran += 1
            except Exception:
                session.rollback()
                log.exception("Shadow portfolio %s failed", portfolio.id)
    return ran


def schedule(trader: TraderService, league: League, row: UserAutomation, squad: kb.ManagerSquad, budget: int,
             market: kb.Market, now: datetime) -> int:
    """Dispatch a bounded number of due simulations and return without waiting for them."""
    if flags.load(row.trader_flags)[FLAG] == flags.OFF:
        return 0
    started = time.monotonic()
    portfolios = _prepare_tick(trader, league, row, squad, budget, now)
    submitted = 0
    for portfolio_id in portfolios:
        if submitted >= pf.MAX_RUNS_PER_TICK or time.monotonic() - started >= pf.TICK_BUDGET_SECONDS:
            break
        with _RUNNING_LOCK:
            if portfolio_id in _RUNNING or not _RUN_SLOTS.acquire(blocking=False):
                continue
            _RUNNING.add(portfolio_id)
        try:
            _WORKERS.submit(_run_scheduled, trader, league, row, squad, market, now, portfolio_id)
            submitted += 1
        except Exception:
            with _RUNNING_LOCK:
                _RUN_SLOTS.release()
                _RUNNING.discard(portfolio_id)
            log.exception("Could not schedule shadow portfolio %s", portfolio_id)
    return submitted


def _prepare_tick(trader: TraderService, league: League, row: UserAutomation, squad: kb.ManagerSquad,
                  budget: int, now: datetime) -> list[int]:
    """Record the real account before returning stable, oldest-first work IDs."""
    with Session(trader.engine) as session:
        ### The champion: the real balance, team value and eleven of this round
        real = _champion(session, row.user_id, league.id, now)
        latest = trader._latest.get((league.id, row.user_id))
        debug = latest[1] if latest else {}
        team_value = sum(p.market_value or 0 for p in squad.players)
        real.history = pf.record_day(list(real.history or []), _day_entry(
            now, budget, team_value, int(debug.get("worst_case", budget)), points_of(debug)))
        real.budget, real.last_run_at = budget, now
        session.add(real)
        archive(session, row.user_id, league.id, now)
        session.commit()
        due_before = now - timedelta(minutes=pf.RUN_EVERY_MINUTES)
        statement = select(ShadowPortfolio.id).where(
            ShadowPortfolio.user_id == row.user_id, ShadowPortfolio.league_id == league.id,
            ShadowPortfolio.kind == "shadow", ShadowPortfolio.active.is_(True),
            (ShadowPortfolio.last_run_at.is_(None)) | (ShadowPortfolio.last_run_at <= due_before)).order_by(
                ShadowPortfolio.last_run_at.nulls_first(), ShadowPortfolio.started_at, ShadowPortfolio.id)
        return list(session.exec(statement).all())


def _due(portfolio: ShadowPortfolio, now: datetime) -> bool:
    return portfolio.active and (portfolio.last_run_at is None or
                                 now - portfolio.last_run_at >= timedelta(minutes=pf.RUN_EVERY_MINUTES))


def _run_scheduled(trader: TraderService, league: League, row: UserAutomation, squad: kb.ManagerSquad,
                   market: kb.Market, now: datetime, portfolio_id: int) -> None:
    try:
        with Session(trader.engine) as session:
            portfolio = session.get(ShadowPortfolio, portfolio_id)
            if portfolio is None or not _due(portfolio, now):
                return
            _run_one(trader, session, league, row, portfolio, squad, market, now)
            session.commit()
    except Exception:
        log.exception("Shadow portfolio %s failed", portfolio_id)
    finally:
        with _RUNNING_LOCK:
            _RUN_SLOTS.release()
            _RUNNING.discard(portfolio_id)


def _settle(trader: TraderService, session: Session, league_id: str, portfolio: ShadowPortfolio,
            positions: list[ShadowPosition], listed: dict[str, kb.MarketPlayer], now: datetime) -> None:
    """Open virtual bids against the league's known transfers, like the paper trades (E03.04)."""
    for pos in positions:
        if pos.status != "open":
            continue
        listing = listed.get(pos.player_id)
        if listing is not None and (pos.expires_at is None or pos.expires_at > now):
            pos.value = listing.market_value or pos.value
            continue
        ### W14.06: the same auction identity as every other module; the seller when the bid stored it
        details = pos.details or {}
        auction = resolver.Auction(pos.player_id, pos.at, seller_id=details.get("seller"), seller_known="seller" in details)
        found = trader._resolve(session, league_id, auction, now, bid=pos.bid)
        if found.state == resolver.WON and found.sale is not None:
            pos.status, pos.paid, pos.resolved_at = "owned", pos.bid, found.sale.date
            portfolio.budget -= pos.bid
        elif found.state in (resolver.TIE, resolver.AMBIGUOUS, resolver.MISSING):
            ### W14.07: a tie at Kickbase is decided unseen, an unclear transfer proves nothing: unknown
            pos.status, pos.resolved_at = "unknown", now
            pos.details = {**details, "resolution": found.state}
        elif found.state == resolver.LOST:
            pos.status, pos.resolved_at = "lost", now
        elif found.state == resolver.EXPIRED or now - (pos.expires_at or pos.at) > EXPIRE_AFTER:
            pos.status, pos.resolved_at = "expired", now
        session.add(pos)


def _squad(session: Session, owned: list[ShadowPosition], real: kb.ManagerSquad, listed: dict[str, kb.MarketPlayer]) -> tuple[kb.ManagerSquad, list[str]]:
    """The virtual squad with today's data: from the real squad, the market or the stored player."""
    real_players = {p.id: p for p in real.players}
    stored = {p.id: p for p in session.exec(select(Player).where(Player.id.in_([o.player_id for o in owned]))).all()} if owned else {}
    players = []
    missing: list[str] = []
    for pos in owned:
        source = real_players.get(pos.player_id) or listed.get(pos.player_id) or stored.get(pos.player_id)
        if source is None:
            missing.append(pos.player_id) # Unknown to the database: left out rather than guessed, and counted
            continue
        value = source.market_value or pos.value
        pos.value = value
        players.append(kb.SquadPlayer(id=pos.player_id, last_name=source.last_name, team_id=source.team_id, position=source.position,
                                      status=source.status, average_points=source.average_points, market_value=value,
                                      purchase_price=pos.paid if pos.paid is not None else None))
    return kb.ManagerSquad(id="", players=players), missing


def _history(user_id: str, league_id: str, positions: list[ShadowPosition]) -> list[TradeLog]:
    """The portfolio's virtual trades as trade log entries in memory, never stored."""
    entries = []
    for pos in positions:
        if pos.purpose == "start" and pos.status == "owned":
            continue # In the squad from the start: no trade of the trader
        bid_status = {"open": "open", "owned": "won", "sold": "won", "lost": "lost", "expired": "expired", "withdrawn": "expired",
                      "unknown": "lost"}[pos.status]
        if pos.purpose != "start":
            entries.append(TradeLog(user_id=user_id, league_id=league_id, player_id=pos.player_id, kind="bid", purpose=pos.purpose,
                                    status=bid_status, price=pos.bid, market_value=pos.value, paid=pos.paid, at=pos.at,
                                    resolved_at=pos.resolved_at if bid_status != "open" else None, details=dict(pos.details or {})))
        if pos.status == "sold":
            entries.append(TradeLog(user_id=user_id, league_id=league_id, player_id=pos.player_id, kind="sell", purpose=pos.sold_for or "exit",
                                    status="sold", price=pos.proceeds or 0, market_value=pos.value,
                                    profit=(pos.proceeds or 0) - pos.paid if pos.paid is not None else None,
                                    at=pos.sold_at or pos.resolved_at or pos.at, resolved_at=pos.sold_at or pos.resolved_at))
    entries.sort(key=lambda e: e.at)
    return entries


def _run_one(trader: TraderService, session: Session, league: League, row: UserAutomation, portfolio: ShadowPortfolio,
             real_squad: kb.ManagerSquad, market: kb.Market, now: datetime) -> None:
    positions = list(session.exec(select(ShadowPosition).where(ShadowPosition.portfolio_id == portfolio.id)).all())
    listed = {p.id: p for p in market.players}
    _settle(trader, session, league.id, portfolio, positions, listed, now)
    owned = [p for p in positions if p.status == "owned"]
    open_bids = {p.player_id: p for p in positions if p.status == "open"}
    vid = virtual_user(portfolio.id)
    squad, missing = _squad(session, owned, real_squad, listed)
    owned_ids = {p.player_id for p in owned}
    ### The real market with only this portfolio's bids as "own" bids; players it owns are not for sale to it
    vmarket = kb.Market(day=market.day, players=[
        mp.model_copy(update={"own_offer_user_id": vid if mp.id in open_bids else None,
                              "own_offer_price": open_bids[mp.id].bid if mp.id in open_bids else None,
                              "offers": [o for o in mp.offers if (o.user_id or o.owner_id) != row.user_id]})
        for mp in market.players if mp.id not in owned_ids
    ])
    data = row.model_dump()
    frozen = dict(portfolio.flags or {})
    frozen_rules = frozen.pop("_player_rules", None)
    data.update(user_id=vid, trader=True, trader_live=False, auto_lineup=True,
                trader_flags={**flags.load(row.trader_flags), **frozen},
                ### W14.11: the rules of the start, not the user's current ones
                trader_player_rules=frozen_rules if frozen_rules is not None else row.trader_player_rules)
    vrow = UserAutomation(**data)
    config = (0, sc.to_options(portfolio.config or sc.default()))
    ### W14.07: open bids whose listing is not visible stay committed until their outcome is known
    hidden = [pos for pid, pos in open_bids.items() if pid not in listed]
    teams = dict(session.exec(select(Player.id, Player.team_id).where(Player.id.in_([p.player_id for p in hidden]))).all()) if hidden else {}
    reserved = {pos.player_id: (pos.bid, teams.get(pos.player_id)) for pos in hidden}
    planned, _ = trader._plan(league, vrow, squad, portfolio.budget, vmarket, now, None, config, simulate=True, rules=(portfolio.config or {}).get("rules") or [],
                              history_override=_history(vid, league.id, positions), reserved_bids=reserved)
    debug = trader._simulated.pop(id(planned), {})
    ### Carried out on paper
    by_player = {p.player_id: p for p in owned}
    for action in planned:
        if action.kind == "bid":
            current = open_bids.get(action.player_id)
            listing = listed.get(action.player_id)
            expires = now + timedelta(seconds=listing.expires_in) if listing is not None and listing.expires_in is not None else None
            backing = {"collateral": [{"player_id": c.player_id, "kind": c.kind, "value": c.value} for c in action.collateral]} if action.collateral else {}
            if listing is not None:
                backing["seller"] = listing.seller.id if listing.seller else None # W14.06: the auction's identity
            if current is not None:
                current.bid, current.at, current.details = action.price, now, backing
                session.add(current)
            else:
                session.add(ShadowPosition(portfolio_id=portfolio.id, player_id=action.player_id, purpose=action.purpose, status="open",
                                           bid=action.price, value=action.market_value, at=now, expires_at=expires, details=backing))
        elif action.kind == "withdraw" and action.player_id in open_bids:
            pos = open_bids[action.player_id]
            pos.status, pos.resolved_at = "withdrawn", now
            session.add(pos)
        elif action.kind == "sell" and action.player_id in by_player:
            pos = by_player[action.player_id]
            pos.status, pos.proceeds, pos.sold_for, pos.sold_at = "sold", action.price, action.purpose, now
            portfolio.budget += action.price
            session.add(pos)
    remaining = [p for p in owned if p.status == "owned"]
    team_value = sum(p.value for p in remaining)
    still_open = sum(p.bid for p in positions if p.status == "open") + sum(a.price for a in planned if a.kind == "bid" and a.player_id not in open_bids)
    entry = _day_entry(now, portfolio.budget, team_value, portfolio.budget - still_open, points_of(debug))
    entry["missing_players"] = len(missing)
    entry["runtime_ms"] = debug.get("runtime_ms") # W14.19: what a portfolio round costs
    entry["reserved_bids"] = len(reserved)
    portfolio.history = pf.record_day(list(portfolio.history or []), entry)
    portfolio.last_run_at = now
    session.add(portfolio)


def external_moves(session: Session, user_id: str, league_id: str, since: datetime) -> int:
    """W14.11: transfers of the real account since `since` the trader did not make (manual buys and sales)."""
    from db.models import TradeLog, Transfer

    moves = session.exec(select(Transfer.player_id, Transfer.buyer_id, Transfer.seller_id).where(
        Transfer.league_id == league_id, Transfer.date >= since,
        (Transfer.buyer_id == user_id) | (Transfer.seller_id == user_id))).all()
    traded = {(r.player_id, r.kind) for r in session.exec(select(TradeLog).where(
        TradeLog.user_id == user_id, TradeLog.league_id == league_id, TradeLog.at >= since - timedelta(days=1),
        TradeLog.status.in_(["won", "sold"]))).all()}
    return sum(1 for pid, buyer, _ in moves if (pid, "bid" if buyer == user_id else "sell") not in traded)


def overview(session: Session, user_id: str, league_id: str, ratio: float) -> dict:
    """E09.05/E09.06: every portfolio with its figures and the comparison with the real account."""
    rows = session.exec(select(ShadowPortfolio).where(ShadowPortfolio.user_id == user_id, ShadowPortfolio.league_id == league_id)
                        .order_by(ShadowPortfolio.id)).all()
    real = next((r for r in rows if r.kind == "real"), None)
    out = []
    for r in rows:
        positions = session.exec(select(ShadowPosition).where(ShadowPosition.portfolio_id == r.id)).all() if r.kind == "shadow" else []
        final = (r.flags or {}).get("_final_metrics")
        figures = final if final is not None and not positions else pf.metrics(r.history or [], [p.model_dump() for p in positions], ratio)
        out.append({
            "id": r.id, "kind": r.kind, "name": r.name, "active": r.active, "started_at": r.started_at.isoformat(),
            "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None, "budget": r.budget,
            "config_changes": sc.diff(sc.default(), r.config) if r.kind == "shadow" and r.config else [], "flags": {k: v for k, v in (r.flags or {}).items() if not k.startswith("_")},
            "metrics": figures,
            "comparison": pf.compare(real.history or [], r.history or [], external_moves=external_moves(session, user_id, league_id, r.started_at))
            if real is not None and r.kind == "shadow" else None,
            "open_bids": [{"player_id": p.player_id, "bid": p.bid, "purpose": p.purpose} for p in positions if p.status == "open"],
        })
    return {"portfolios": out, "limits": pf.LIMITS, "presets": {k: v["text"] for k, v in pf.PRESETS.items()},
            "max_portfolios": pf.MAX_PORTFOLIOS, "min_days": pf.MIN_DAYS, "run_every_minutes": pf.RUN_EVERY_MINUTES}
