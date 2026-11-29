"""Age-weighted effective sample size stays shadow-only until reviewed."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import adaptive  # noqa: E402


def main() -> None:
    now = datetime(2026, 11, 29, tzinfo=timezone.utc)
    assert adaptive.age_weighted_n([(now, {"sample_count": 0}), (now, {"sample_count": 10})], now) == 10
    aged = adaptive.age_weighted_n([(now - timedelta(days=30), {"sample_count": 0}),
                                    (now - timedelta(days=30), {"sample_count": 10})], now)
    assert aged == 5, aged
    versions = [
        (now - timedelta(days=30), {"won": 8, "lost": 2, "shadow_won": 0, "shadow_lost": 0,
                                    "gain_samples": 4, "regret_samples": 1}),
        (now, {"won": 10, "lost": 4, "shadow_won": 2, "shadow_lost": 0,
               "gain_samples": 6, "regret_samples": 2}),
    ]
    report = adaptive.age_weighted_shadow(versions, now)
    assert report["mode"] == "shadow_only"
    assert report["effective_n"]["auctions"] == 5.0  # 4 recent real + one weighted paper
    assert report["effective_n"]["forecast"] == 2.0
    assert report["trusted"]["forecast"] is False
    print("W14 learning age shadow checks passed.")


if __name__ == "__main__":
    main()
