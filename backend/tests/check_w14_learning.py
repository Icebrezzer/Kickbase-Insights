"""Wave 14B (audit P0.04): a learning step is rolled back on its own parameter only, never over a manual
change, never reported as done when it failed, and survives a restart between its writes.

    python tests/check_w14_learning.py
"""

from __future__ import annotations

import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, select  # noqa: E402

from core import analytics, flags  # noqa: E402
from core import strategy_config as sc  # noqa: E402
from core import trader as t  # noqa: E402
from db import create_db_engine, init_db  # noqa: E402
from db.models import ShadowPortfolio  # noqa: E402
from sync import learning_assist as la  # noqa: E402
from sync.learning import load_state  # noqa: E402
from sync.strategy import ConfigConflict, StrategyStore  # noqa: E402

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
START = NOW - timedelta(days=16)
DAY = analytics.market_value_day(START)
PATH = "profit.min_roi_pct"
passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def history(step: int, days: int = 17) -> list[dict]:
    return [{"day": DAY + i, "net_worth": 100_000_000 + i * step, "budget": 0, "team_value": 0, "worst_case": 0, "points": 0} for i in range(days)]


class World:
    """A database with the real account, a reference portfolio and a configuration with one learning step."""

    def __init__(self, folder: Path, name: str, reference_step: int = 300_000, reference_active: bool = True, days: int = 17):
        self.engine = create_db_engine(f"sqlite:///{folder / name}.db")
        init_db(self.engine)
        self.configs = StrategyStore(self.engine)
        self.events: list[str] = []
        self.trader = SimpleNamespace(engine=self.engine, configs=self.configs, _pushes=[], _last_inputs={},
                                      automation=SimpleNamespace(record=lambda user, league, kind, text, **kw: self.events.append(text)),
                                      learned_for=lambda league_id: t.Learned(), forecast_quality=lambda league_id: {})
        self.league = SimpleNamespace(id="l1")
        self.row = SimpleNamespace(user_id="u1", trader_flags={la.FLAG: "live"}, trader_live=True)
        base = self.configs.active("u1", "l1")
        start, _ = sc.validate({"schema_version": 1, "profit": {"min_roi_pct": 2.0}}, base.data)
        self.v1 = self.configs.activate("u1", "l1", start, "config")
        stepped, _ = sc.validate({"schema_version": 1, "profit": {"min_roi_pct": 2.5}}, start)
        self.v2 = self.configs.activate("u1", "l1", stepped, "learning", "Lernschritt [lern:test]")
        with Session(self.engine) as s:
            s.add(ShadowPortfolio(user_id="u1", league_id="l1", kind="real", name="Echt", history=history(100_000, days)))
            ref = ShadowPortfolio(user_id="u1", league_id="l1", kind="shadow", name="Referenz", active=reference_active,
                                  history=history(reference_step, days), config=start)
            s.add(ref)
            s.commit()
            self.ref_id = ref.id
        self.step = {"portfolio_id": self.ref_id, "from_version": self.v1.version, "to_version": self.v2.version, "at": START.isoformat(),
                     "day": DAY, "path": PATH, "before": 2.0, "after": 2.5, "marker": "[lern:test]"}
        self.save({"active": self.step})

    def save(self, auto: dict) -> None:
        with Session(self.engine) as s:
            la._save(s, la._state_key("l1", "u1"), auto)
            s.commit()

    def state(self) -> dict:
        with Session(self.engine) as s:
            return dict(load_state(s, la._state_key("l1", "u1")))

    def value(self, path: str = PATH):
        return sc.get(self.configs.active("u1", "l1").data, path)

    def change(self, patch: dict, by: str = "config") -> None:
        active = self.configs.active("u1", "l1")
        data, errors = sc.validate({"schema_version": 1, **patch}, active.data)
        assert not errors, errors
        self.configs.activate("u1", "l1", data, by, expected=active.version)

    def run(self, when: datetime = NOW) -> str | None:
        return la.run(self.trader, self.league, self.row, when)

    def reference_active(self) -> bool:
        with Session(self.engine) as s:
            return s.get(ShadowPortfolio, self.ref_id).active

    def dispose(self) -> None:
        self.engine.dispose()


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)

        ### Another parameter changed by hand during the experiment: it stays, only the learned one goes back
        w = World(folder, "other")
        w.change({"finance": {"reserve": 1_000_000}})
        ok(w.run() == "rollback", "the reference was clearly better: roll back")
        ok(w.value() == 2.0 and w.value("finance.reserve") == 1_000_000, f"only the learned parameter went back ({w.value()}, reserve {w.value('finance.reserve')})")
        ok(w.configs.active("u1", "l1").created_by == "rollback" and not w.reference_active() and w.state()["active"] is None, "a rollback version, reference stopped")
        ok(any("zurückgenommen" in e for e in w.events), "the rollback is reported")
        w.dispose()

        ### The same parameter changed by hand: never overwritten
        w = World(folder, "same")
        w.change({"profit": {"min_roi_pct": 3.0}})
        ok(w.run() == "blocked" and w.value() == 3.0, "a manual change of the same parameter blocks the rollback")
        ok(not any("zurückgenommen (" in e for e in w.events) and any("blockiert" in e for e in w.events), "reported as blocked, not as rolled back")
        w.dispose()

        ### Concurrent activation (compare and swap) and a failing database write: never reported as done
        w = World(folder, "conflict")
        real_activate = w.configs.activate

        def conflict(*args, **kwargs):
            raise ConfigConflict("someone else was faster")

        w.configs.activate = conflict
        ok(w.run() == "conflict" and w.value() == 2.5 and w.state()["active"] is not None, "conflict: nothing changed, the experiment stays")

        def broken(*args, **kwargs):
            raise RuntimeError("disk full")

        w.configs.activate = broken
        ok(w.run(NOW + timedelta(days=1)) == "failed" and w.value() == 2.5 and w.state()["active"] is not None, "a failed write: not rolled back, retried later")
        ok(not any("zurückgenommen (" in e for e in w.events), "a failed rollback is never reported as done")
        w.configs.activate = real_activate
        ok(w.run(NOW + timedelta(days=2)) == "rollback" and w.value() == 2.0, "the next day it goes through")
        w.dispose()

        ### Reference stopped or missing, too few comparable days: not judged, no further step until the user looked
        w = World(folder, "stopped", reference_active=False)
        ok(w.run() == "unassessable" and w.value() == 2.5 and w.state()["hold"], "a stopped reference: not judged, step kept, hold set")
        ok(la._step(w.trader, w.league, w.row, w.state(), flags.LIVE, NOW + timedelta(days=9)) is None, "no new step while on hold")
        ok(la.release_hold(w.trader, "l1", "u1") and not w.state().get("hold"), "the user releases the hold")
        w.dispose()
        w = World(folder, "thin", days=5)
        ok(w.run() == "unassessable" and w.value() == 2.5, "too few comparable days: not judged")
        w.dispose()
        w = World(folder, "same-result", reference_step=100_000)
        ok(w.run() == "keep" and w.value() == 2.5 and not w.state().get("hold"), "no clear difference: the step stays")
        w.dispose()

        ### Learning switched off during the experiment: ended unjudged, nothing rolled back
        w = World(folder, "off")
        w.row.trader_flags = {la.FLAG: "off"}
        ok(w.run() == "aborted" and w.value() == 2.5 and not w.reference_active() and w.state()["active"] is None, "switched off: ended, not rolled back")
        w.dispose()

        ### Restart during the activation: the marker in the version's note decides
        w = World(folder, "restart-activation")
        w.save({"pending": {**w.step, "marker": "[lern:test]"}})
        ok(w.run() == "recovered" and w.state()["active"]["to_version"] == w.v2.version, "activated before the crash: the experiment runs on")
        w.dispose()
        w = World(folder, "restart-before")
        w.save({"pending": {**w.step, "marker": "[lern:never]"}})
        ok(w.run() == "recovered" and w.state().get("active") is None and not w.reference_active(), "not activated: the orphaned reference is stopped")
        w.dispose()

        ### Restart during the rollback: the rollback is not done twice
        w = World(folder, "restart-rollback")
        w.change({"profit": {"min_roi_pct": 2.0}}, by="rollback")
        active = w.configs.active("u1", "l1")
        with Session(w.engine) as s:
            from db.models import StrategyConfig

            row = s.exec(select(StrategyConfig).where(StrategyConfig.version == active.version, StrategyConfig.user_id == "u1")).one()
            row.note = "Lernschritt zurückgenommen [rueck:abc]"
            s.add(row)
            s.commit()
        w.save({"active": {**w.step, "rollback_marker": "[rueck:abc]"}})
        before = w.configs.active("u1", "l1").version
        ok(w.run() == "rollback" and w.configs.active("u1", "l1").version == before, "confirmed after the restart, no second version")
        w.dispose()
    print(f"All {passed} wave 14B learning checks passed.")


if __name__ == "__main__":
    main()
