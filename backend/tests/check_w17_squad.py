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

    ### W17.04: transfer targets ranked by what they fix
    def cand(pid, position, points, price=4_000_000, team="X", wish=False, series=True, available=True):
        return si.Candidate(pid, position, team, available, 0.9, 5, price, not wish, wish, 1 if wish else None,
                            tuple([points] * 5) if series else None)

    # The best formation uses five midfielders. Test both a missing reserve and a genuine upgrade.
    short_mid = si.assess(hurt, None)
    check(any(w["code"] == si.NO_RESERVE and w["position"] == 3 for w in si.weaknesses(hurt, short_mid)),
          "five midfield starters require a sixth midfielder as reserve")
    covered_mid = [*hurt, member("mid_bench", 3, 1.0, "Bench")]
    a = si.assess(covered_mid, None)
    found = si.weaknesses(covered_mid, a)
    ranked = si.rank_targets(covered_mid, a, found, [
        cand("better_mid", 3, 12.0), cand("weak_mid", 3, 1.0), cand("keeper", 1, 3.0), cand("striker", 4, 9.0),
        cand("hurt_striker", 4, 20.0, available=False), cand("f0", 4, 30.0), cand("blind", 4, 0, series=False, price=None),
        cand("dear", 3, 15.0, price=50_000_000, wish=True),
    ], 10_000_000)
    order = [r["player_id"] for r in ranked]
    check(order[:2] == ["striker", "keeper"] and ranked[0]["reasons"] == [si.ADDS_RESERVE], f"missing substitutes first ({order})")
    check(order.index("dear") < order.index("better_mid"), "upgrades by gain over the weakest starter")
    no_forward = [m for m in base if m.position != 4]
    gap_found = si.weaknesses(no_forward, si.assess(no_forward, None))
    gap_ranked = si.rank_targets(no_forward, si.assess(no_forward, None), gap_found, [cand("keeper", 1, 30.0), cand("striker", 4, 5.0)], None)
    check(gap_ranked[0]["player_id"] == "striker" and gap_ranked[0]["reasons"][0] == si.FILLS_GAP and gap_ranked[0]["gain"] == 15.0,
          "the gap comes before any upgrade, gain is all its points")
    check("weak_mid" not in order and "hurt_striker" not in order and "f0" not in order, "no gain, unavailable or own player: not ranked")
    blind = next(r for r in ranked if r["player_id"] == "blind")
    check(blind["gain"] is None and {si.UNKNOWN_FORM, si.UNKNOWN_PRICE} <= set(blind["reasons"]) and order.index("blind") > order.index("striker"),
          "unknown form and price: named and ranked last of its group, never zero")
    dear = next(r for r in ranked if r["player_id"] == "dear")
    check({si.UPGRADES_STARTER, si.WISH_PLAYER, si.OVER_BUDGET} <= set(dear["reasons"]) and dear["gain"] == 21.0, f"upgrade over budget named ({dear['reasons']}, {dear['gain']})")
    check(si.analyse(base, None)["targets"] == [], "no candidates: no targets")
    ### G review W17.04: a candidate without any fixture has unknown form, not 0 points
    no_fixture = si.Candidate("nofix", 4, "Y", True, 0.9, 5, 4_000_000, True, False, None, ())
    row = next(r for r in si.rank_targets(no_forward, si.assess(no_forward, None), gap_found, [no_fixture, cand("striker", 4, 5.0)], None)
               if r["player_id"] == "nofix")
    check(row["gain"] is None and row["points"] is None and si.UNKNOWN_FORM in row["reasons"], f"empty fixture series is unknown form ({row})")
    planned = si.analyse(no_forward, 5_000_000, [cand("striker", 4, 5.0)])
    step = planned["development_plan"]["steps"][0]
    check(step["code"] == si.POSITION_GAP and step["target_ids"] == ["striker"] and step["estimated_gain"] == 15.0,
          "development plan ranks and links the best gap target")
    unknown_plan = si.development_plan([{"code": si.POSITION_GAP, "position": 4, "text": "Lücke"}],
                                       [{"player_id": "unknown", "position": 4, "reasons": [si.FILLS_GAP], "gain": None, "price": None}], None)
    unknown_step = unknown_plan["steps"][0]
    check(unknown_step["estimated_gain"] is None and unknown_step["estimated_cost"] is None and unknown_plan["budget"] is None,
          "development plan keeps unknown form, price and budget unknown")
    chain_target = cand("chain_star", 4, 12.0, price=10_000_000, team="X")
    chains = si.transfer_chains(base, [chain_target], [
        {"player_id": "chain_star", "tier": 3, "reasons": [si.UPGRADES_STARTER]}
    ], 5_000_000, len(base), 3)
    scenario = chains["scenarios"][0]
    check(scenario["buy_ids"] == ["chain_star"] and scenario["sell_ids"] and scenario["feasible"]
          and scenario["net_cost"] <= 5_000_000, "transfer chain sells a reserve to fund an upgrade")
    locked_chains = si.transfer_chains(base, [chain_target], [
        {"player_id": "chain_star", "tier": 3, "reasons": [si.UPGRADES_STARTER]}
    ], 5_000_000, len(base), 3, {"gk2"})
    check(all("gk2" not in chain["sell_ids"] for chain in locked_chains["scenarios"]), "protected players are never suggested for sale")
    unknown_chains = si.transfer_chains(base, [cand("blind_chain", 4, 12.0, price=None, series=False)], [
        {"player_id": "blind_chain", "tier": 3, "reasons": [si.UPGRADES_STARTER]}
    ], None, len(base), 3)
    check(not unknown_chains["scenarios"] and {si.UNKNOWN_PRICE, si.UNKNOWN_FORM} <= set(unknown_chains["excluded_targets"][0]["reasons"]),
          "unknown price or form is excluded instead of treated as zero")
    unknown_team = si.transfer_chains([member("teamless", 1, 1.0, team=None)], [chain_target], [
        {"player_id": "chain_star", "tier": 3, "reasons": [si.UPGRADES_STARTER]}
    ], 5_000_000, 18, 3)
    check(not unknown_team["scenarios"] and unknown_team["blocked"] == [si.UNKNOWN_TEAM],
          "unknown squad club blocks unsafe club-limit simulations")

    ### No squad at all
    empty = si.analyse([], None)
    check(empty["assessment"]["certainty"] == "unbekannt" and empty["forecast"][0]["points"] is None, "no squad: unknown, not zero")
    empty_steps = empty["development_plan"]["steps"]
    check(len(empty_steps) == 4 and all(step["code"] == si.POSITION_GAP and not step["target_ids"]
                                        and step["estimated_gain"] is None and step["estimated_cost"] is None
                                        for step in empty_steps), "empty squad shows gaps without invented targets or values")

    print(f"\n{'All' if not FAILED else len(FAILED)} W17 squad checks {'passed' if not FAILED else 'failed'}.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
