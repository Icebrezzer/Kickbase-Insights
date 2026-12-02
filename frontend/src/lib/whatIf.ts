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
