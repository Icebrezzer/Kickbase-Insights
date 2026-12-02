"""W15.10: how current, complete and where from the data of one user in one league is, per area.

Unknown is not zero: an area without a timestamp is `missing`, never `fresh`, and a consumer must not read
its values as 0. Areas marked safety-relevant block risky trader actions while they are not fresh (S18).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

FRESH = "fresh"
STALE = "stale"
MISSING = "missing"
INCOMPLETE = "incomplete"

### The league is synced every four hours; two missed syncs make its data stale. Market values (the
### forecasts' input) change once a day, form and odds are refreshed every few hours
LEAGUE_MAX_AGE = timedelta(hours=12)
FORECAST_MAX_AGE = timedelta(hours=36)


@dataclass(frozen=True)
class Area:
    key: str
    label: str
    source: str
    max_age: timedelta
    safety: bool # Stale data here blocks risky trader actions
    text: str


### Every area the manager tools and the trader depend on. The trader reads squad, balance and market live
### from Kickbase before every action; the stored copies below are what every other view shows
AREAS = (
    Area("squad", "Kader", "Liga-Sync", LEAGUE_MAX_AGE, False, "Spieler und Besitzer aus dem letzten Liga-Sync"),
    Area("budget", "Kontostand", "Kickbase (privat)", LEAGUE_MAX_AGE, False, "Eigener Kontostand, zuletzt gelesen"),
    Area("market", "Transfermarkt", "Liga-Sync", LEAGUE_MAX_AGE, False, "Angebote und Gebote aus dem letzten Liga-Sync"),
    Area("transfers", "Transferverlauf", "Liga-Sync", LEAGUE_MAX_AGE, False, "Nur vollständige Transfer-Syncs zählen"),
    Area("forecasts", "Prognosen", "Marktwert-Update", FORECAST_MAX_AGE, False, "Marktwerte als Grundlage der Prognosen"),
    Area("deadline", "Deadline", "Spielplan (Liga-Sync)", LEAGUE_MAX_AGE, True, "Anstoß des nächsten Spieltags; bestimmt Handelsphase und Kredit"),
)


def assess(now: datetime, seen: dict[str, datetime | None], complete: dict[str, bool | None] | None = None) -> dict:
    """The quality of every area from when it was last read (`seen`) and whether that read was complete.
    `blocking` lists the safety-relevant areas that are not fresh."""
    complete = complete or {}
    areas = []
    for area in AREAS:
        at = seen.get(area.key)
        whole = complete.get(area.key)
        if at is None:
            status = MISSING
        elif whole is False:
            status = INCOMPLETE
        elif now - at > area.max_age:
            status = STALE
        else:
            status = FRESH
        areas.append({
            "key": area.key, "label": area.label, "source": area.source, "status": status, "safety": area.safety,
            "at": at.isoformat() if at else None,
            "age_minutes": int((now - at).total_seconds() // 60) if at else None,
            "max_age_minutes": int(area.max_age.total_seconds() // 60),
            "complete": whole, "text": area.text,
        })
    return {"at": now.isoformat(), "areas": areas, "blocking": [a["key"] for a in areas if a["safety"] and a["status"] != FRESH]}


def deadline_stale(now: datetime, league_synced_at: datetime | None) -> bool:
    """The next deadline comes from the schedule of the last league sync; Kickbase moves matchdays, so an
    old schedule cannot say which trading phase it is (S18: unknown blocks, it is not `normal`)."""
    return league_synced_at is None or now - league_synced_at > LEAGUE_MAX_AGE
