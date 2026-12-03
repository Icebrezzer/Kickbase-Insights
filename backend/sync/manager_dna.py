"""W16.02: stored Manager DNA per user and league, versioned and append-only, one active.

A league without a stored version has the default DNA as version 0, which is not written: reading never
writes. Saving needs the version the editor started from (`expected`), so an open tab or a second device
cannot overwrite a newer save silently (409 in the API, like the strategy store).
"""

from __future__ import annotations

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from core import manager_dna as dna
from db import exclusive
from db.models import ManagerProfile

LOCK = "manager-dna"


class ProfileConflict(Exception):
    """The active version changed since the caller read it."""


def _active(session: Session, user_id: str, league_id: str) -> ManagerProfile | None:
    return session.exec(select(ManagerProfile).where(
        ManagerProfile.user_id == user_id, ManagerProfile.league_id == league_id, ManagerProfile.active == True,  # noqa: E712
    ).order_by(ManagerProfile.version.desc())).first()


def active(engine: Engine, user_id: str, league_id: str) -> tuple[int, dict, bool]:
    """(version, DNA, stored): version 0 and the default DNA while nothing was saved."""
    with Session(engine) as session:
        row = _active(session, user_id, league_id)
        if row is None:
            return 0, dna.default(), False
        ### A stored row is trusted only after the same strict check as a save
        checked, errors = dna.validate(row.data)
        return row.version, checked if not errors else dna.default(), True


def save(engine: Engine, user_id: str, league_id: str, data: dict, expected: int, created_by: str, note: str = "") -> ManagerProfile:
    """Stores a validated DNA as the new active version, refused when the active version is not `expected`."""
    with exclusive(engine, LOCK), Session(engine) as session:
        current = _active(session, user_id, league_id)
        if (current.version if current else 0) != expected:
            raise ProfileConflict(f"Aktive Version ist {current.version if current else 0}, nicht {expected}")
        newest = session.exec(select(ManagerProfile.version).where(
            ManagerProfile.user_id == user_id, ManagerProfile.league_id == league_id,
        ).order_by(ManagerProfile.version.desc())).first() or 0
        if current is not None:
            current.active = False
            session.add(current)
        row = ManagerProfile(user_id=user_id, league_id=league_id, version=newest + 1, active=True, data=data,
                             created_by=created_by, note=note[:200])
        session.add(row)
        session.commit()
        session.refresh(row)
        return row


def history(engine: Engine, user_id: str, league_id: str, limit: int = 20) -> list[ManagerProfile]:
    with Session(engine) as session:
        return list(session.exec(select(ManagerProfile).where(
            ManagerProfile.user_id == user_id, ManagerProfile.league_id == league_id,
        ).order_by(ManagerProfile.version.desc()).limit(limit)).all())
