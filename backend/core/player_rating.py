"""W15.20: a market player through the eyes of one manager: fit for his squad, how sure the player plays, the
next matches, points per million, and how certain all of that is. Analytic only: nothing here bids.

Missing inputs stay missing (None, named in `missing`); no play probability or form is made up.
"""

from __future__ import annotations

HIGH, MEDIUM, LOW = "hoch", "mittel", "niedrig"


def rate(*, expected: float | None, ahead: float | None, play_probability: float | None, samples: int,
         price: int | None, weakest_starter: float | None, club_full: bool) -> dict:
    """`weakest_starter`: expected points of the weakest player of the own best eleven on this position
    (None: own squad unknown). `samples`: of the club's last five matches, how many the player played."""
    missing = []
    if weakest_starter is None:
        missing.append("Kader")
    if play_probability is None:
        missing.append("Einsatzquote")
    if ahead is None:
        missing.append("Spielplan")
    fit = None if weakest_starter is None or expected is None else round(expected - weakest_starter, 1)
    basis = ahead if ahead is not None else expected
    per_million = round(basis / (price / 1_000_000), 1) if basis is not None and price and price > 0 else None
    if samples < 3 or play_probability is None:
        uncertainty = HIGH
    elif samples < 5 or ahead is None:
        uncertainty = MEDIUM
    else:
        uncertainty = LOW
    notes = []
    if club_full:
        notes.append("Vereinslimit erreicht: nur nach einem Verkauf aus diesem Verein kaufbar.")
    if fit is not None:
        notes.append(f"Startelf um {fit:+.1f} Punkte stärker." if fit > 0 else "Keine Verbesserung der Startelf.")
    return {"fit": fit, "play_probability": play_probability, "ahead": ahead, "points_per_million": per_million,
            "uncertainty": uncertainty, "samples": samples, "missing": missing, "notes": notes}
