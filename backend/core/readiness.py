"""W15.19: is the viewer ready for the next matchday? Deterministic, from facts the coach already has.

Hard risks (a matchday with 0 points or a minus at kick-off) are listed apart and never scored away: with
one of them the state is `critical` and there is no score. Unknown facts are risks too, never assumed fine.
"""

from __future__ import annotations

from dataclasses import dataclass

CRITICAL, LIMITED, READY = "critical", "limited", "ready"
SOFT_PENALTY = 15 # Points off 100 per soft risk


@dataclass(frozen=True)
class Facts:
    fielded: int # Players of the saved eleven in the squad
    out: list[str] # Starters who will not play
    doubtful: list[str] # Starters who might not play
    budget: int | None # None: unknown
    bids_due: int | None # Own open bids on auctions ending before the deadline; None: unknown
    lineup_known: bool # The saved eleven was read from Kickbase, not taken from the ranking
    schedule_stale: bool # The deadline comes from an outdated schedule (W15.10)
    better_by: float = 0.0 # Expected points the best eleven adds


def _euro(value: int) -> str:
    return f"{value:,} €".replace(",", ".")


def assess(f: Facts) -> dict:
    hard: list[dict] = []
    soft: list[dict] = []
    if f.fielded < 11:
        hard.append({"code": "ELEVEN_INCOMPLETE", "text": f"Nur {f.fielded} von 11 Plätzen besetzt."})
    if f.out:
        hard.append({"code": "STARTER_OUT", "text": f"Fällt aus und steht in der Startelf: {', '.join(f.out)}."})
    if f.budget is None:
        hard.append({"code": "BALANCE_UNKNOWN", "text": "Kontostand unbekannt: ein Minus zum Anpfiff ist nicht auszuschließen."})
    elif f.budget < 0:
        hard.append({"code": "BALANCE_NEGATIVE", "text": f"Kontostand im Minus ({_euro(f.budget)}): ohne Ausgleich 0 Punkte."})
    elif f.bids_due is None:
        soft.append({"code": "BIDS_UNKNOWN", "text": "Offene Gebote nicht lesbar: der Kontostand nach Zuschlägen ist offen."})
    elif f.budget - f.bids_due < 0:
        hard.append({"code": "BIDS_OVER_BALANCE", "text": f"Gewinnen alle Gebote vor der Deadline, steht der Kontostand bei {_euro(f.budget - f.bids_due)}."})
    if f.doubtful:
        soft.append({"code": "STARTER_DOUBTFUL", "text": f"Einsatz fraglich: {', '.join(f.doubtful)}."})
    if not f.lineup_known:
        soft.append({"code": "LINEUP_UNREAD", "text": "Gespeicherte Elf nicht lesbar, Stand aus der Rangliste."})
    if f.schedule_stale:
        soft.append({"code": "SCHEDULE_STALE", "text": "Spielplan veraltet: die Deadline kann sich verschoben haben."})
    if f.better_by >= 1:
        soft.append({"code": "BETTER_ELEVEN", "text": f"Die beste Elf bringt voraussichtlich +{f.better_by:.0f} Punkte."})
    if hard:
        return {"state": CRITICAL, "score": None, "hard": hard, "soft": soft}
    score = max(0, 100 - SOFT_PENALTY * len(soft))
    return {"state": LIMITED if soft else READY, "score": score, "hard": hard, "soft": soft}
