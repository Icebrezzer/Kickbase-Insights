"""Declarative strategy rules (E08.01), stored in the strategy configuration under "rules".

A rule: when every condition holds, its actions apply for this round.

    {"id": "near-deadline", "when": [{"metric": "hours_to_deadline", "op": "<=", "value": 48}],
     "then": [{"set": "finance.max_utilization_pct", "value": 50}]}

Conditions only use the metrics listed in METRICS, actions only set an editable setting of the schema
within its bounds (not the ones in PROTECTED) or send a push note. Nothing is evaluated as code (S13);
an unknown metric, operator or target refuses the whole configuration. A metric that is unknown in a
round (no deadline, no forecast data) makes its condition false. Later rules win over earlier ones on the
same setting. The safety rules are no settings and cannot be reached (S1-S18).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from core import strategy_config as sc
from core import trader as t

### Metric -> explanation. Values come from the round (sync.trader); None when unknown
METRICS: dict[str, str] = {
    "hours_to_deadline": "Stunden bis zur Deadline des nächsten Spieltags",
    "balance": "Kontostand in €",
    "team_value": "Teamwert in €",
    "matchday": "Nummer des nächsten Spieltags",
    "season_progress": "Saisonfortschritt 0–1 (Spieltag / 34)",
    "phase": "Phase vor dem Spieltag: normal, prepare, repay, final",
    "forecast_hit_rate": "Trefferquote der Marktwertprognose 0–1 (E10.00)",
    "hours_since_last_bid": "Stunden seit dem letzten echten Gebot des Traders",
    "unfit_players": "Anzahl nicht fitter Spieler im Kader",
}
OPS = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    "==": lambda a, b: a == b,
}
### Settings a rule may not touch: facts about Kickbase, the emergency rule, the bookkeeping of learning
PROTECTED = {"finance.sell_ratio_pct", "matchday.rescue_override", "learning.shadow_enabled", "learning.snapshot_days", "learning.snapshot_limit"}
MAX_RULES = 20
ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


def targets() -> list[str]:
    """The settings rules may set: every editable one of the schema except PROTECTED."""
    return [s.path for s in sc.SETTINGS if not s.fixed and s.path not in PROTECTED]


def validate(raw: object) -> tuple[list[dict] | None, list[dict]]:
    """Strict: the list of rules, or None and every error with its path."""
    if not isinstance(raw, list):
        return None, [{"path": "rules", "message": "muss eine Liste sein"}]
    if len(raw) > MAX_RULES:
        return None, [{"path": "rules", "message": f"höchstens {MAX_RULES} Regeln"}]
    errors: list[dict] = []
    seen: set[str] = set()
    allowed = set(targets())
    for i, rule in enumerate(raw):
        where = f"rules[{i}]"
        if not isinstance(rule, dict) or set(rule) - {"id", "when", "then", "enabled"}:
            errors.append({"path": where, "message": "nur id, when, then und enabled erlaubt"})
            continue
        rid = rule.get("id")
        if not isinstance(rid, str) or not ID.match(rid) or rid in seen:
            errors.append({"path": f"{where}.id", "message": "eindeutig, a–z, 0–9, - und _, höchstens 40 Zeichen"})
        seen.add(str(rid))
        if "enabled" in rule and not isinstance(rule["enabled"], bool):
            errors.append({"path": f"{where}.enabled", "message": "muss true oder false sein"})
        when, then = rule.get("when"), rule.get("then")
        if not isinstance(when, list) or not when:
            errors.append({"path": f"{where}.when", "message": "mindestens eine Bedingung"})
            when = []
        if not isinstance(then, list) or not then:
            errors.append({"path": f"{where}.then", "message": "mindestens eine Aktion"})
            then = []
        for j, cond in enumerate(when):
            at = f"{where}.when[{j}]"
            if not isinstance(cond, dict) or set(cond) != {"metric", "op", "value"}:
                errors.append({"path": at, "message": "braucht genau metric, op und value"})
            elif cond["metric"] not in METRICS:
                errors.append({"path": f"{at}.metric", "message": f"unbekannte Kennzahl, erlaubt: {', '.join(METRICS)}"})
            elif cond["op"] not in OPS:
                errors.append({"path": f"{at}.op", "message": f"erlaubt: {' '.join(OPS)}"})
            elif cond["metric"] == "phase":
                if cond["op"] != "==" or cond["value"] not in ("normal", "prepare", "repay", "final"):
                    errors.append({"path": at, "message": "phase nur mit == und normal, prepare, repay oder final"})
            elif isinstance(cond["value"], bool) or not isinstance(cond["value"], (int, float)):
                errors.append({"path": f"{at}.value", "message": "muss eine Zahl sein"})
        for j, action in enumerate(then):
            at = f"{where}.then[{j}]"
            if isinstance(action, dict) and set(action) == {"notify"}:
                if not isinstance(action["notify"], str) or not 0 < len(action["notify"]) <= 120:
                    errors.append({"path": f"{at}.notify", "message": "Text mit 1–120 Zeichen"})
            elif isinstance(action, dict) and set(action) == {"set", "value"}:
                if action["set"] not in allowed:
                    errors.append({"path": f"{at}.set", "message": "keine Einstellung, die eine Regel ändern darf"})
                else:
                    _, error = sc._check(sc.BY_PATH[action["set"]], action["value"])
                    if error:
                        errors.append({"path": f"{at}.value", "message": error})
            else:
                errors.append({"path": at, "message": "Aktion ist {set, value} oder {notify}"})
    return (None, errors) if errors else (list(raw), [])


@dataclass(frozen=True)
class Outcome:
    options: t.Options
    applied: list[dict] # Rules that held: id, the settings they set, their notes
    notes: list[tuple[str, str]] # (rule id, text) of notify actions


def holds(cond: dict, metrics: dict) -> bool:
    value = metrics.get(cond["metric"])
    if value is None:
        return False
    try:
        return bool(OPS[cond["op"]](value, cond["value"]))
    except TypeError:
        return False


def apply(rules: list[dict], metrics: dict, options: t.Options) -> Outcome:
    """The options of this round after every enabled rule whose conditions all hold. Rules were checked by
    validate when stored; a setting is taken through Options.load, so bounds hold in any case."""
    data = sc.from_options(options)
    applied, notes = [], []
    for rule in rules:
        if rule.get("enabled", True) is False or not all(holds(c, metrics) for c in rule["when"]):
            continue
        sets = {}
        for action in rule["then"]:
            if "notify" in action:
                notes.append((rule["id"], action["notify"]))
            elif action.get("set") in PROTECTED or action.get("set") not in sc.BY_PATH:
                continue
            else:
                section, key = action["set"].split(".", 1)
                data.setdefault(section, {})[key] = action["value"]
                sets[action["set"]] = action["value"]
        applied.append({"id": rule["id"], "set": sets})
    return Outcome(sc.to_options(data), applied, notes)


### Starting points (E08.02 season, E08.03 team value, E04.07 credit near the deadline): copied into the
### configuration by the user, never applied on their own. The season weights of the handover (60/30/10
### at the start to 5/90/5 at the end) become the share of capital for profit trading and the demands on
### lineup upgrades
TEMPLATES: dict[str, dict] = {
    "season_start": {"id": "season-start", "when": [{"metric": "season_progress", "op": "<=", "value": 0.15}],
                     "then": [{"set": "profit.max_total_share_pct", "value": 70}, {"set": "sport.min_points_gain", "value": 4}]},
    "season_middle": {"id": "season-middle", "when": [{"metric": "season_progress", "op": ">", "value": 0.33}, {"metric": "season_progress", "op": "<=", "value": 0.66}],
                      "then": [{"set": "profit.max_total_share_pct", "value": 40}]},
    "season_end": {"id": "season-end", "when": [{"metric": "season_progress", "op": ">", "value": 0.85}],
                   "then": [{"set": "profit.max_total_share_pct", "value": 10}, {"set": "sport.min_points_gain", "value": 1}]},
    "low_team_value": {"id": "low-team-value", "when": [{"metric": "team_value", "op": "<", "value": 100_000_000}],
                       "then": [{"set": "profit.max_total_share_pct", "value": 70}]},
    "credit_near_deadline": {"id": "credit-near-deadline", "when": [{"metric": "hours_to_deadline", "op": "<=", "value": 48}],
                             "then": [{"set": "finance.max_utilization_pct", "value": 50}]},
    "minus_near_deadline": {"id": "minus-near-deadline", "when": [{"metric": "balance", "op": "<", "value": 0}, {"metric": "hours_to_deadline", "op": "<=", "value": 72}],
                            "then": [{"set": "finance.max_utilization_pct", "value": 0}]},
    "no_bids_48h": {"id": "no-bids-48h", "when": [{"metric": "hours_since_last_bid", "op": ">=", "value": 48}],
                    "then": [{"notify": "Seit 48 Stunden kein Gebot – Diagnose auf der Automatik-Seite ansehen"}]},
    "forecast_weak": {"id": "forecast-weak", "when": [{"metric": "forecast_hit_rate", "op": "<", "value": 0.6}],
                      "then": [{"set": "profit.min_roi_pct", "value": 5.0}]},
    "injuries": {"id": "injuries", "when": [{"metric": "unfit_players", "op": ">=", "value": 2}],
                 "then": [{"set": "bench.max_price", "value": 5_000_000}]},
}
