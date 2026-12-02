/**
 * W15.13: the trader control center in five parts. The part is in the URL (`/automatik?bereich=lernen`),
 * so a link opens it directly; `/automatik` alone opens the overview.
 */

export type TraderTab = "overview" | "trading" | "strategy" | "learning" | "expert"

export const TRADER_TABS: { value: TraderTab; label: string; slug: string }[] = [
  { value: "overview", label: "Übersicht", slug: "" },
  { value: "trading", label: "Handel", slug: "handel" },
  { value: "strategy", label: "Strategie", slug: "strategie" },
  { value: "learning", label: "Lernen", slug: "lernen" },
  { value: "expert", label: "Experten", slug: "experten" },
]

export function tabFrom(search: string): TraderTab {
  const slug = new URLSearchParams(search).get("bereich") ?? ""
  return TRADER_TABS.find((tab) => tab.slug === slug)?.value ?? "overview"
}

export function searchFor(tab: TraderTab, search: string): string {
  const params = new URLSearchParams(search)
  const slug = TRADER_TABS.find((entry) => entry.value === tab)?.slug ?? ""
  if (slug) params.set("bereich", slug)
  else params.delete("bereich")
  const text = params.toString()
  return text ? `?${text}` : ""
}

/** When the next round is due, in words, from the latest round and the round interval */
export function nextRoundText(next: string | null | undefined, now: number): string {
  if (!next) return "unbekannt"
  const minutes = Math.round((Date.parse(next) - now) / 60_000)
  if (Number.isNaN(minutes)) return "unbekannt"
  if (minutes <= 0) return "fällig"
  return `in ${minutes} Min.`
}
