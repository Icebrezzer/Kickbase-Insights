"""Feature flags of the autotrader, per user and league (E02.08, ADR-002).

Every new trading function is installed switched off and goes through four stages:
off (installed, does nothing), shadow (computes alongside, changes nothing), dry_run (plans, sends
nothing to Kickbase), live (really trades). `live` only takes effect when the league's switch "Live
handeln" is on as well; otherwise the flag works as dry_run at most.

New flags are added here only, with a German explanation; unknown flags in an import are refused.
With a flag off the trader behaves exactly as without the function (tested in each package).
"""

from __future__ import annotations

OFF, SHADOW, DRY_RUN, LIVE = "off", "shadow", "dry_run", "live"
STAGES = (OFF, SHADOW, DRY_RUN, LIVE)

### Name -> what it switches. Planned functions are listed before they exist, so a configuration can
### already carry them; each stays without effect until its package is done
FLAGS: dict[str, str] = {
    "decision_snapshots": "Stichprobe der Marktentscheidungen speichern und hypothetische Alternativen auswerten",
    "flexible_bench": "Konfigurierbare Ersatzbank statt voller Positionsabsicherung (E05.02)",
    "multi_day_liquidation": "Kredit mit allen Verkaufsmöglichkeiten bis zur Deadline (E04.02)",
    "scenario_credit": "Kredit nur auf den pessimistisch bewerteten Verkaufserlösen (E04.03)",
    "auction_model_v2": "Zuschlagschance zeitgewichtet und je Preisklasse gemischt, nur wenn sie die Liga besser vorhersagt (E07.02)",
    "strategy_rules": "Regeln der Konfiguration anwenden: wenn Bedingung, dann Einstellung (E08.01)",
    "capital_rotation": "Schwächere Gewinnposition nach gewonnenem Gebot gegen einen besseren Kandidaten tauschen (E06.03)",
    "player_roles": "Rollenwechsel protokollieren, etwa Gewinnspieler rückt in die Startelf (E05.05)",
    "shadow_portfolios": "Schattenportfolios: andere Strategien virtuell mitlaufen lassen, nie echte Transfers (E09)",
    "learning_confidence": "Gelernte Werte erst ab Mindeststichprobe und 14 Tagen Daten nutzen (E10.01)",
    "variable_hold": "Haltedauer je Kandidat aus der Prognose wählen, 1–5 Updates (E06.01)",
    "bounded_learning": "Begrenzt autonomes Lernen: kleine Schritte mit Referenzportfolio und Rollback (E10.05/E10.07)",
    "marginal_bid": "Gebot ohne unnötigen Aufschlag: das niedrigste mit fast gleichem Erwartungswert (E07.04)",
    "league_learning": "Ligaeigenes Lernmodell: Marge, Prognosevertrauen und Tauschschwelle je Liga (W14.09)",
    "strategy_parameters": "Nutzerkonfiguration von Platzaufschlag und Prognoseschwelle: wirkt nur in dry_run/live",
    "early_repayment": "Ein bestätigtes Minus schon ab 24 Std. vor dem Spieltag zurückverkaufen (E04.09)",
    "conditional_repayment": "Gewinnspieler sichern ihre eigene Finanzierung ab (E04.04)",
    "upgrade_financing": "Startelf-Upgrade über den Verkauf des Verdrängten finanzieren (E04.05)",
    "transfer_combinations": "What-if: bis zu 2 Käufe mit bis zu 2 Verkäufen bewerten, nur Anzeige, nie gehandelt (W15.23)",
    "capital_efficiency": "What-if: Kapitalbindung in Elf, Reserve, Überhang, Gewinnpositionen und Geboten, nur Anzeige (W15.24)",
    "exit_strategies": "What-if: Rolle und Ausstiegsplan je Spieler mit Stop-, Trailing- und Zeitgrenzen, nur Anzeige (W15.25)",
    "strategy_health": "What-if: Gesundheitscheck der Strategie aus den Statistiken; lockert nie eine Sicherheitsgrenze (W15.26)",
    "inferred_no_buyer": "Shadow Intelligence: Kickbase-Angebot ohne Transfer bis 2 Tage nach dem Ende gilt als ohne Käufer, jedes Gebot als gewonnen (W14.30, nur Lerndaten)",
}


def load(raw: object) -> dict[str, str]:
    """The stored flags, every known one with its stage: tolerant, like loading options. Unknown names
    are dropped, junk stages count as off."""
    data = raw if isinstance(raw, dict) else {}
    return {name: data[name] if data.get(name) in STAGES else OFF for name in FLAGS}


def validate(raw: object) -> tuple[dict[str, str] | None, list[dict]]:
    """Strict, for imports and the UI: a dict of known flag names to stages. Missing flags stay as they
    are (the caller merges). Every error with its name, nothing is taken over with an error."""
    if not isinstance(raw, dict):
        return None, [{"path": "flags", "message": "muss ein JSON-Objekt sein"}]
    errors = []
    for name, stage in raw.items():
        if name not in FLAGS:
            errors.append({"path": f"flags.{name}", "message": "unbekanntes Feature Flag"})
        elif stage not in STAGES:
            errors.append({"path": f"flags.{name}", "message": f"erlaubt sind {', '.join(STAGES)}"})
    return (None, errors) if errors else (dict(raw), [])


def effective(flags: dict[str, str], name: str, live_trading: bool) -> str:
    """The stage that really applies: `live` needs the league's live switch, else it is a dry run."""
    stage = flags.get(name, OFF)
    return DRY_RUN if stage == LIVE and not live_trading else stage


def all_effective(flags: dict[str, str], live_trading: bool) -> dict[str, str]:
    return {name: effective(flags, name, live_trading) for name in FLAGS}
