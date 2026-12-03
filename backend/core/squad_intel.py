"""W17.01-W17.03: the own squad of one manager in one league, assessed, its weak spots, and its expected
points over the next 1, 3 and 5 matchdays. Pure and analytic: nothing here bids, sells or sets a lineup.

Builds on the coach (best eleven, expected points) and W15.21 (position coverage); nothing of them is
computed twice. Unknown stays unknown: a starter without play probability is counted as unknown, never
as sure, and a horizon without enough fixtures says so instead of filling the gap.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from core import coach, combinations, squad_plan

HORIZONS = (1, 3, 5)
### A starter below this play probability counts as unsure (W15.20 uses the same scale)
UNSURE_PLAY = 0.6
### Fewer of the club's last five matches played than this: the form rests on too little
FEW_SAMPLES = 3
### Share of the eleven's expected points from one club, of the squad value in one player
CLUB_SHARE = 0.35
PLAYER_VALUE_SHARE = 0.25
### A position whose starters average this many points below the eleven's mean is weak
WEAK_GAP = 1.5

POSITION_LABEL = {1: "Tor", 2: "Abwehr", 3: "Mittelfeld", 4: "Sturm"}

### Stable codes of the weak spots (never rename, only add)
POSITION_GAP = "POSITION_GAP"
NO_RESERVE = "NO_RESERVE"
WEAK_POSITION = "WEAK_POSITION"
UNSURE_STARTERS = "UNSURE_STARTERS"
CLUB_DEPENDENCY = "CLUB_DEPENDENCY"
VALUE_CONCENTRATION = "VALUE_CONCENTRATION"
THIN_DATA = "THIN_DATA"

### W17.04: stable reason codes of a transfer target (never rename, only add)
FILLS_GAP = "FILLS_GAP"
ADDS_RESERVE = "ADDS_RESERVE"
UPGRADES_WEAK_POSITION = "UPGRADES_WEAK_POSITION"
UPGRADES_STARTER = "UPGRADES_STARTER"
WISH_PLAYER = "WISH_PLAYER"
OVER_BUDGET = "OVER_BUDGET"
UNKNOWN_PRICE = "UNKNOWN_PRICE"
UNKNOWN_FORM = "UNKNOWN_FORM"
ADDS_CLUB_DEPENDENCY = "ADDS_CLUB_DEPENDENCY"
### Gain over this many fixtures ranks the targets: one matchday is noise, five rests on today's form too long
RANK_HORIZON = 3
UNKNOWN_TEAM = "UNKNOWN_TEAM"


@dataclass(frozen=True)
class Member:
    player_id: str
    position: int
    team_id: str | None
    available: bool
    expected: float # Next matchday, coach model (0 when he will not play)
    play_probability: float | None
    samples: int # Of the club's last five matches, how many he played
    market_value: int
    ### Expected points of each of the club's next fixtures, nearest first (status and form as today)
    series: tuple[float, ...] = field(default_factory=tuple)


def _eleven(members: list[Member]) -> coach.Eleven:
    return coach.best_eleven([coach.LineupCandidate(m.player_id, m.position, m.expected, m.market_value) for m in members if m.available])


def assess(members: list[Member], budget: int | None) -> dict:
    """W17.01: sporting quality, how sure the starters play, position coverage, points per million and how
    certain the picture is."""
    eleven = _eleven(members)
    by_id = {m.player_id: m for m in members}
    starters = [by_id[pid] for pid in eleven.player_ids]
    coverage = squad_plan.plan([squad_plan.Member(m.player_id, m.position, m.expected, m.available, m.market_value) for m in members],
                               [], budget)["positions"]
    probabilities = [m.play_probability for m in starters if m.play_probability is not None]
    eleven_value = sum(m.market_value for m in starters)
    squad_value = sum(m.market_value for m in members)
    thin = [m.player_id for m in starters if m.samples < FEW_SAMPLES]
    unknown_play = sum(1 for m in starters if m.play_probability is None)
    if not starters:
        certainty = "unbekannt"
    elif len(thin) >= 3 or unknown_play >= 3:
        certainty = "niedrig"
    elif thin or unknown_play:
        certainty = "mittel"
    else:
        certainty = "hoch"
    return {
        "formation": eleven.formation,
        "eleven": list(eleven.player_ids),
        "empty_slots": eleven.empty_slots,
        "points": round(eleven.expected, 1),
        "reliability": {
            "mean_play_probability": round(sum(probabilities) / len(probabilities), 2) if probabilities else None,
            "unsure": [m.player_id for m in starters if m.play_probability is not None and m.play_probability < UNSURE_PLAY],
            "unknown": unknown_play,
        },
        "coverage": coverage,
        "value": {
            "squad": squad_value,
            "eleven": eleven_value,
            "bench_share": round(1 - eleven_value / squad_value, 2) if squad_value else None,
            "points_per_million": round(eleven.expected / (eleven_value / 1_000_000), 2) if eleven_value else None,
        },
        "certainty": certainty,
        "thin_data": thin,
    }


def weaknesses(members: list[Member], assessment: dict) -> list[dict]:
    """W17.02: weakest positions, missing substitutes, dependence on one club and concentrated value, most
    severe first. Each with a stable code and the players it concerns."""
    by_id = {m.player_id: m for m in members}
    starters = [by_id[pid] for pid in assessment["eleven"]]
    found: list[dict] = []
    for row in assessment["coverage"]:
        label = POSITION_LABEL[row["position"]]
        if row["state"] == squad_plan.GAP:
            found.append({"code": POSITION_GAP, "severity": 1, "position": row["position"],
                          "text": f"{label}: nur {row['available']} einsatzfähige Spieler, die Elf ist nicht vollständig besetzbar."})
        elif row["state"] == squad_plan.THIN:
            found.append({"code": NO_RESERVE, "severity": 2, "position": row["position"],
                          "text": f"{label}: kein Ersatz, ein Ausfall reißt eine Lücke."})
    if starters:
        mean = sum(m.expected for m in starters) / len(starters)
        rows: dict[int, list[Member]] = defaultdict(list)
        for m in starters:
            rows[m.position].append(m)
        for position, row in sorted(rows.items(), key=lambda item: sum(m.expected for m in item[1]) / len(item[1])):
            average = sum(m.expected for m in row) / len(row)
            if mean - average >= WEAK_GAP:
                found.append({"code": WEAK_POSITION, "severity": 2, "position": position, "players": [m.player_id for m in row],
                              "text": f"{POSITION_LABEL[position]}: im Schnitt {average:.1f} statt {mean:.1f} erwartete Punkte."})
    unsure = assessment["reliability"]["unsure"]
    unknown = [m.player_id for m in starters if m.play_probability is None]
    if unsure or unknown:
        found.append({"code": UNSURE_STARTERS, "severity": 2, "players": unsure + unknown,
                      "text": f"{len(unsure)} Stammspieler mit unsicherem Einsatz, {len(unknown)} ohne Einsatzdaten."})
    total = sum(m.expected for m in starters)
    clubs: dict[str, list[Member]] = defaultdict(list)
    for m in starters:
        if m.team_id is not None:
            clubs[m.team_id].append(m)
    for team_id, row in clubs.items():
        share = sum(m.expected for m in row) / total if total > 0 else 0
        if len(row) >= 3 or share >= CLUB_SHARE:
            found.append({"code": CLUB_DEPENDENCY, "severity": 3, "team_id": team_id, "players": [m.player_id for m in row],
                          "text": f"{len(row)} Stammspieler aus einem Verein, {share:.0%} der erwarteten Punkte: ein schwacher Spieltag des Vereins trifft die ganze Elf."})
    squad_value = assessment["value"]["squad"]
    for m in members:
        if squad_value and m.market_value / squad_value >= PLAYER_VALUE_SHARE:
            found.append({"code": VALUE_CONCENTRATION, "severity": 3, "players": [m.player_id],
                          "text": f"{m.market_value / squad_value:.0%} des Kaderwerts in einem Spieler: sein Marktwert bestimmt dein Vermögen."})
    if assessment["thin_data"]:
        found.append({"code": THIN_DATA, "severity": 3, "players": assessment["thin_data"],
                      "text": f"{len(assessment['thin_data'])} Stammspieler mit weniger als {FEW_SAMPLES} Einsätzen in den letzten fünf Spielen: die Prognose ist unsicher."})
    return sorted(found, key=lambda w: w["severity"])


def forecast(members: list[Member], assessment: dict) -> list[dict]:
    """W17.03: expected points of today's best eleven over the next 1, 3 and 5 matchdays of each club.
    Status and form stay as today; Kickbase odds only exist for the next matchday. A starter whose club
    has fewer fixtures in the schedule makes the horizon incomplete, the missing matches are not filled."""
    by_id = {m.player_id: m for m in members}
    starters = [by_id[pid] for pid in assessment["eleven"]]
    result = []
    for horizon in HORIZONS:
        points = 0.0
        missing = 0
        for m in starters:
            values = m.series[:horizon]
            points += sum(values)
            missing += horizon - len(values)
        result.append({
            "matchdays": horizon, "points": round(points, 1) if starters else None,
            "per_matchday": round(points / horizon, 1) if starters else None,
            "missing_matches": missing, "complete": bool(starters) and missing == 0,
        })
    return result


@dataclass(frozen=True)
class Candidate:
    """A player on the market or on the watchlist, not in the own squad"""
    player_id: str
    position: int
    team_id: str | None
    available: bool
    play_probability: float | None
    samples: int
    price: int | None # Listing price, or market value when not listed; None: unknown
    listed: bool
    wish: bool
    priority: int | None # W15.21 priority when on the watchlist
    series: tuple[float, ...] | None # None: no form known


def rank_targets(members: list[Member], assessment: dict, found: list[dict], candidates: list[Candidate], budget: int | None) -> list[dict]:
    """W17.04: transfer targets in the order they help the own squad. First what closes a gap, then a
    missing substitute, then a weak row, then any other upgrade of a starter; within that by the points
    gained over the weakest starter of the row in the next RANK_HORIZON fixtures. Every target carries its
    reason codes; unknown form or price ranks last in its group and is named, never taken as zero."""
    by_id = {m.player_id: m for m in members}
    starters = [by_id[pid] for pid in assessment["eleven"]]
    weakest: dict[int, float] = {}
    for m in starters:
        total = sum(m.series[:RANK_HORIZON])
        weakest[m.position] = min(weakest.get(m.position, total), total)
    gaps = {w["position"] for w in found if w["code"] == POSITION_GAP}
    thin = {w["position"] for w in found if w["code"] == NO_RESERVE}
    weak = {w["position"] for w in found if w["code"] == WEAK_POSITION}
    club_count: dict[str, int] = defaultdict(int)
    for m in starters:
        if m.team_id is not None:
            club_count[m.team_id] += 1
    rows = []
    for c in candidates:
        if c.player_id in by_id or not c.available:
            continue
        ### No fixture known (None or an empty series) is unknown form, never 0 points (G review W17.04)
        points = round(sum(c.series[:RANK_HORIZON]), 1) if c.series else None
        gain = None if points is None else round(points - weakest[c.position], 1) if c.position in weakest else points
        reasons = []
        if c.position in gaps:
            tier, reasons = 0, [FILLS_GAP]
        elif c.position in thin:
            tier, reasons = 1, [ADDS_RESERVE]
        elif c.position in weak and gain is not None and gain > 0:
            tier, reasons = 2, [UPGRADES_WEAK_POSITION]
        elif gain is not None and gain > 0:
            tier, reasons = 3, [UPGRADES_STARTER]
        else:
            continue # Helps neither a weak spot nor the eleven
        if c.wish:
            reasons.append(WISH_PLAYER)
        if not c.series:
            reasons.append(UNKNOWN_FORM)
        if c.price is None:
            reasons.append(UNKNOWN_PRICE)
        elif budget is not None and c.price > budget:
            reasons.append(OVER_BUDGET)
        if c.team_id is not None and club_count[c.team_id] >= 2:
            reasons.append(ADDS_CLUB_DEPENDENCY)
        if c.samples < FEW_SAMPLES and c.series:
            reasons.append(THIN_DATA)
        rows.append({
            "player_id": c.player_id, "position": c.position, "team_id": c.team_id, "tier": tier, "reasons": reasons,
            "points": points, "gain": gain, "price": c.price, "listed": c.listed, "priority": c.priority,
            "play_probability": c.play_probability,
            "gain_per_million": round(gain / (c.price / 1_000_000), 2) if gain is not None and c.price else None,
        })
    return sorted(rows, key=lambda r: (r["tier"], r["gain"] is None, -(r["gain"] or 0), r["priority"] or 9, r["player_id"]))


def development_plan(found: list[dict], targets: list[dict], budget: int | None) -> dict:
    """W17.05: rank squad needs and attach the best matching known target, without inventing costs or gains."""
    target_reason = {POSITION_GAP: FILLS_GAP, NO_RESERVE: ADDS_RESERVE, WEAK_POSITION: UPGRADES_WEAK_POSITION}
    used: set[str] = set()
    steps = []
    for rank, issue in enumerate(found, start=1):
        reason = target_reason.get(issue["code"])
        target = next((row for row in targets if row["player_id"] not in used and reason in row["reasons"]
                       and (issue.get("position") is None or row["position"] == issue["position"])), None) if reason else None
        if target:
            used.add(target["player_id"])
        steps.append({
            "rank": rank, "code": issue["code"], "position": issue.get("position"), "reason": issue["text"],
            "target_ids": [target["player_id"]] if target else [],
            "estimated_gain": target["gain"] if target else None,
            "estimated_cost": target["price"] if target else None,
        })
    return {
        "horizon": RANK_HORIZON, "budget": budget, "steps": steps,
        "assumptions": ["Schwere der Schwachstelle bestimmt die Reihenfolge.",
                        "Punktezuwachs bezieht sich auf den Ranghorizont und den schwächsten Stammspieler der Position.",
                        "Kosten gelten je Schritt, nicht kumuliert; unbekannte Werte bleiben null."],
    }


def transfer_chains(members: list[Member], candidates: list[Candidate], targets: list[dict], budget: int | None,
                    max_squad: int, max_per_club: int, locked_ids: set[str] | None = None) -> dict:
    """W17.06: read-only buy/sell what-if chains for the next matchday, using W15.23 safety bounds."""
    ranked_ids = {row["player_id"] for row in targets}
    excluded = []
    offers = []
    for candidate in candidates:
        if candidate.player_id not in ranked_ids:
            continue
        reasons = []
        if candidate.price is None or candidate.price <= 0:
            reasons.append(UNKNOWN_PRICE)
        if not candidate.series:
            reasons.append(UNKNOWN_FORM)
        if candidate.team_id is None:
            reasons.append(UNKNOWN_TEAM)
        if reasons:
            excluded.append({"player_id": candidate.player_id, "reasons": reasons})
        else:
            offers.append(combinations.Offer(candidate.player_id, candidate.position, candidate.series[0],
                                             candidate.price, candidate.team_id))

    blocked = [UNKNOWN_TEAM] if any(member.team_id is None for member in members) else []
    rows = [] if blocked else combinations.search(
        [combinations.Held(member.player_id, member.position, member.expected, member.market_value, member.team_id,
                           member.player_id in (locked_ids or set()) or member.market_value <= 0)
         for member in members], offers, budget, max_squad, max_per_club)
    scenarios = []
    for rank, row in enumerate(rows, start=1):
        budget_status = "unknown" if combinations.BUDGET_UNKNOWN in row["blocked"] else "over_budget" if combinations.BUDGET in row["blocked"] else "within_budget"
        scenarios.append({
            "rank": rank, "buy_ids": row["buys"], "sell_ids": row["sells"], "total_cost": row["cost"],
            "sale_proceeds": row["proceeds"], "net_cost": row["net"], "expected_gain": row["points_gain"],
            "budget_after": row["budget_after"], "budget_status": budget_status,
            "feasible": row["feasible"], "blocked": row["blocked"],
        })
    return {
        "horizon": 1, "scenarios": scenarios, "excluded_targets": excluded, "blocked": blocked,
        "assumptions": ["Punktezuwachs für den nächsten Spieltag mit derselben Elf-Berechnung wie im Kader-Ranking.",
                        "Verkaufserlös ist der bekannte aktuelle Marktwert (W15.23).",
                        "Maximal zwei Käufe und zwei Verkäufe; geschützte Spieler bleiben ausgeschlossen.",
                        "Nur What-if: Es werden keine Kickbase-Aktionen ausgelöst."],
    }


def analyse(members: list[Member], budget: int | None, candidates: list[Candidate] | None = None) -> dict:
    assessment = assess(members, budget)
    found = weaknesses(members, assessment)
    targets = rank_targets(members, assessment, found, candidates or [], budget)
    return {"assessment": assessment, "weaknesses": found, "forecast": forecast(members, assessment),
            "targets": targets, "development_plan": development_plan(found, targets, budget), "rank_horizon": RANK_HORIZON,
            "assumptions": ["Status und Form wie heute", "Quoten nur für den nächsten Spieltag, danach Tabelle und Heimvorteil",
                            "Startelf von heute über alle Spieltage"]}
