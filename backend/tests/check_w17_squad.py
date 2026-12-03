"""W17.01-W17.03: squad assessment, weak spots and the multi-matchday forecast (core/squad_intel.py).

Unknown play data stays unknown, gaps and missing substitutes come from W15.21, one club or one player
carrying the squad is named, and a horizon without enough fixtures is marked incomplete, not filled.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import squad_intel as si

FAILED = []


def check(ok: bool, label: str) -> None:
    print(("ok  " if ok else "FAIL") + "  " + label)
    if not ok:
        FAILED.append(label)


def member(pid, position, expected, team="A", play=0.9, samples=5, value=5_000_000, available=True, series=None):
    return si.Member(pid, position, team, available, expected, play, samples, value, tuple(series if series is not None else [expected] * 5))


def squad() -> list[si.Member]:
    ### Every player in his own club, so nothing depends on one club
    out = [member("gk", 1, 6.0, "A"), member("gk2", 1, 2.0, "B")]
    out += [member(f"d{i}", 2, 7.0, f"D{i}") for i in range(5)]
    out += [member(f"m{i}", 3, 8.0, f"M{i}") for i in range(5)]
    out += [member(f"f{i}", 4, 9.0, f"F{i}") for i in range(3)]
    return out


def main() -> None:
    base = squad()
    result = si.analyse(base, 10_000_000)
    a = result["assessment"]
    check(len(a["eleven"]) == 11 and a["empty_slots"] == 0, f"a full eleven ({a['formation']})")
    check(a["certainty"] == "hoch" and a["reliability"]["unknown"] == 0, "complete data: high certainty")
    check([f["matchdays"] for f in result["forecast"]] == [1, 3, 5] and all(f["complete"] for f in result["forecast"]), "three complete horizons")
    one, three = result["forecast"][0], result["forecast"][1]
    check(three["points"] == round(one["points"] * 3, 1), "constant form: three matchdays are three times one")
    check(not any(w["code"] == si.CLUB_DEPENDENCY for w in result["weaknesses"]), "clubs spread: no dependency")

    ### Unknown play data is not taken as sure
    unsure = [member("gk", 1, 6.0, play=None, samples=1)] + base[1:]
    a = si.assess(unsure, None)
    check(a["reliability"]["unknown"] == 1 and a["certainty"] == "mittel" and "gk" in a["thin_data"], "unknown play probability counted, certainty lowered")
    codes = {w["code"] for w in si.weaknesses(unsure, a)}
    check({si.UNSURE_STARTERS, si.THIN_DATA} <= codes, f"unsure starter and thin data named ({sorted(codes)})")

    ### Gap and missing substitute (W15.21 rows)
    hurt = [m if m.player_id not in ("f1", "f2") else member(m.player_id, 4, 0.0, available=False) for m in base]
    hurt = [m for m in hurt if m.player_id != "gk2"]
    codes = {w["code"] for w in si.weaknesses(hurt, si.assess(hurt, None))}
    check(si.NO_RESERVE in codes, f"no substitute goalkeeper named ({sorted(codes)})")

    ### One club carries the eleven, one player carries the value
    heavy = [member(m.player_id, m.position, m.expected, "A" if m.position >= 3 else m.team_id, value=m.market_value) for m in base]
    heavy[0] = member("gk", 1, 6.0, "A", value=60_000_000)
    found = si.weaknesses(heavy, si.assess(heavy, None))
    club = next((w for w in found if w["code"] == si.CLUB_DEPENDENCY), None)
    check(club is not None and club["team_id"] == "A", "club dependency named with the club")
    check(any(w["code"] == si.VALUE_CONCENTRATION and w["players"] == ["gk"] for w in found), "value concentration named")
    check([w["severity"] for w in found] == sorted(w["severity"] for w in found), "most severe first")

    ### A weak row
    weak = [member(m.player_id, m.position, 3.0 if m.position == 2 else m.expected, m.team_id) for m in base]
    check(any(w["code"] == si.WEAK_POSITION and w["position"] == 2 for w in si.weaknesses(weak, si.assess(weak, None))), "weak defence named")

    ### A club with fewer fixtures: the horizon is incomplete, nothing is filled in
    short = [member(m.player_id, m.position, m.expected, m.team_id, series=[m.expected] * 2) if m.position == 4 else m for m in base]
    f = {row["matchdays"]: row for row in si.forecast(short, si.assess(short, None))}
    check(f[3]["complete"] is False and f[3]["missing_matches"] == 3 and f[1]["complete"], "missing fixtures counted, not filled")

    ### No squad at all
    empty = si.analyse([], None)
    check(empty["assessment"]["certainty"] == "unbekannt" and empty["forecast"][0]["points"] is None, "no squad: unknown, not zero")

    print(f"\n{'All' if not FAILED else len(FAILED)} W17 squad checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
