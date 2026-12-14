import type { BuyOption } from "../api/types"

export function currentListings<T extends { expiresAt: string | null }>(list: T[], now: number) {
  return list.filter(p => !p.expiresAt || !(Date.parse(p.expiresAt) <= now))
}

export function purpose(o: Pick<BuyOption, "starter" | "replaces" | "formation" | "margin">) {
  if (o.starter) {
    const role = o.replaces.length ? "für " + o.replaces.join(", ") : "besetzt freien Platz"
    return `Startelf · ${role} (${o.formation})`
  }
  if (o.margin != null && o.margin > 0) return "Wertanlage · positive Prognose ohne Startelfplatz"
  return o.margin == null ? "Kein Startelfgewinn · Marge unbekannt" : "Kein Startelfgewinn und keine positive Marge"
}
