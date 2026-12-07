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

/** W18.08: the market phase (W18.03), worked out from the fixture schedule */
export const PHASE_LABEL: Record<string, string> = {
  between_matchdays: "Zwischen den Spieltagen",
  pre_matchday: "Vor dem Spieltag",
  matchday: "Spieltag läuft",
  post_matchday: "Nach dem Spieltag",
  unknown: "Unbekannt",
}

type PhaseCounts = { hours_to_next_kickoff: number | null; matches_total: number | null; matches_finished: number | null }

/** Time to the next kickoff and the games played so far; unknown parts are left out, never shown as 0 */
export function phaseDetail(phase: PhaseCounts): string {
  const parts: string[] = []
  const hours = phase.hours_to_next_kickoff
  if (hours != null) {
    if (hours < 1) parts.push("nächster Anstoß in unter einer Stunde")
    else if (hours < 48) parts.push(`nächster Anstoß in ${Math.round(hours)} Std.`)
    else parts.push(`nächster Anstoß in ${Math.round(hours / 24)} Tagen`)
  }
  if (phase.matches_total != null && phase.matches_finished != null) parts.push(`${phase.matches_finished} von ${phase.matches_total} Spielen beendet`)
  return parts.length ? parts.join(" · ") : "Spielplan unbekannt"
}

/** What the concentration index means, said once under the groups */
export const HHI_HINT = "Konzentration: 0 = breit gestreut, 1 = der ganze Wert in einer Gruppe."

/** The value-weighted play chance counts only players whose chance is known; then it says so */
export function playChanceHint(unknownShare: number | null | undefined): string {
  return unknownShare != null && unknownShare > 0 ? "nach Marktwert gewichtet, nur Spieler mit bekannter Chance" : "nach Marktwert gewichtet"
}

/** Concentration index 0..1 (HHI) as a number with two digits, unknown as a dash */
export function hhiText(value: number | null): string {
  return value == null ? "–" : value.toFixed(2).replace(".", ",")
}
