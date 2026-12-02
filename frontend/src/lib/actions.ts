/**
 * W15.18: the daily action center. One prioritized, deduplicated list from what the app already knows:
 * deadline and lineup (coach), balance, the trader, the data quality and the transfer market. Every entry
 * has a reason, a priority, the time of its data and where to act. Nothing is executed from here.
 */

export type Priority = 1 | 2 | 3
export const PRIORITY_LABEL: Record<Priority, string> = { 1: "Dringend", 2: "Wichtig", 3: "Hinweis" }

export type ActionItem = { id: string; priority: Priority; title: string; reason: string; at: string | null; link: string; linkLabel: string }

type Check = { level: string; message: string }
export type ActionInputs = {
  now: number
  coach?: { matchday: { deadline: string } | null; lineupOpen: boolean; budget: number | null; checks: Check[]; at?: string | null } | null
  trader?: { at: string | null; paused?: boolean; blocked?: unknown[]; deadline_forecast?: { status: string; worst: number } | null } | null
  quality?: { at: string; areas: { key: string; label: string; status: string; safety: boolean }[] } | null
  market?: { id: string; lastName: string; ownBid: number | null; expiresAt: string | null }[] | null
  syncFailed?: { at: string | null } | null
}

const HOUR = 3_600_000

/** Every source on its own; merged and ordered by `actions` */
function collect(input: ActionInputs): ActionItem[] {
  const out: ActionItem[] = []
  const { now, coach, trader, quality, market, syncFailed } = input
  const coachAt = coach?.at ?? null
  for (const check of coach?.checks ?? []) {
    if (check.level !== "error" && check.level !== "warn") continue
    const priority: Priority = check.level === "error" ? 1 : 2
    if (check.message.startsWith("Budget negativ")) out.push({ id: "balance", priority: 1, title: "Kontostand ins Plus bringen", reason: check.message, at: coachAt, link: "/spieltag", linkLabel: "Mein Team" })
    else if (check.message.startsWith("Nur ")) out.push({ id: "lineup-gaps", priority: 1, title: "Startelf vervollständigen", reason: check.message, at: coachAt, link: "/planer", linkLabel: "Aufstellung" })
    else if (check.message.startsWith("Die beste Elf")) out.push({ id: "better-eleven", priority: 2, title: "Bessere Elf möglich", reason: check.message, at: coachAt, link: "/spieltag", linkLabel: "Mein Team" })
    else out.push({ id: `check:${check.message}`, priority, title: "Startelf prüfen", reason: check.message, at: coachAt, link: "/spieltag", linkLabel: "Mein Team" })
  }
  const deadline = coach?.matchday ? Date.parse(coach.matchday.deadline) : NaN
  if (coach?.lineupOpen && deadline > now && deadline - now <= 24 * HOUR) {
    const hours = Math.max(1, Math.round((deadline - now) / HOUR))
    out.push({ id: "deadline", priority: 3, title: `Deadline in ${hours} Std.`, reason: "Aufstellung und Kontostand bis zum Anpfiff prüfen.", at: coachAt, link: "/spieltag", linkLabel: "Mein Team" })
  }
  const forecast = trader?.deadline_forecast
  if (forecast?.status === "short") out.push({ id: "balance", priority: 1, title: "Kontostand ins Plus bringen", reason: "Auch nach den geplanten Verkäufen bliebe zum Anpfiff ein Minus.", at: trader?.at ?? null, link: "/automatik", linkLabel: "Trader" })
  else if (forecast?.status === "needs_sales") out.push({ id: "balance", priority: 2, title: "Verkäufe vor dem Anpfiff nötig", reason: "Gewinnen alle offenen Gebote, reicht der Kontostand nur mit Verkäufen.", at: trader?.at ?? null, link: "/automatik", linkLabel: "Trader" })
  if (trader?.paused) out.push({ id: "trader-paused", priority: 3, title: "Gewinnhandel pausiert", reason: "Wochen-Stop-Loss oder unzuverlässige Prognose.", at: trader.at, link: "/automatik", linkLabel: "Trader" })
  if (trader?.blocked?.length) out.push({ id: "trader-blocked", priority: 3, title: "Trader-Aktionen blockiert", reason: `${trader.blocked.length} geplante Aktion(en) hat die Risikoprüfung abgelehnt.`, at: trader.at, link: "/automatik", linkLabel: "Trader" })
  const stale = (quality?.areas ?? []).filter((area) => area.safety && area.status !== "fresh")
  if (stale.length) out.push({ id: "data", priority: 1, title: "Daten veraltet", reason: `${stale.map((area) => area.label).join(", ")} nicht aktuell: der Trader bietet nicht auf Gewinn.`, at: quality?.at ?? null, link: "/status", linkLabel: "Status" })
  if (syncFailed) out.push({ id: "data", priority: 2, title: "Letzter Sync fehlgeschlagen", reason: "Die angezeigten Daten können veraltet sein.", at: syncFailed.at, link: "/status", linkLabel: "Status" })
  for (const player of market ?? []) {
    const end = player.expiresAt ? Date.parse(player.expiresAt) : NaN
    if (player.ownBid != null && end > now && end - now <= HOUR) {
      out.push({ id: `bid:${player.id}`, priority: 2, title: `Gebot auf ${player.lastName} endet bald`, reason: `Noch ${Math.max(1, Math.round((end - now) / 60_000))} Min.: Gebot prüfen oder zurückziehen.`, at: null, link: "/markt", linkLabel: "Markt" })
    }
  }
  return out
}

/** Deduplicated by id (the most urgent wins, the other reasons are kept), most urgent first */
export function actions(input: ActionInputs): ActionItem[] {
  const merged = new Map<string, ActionItem>()
  for (const item of collect(input)) {
    const known = merged.get(item.id)
    if (!known) merged.set(item.id, item)
    else {
      const [first, second] = item.priority < known.priority ? [item, known] : [known, item]
      merged.set(item.id, first.reason.includes(second.reason) ? first : { ...first, reason: `${first.reason} ${second.reason}` })
    }
  }
  return [...merged.values()].sort((a, b) => a.priority - b.priority || a.title.localeCompare(b.title, "de"))
}
