/**
 * W18.07/W18.08: the words for trading intelligence (GET /trading-intelligence, docs/intelligence/CONTRACTS.md).
 * The server ranks, allocates and judges (core/trade_priorities.py, core/exit_optimizer.py); here it is only
 * put into words. Everything is shadow analysis: nothing is bid or sold. Unknown stays unknown, never zero.
 */

const oneDecimal = (value: number) => value.toFixed(1).replace(".", ",")

/** Status of the shadow capital allocation (W18.01) */
export const ALLOCATION_STATUS_LABEL: Record<string, string> = {
  ready: "berechnet",
  unknown: "Kontostand unbekannt",
  reserve_unmet: "Reserve nicht gedeckt",
}

/** Reason codes of an exit option or a skipped holding (W18.06); an unknown code is shown as it is */
export const EXIT_REASON_TEXT: Record<string, string> = {
  BETTER_RISK_ADJUSTED_RETURN: "mehr risikobereinigte Punkte",
  PROTECTED: "geschützt oder in der besten Elf",
  BUDGET_UNKNOWN: "Kontostand unbekannt",
  HOLDING_DATA_UNKNOWN: "Daten des Spielers unvollständig",
  NO_POSITION_MATCH: "kein Ersatz auf derselben Position",
  RESERVE_REQUIRED: "würde die Reserve angreifen",
  NO_BETTER_REPLACEMENT: "kein besserer Ersatz",
}

export function exitReasonText(code: string): string {
  return EXIT_REASON_TEXT[code] ?? code
}

/** Risk-adjusted points per million euros, e.g. "4,2 Pkt./Mio." */
export function perMillionText(value: number | null): string {
  return value == null ? "Effizienz unbekannt" : `${oneDecimal(value)} Pkt./Mio.`
}

/** Risk-adjusted expected points, e.g. "6,3 Pkt." */
export function pointsText(value: number | null): string {
  return value == null ? "unbekannt" : `${oneDecimal(value)} Pkt.`
}

/** What a buy does to the squad's team and position concentration (sum of both HHI changes) */
export function concentrationText(delta: number | null): string {
  if (delta == null) return "Streuung unbekannt"
  if (Math.abs(delta) < 0.005) return "Streuung bleibt gleich"
  return delta > 0 ? "Kader wird einseitiger" : "Kader wird breiter gestreut"
}

/** A share 0..1 as percent, unknown as a dash */
export function percentText(value: number | null | undefined): string {
  return value == null ? "–" : `${Math.round(value * 100)} %`
}

/** Point gain of an exit scenario */
export function exitGainText(gain: number | null): string {
  if (gain == null) return "Zugewinn unbekannt"
  return gain > 0 ? `+${oneDecimal(gain)} Pkt. risikobereinigt` : "keine Verbesserung"
}
