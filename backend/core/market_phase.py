"""W18.03: schedule-derived market phase, with no price or trading side effects."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


PRE_MATCHDAY_WINDOW = timedelta(hours=36)
UNKNOWN = "unknown"


@dataclass(frozen=True)
class Fixture:
    kickoff_at: datetime
    finished_at: datetime | None = None


def _utc(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(timezone.utc)


def assess(now: datetime, fixtures: list[Fixture]) -> dict[str, object]:
    """Classify one matchday: between, pre-matchday, in-progress, or post-matchday.

    A 36-hour lead-in identifies pre-matchday activity; farther away is the
    between-matchdays phase. Missing or naive schedule times remain unknown.
    """
    current = _utc(now)
    if current is None or not fixtures:
        return {"phase": UNKNOWN, "evidence": UNKNOWN, "as_of": None, "next_kickoff": None,
                "hours_to_next_kickoff": None, "matches_total": None, "matches_started": None,
                "matches_finished": None, "matches_pending": None}

    normalized = []
    for fixture in fixtures:
        kickoff = _utc(fixture.kickoff_at)
        finished = _utc(fixture.finished_at)
        if kickoff is None or (fixture.finished_at is not None and finished is None) or (finished and finished < kickoff):
            return {"phase": UNKNOWN, "evidence": UNKNOWN, "as_of": current.isoformat(), "next_kickoff": None,
                    "hours_to_next_kickoff": None, "matches_total": len(fixtures), "matches_started": None,
                    "matches_finished": None, "matches_pending": None}
        normalized.append((kickoff, finished))

    normalized.sort(key=lambda row: row[0])
    started = [(kickoff, finished) for kickoff, finished in normalized if kickoff <= current]
    finished = [(kickoff, end) for kickoff, end in started if end is not None and end <= current]
    upcoming = [kickoff for kickoff, _ in normalized if kickoff > current]
    pending_count = len(normalized) - len(finished)

    if not started:
        next_kickoff = upcoming[0]
        lead = next_kickoff - current
        phase = "pre_matchday" if lead <= PRE_MATCHDAY_WINDOW else "between_matchdays"
    elif len(finished) == len(normalized):
        next_kickoff, lead, phase = None, None, "post_matchday"
    else:
        next_kickoff = upcoming[0] if upcoming else None
        lead = next_kickoff - current if next_kickoff else None
        phase = "matchday"

    return {
        "phase": phase,
        "evidence": "computed",
        "as_of": current.isoformat(),
        "next_kickoff": next_kickoff.isoformat() if next_kickoff else None,
        "hours_to_next_kickoff": round(lead.total_seconds() / 3600, 1) if lead else None,
        "matches_total": len(normalized),
        "matches_started": len(started),
        "matches_finished": len(finished),
        "matches_pending": pending_count,
    }
