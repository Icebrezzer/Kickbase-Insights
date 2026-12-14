/**
 * W15.21: the words for the squad plan. Unknown stays unknown: a missing budget or price is named, never
 * read as zero.
 */

export const PRIORITY_LABEL: Record<number, string> = { 1: "Muss", 2: "Wunsch", 3: "Vielleicht" }
export const STATE_LABEL: Record<string, string> = { gap: "Lücke", thin: "dünn", ok: "besetzt" }

type Capital = { priority: number; players: number; cost: number; unknownPrices: number; shortfall: number | null }

/** One line per priority level, e.g. "Muss: 2 Spieler · fehlen 3 Mio." */
export function capitalText(capital: Capital, money: (value: number) => string): string {
  const scope = capital.priority === 1 ? PRIORITY_LABEL[1] : `bis ${PRIORITY_LABEL[capital.priority]}`
  if (capital.players === 0) return `${scope}: keine Spieler`
  const parts = [`${scope}: ${capital.players} Spieler · ${capital.unknownPrices ? "mind. " : ""}${money(capital.cost)}`]
  if (capital.unknownPrices > 0) parts.push(`${capital.unknownPrices} Preis${capital.unknownPrices > 1 ? "e" : ""} unbekannt`)
  if (capital.shortfall == null) parts.push("Kontostand unbekannt")
  else if (capital.shortfall > 0) parts.push(`fehlen ${capital.unknownPrices ? "mind. " : ""}${money(capital.shortfall)}`)
  else if (capital.unknownPrices) parts.push("Finanzierung offen")
  else parts.push("finanzierbar")
  return parts.join(" · ")
}

/** Fit in points per match against the weakest own starter of the row */
export function fitText(fit: number | null): string {
  if (fit == null) return "Fit unbekannt"
  return fit > 0 ? `+${fit.toFixed(1).replace(".", ",")} Pkt./Spiel` : "keine Verbesserung"
}
