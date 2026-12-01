"""One auction identity and one set of outcomes (W14.06) for real bids, paper trades, shadow portfolios
and the shadow intelligence.

An auction is a listing of one player in one league by one seller (None: Kickbase), from its listing
to its end. Its outcome comes only from the league's transfers: a transfer of that player, from that
seller, at the auction's end (within END_TOLERANCE, when the end is known) or, for older records that only know
when the bid was placed, the only transfer of that player in the window after it. Two transfers that
could both belong to it make it ambiguous: nothing is guessed, no winner price is invented.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

WON, LOST, TIE, NO_BUYER, EXPIRED, WITHDRAWN, AMBIGUOUS, MISSING, OPEN = (
    "won", "lost", "tie", "no_buyer", "expired", "withdrawn", "ambiguous", "missing", "open",
)
FINAL = {WON, LOST, TIE, NO_BUYER, EXPIRED, WITHDRAWN, AMBIGUOUS, MISSING}

### The transfer of an auction with a known end carries that end (shadow intelligence 2.0, wave 6). The end is
### computed as round time + `expires_in`, so it is off by the request latency and Kickbase's processing of the
### expiry: one second never matched a real transfer (exports 2026-12-01: 0 of 57 ended auctions settled).
### Ten minutes is far below any relisting of the same player; seller and overlap checks still apply.
END_TOLERANCE = timedelta(minutes=10)
### Older records only know when the bid was placed: the auction ended within this window after it
BEFORE_BID = timedelta(hours=1)
MAX_OPEN = timedelta(days=4)
### Without a transfer an auction counts as gone this long after its end (the sync may lag)
GRACE = timedelta(days=2)


@dataclass(frozen=True)
class Auction:
    player_id: str
    seen_at: datetime # When the bid (real or hypothetical) was placed or the listing was seen
    end: datetime | None = None # The auction's end, when known
    seller_id: str | None = None # None: Kickbase
    seller_known: bool = False # False for older records that did not store the seller


@dataclass(frozen=True)
class Sale:
    player_id: str
    date: datetime
    price: int
    buyer_id: str | None
    seller_id: str | None


@dataclass(frozen=True)
class Resolution:
    state: str
    sale: Sale | None = None

    @property
    def winner_price(self) -> int | None:
        return self.sale.price if self.sale is not None and self.state in (WON, LOST, TIE) else None


def candidates(auction: Auction, sales: Sequence[Sale]) -> list[Sale]:
    """The transfers that could be this auction's."""
    found = []
    for s in sales:
        if s.player_id != auction.player_id:
            continue
        if auction.seller_known and s.seller_id != auction.seller_id:
            continue
        if auction.end is not None:
            if abs(s.date - auction.end) <= END_TOLERANCE:
                found.append(s)
        elif auction.seen_at - BEFORE_BID <= s.date <= auction.seen_at + MAX_OPEN:
            found.append(s)
    return found


def resolve(auction: Auction, sales: Sequence[Sale], now: datetime, bid: int | None = None, own_user: str | None = None,
            still_listed: bool = False, withdrawn: bool = False, no_buyer_seen: bool = False) -> Resolution:
    """The outcome of `auction` for a bid of `bid` (real when `own_user` placed it, else hypothetical).

    won/lost/tie: a real bid by the buyer's id; a hypothetical one by the winner's price (above it: won,
    below: lost, equal: tie, which Kickbase decides unseen). no_buyer: confirmed listing without a buyer.
    expired: gone without a transfer after the grace time. ambiguous: more than one transfer fits.
    missing: the transfer lacks the buyer or a positive price. open: not decided yet."""
    if withdrawn:
        return Resolution(WITHDRAWN)
    if still_listed and (auction.end is None or auction.end > now):
        return Resolution(OPEN)
    found = candidates(auction, sales)
    if len(found) > 1:
        return Resolution(AMBIGUOUS)
    if not found:
        if no_buyer_seen:
            return Resolution(NO_BUYER)
        due = (auction.end or auction.seen_at) + GRACE
        return Resolution(EXPIRED) if now > due else Resolution(OPEN)
    sale = found[0]
    if sale.price <= 0 or not sale.buyer_id:
        return Resolution(MISSING, sale)
    if own_user is not None:
        return Resolution(WON if sale.buyer_id == own_user else LOST, sale)
    if bid is None:
        return Resolution(LOST, sale)
    if bid > sale.price:
        return Resolution(WON, sale)
    return Resolution(TIE if bid == sale.price else LOST, sale)
