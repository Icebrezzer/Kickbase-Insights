"""Offline shadow settlement. All inputs come from the current round or local storage."""

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import tuple_
from sqlmodel import Session, select

from core import analytics, flags, resolver
from core.shadow_intelligence import (
    INFERRED,
    UNKNOWN,
    AuctionEvidence,
    bid_variants,
    evidence_class,
    sale_strategies,
    settle_bids,
)
from db.models import (
    DecisionSnapshot,
    ForecastObservation,
    LeagueSeason,
    MarketValueHistory,
    ShadowAnalysis,
    TradeLog,
    Transfer,
)


def freeze(user, league, pid, auction, values, listing, extra, deadline, trailing, now):
    end = values.get("expires_at")
    if end is None and listing and listing.expires_in is not None:
        end = now + timedelta(seconds=listing.expires_in)
    floor = values.get("min_bid") or max(values.get("price") or 0, values.get("value") or 0)
    bids = bid_variants(floor, values.get("hypothetical_bid"), None, defensive=extra.get("defensive"),
                        aggressive=extra.get("aggressive")) if floor > 0 else {}
    if end and end <= now:
        bids = {}
    if bids and extra.get("ev") and extra["ev"] >= bids.get("minimum", 0):
        bids["ev"] = extra["ev"]
    return ShadowAnalysis(user_id=user, league_id=league, player_id=pid, auction=auction,
        next_check=end + timedelta(seconds=2) if end else None, inputs={
            "bids": bids, "end": end.isoformat() if end else None, "seller": listing.seller.id if listing and listing.seller else None,
            "listed": bool(listing and listing.listed_at), "cap": extra.get("cap"),
            "ratio": values.get("sell_ratio"), "deadline": deadline, "trailing": trailing,
            "no_buyer": bool(listing and listing.seller is None and listing.expires_in == 0 and listing.offer_count == 0),
        })


def record_closed_listings(session, user, league, listings):
    """A later observation of the same expired free-agent listing can supply no-buyer evidence."""
    closed = [(p.id, p.listed_at.isoformat()) for p in listings.values()
              if p.listed_at and p.seller is None and p.expires_in == 0 and p.offer_count == 0]
    if closed:
        for row in session.exec(select(ShadowAnalysis).where(ShadowAnalysis.user_id == user,
                ShadowAnalysis.league_id == league, tuple_(ShadowAnalysis.player_id, ShadowAnalysis.auction).in_(closed))):
            if not row.inputs.get("no_buyer"):
                row.inputs = {**row.inputs, "no_buyer": True}


### Settlement version in each result. 2: transfers match within resolver.END_TOLERANCE of the computed end
### (version 1 needed one second and settled nothing).
MATCH_VERSION = 2
_reopened: set[tuple[str, str, str, str]] = set()
### W14.30: a Kickbase listing without any transfer of the player from its end until GRACE later had no buyer.
### Only after a league sync that covers the end by SYNC_MARGIN (the transfer appears seconds after the end)
GRACE = timedelta(days=2)
SYNC_MARGIN = timedelta(hours=1)


def reopen_unmatched(session: Session, user: str, league: str, now: datetime, infer: str = flags.OFF) -> int:
    """Once per process, league and stage of `inferred_no_buyer`: settle again the rows closed without any
    evidence, by version 1 (one second) or before the stage now in force looked at them.

    Transfers are kept forever, so one more pass finds them; a row that still has none stays final
    (settle_due ends it again after GRACE). Rows with a winner or confirmed no buyer stay.
    """
    key = (str(session.get_bind().url), user, league, infer)
    if key in _reopened:
        return 0
    rows = [row for row in session.exec(select(ShadowAnalysis).where(ShadowAnalysis.user_id == user,
            ShadowAnalysis.league_id == league, ShadowAnalysis.next_check.is_(None), ShadowAnalysis.result.is_not(None)))
            if row.inputs.get("end") and "outcomes" in row.result and row.result.get("winner_price") is None
            and not row.result.get("no_buyer") and not row.result.get("no_buyer_inferred")
            and (row.result.get("match") is None or (infer != flags.OFF and row.result.get("inferred") != infer))]
    for row in rows:
        row.next_check = now
    _reopened.add(key)
    return len(rows)


### W15.08: closed analyses this far back are corrected when a late transfer turns up
CORRECTION_DAYS = timedelta(days=21)


def reopen_with_new_evidence(session: Session, user: str, league: str, now: datetime, infer: str = flags.OFF) -> int:
    """W15.08: a closed analysis without a confirmed outcome is settled again when evidence came later: a
    transfer stored after it was closed (the sync was down or late), or the flag `inferred_no_buyer` turned
    off for an outcome it had inferred. Idempotent: once settled again with the transfer, its evidence is
    confirmed and it is not reopened again; nothing changes without new evidence."""
    since = now - CORRECTION_DAYS
    ### Closed rows, and inferred ones still followed for their sale strategies (checked every few hours)
    rows = [row for row in session.exec(select(ShadowAnalysis).where(ShadowAnalysis.user_id == user, ShadowAnalysis.league_id == league,
            ShadowAnalysis.next_check.is_(None) | (ShadowAnalysis.next_check > now)))
            if row.inputs.get("end") and "outcomes" in (row.result or {}) and datetime.fromisoformat(row.inputs["end"]) >= since
            and (row.next_check is None or row.result.get("no_buyer_inferred"))
            and evidence_class(row.result) in (INFERRED, UNKNOWN)]
    if not rows:
        return 0
    ends = {(r.player_id, r.auction): datetime.fromisoformat(r.inputs["end"]) for r in rows}
    jitter = resolver.END_TOLERANCE
    found = defaultdict(list)
    for player_id, date in session.exec(select(Transfer.player_id, Transfer.date).where(Transfer.league_id == league,
            Transfer.player_id.in_({r.player_id for r in rows}), Transfer.date >= min(ends.values()) - jitter,
            Transfer.date <= max(ends.values()) + jitter)):
        found[player_id].append(date)
    reopened = 0
    for row in rows:
        end = ends[(row.player_id, row.auction)]
        late_transfer = any(abs(date - end) <= jitter for date in found[row.player_id])
        flag_off = infer == flags.OFF and row.result.get("no_buyer_inferred")
        if late_transfer or flag_off:
            row.result = {**row.result, "correction": {"at": now.isoformat(), "from": evidence_class(row.result),
                                                       "why": "late_transfer" if late_transfer else "flag_off"}}
            row.next_check = now
            reopened += 1
    return reopened


def settle_due(session: Session, user: str, league: str, now: datetime, infer: str = flags.OFF):
    """`infer`: effective stage of the flag inferred_no_buyer. off: as before; shadow: the conclusion is only
    noted (`no_buyer_candidate`); dry_run/live: every bid variant counts as won at its own amount."""
    reopen_unmatched(session, user, league, now, infer)
    reopen_with_new_evidence(session, user, league, now, infer)
    rows = session.exec(select(ShadowAnalysis).where(ShadowAnalysis.user_id == user,
        ShadowAnalysis.league_id == league, ShadowAnalysis.next_check <= now)
        .order_by(ShadowAnalysis.next_check, ShadowAnalysis.player_id, ShadowAnalysis.auction).limit(64)).all()
    if not rows:
        return
    ends = [datetime.fromisoformat(row.inputs["end"]) for row in rows]
    jitter = resolver.END_TOLERANCE
    transfers = defaultdict(list)
    for sale in session.exec(select(Transfer).where(Transfer.league_id == league,
            Transfer.player_id.in_({r.player_id for r in rows}), Transfer.date >= min(ends) - jitter,
            Transfer.date <= max(ends) + max(jitter, GRACE))):
        transfers[sale.player_id].append(sale)
    ids = {r.player_id for r in rows}
    overlaps = defaultdict(list)
    snap = DecisionSnapshot
    for pid, auction, listed, expires in session.exec(select(snap.player_id, snap.auction, snap.listed_at, snap.expires_at)
            .where(snap.user_id == user, snap.league_id == league, snap.player_id.in_(ids),
                   snap.listed_at <= max(ends) + jitter, snap.expires_at >= min(ends) - jitter)):
        overlaps[pid].append((auction, listed, expires))
    histories = dict(session.exec(select(MarketValueHistory.player_id, MarketValueHistory.points)
                                  .where(MarketValueHistory.player_id.in_(ids))).all())
    lost_bids = defaultdict(list)
    for bid in session.exec(select(TradeLog).where(TradeLog.user_id == user, TradeLog.league_id == league,
            TradeLog.player_id.in_(ids), TradeLog.kind == "bid", TradeLog.status == "lost",
            TradeLog.resolved_at >= min(ends) - jitter, TradeLog.at <= max(ends) + jitter)):
        lost_bids[bid.player_id].append(bid)
    observations = defaultdict(dict)
    for obs in session.exec(select(ForecastObservation).where(ForecastObservation.league_id == league,
            ForecastObservation.player_id.in_(ids), ForecastObservation.day >= analytics.market_value_day(min(ends)),
            ForecastObservation.day <= analytics.market_value_day(max(ends)) + 14, ForecastObservation.observed_at <= now)):
        observations[obs.player_id][obs.day] = obs
    ### W15.08: "no transfer" only counts when every manager's transfer list was read after the end
    season = session.get(LeagueSeason, league) if infer != flags.OFF else None
    synced = season.transfers_synced_at if season else None
    for row, end in zip(rows, ends, strict=True):
        data = row.inputs
        matches = [s for s in transfers[row.player_id] if abs(s.date - end) <= jitter]
        conflict = any(other != row.auction and listed - jitter <= end <= expires + jitter
                       for other, listed, expires in overlaps[row.player_id])
        sale = matches[0] if len(matches) == 1 and data["listed"] and not conflict else None
        if sale and (not sale.buyer_id or sale.seller_id != data["seller"] or
                     (sale.seller and not sale.seller_id) or sale.price <= 0):
            sale = None
        own = sale is not None and sale.buyer_id == user
        evidence = AuctionEvidence(sale.price if sale and not own else None, bool(not conflict and not matches and data["no_buyer"]))
        correction = row.result.get("correction") if row.result else None
        row.result = {"outcomes": {v.name: v.outcome for v in settle_bids(data["bids"], evidence)},
                      "winner_price": sale.price if sale else None, "own": own, "no_buyer": evidence.confirmed_no_buyer,
                      "match": MATCH_VERSION, **({"correction": correction} if correction else {})}
        row.next_check = None if sale or evidence.confirmed_no_buyer or now >= end + GRACE else now + timedelta(hours=1)
        ### W14.30: no buyer inferred. Only Kickbase's own listings (a manager can withdraw his), only once
        ### GRACE passed without any transfer of the player since the end and a sync covered it
        inferred = (infer != flags.OFF and sale is None and not evidence.confirmed_no_buyer and not conflict
                    and data["listed"] and data["seller"] is None and bool(data["bids"]) and now >= end + GRACE
                    and synced is not None and synced >= end + SYNC_MARGIN
                    and not any(end - jitter <= s.date for s in transfers[row.player_id]))
        if infer != flags.OFF and now >= end + GRACE:
            row.result = {**row.result, "inferred": infer}
        if inferred and infer == flags.SHADOW:
            row.result = {**row.result, "no_buyer_candidate": True}
        elif inferred:
            row.result = {**row.result, "outcomes": {name: "won" for name in data["bids"]}, "no_buyer_inferred": True}
        if sale and not own:
            listed_at = datetime.fromisoformat(row.auction)
            lost = [b for b in lost_bids[row.player_id] if listed_at <= b.at <= sale.date
                    and b.details.get("winner_id") == sale.buyer_id and b.details.get("winner_price") == sale.price]
            if len(lost) == 1:
                row.result = {**row.result, "real_lost": True}
        row.result = {**row.result, "evidence": evidence_class(row.result)}  # W15.07
        settled_at = sale.date if sale else end if row.result.get("no_buyer_inferred") else None
        if settled_at and (own or "won" in row.result["outcomes"].values()):
            start = analytics.market_value_day(settled_at)
            today = analytics.market_value_day(now)
            points = {d: (v, None) for d, v in histories.get(row.player_id, []) if start <= d <= min(start + 14, today)}
            deadline = datetime.fromisoformat(data["deadline"]) if data.get("deadline") else None
            for day, obs in observations[row.player_id].items():
                if day <= today:
                    points[day] = (obs.value, obs.forecast_1)
            end_day = analytics.market_value_day(deadline) if deadline and settled_at < deadline <= now else None
            row.result = {**row.result, **sale_strategies(start, points, data["ratio"] or 0, data["trailing"], end_day)}
            if today <= start + 14:
                row.next_check = now + timedelta(hours=6)
    finished = [(row.player_id, row.auction) for row in rows if row.next_check is None]
    if finished:
        from sqlalchemy import update
        session.exec(update(DecisionSnapshot).where(DecisionSnapshot.user_id == user, DecisionSnapshot.league_id == league,
            tuple_(DecisionSnapshot.player_id, DecisionSnapshot.auction).in_(finished)).values(resolved=True))
