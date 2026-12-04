/**
 * W17.07: the words for the squad cockpit. The server decides weak spots, order and reasons
 * (core/squad_intel.py); here they are only put into words. Unknown stays unknown, never zero.
 */

export const CERTAINTY_LABEL: Record<string, string> = { hoch: "sicher", mittel: "teils unsicher", niedrig: "unsicher", unbekannt: "unbekannt" }

/** Reason codes of a transfer target (W17.04); an unknown code is shown as it is */
export const REASON_TEXT: Record<string, string> = {
  FILLS_GAP: "schließt eine Lücke",
  ADDS_RESERVE: "gibt Ersatz",
  UPGRADES_WEAK_POSITION: "stärkt die schwächste Reihe",
  UPGRADES_STARTER: "besser als ein Stammspieler",
  WISH_PLAYER: "auf der Watchlist",
  OVER_BUDGET: "über dem Kontostand",
  UNKNOWN_PRICE: "Preis unbekannt",
  UNKNOWN_FORM: "Form unbekannt",
  ADDS_CLUB_DEPENDENCY: "noch ein Spieler desselben Vereins",
  THIN_DATA: "wenige Einsätze",
  UNKNOWN_TEAM: "Verein unbekannt",
}

/** Reasons that speak against a target, shown as a warning */
export const CAUTION = new Set(["OVER_BUDGET", "UNKNOWN_PRICE", "UNKNOWN_FORM", "ADDS_CLUB_DEPENDENCY", "THIN_DATA", "UNKNOWN_TEAM"])

export function reasonText(code: string): string {
  return REASON_TEXT[code] ?? code
}

const decimal = (value: number) => value.toFixed(1).replace(".", ",")

type Forecast = { matchdays: number; points: number | null; per_matchday: number | null; missing_matches: number; complete: boolean }

/** e.g. "3 Spieltage: 2.377 Pkt. (792,3 je Spieltag)", incomplete horizons say how many fixtures are missing */
export function forecastText(row: Forecast): string {
  const scope = row.matchdays === 1 ? "Nächster Spieltag" : `${row.matchdays} Spieltage`
  if (row.points == null) return `${scope}: unbekannt`
  const total = Math.round(row.points).toLocaleString("de-DE")
  const parts = [`${scope}: ${total} Pkt.`]
  if (row.matchdays > 1 && row.per_matchday != null) parts[0] += ` (${decimal(row.per_matchday)} je Spieltag)`
  if (!row.complete) parts.push(`${row.missing_matches} Spiel${row.missing_matches === 1 ? "" : "e"} ohne Termin, nicht eingerechnet`)
  return parts.join(" · ")
}

/** Points over the ranking horizon against the weakest starter of the row */
export function gainText(gain: number | null, horizon: number): string {
  if (gain == null) return "Zugewinn unbekannt"
  return `+${decimal(gain)} Pkt. in ${horizon} Spielen`
}

/** Share 0..1 as percent, unknown as a dash */
export function shareText(value: number | null): string {
  return value == null ? "–" : `${Math.round(value * 100)} %`
}

/** W17.08: words for the squad planner (development plan W17.05, transfer chains W17.06) */
type Money = (value: number) => string
type Step = { target_ids: string[]; estimated_gain: number | null; estimated_cost: number | null }

/** What a development step would bring in: the linked target, or that none fits */
export function stepTargetText(step: Step, names: Record<string, string>, horizon: number, money: Money): string {
  if (step.target_ids.length === 0) return "Kein passendes Ziel auf Markt oder Watchlist"
  const who = step.target_ids.map((id) => names[id] ?? "Unbekannt").join(", ")
  const cost = step.estimated_cost == null ? "Preis unbekannt" : money(step.estimated_cost)
  return `${who} · ${gainText(step.estimated_gain, horizon)} · ${cost}`
}

export const BUDGET_STATUS_LABEL: Record<string, string> = { within_budget: "finanzierbar", over_budget: "über dem Kontostand", unknown: "Kontostand unbekannt" }

type Chain = { total_cost: number | null; sale_proceeds: number | null; net_cost: number | null; budget_after: number | null }

/** Cost, proceeds, net and the balance afterwards; unknown values are named, never 0 */
export function chainMoneyText(chain: Chain, money: Money): string {
  const show = (value: number | null) => (value == null ? "unbekannt" : money(value))
  const parts = [`Kauf ${show(chain.total_cost)}`]
  if (chain.sale_proceeds != null && chain.sale_proceeds !== 0) parts.push(`Erlös ${money(chain.sale_proceeds)}`)
  parts.push(`netto ${show(chain.net_cost)}`, `danach ${show(chain.budget_after)}`)
  return parts.join(" · ")
}

/** Next-matchday points gained by a chain */
export function chainGainText(gain: number | null): string {
  if (gain == null) return "Zugewinn unbekannt"
  return gain > 0 ? `+${decimal(gain)} Pkt. am nächsten Spieltag` : "keine Verbesserung"
}
