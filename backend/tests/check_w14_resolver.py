"""W14.06: one auction identity and one set of outcomes (core.resolver).

    python tests/check_w14_resolver.py
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import resolver as r  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
BID = NOW - timedelta(days=1)
END = BID + timedelta(hours=6)
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def sale(when: datetime, price: int = 5_000_000, buyer: str | None = "m1", seller: str | None = None, pid: str = "p") -> r.Sale:
    return r.Sale(pid, when, price, buyer, seller)


def main() -> None:
    auction = r.Auction("p", BID)
    exact = r.Auction("p", BID, end=END, seller_id=None, seller_known=True)

    ### Hypothetical bids against the winner's price
    ok(r.resolve(auction, [sale(END)], NOW, bid=5_100_000).state == r.WON, "above the winner's price: won")
    ok(r.resolve(auction, [sale(END)], NOW, bid=4_900_000).state == r.LOST, "below: lost")
    tie = r.resolve(auction, [sale(END)], NOW, bid=5_000_000)
    ok(tie.state == r.TIE and tie.winner_price == 5_000_000, "equal: a tie, decided unseen")
    ### Real bids by the buyer
    ok(r.resolve(auction, [sale(END, buyer="me")], NOW, own_user="me").state == r.WON, "the user bought it: won")
    ok(r.resolve(auction, [sale(END, buyer="m1")], NOW, own_user="me").state == r.LOST, "another manager: lost")

    ### Several auctions of the same player, a relisting shortly after, a transfer before the auction
    relisted = [sale(END), sale(END + timedelta(hours=30))]
    ok(r.resolve(auction, relisted, NOW + timedelta(days=2), bid=6_000_000).state == r.AMBIGUOUS, "two transfers in the window: ambiguous, no guess")
    ok(r.resolve(exact, relisted, NOW + timedelta(days=2), bid=6_000_000).state == r.WON, "with the auction's end the right transfer is clear")
    before = [sale(BID - timedelta(hours=5))]
    ok(r.resolve(auction, before, NOW + timedelta(days=3), bid=6_000_000).state == r.EXPIRED, "a transfer before the auction is not its outcome")
    ok(r.resolve(auction, [sale(BID - timedelta(minutes=30))], NOW, bid=6_000_000).state == r.WON, "a small time offset between the APIs is tolerated")
    ok(r.resolve(exact, [sale(END + timedelta(seconds=30, microseconds=314233))], NOW, bid=6_000_000).state == r.WON,
       "a computed end (round time + expires_in) is off by seconds: still this auction")
    ok(r.resolve(exact, [sale(END + r.END_TOLERANCE + timedelta(seconds=1))], NOW, bid=6_000_000).state == r.OPEN,
       "with a known end only a transfer near it counts")
    other_player = [sale(END, pid="q")]
    ok(r.resolve(auction, other_player, NOW, bid=6_000_000).state == r.OPEN, "another player's transfer: not this auction")

    ### Seller identity: a manager's listing is not Kickbase's
    from_manager = r.Auction("p", BID, end=END, seller_id="m9", seller_known=True)
    ok(r.resolve(from_manager, [sale(END, seller=None)], NOW, bid=6_000_000).state == r.OPEN, "a transfer from another seller is not this auction")
    ok(r.resolve(from_manager, [sale(END, seller="m9")], NOW, bid=6_000_000).state == r.WON, "the same seller: it is")
    ok(r.resolve(auction, [sale(END, seller="m9")], NOW, bid=6_000_000).state == r.WON, "older records without the seller: not checked")

    ### Missing data is never invented
    missing_price = r.resolve(auction, [sale(END, price=0)], NOW, bid=6_000_000)
    ok(missing_price.state == r.MISSING and missing_price.winner_price is None, "no winner price: missing, none invented")
    ok(r.resolve(auction, [sale(END, buyer=None)], NOW, bid=6_000_000).state == r.MISSING, "no buyer in the transfer: missing")

    ### Without a transfer: open, then expired; confirmed no buyer; withdrawn; still listed
    ok(r.resolve(auction, [], BID + timedelta(days=1)).state == r.OPEN, "the sync may still bring the transfer")
    ok(r.resolve(auction, [], BID + timedelta(days=3)).state == r.EXPIRED, "after the grace time: expired")
    ok(r.resolve(exact, [], NOW, no_buyer_seen=True).state == r.NO_BUYER, "a listing seen closed without offers: no buyer")
    ok(r.resolve(auction, [sale(END)], NOW, withdrawn=True).state == r.WITHDRAWN, "a withdrawn bid is withdrawn, whatever followed")
    ok(r.resolve(exact, [], END - timedelta(hours=1), still_listed=True).state == r.OPEN, "still listed before its end: open")
    ok(r.resolve(exact, [sale(END)], END + timedelta(minutes=5), bid=6_000_000, still_listed=True).state == r.WON,
       "still shown after its end: the transfer decides")
    ok(r.Resolution(r.EXPIRED).winner_price is None and r.Resolution(r.AMBIGUOUS, sale(END)).winner_price is None,
       "only won, lost and tie carry a winner price")
    print(f"All {passed} auction resolver checks passed.")


if __name__ == "__main__":
    main()
