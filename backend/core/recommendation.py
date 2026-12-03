"""W16.04: the one decision object every manager function hands to the UI (docs/intelligence/CONTRACTS.md).

A Recommendation is a proposal, never an action: nothing here bids, sells or switches anything. It
carries its scope (user, league, season), the time of the data it rests on, how long it holds, the
strategy and DNA versions it was made with, a stable reason code, the evidence, the expected effect,
the uncertainty, alternatives and what blocks it. Unknown stays None, never 0 (S-rules).

Pure: the caller reads every input for exactly one user and league.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

CONTRACT_VERSION = 1

### Evidence levels: how the basis of a recommendation is known (ordered, strongest first)
CONFIRMED = "confirmed" # Read from Kickbase as it is (balance, deadline, own bids)
COMPUTED = "computed" # A deterministic calculation on fresh data
ESTIMATED = "estimated" # A forecast or a model
UNKNOWN = "unknown" # The basis is missing or stale
EVIDENCE_LEVELS = (CONFIRMED, COMPUTED, ESTIMATED, UNKNOWN)

### Kinds of action (W21.02 adds more; never rename)
KINDS = ("buy", "sell", "hold", "wait", "repay", "lineup", "check_data", "review_settings", "review_bids")

### Reason codes of recommendations: stable, machine-readable, UPPER CASE; never rename, only add.
### The trader's own codes (core.reasons, core.risk) may appear in `blocked_by`
BALANCE_NEGATIVE = "BALANCE_NEGATIVE"
BALANCE_UNKNOWN = "BALANCE_UNKNOWN"
BIDS_OVER_BALANCE = "BIDS_OVER_BALANCE"
UNSETTLED_ACTIONS = "UNSETTLED_ACTIONS"
DATA_BLOCKING = "DATA_BLOCKING"
DATA_STALE = "DATA_STALE"
DNA_MISSING = "DNA_MISSING"
DNA_CONFLICT = "DNA_CONFLICT"
### Codes the client maps its own sources to (W15.18 sources still computed in the browser)
LINEUP_GAPS = "LINEUP_GAPS"
BETTER_ELEVEN = "BETTER_ELEVEN"
LINEUP_CHECK = "LINEUP_CHECK"
DEADLINE_SOON = "DEADLINE_SOON"
SALES_NEEDED = "SALES_NEEDED"
TRADER_PAUSED = "TRADER_PAUSED"
TRADER_BLOCKED = "TRADER_BLOCKED"
SYNC_FAILED = "SYNC_FAILED"
BID_ENDING = "BID_ENDING"

PRIORITIES = (1, 2, 3) # 1 urgent, 2 important, 3 note


### Machine-readable reason codes (CONTRACTS.md)
CODE = re.compile(r"[A-Z][A-Z0-9_]*")


@dataclass(frozen=True)
class Scope:
    user_id: str
    league_id: str
    season: str | None


@dataclass
class Recommendation:
    id: str # Deduplication key: the same problem has the same id, whatever source found it
    scope: Scope
    kind: str
    reason_code: str
    priority: int
    title: str
    reason: str
    as_of: datetime | None # The time of the data it rests on; None: unknown
    valid_until: datetime | None = None
    evidence: str = COMPUTED
    expected_effect: dict | None = None # {"money": int €, "points": float}; None: not quantified
    uncertainty: str | None = None # In words; None when nothing beyond the evidence level is known
    alternatives: list[dict] = field(default_factory=list) # [{"title", "reason", "target"}]
    blocked_by: list[str] = field(default_factory=list) # Reason codes
    depends_on: list[str] = field(default_factory=list) # Data quality areas (core.data_quality)
    config_version: int | None = None # Active strategy version
    dna_version: int | None = None # Active Manager DNA version (0: not saved)
    target: dict | None = None # Deep link {"route": "/automatik", "params": {...}, "label": "Trader"}

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown kind {self.kind}")
        if self.priority not in PRIORITIES:
            raise ValueError(f"unknown priority {self.priority}")
        if self.evidence not in EVIDENCE_LEVELS:
            raise ValueError(f"unknown evidence {self.evidence}")
        if not all(CODE.fullmatch(code) for code in (self.reason_code, *self.blocked_by)):
            raise ValueError("reason codes are UPPER_CASE with digits and underscores")

    def out(self) -> dict:
        data = asdict(self)
        data["contract_version"] = CONTRACT_VERSION
        for key in ("as_of", "valid_until"):
            data[key] = data[key].isoformat() if data[key] else None
        return data


def apply_quality(rec: Recommendation, quality: dict) -> Recommendation:
    """W15.10 on a recommendation: a stale or missing area it depends on lowers the evidence to unknown
    and, for a safety-relevant area, blocks it (S18). The oldest area's time becomes `as_of`."""
    areas = {a["key"]: a for a in quality.get("areas", [])}
    for key in rec.depends_on:
        area = areas.get(key)
        if area is None or area["status"] != "fresh":
            rec.evidence = UNKNOWN
            if (area is None or area["safety"]) and DATA_BLOCKING not in rec.blocked_by:
                rec.blocked_by.append(DATA_BLOCKING)
            elif DATA_STALE not in rec.blocked_by:
                rec.blocked_by.append(DATA_STALE)
        if area and area["at"]:
            at = datetime.fromisoformat(area["at"])
            rec.as_of = at if rec.as_of is None or at < rec.as_of else rec.as_of
        elif area is not None:
            rec.as_of = None
    return rec


def dedupe(items: list[Recommendation]) -> list[Recommendation]:
    """One entry per id: the most urgent wins, the other reasons are kept; most urgent first"""
    merged: dict[str, Recommendation] = {}
    for item in items:
        known = merged.get(item.id)
        if known is None:
            merged[item.id] = item
            continue
        first, second = (item, known) if item.priority < known.priority else (known, item)
        if second.reason not in first.reason:
            first.reason = f"{first.reason} {second.reason}"
        first.blocked_by = list(dict.fromkeys(first.blocked_by + second.blocked_by))
        merged[item.id] = first
    return sorted(merged.values(), key=lambda r: (r.priority, r.title))


def league_recommendations(*, now: datetime, scope: Scope, quality: dict, cockpit_row: dict, config_version: int | None,
                           dna_version: int, dna_stored: bool, dna_conflicts: list[dict]) -> list[Recommendation]:
    """The recommendations the server can make for one league from data it already has: data quality,
    balance and bids (the cockpit row of W15.22) and the Manager DNA. Nothing new is computed."""
    common = dict(scope=scope, config_version=config_version, dna_version=dna_version)
    out: list[Recommendation] = []
    stale = [a for a in quality.get("areas", []) if a["status"] != "fresh"]
    blocking = [a for a in stale if a["safety"]]
    if blocking:
        out.append(Recommendation(
            id="data", kind="check_data", reason_code=DATA_BLOCKING, priority=1, title="Daten veraltet",
            reason=f"{', '.join(a['label'] for a in blocking)} nicht aktuell: der Trader bietet nicht auf Gewinn.",
            as_of=None, evidence=UNKNOWN, target={"route": "/status", "params": {}, "label": "Status"}, **common))
    elif stale:
        out.append(Recommendation(
            id="data", kind="check_data", reason_code=DATA_STALE, priority=3, title="Einige Daten nicht aktuell",
            reason=f"{', '.join(a['label'] for a in stale)}: Anzeigen können veraltet sein.",
            as_of=None, evidence=UNKNOWN, target={"route": "/status", "params": {}, "label": "Status"}, **common))
    budget = cockpit_row.get("budget")
    if not cockpit_row.get("inactive"):
        if budget is None:
            out.append(apply_quality(Recommendation(
                id="balance", kind="check_data", reason_code=BALANCE_UNKNOWN, priority=2, title="Kontostand unbekannt",
                reason="Der Kontostand wurde noch nicht gelesen; Prüfungen, die ihn brauchen, sind nicht möglich.",
                as_of=None, evidence=UNKNOWN, depends_on=["budget"], target={"route": "/status", "params": {}, "label": "Status"}, **common), quality))
        elif budget < 0:
            out.append(apply_quality(Recommendation(
                id="balance", kind="sell", reason_code=BALANCE_NEGATIVE, priority=1, title="Kontostand ins Plus bringen",
                reason="Mit negativem Kontostand gibt es am Spieltag keine Punkte.", as_of=None, evidence=CONFIRMED,
                expected_effect={"money": -budget, "points": None}, depends_on=["budget"],
                target={"route": "/spieltag", "params": {}, "label": "Mein Team"}, **common), quality))
        elif cockpit_row.get("own_bids") and budget - cockpit_row.get("own_bid_sum", 0) < 0:
            out.append(apply_quality(Recommendation(
                id="balance", kind="review_bids", reason_code=BIDS_OVER_BALANCE, priority=2, title="Gebote übersteigen den Kontostand",
                reason="Gewinnen alle offenen Gebote, wird der Kontostand negativ.", as_of=None, evidence=CONFIRMED,
                expected_effect={"money": budget - cockpit_row["own_bid_sum"], "points": None},
                uncertainty="Ob ein Gebot gewinnt, ist offen.", depends_on=["budget", "market"],
                alternatives=[{"title": "Gebote prüfen", "reason": "Einzelne Gebote zurückziehen", "target": {"route": "/markt", "params": {}, "label": "Markt"}},
                              {"title": "Verkaufen", "reason": "Platz im Kontostand schaffen", "target": {"route": "/spieltag", "params": {}, "label": "Mein Team"}}],
                target={"route": "/markt", "params": {}, "label": "Markt"}, **common), quality))
        unsettled = cockpit_row.get("unsettled") or 0
        if unsettled:
            out.append(Recommendation(
                id="unsettled", kind="wait", reason_code=UNSETTLED_ACTIONS, priority=2, title="Trader wartet auf Abgleich",
                reason=f"{unsettled} unbestätigte Aktion{'en' if unsettled > 1 else ''}: neuer Handel erst nach dem Abgleich.",
                as_of=now, evidence=CONFIRMED, target={"route": "/automatik", "params": {}, "label": "Trader"}, **common))
        if not dna_stored:
            out.append(Recommendation(
                id="dna", kind="review_settings", reason_code=DNA_MISSING, priority=3, title="Manager-DNA festlegen",
                reason="Mit deinen Zielen und Vorlieben werden Empfehlungen persönlicher. Es ändert sich nichts am Handel.",
                as_of=None, evidence=UNKNOWN, valid_until=None, target={"route": "/automatik", "params": {"bereich": "strategie"}, "label": "Manager-DNA"}, **common))
        elif dna_conflicts:
            out.append(Recommendation(
                id="dna", kind="review_settings", reason_code=DNA_CONFLICT, priority=3, title="Manager-DNA widersprüchlich",
                reason=" ".join(c["text"] for c in dna_conflicts), as_of=None, evidence=COMPUTED,
                target={"route": "/automatik", "params": {"bereich": "strategie"}, "label": "Manager-DNA"}, **common))
    ### Recommendations from synced data hold until the next sync is due
    for rec in out:
        if rec.valid_until is None and rec.as_of is not None:
            rec.valid_until = rec.as_of + timedelta(hours=12)
    return dedupe(out)
