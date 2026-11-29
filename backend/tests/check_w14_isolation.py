"""W14.26: trader learning is isolated per user and league."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, SQLModel  # noqa: E402

from core import trader as t  # noqa: E402
from db import create_db_engine  # noqa: E402
from db.models import ModelState  # noqa: E402
from sync.trader import TraderService, _state_key  # noqa: E402


def main() -> None:
    engine = create_db_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    key_a = _state_key("user-a", "league")
    key_b = _state_key("user-b", "league")
    assert key_a != key_b
    with Session(engine) as session:
        state_a = t.Learned(extra=(0.8, 0.8, 0.8), won=20).dump()
        shared_legacy = t.Learned(extra=(0.3, 0.3, 0.3), won=100).dump()
        session.add_all([ModelState(key=key_a, data=state_a), ModelState(key="trader", data=shared_legacy),
                         ModelState(key="trader:league", data=shared_legacy)])
        session.commit()
    with Session(engine) as session:
        seen_a = TraderService._load_states(session, "user-a", "league")[0]
        seen_b = TraderService._load_states(session, "user-b", "league")[0]
    assert seen_a.extra == (0.8, 0.8, 0.8) and seen_a.won == 20
    assert seen_b == t.Learned(), "user A's model must not affect user B"
    assert _state_key("user-a", "league-2") != key_a, "league models must also be isolated"
    with Session(engine) as session:
        league_b = TraderService._load_states(session, "user-a", "league-2")[0]
    assert league_b == t.Learned(), "one league's model must not affect another league"
    engine.dispose()
    print("W14 model isolation checks passed.")


if __name__ == "__main__":
    main()
