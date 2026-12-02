"""W15.26: a health check of the trader's strategy in one league, as a What-if. It reads the statistics the
dashboard already has and names what does not fit together. It never changes a setting: findings carry
a direction to *check*, and a safety limit is never suggested to be loosened (S1). Too little data is a
finding of its own instead of a verdict.
"""

from __future__ import annotations

OK, NOTE, WARN = "ok", "note", "warn"
### Below this many settled auctions or sales a rate says nothing
MIN_AUCTIONS, MIN_SALES = 10, 5


def _finding(code: str, severity: str, text: str, check: str, metric: object = None) -> dict:
    return {"code": code, "severity": severity, "text": text, "check": check, "metric": metric}


def assess(stats: dict) -> dict:
    findings = []
    auctions = (stats.get("auctions_won") or 0) + (stats.get("auctions_lost") or 0)
    sales = stats.get("sales") or 0
    if auctions < MIN_AUCTIONS or sales < MIN_SALES:
        findings.append(_finding("LITTLE_DATA", NOTE, f"Erst {auctions} Auktionen und {sales} Verkäufe: Quoten sind noch nicht aussagekräftig.",
                                 "Abwarten, keine Strategie aus wenigen Fällen ableiten.", {"auctions": auctions, "sales": sales}))
    win_rate, markup = stats.get("win_rate"), stats.get("avg_markup")
    if auctions >= MIN_AUCTIONS and win_rate is not None:
        if win_rate < 0.2:
            findings.append(_finding("LOW_WIN_RATE", WARN, f"Nur {win_rate:.0%} der Auktionen gewonnen.",
                                     "Gebotsaufschlag und Kandidatenwahl prüfen; Budgetgrenzen bleiben.", win_rate))
        elif win_rate > 0.8 and markup is not None and markup > 0.1:
            findings.append(_finding("OVERPAYING", WARN, f"{win_rate:.0%} gewonnen bei Ø {markup:.0%} Aufschlag: vermutlich zu viel bezahlt.",
                                     "Aufschlag senken prüfen (Grenzbetrachtung, marginal_bid).", markup))
    realized = stats.get("realized")
    if sales >= MIN_SALES and realized is not None and realized < 0:
        findings.append(_finding("NEGATIVE_RESULT", WARN, f"Realisiert {realized / 1e6:+.2f} Mio. € aus {sales} Verkäufen.",
                                 "Ausstiegsregeln und Prognosevertrauen prüfen; Stops nicht aufweichen.", realized))
    completeness = stats.get("data_completeness")
    if completeness is not None and completeness < 0.7:
        findings.append(_finding("UNKNOWN_PROFITS", NOTE, f"Nur {completeness:.0%} der Verkäufe mit bekanntem Ergebnis.",
                                 "Transferdaten vervollständigen (Sync), bevor aus Ergebnissen gelernt wird.", completeness))
    if (stats.get("matchdays_at_risk") or 0) > 0:
        findings.append(_finding("DEBT_RISK", WARN, f"{stats['matchdays_at_risk']} Spieltag(e) mit drohendem Minus.",
                                 "Kreditmodus und offene Gebote vor dem Spieltag prüfen; Reserve nicht senken.", stats["matchdays_at_risk"]))
    blocked = stats.get("blocked_this_week") or 0
    if blocked >= 10:
        findings.append(_finding("OFTEN_BLOCKED", NOTE, f"{blocked} Handelsideen diese Woche von der Risk Engine gestoppt.",
                                 "Gründe im Debug ansehen. Die Grenzen sind Absicht und werden nicht automatisch gelockert.", blocked))
    hold, ret = stats.get("avg_hold_days"), stats.get("return_per_euro_day")
    if hold is not None and ret is not None and sales >= MIN_SALES and ret < 0.001 and hold > 5:
        findings.append(_finding("SLOW_CAPITAL", NOTE, f"Ø {hold:.1f} Tage gehalten bei {ret * 100:.2f} % pro Tag.",
                                 "Haltedauer und Kapitaleffizienz prüfen (W15.24).", ret))
    worst = WARN if any(f["severity"] == WARN for f in findings) else NOTE if findings else OK
    return {"state": worst, "findings": findings}
