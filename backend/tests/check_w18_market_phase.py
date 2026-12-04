"""W18.03 schedule-phase self-check; run with python tests/check_w18_market_phase.py."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.market_phase import Fixture, assess


UTC = timezone.utc
NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


def main() -> None:
    between = assess(NOW, [Fixture(NOW + timedelta(hours=48))])
    assert between["phase"] == "between_matchdays" and between["hours_to_next_kickoff"] == 48

    pre = assess(NOW, [Fixture(NOW + timedelta(hours=36))])
    assert pre["phase"] == "pre_matchday" and pre["matches_pending"] == 1
    assert assess(NOW, [Fixture(NOW + timedelta(hours=12))])["phase"] == "pre_matchday"

    matchday = assess(NOW, [Fixture(NOW - timedelta(hours=1)), Fixture(NOW + timedelta(hours=2))])
    assert matchday["phase"] == "matchday" and matchday["matches_started"] == 1
    assert matchday["matches_finished"] == 0 and matchday["hours_to_next_kickoff"] == 2

    post = assess(NOW, [Fixture(NOW - timedelta(hours=3), NOW - timedelta(hours=1))])
    assert post["phase"] == "post_matchday" and post["matches_finished"] == 1
    assert post["next_kickoff"] is None

    local_now = NOW.astimezone(timezone(timedelta(hours=2)))
    local_kickoff = (NOW + timedelta(hours=12)).astimezone(timezone(timedelta(hours=2)))
    assert assess(local_now, [Fixture(local_kickoff)]) == assess(NOW, [Fixture(NOW + timedelta(hours=12))])

    assert assess(NOW, [])["phase"] == "unknown"
    assert assess(datetime(2026, 12, 4, 12), [Fixture(NOW + timedelta(hours=1))])["phase"] == "unknown"
    assert assess(NOW, [Fixture(datetime(2026, 12, 4, 13))])["phase"] == "unknown"
    invalid = assess(NOW, [Fixture(NOW - timedelta(hours=2), NOW - timedelta(hours=3))])
    assert invalid["phase"] == "unknown" and invalid["matches_started"] is None

    print("W18.03 market-phase checks passed")


if __name__ == "__main__":
    main()
