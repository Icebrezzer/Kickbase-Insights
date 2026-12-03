/**
 * W15.18: the daily action center. One prioritized, deduplicated list from what the app already knows:
 * deadline and lineup (coach), balance, the trader, the data quality and the transfer market. Every entry
 * has a reason, a priority, the time of its data and where to act. Nothing is executed from here.
 *
 * W16.06: the server's recommendations (W16.04, docs/intelligence/CONTRACTS.md) join the list. Every entry
 * carries the stable reason code of the contract, so the same problem found by the browser and by the
 * server is one entry. No rule is decided here beyond what W15.18 already derived from the sources.
 */

export type Priority = 1 | 2 | 3
export const PRIORITY_LABEL: Record<Priority, string> = { 1: "Dringend", 2: "Wichtig", 3: "Hinweis" }

export type ActionItem = {
  id: string
  code: string
  priority: Priority
  title: string
  reason: string
  at: string | null
  link: string
  linkLabel: string
  /** W16.04 evidence level; null for what the browser derived itself */
  evidence: string | null
  blockedBy: string[]
}

/** The part of a W16.04 recommendation the action center shows (the whole contract is in api/intelligence) */
export type ServerRecommendation = {
  id: string
  reason_code: string
  priority: Priority
  title: string
  reason: string
  as_of: string | null
  evidence: string
  blocked_by: string[]
  target: { route: string; params: Record<string, string>; label: string } | null
}

export const EVIDENCE_TEXT: Record<string, string> = {
  confirmed: "bestätigt",
  computed: "berechnet",
  estimated: "geschätzt",
  unknown: "Datenstand unklar",
}

export const BLOCKED_TEXT: Record<string, string> = {
  DATA_BLOCKING: "Daten blockieren den Handel",
  DATA_STALE: "Daten nicht aktuell",
}

type Check = { level: string; message: string }
export type ActionInputs = {
  now: number
  coach?: { matchday: { deadline: string } | null; lineupOpen: boolean; budget: number | null; checks: Check[]; at?: string | null } | null
  trader?: { at: string | null; paused?: boolean; blocked?: unknown[]; deadline_forecast?: { status: string; worst: number } | null } | null
  quality?: { at: string; areas: { key: string; label: string; status: string; safety: boolean }[] } | null
  market?: { id: string; lastName: string; ownBid: number | null; expiresAt: string | null }[] | null
  syncFailed?: { at: string | null } | null
  recommendations?: ServerRecommendation[] | null
}

const HOUR = 3_600_000

/** The deep link of a recommendation's target, its parameters as query string */
export function targetLink(target: { route: string; params: Record<string, string> }): string {
  const query = new URLSearchParams(target.params).toString()
  return query ? `${target.route}?${query}` : target.route
}

function item(id: string, code: string, priority: Priority, title: string, reason: string, at: string | null, link: string, linkLabel: string): ActionItem {
  return { id, code, priority, title, reason, at, link, linkLabel, evidence: null, blockedBy: [] }
}

/** Every source on its own; merged and ordered by `actions` */
function collect(input: ActionInputs): ActionItem[] {
  const out: ActionItem[] = []
  const { now, coach, trader, quality, market, syncFailed, recommendations } = input
  const coachAt = coach?.at ?? null
  for (const check of coach?.checks ?? []) {
    if (check.level !== "error" && check.level !== "warn") continue
    const priority: Priority = check.level === "error" ? 1 : 2
    if (check.message.startsWith("Budget negativ")) out.push(item("balance", "BALANCE_NEGATIVE", 1, "Kontostand ins Plus bringen", check.message, coachAt, "/spieltag", "Mein Team"))
    else if (check.message.startsWith("Nur ")) out.push(item("lineup-gaps", "LINEUP_GAPS", 1, "Startelf vervollständigen", check.message, coachAt, "/planer", "Aufstellung"))
    else if (check.message.startsWith("Die beste Elf")) out.push(item("better-eleven", "BETTER_ELEVEN", 2, "Bessere Elf möglich", check.message, coachAt, "/spieltag", "Mein Team"))
    else out.push(item(`check:${check.message}`, "LINEUP_CHECK", priority, "Startelf prüfen", check.message, coachAt, "/spieltag", "Mein Team"))
  }
  const deadline = coach?.matchday ? Date.parse(coach.matchday.deadline) : NaN
  if (coach?.lineupOpen && deadline > now && deadline - now <= 24 * HOUR) {
    const hours = Math.max(1, Math.round((deadline - now) / HOUR))
    out.push(item("deadline", "DEADLINE_SOON", 3, `Deadline in ${hours} Std.`, "Aufstellung und Kontostand bis zum Anpfiff prüfen.", coachAt, "/spieltag", "Mein Team"))
  }
  const forecast = trader?.deadline_forecast
  if (forecast?.status === "short") out.push(item("balance", "BALANCE_NEGATIVE", 1, "Kontostand ins Plus bringen", "Auch nach den geplanten Verkäufen bliebe zum Anpfiff ein Minus.", trader?.at ?? null, "/automatik", "Trader"))
  else if (forecast?.status === "needs_sales") out.push(item("balance", "SALES_NEEDED", 2, "Verkäufe vor dem Anpfiff nötig", "Gewinnen alle offenen Gebote, reicht der Kontostand nur mit Verkäufen.", trader?.at ?? null, "/automatik", "Trader"))
  if (trader?.paused) out.push(item("trader-paused", "TRADER_PAUSED", 3, "Gewinnhandel pausiert", "Wochen-Stop-Loss oder unzuverlässige Prognose.", trader.at, "/automatik", "Trader"))
  if (trader?.blocked?.length) out.push(item("trader-blocked", "TRADER_BLOCKED", 3, "Trader-Aktionen blockiert", `${trader.blocked.length} geplante Aktion(en) hat die Risikoprüfung abgelehnt.`, trader.at, "/automatik", "Trader"))
  const stale = (quality?.areas ?? []).filter((area) => area.safety && area.status !== "fresh")
  if (stale.length) out.push(item("data", "DATA_BLOCKING", 1, "Daten veraltet", `${stale.map((area) => area.label).join(", ")} nicht aktuell: der Trader bietet nicht auf Gewinn.`, quality?.at ?? null, "/status", "Status"))
  if (syncFailed) out.push(item("data", "SYNC_FAILED", 2, "Letzter Sync fehlgeschlagen", "Die angezeigten Daten können veraltet sein.", syncFailed.at, "/status", "Status"))
  for (const player of market ?? []) {
    const end = player.expiresAt ? Date.parse(player.expiresAt) : NaN
    if (player.ownBid != null && end > now && end - now <= HOUR) {
      out.push(item(`bid:${player.id}`, "BID_ENDING", 2, `Gebot auf ${player.lastName} endet bald`, `Noch ${Math.max(1, Math.round((end - now) / 60_000))} Min.: Gebot prüfen oder zurückziehen.`, null, "/markt", "Markt"))
    }
  }
  for (const rec of recommendations ?? []) {
    out.push({
      id: rec.id,
      code: rec.reason_code,
      priority: rec.priority,
      title: rec.title,
      reason: rec.reason,
      at: rec.as_of,
      link: rec.target ? targetLink(rec.target) : "/",
      linkLabel: rec.target?.label ?? "Öffnen",
      evidence: rec.evidence,
      blockedBy: rec.blocked_by,
    })
  }
  return out
}

/** Deduplicated by id (the most urgent wins, the other reasons and blockers are kept), most urgent first */
export function actions(input: ActionInputs): ActionItem[] {
  const merged = new Map<string, ActionItem>()
  for (const entry of collect(input)) {
    const known = merged.get(entry.id)
    if (!known) merged.set(entry.id, entry)
    else {
      const [first, second] = entry.priority < known.priority ? [entry, known] : [known, entry]
      const reason = first.reason.includes(second.reason) ? first.reason : `${first.reason} ${second.reason}`
      merged.set(entry.id, { ...first, reason, blockedBy: [...new Set([...first.blockedBy, ...second.blockedBy])] })
    }
  }
  return [...merged.values()].sort((a, b) => a.priority - b.priority || a.title.localeCompare(b.title, "de"))
}
