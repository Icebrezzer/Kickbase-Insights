"""W16.02/W16.03: the Manager DNA of one user in one league and how it maps onto the strategy settings.

The DNA states what a manager wants: a season goal and four preferences from 0 to 100. It changes
nothing by itself. `mapping` turns it into a proposed strategy configuration: every mapped setting is
interpolated between the existing profiles (core.trader.PROFILES), 0 = conservative, 50 = the defaults
("balanced"), 100 = aggressive, so a neutral DNA proposes exactly the defaults and every value stays
inside the bounds of the schema. The proposal is a preview only; taking it over goes through the strategy
store like any other change (POST /automation/trader/config/activate).

Never mapped (S-rules: no autonomous credit increase, limits and locks stay the user's): credit,
credit utilization, daily limits, locks and the matchday rules. Conflicts are named, never resolved here.
"""

from __future__ import annotations

from dataclasses import dataclass

from core import strategy_config as sc
from core import trader as t

DNA_VERSION = 1

### Season goals (informational in W16; the season planning of epic 20 builds on them)
GOALS: dict[str, str] = {
    "title": "Meisterschaft",
    "top": "Vorderes Drittel",
    "midfield": "Gesichertes Mittelfeld",
    "fun": "Spaß und Lernen",
}


@dataclass(frozen=True)
class Trait:
    key: str
    label: str
    low: str # What 0 means
    high: str # What 100 means
    text: str


TRAITS: tuple[Trait, ...] = (
    Trait("risk", "Risikobereitschaft", "sicher", "offensiv",
          "Wie viel Verlust du für eine höhere Rendite in Kauf nimmst: Mindestrendite, Stop-Loss und Rücklage"),
    Trait("points_focus", "Punkteorientierung", "Punkte nebensächlich", "jeder Punkt zählt",
          "Wie viel du für zusätzliche erwartete Punkte der Elf bezahlst"),
    Trait("capital_growth", "Kapitalwachstum", "kaum Handel", "viel Gewinnhandel",
          "Welcher Anteil deines Vermögens für Gewinnhandel genutzt wird und wie lange Positionen laufen"),
    Trait("squad_stability", "Kaderstabilität", "häufige Wechsel", "fester Stamm",
          "Wie sicher ein neuer Spieler spielen muss, bevor er geholt wird"),
)
TRAIT_KEYS = tuple(trait.key for trait in TRAITS)


def default() -> dict:
    return {"dna_version": DNA_VERSION, "goal": "top", **{key: 50 for key in TRAIT_KEYS}}


### Starting points for the simple editor; every value stays editable
PRESETS: dict[str, dict] = {
    "safe": {"label": "Sicher", "goal": "midfield", "risk": 20, "points_focus": 50, "capital_growth": 30, "squad_stability": 75},
    "balanced": {"label": "Ausgewogen", "goal": "top", "risk": 50, "points_focus": 50, "capital_growth": 50, "squad_stability": 50},
    "points": {"label": "Punktejäger", "goal": "title", "risk": 50, "points_focus": 85, "capital_growth": 30, "squad_stability": 55},
    "investor": {"label": "Investor", "goal": "top", "risk": 65, "points_focus": 35, "capital_growth": 85, "squad_stability": 30},
}


def preset(name: str) -> dict:
    values = {k: v for k, v in PRESETS[name].items() if k != "label"}
    return {"dna_version": DNA_VERSION, **values}


def label(dna: dict) -> str:
    """The preset's name when the DNA is one, otherwise 'Eigenes Profil'"""
    for key, p in PRESETS.items():
        if all(dna.get(k) == v for k, v in preset(key).items() if k != "dna_version"):
            return p["label"]
    return "Eigenes Profil"


def schema() -> dict:
    """Everything the editor needs: no bound or label lives in the frontend."""
    return {
        "dna_version": DNA_VERSION,
        "goals": [{"key": key, "label": label} for key, label in GOALS.items()],
        "traits": [{"key": tr.key, "label": tr.label, "low": tr.low, "high": tr.high, "text": tr.text, "min": 0, "max": 100, "default": 50}
                   for tr in TRAITS],
        "presets": [{"key": key, "label": p["label"], "dna": preset(key)} for key, p in PRESETS.items()],
        "mapped": [{"path": m.path, "trait": m.trait, "inverse": m.inverse} for m in MAPPING],
        "not_mapped": list(NOT_MAPPED),
    }


def validate(data: object) -> tuple[dict | None, list[dict]]:
    """A complete DNA or None and every error with its field. Strict like strategy imports: nothing is
    clamped or guessed; missing fields keep the default."""
    if not isinstance(data, dict):
        return None, [{"path": "", "message": "muss ein JSON-Objekt sein"}]
    errors: list[dict] = []
    result = default()
    for key, value in data.items():
        if key == "dna_version":
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= DNA_VERSION:
                errors.append({"path": key, "message": f"unbekannte Version (diese App: {DNA_VERSION})"})
        elif key == "goal":
            if not isinstance(value, str) or value not in GOALS: # A list or object is not hashable
                errors.append({"path": key, "message": f"erlaubt sind {', '.join(GOALS)}"})
            else:
                result[key] = value
        elif key in TRAIT_KEYS:
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
                errors.append({"path": key, "message": "muss eine ganze Zahl von 0 bis 100 sein"})
            else:
                result[key] = value
        else:
            errors.append({"path": key, "message": "unbekanntes Feld"})
    return (None, errors) if errors else (result, [])


### ===============================================================================
### W16.03: mapping onto the strategy settings
### ===============================================================================


@dataclass(frozen=True)
class Mapped:
    path: str # Strategy setting (core.strategy_config)
    trait: str
    inverse: bool = False # 100 of the trait means the conservative end


MAPPING: tuple[Mapped, ...] = (
    Mapped("profit.min_roi_pct", "risk"),
    Mapped("profit.weekly_stop_loss", "risk"),
    Mapped("profit.trailing_stop_pct", "risk"),
    Mapped("profit.position_stop_pct", "risk"),
    Mapped("finance.reserve", "risk"),
    Mapped("sport.min_points_gain", "points_focus"),
    Mapped("sport.max_cost_per_point", "points_focus"),
    Mapped("sport.min_quality_edge_pct", "points_focus"),
    Mapped("finance.lineup_cash_share_pct", "points_focus"),
    Mapped("profit.max_total_share_pct", "capital_growth"),
    Mapped("profit.max_hold_days", "capital_growth"),
    Mapped("sport.min_play_pct", "squad_stability", inverse=True),
)

NOT_MAPPED: tuple[str, ...] = (
    "finance.credit_mode", "finance.max_utilization_pct", "limits.daily_bids", "limits.daily_sales",
    "matchday.starter_lock_min", "matchday.rescue_override", "auction.room_sale_window_min",
)

### Money is rounded to the bid step
STEP = 10_000


def _value(m: Mapped, level: int) -> float | int:
    """The setting at `level` (0..100): conservative at 0, the default at 50, aggressive at 100."""
    setting = sc.BY_PATH[m.path]
    option = setting.option
    conservative = t.PROFILES["conservative"].get(option, getattr(t.Options(), option))
    balanced = getattr(t.Options(), option)
    aggressive = t.PROFILES["aggressive"].get(option, getattr(t.Options(), option))
    x = 100 - level if m.inverse else level
    value = conservative + (balanced - conservative) * x / 50 if x <= 50 else balanced + (aggressive - balanced) * (x - 50) / 50
    if setting.kind == "float":
        return round(value, 1)
    if setting.unit == "€":
        return int(round(value / STEP) * STEP)
    return int(round(value))


def _riskier(m: Mapped, before: object, after: object) -> bool:
    """True when the change moves the setting towards the aggressive profile"""
    option = sc.BY_PATH[m.path].option
    conservative = t.PROFILES["conservative"].get(option, getattr(t.Options(), option))
    aggressive = t.PROFILES["aggressive"].get(option, getattr(t.Options(), option))
    if not isinstance(before, (int, float)) or not isinstance(after, (int, float)) or before == after:
        return False
    return (after - before) * (aggressive - conservative) > 0


### Stable, machine-readable codes of conflicts (never rename, only add)
DNA_GROWTH_NEEDS_RISK = "DNA_GROWTH_NEEDS_RISK"
DNA_POINTS_VS_GROWTH = "DNA_POINTS_VS_GROWTH"
DNA_STABILITY_VS_GROWTH = "DNA_STABILITY_VS_GROWTH"
RISK_INCREASE = "RISK_INCREASE"
OVERRIDES_MANUAL = "OVERRIDES_MANUAL"

CONFLICT_TEXT = {
    DNA_GROWTH_NEEDS_RISK: "Viel Kapitalwachstum bei geringer Risikobereitschaft: Gewinnhandel bleibt durch die vorsichtigen Grenzen klein.",
    DNA_POINTS_VS_GROWTH: "Hohe Punkteorientierung und hohes Kapitalwachstum konkurrieren um dasselbe Geld.",
    DNA_STABILITY_VS_GROWTH: "Fester Stamm und viel Gewinnhandel: Handel bedeutet häufige Kaderwechsel.",
    RISK_INCREASE: "Der Vorschlag ist bei diesen Einstellungen riskanter als deine aktive Strategie.",
    OVERRIDES_MANUAL: "Der Vorschlag überschreibt Werte, die du selbst vom Standard abweichend gesetzt hast.",
}


def conflicts(dna: dict) -> list[dict]:
    found = []
    if dna["capital_growth"] >= 70 and dna["risk"] <= 30:
        found.append(DNA_GROWTH_NEEDS_RISK)
    if dna["capital_growth"] >= 70 and dna["points_focus"] >= 70:
        found.append(DNA_POINTS_VS_GROWTH)
    if dna["capital_growth"] >= 70 and dna["squad_stability"] >= 70:
        found.append(DNA_STABILITY_VS_GROWTH)
    return [{"code": code, "text": CONFLICT_TEXT[code]} for code in found]


def mapping(dna: dict, active: dict) -> dict:
    """The strategy configuration this DNA proposes on top of `active` (only mapped settings change),
    every change with its reason, and the conflicts. Writes nothing, activates nothing."""
    proposed = {k: dict(v) if isinstance(v, dict) else v for k, v in active.items()}
    defaults = sc.default()
    changes, riskier, manual = [], [], []
    for m in MAPPING:
        before = sc.get(active, m.path)
        after = _value(m, dna[m.trait])
        section, key = m.path.split(".", 1)
        proposed.setdefault(section, {})[key] = after
        if before == after:
            continue
        setting = sc.BY_PATH[m.path]
        risk = _riskier(m, before, after)
        overrides = before != sc.get(defaults, m.path)
        changes.append({"path": m.path, "text": setting.text, "unit": setting.unit, "before": before, "after": after,
                        "trait": m.trait, "riskier": risk, "overrides_manual": overrides})
        riskier += [m.path] if risk else []
        manual += [m.path] if overrides else []
    found = conflicts(dna)
    if riskier:
        found.append({"code": RISK_INCREASE, "text": CONFLICT_TEXT[RISK_INCREASE], "paths": riskier})
    if manual:
        found.append({"code": OVERRIDES_MANUAL, "text": CONFLICT_TEXT[OVERRIDES_MANUAL], "paths": manual})
    checked, errors = sc.validate(proposed, active)
    return {"config": checked, "valid": not errors, "errors": errors, "changes": changes, "conflicts": found,
            "not_mapped": list(NOT_MAPPED)}
