/** W15.23–26: words for the What-if analyses. Nothing here is a trading instruction. */

export const BLOCKED_LABEL: Record<string, string> = {
  SQUAD_FULL: "Kader voll",
  CLUB_LIMIT: "Vereinslimit",
  BUDGET: "Kontostand reicht nicht",
  BUDGET_UNKNOWN: "Kontostand unbekannt",
}

export function comboText(combo: { buys: string[]; sells: string[] }, names: Record<string, string>): string {
  const name = (id: string) => names[id] ?? "Unbekannt"
  const buys = `Kauf ${combo.buys.map(name).join(" + ")}`
  return combo.sells.length ? `${buys} · Verkauf ${combo.sells.map(name).join(" + ")}` : buys
}

export function blockedText(blocked: string[]): string {
  return blocked.map((code) => BLOCKED_LABEL[code] ?? code).join(", ")
}

export const BUCKET_LABEL: Record<string, string> = {
  eleven: "Startelf",
  reserves: "Nötige Reserve",
  surplus: "Überhang Bank",
  profit: "Gewinnpositionen",
  bids: "Offene Gebote",
  cash: "Frei",
}

/** Return per euro and day as percent per day, e.g. 0.004 -> "0,40 %/Tag" */
export function perDayText(rate: number | null | undefined): string {
  if (rate == null) return "unbekannt"
  return `${(rate * 100).toFixed(2).replace(".", ",")} %/Tag`
}
