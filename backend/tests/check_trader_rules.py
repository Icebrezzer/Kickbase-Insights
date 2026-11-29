"""Declarative strategy rules (E08.01-E08.03): strict check, no code, protected settings, applying.

    python tests/check_trader_rules.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import rules  # noqa: E402
from core import strategy_config as sc  # noqa: E402
from core import trader as t  # noqa: E402

passed = 0


def ok(condition: bool, label: str) -> None:
    global passed
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    passed += 1


def rule(**overrides) -> dict:
    base = {"id": "near", "when": [{"metric": "hours_to_deadline", "op": "<=", "value": 48}],
            "then": [{"set": "finance.max_utilization_pct", "value": 50}]}
    return base | overrides


def paths(raw) -> set[str]:
    return {e["path"] for e in rules.validate(raw)[1]}


def main() -> None:
    ### Strict check
    ok(rules.validate([rule()]) == ([rule()], []), "a valid rule passes unchanged")
    ok(rules.validate([]) == ([], []), "no rules are fine")
    ok(rules.validate({"id": "x"})[0] is None, "rules must be a list")
    ok(rules.validate([rule(id=f"r{i}") for i in range(rules.MAX_RULES + 1)])[0] is None, "at most MAX_RULES rules")
    ok(paths([rule(), rule()]) == {"rules[1].id"}, "ids are unique")
    ok(paths([rule(id="Bad Id!")]) == {"rules[0].id"}, "ids: lower case, digits, - and _")
    ok(paths([rule(code="import os")]) == {"rules[0]"}, "no extra keys (no code, S13)")
    ok(paths([rule(enabled="yes")]) == {"rules[0].enabled"}, "enabled is a bool")
    ok(paths([rule(when=[])]) == {"rules[0].when"} and paths([rule(then=[])]) == {"rules[0].then"}, "a condition and an action needed")
    ok(paths([rule(when=[{"metric": "__import__", "op": "<=", "value": 1}])]) == {"rules[0].when[0].metric"}, "unknown metric refused")
    ok(paths([rule(when=[{"metric": "balance", "op": "in", "value": 1}])]) == {"rules[0].when[0].op"}, "unknown operator refused")
    ok(paths([rule(when=[{"metric": "balance", "op": "<", "value": "0"}])]) == {"rules[0].when[0].value"}, "values are numbers")
    ok(paths([rule(when=[{"metric": "balance", "op": "<", "value": True}])]) == {"rules[0].when[0].value"}, "a bool is no number")
    ok(paths([rule(when=[{"metric": "balance", "op": "<"}])]) == {"rules[0].when[0]"}, "a condition needs metric, op and value")
    ok(rules.validate([rule(when=[{"metric": "phase", "op": "==", "value": "repay"}])])[0] is not None, "phase with == and a phase name")
    ok(paths([rule(when=[{"metric": "phase", "op": ">=", "value": "repay"}])]) == {"rules[0].when[0]"}, "phase only with ==")
    ok(paths([rule(when=[{"metric": "phase", "op": "==", "value": "panic"}])]) == {"rules[0].when[0]"}, "phase only known phases")
    ok(paths([rule(then=[{"set": "finance.nope", "value": 1}])]) == {"rules[0].then[0].set"}, "unknown setting refused")
    for protected in sorted(rules.PROTECTED):
        ok(protected not in rules.targets(), f"{protected} is no target")
    ok(paths([rule(then=[{"set": "finance.sell_ratio_pct", "value": 100}])]) == {"rules[0].then[0].set"}, "a protected setting refused")
    ok(paths([rule(then=[{"set": "finance.max_utilization_pct", "value": 500}])]) == {"rules[0].then[0].value"}, "values stay in the schema's bounds")
    ok(paths([rule(then=[{"notify": ""}])]) == {"rules[0].then[0].notify"} and paths([rule(then=[{"notify": "x" * 121}])]) == {"rules[0].then[0].notify"},
       "notes have 1-120 characters")
    ok(paths([rule(then=[{"set": "finance.max_utilization_pct"}])]) == {"rules[0].then[0]"}, "an action is {set, value} or {notify}")
    ok(all(s.path in sc.BY_PATH and not sc.BY_PATH[s.path].fixed for s in (sc.BY_PATH[p] for p in rules.targets())), "targets are editable settings")

    ### Conditions: unknown metrics never hold
    ok(rules.holds({"metric": "balance", "op": "<", "value": 0}, {"balance": -1}), "a condition holds")
    ok(not rules.holds({"metric": "balance", "op": "<", "value": 0}, {"balance": 5}), "a condition fails")
    ok(not rules.holds({"metric": "hours_to_deadline", "op": "<=", "value": 48}, {"hours_to_deadline": None}), "unknown metric: false")
    ok(not rules.holds({"metric": "hours_to_deadline", "op": "<=", "value": 48}, {}), "missing metric: false")
    ok(not rules.holds({"metric": "phase", "op": "<", "value": 3}, {"phase": "repay"}), "a type mismatch: false, no error")

    ### Applying
    base = t.Options()
    near = {"hours_to_deadline": 20, "balance": 1_000_000}
    outcome = rules.apply([rule()], near, base)
    ok(outcome.options.credit_utilization == 50 and outcome.applied == [{"id": "near", "set": {"finance.max_utilization_pct": 50}}],
       f"a holding rule sets its setting ({outcome.options.credit_utilization})")
    ok(rules.apply([rule()], {"hours_to_deadline": 100}, base).options == base, "a rule that does not hold changes nothing")
    ok(rules.apply([], near, base).options == base, "no rules: the options unchanged")
    ok(rules.apply([rule(enabled=False)], near, base).options == base, "a disabled rule is skipped")
    later = rule(id="later", then=[{"set": "finance.max_utilization_pct", "value": 20}])
    ok(rules.apply([rule(), later], near, base).options.credit_utilization == 20, "later rules win")
    both = rule(when=[{"metric": "hours_to_deadline", "op": "<=", "value": 48}, {"metric": "balance", "op": "<", "value": 0}])
    ok(rules.apply([both], near, base).options == base, "every condition must hold")
    note = rules.apply([rule(then=[{"notify": "Achtung"}])], near, base)
    ok(note.notes == [("near", "Achtung")] and note.options == base, "a note is collected, nothing set")
    ### A rule smuggled past validate still cannot reach a protected setting
    sneaky = rule(then=[{"set": "finance.sell_ratio_pct", "value": 100}])
    ok(rules.apply([sneaky], near, base).options.sell_ratio == base.sell_ratio, "protected settings stay even unchecked")
    ok(rules.apply([rule()], near, base).options.sell_ratio == base.sell_ratio, "untouched settings stay")
    ok(base.credit_utilization == 100, "the base options are not changed in place")

    ### Templates (E08.02 season, E08.03 team value, E04.07 credit near the deadline)
    for name, template in rules.TEMPLATES.items():
        ok(rules.validate([template])[1] == [], f"template {name} is valid")
    ok(rules.validate(list(rules.TEMPLATES.values()))[1] == [], "all templates together are valid")
    start = rules.apply([rules.TEMPLATES["season_start"]], {"season_progress": 0.1}, base)
    ok([a["id"] for a in start.applied] == ["season-start"], "season start holds at matchday 3")
    ok(rules.apply([rules.TEMPLATES["season_end"]], {"season_progress": 0.1}, base).applied == [], "season end does not")

    ### The configuration carries the rules
    config, errors = sc.validate({"schema_version": 1, "rules": [rule()]})
    ok(not errors and config["rules"] == [rule()], f"a configuration with rules is valid ({errors})")
    config, errors = sc.validate({"schema_version": 1, "rules": [rule(id="BAD")]})
    ok(config is None and errors[0]["path"] == "rules[0].id", "a bad rule refuses the configuration")
    change = sc.diff({"schema_version": 1}, {"schema_version": 1, "rules": [rule()]})
    ok(change and change[-1]["path"] == "rules" and change[-1]["after"] == "near", "the preview shows changed rules")
    ok(not sc.diff({"rules": [rule()]}, {"rules": [rule()]}), "unchanged rules: no change")
    print(f"All {passed} strategy rule checks passed.")


if __name__ == "__main__":
    main()
