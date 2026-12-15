/**
 * W15.18: the daily action center. One prioritized, deduplicated list from what the app already knows:
 * deadline and lineup (coach), balance, the trader, the data quality and the transfer market. Every entry
 * has a reason, a priority, the time of its data and where to act. Nothing is executed from here.
 *
 * W16.06: the server's recommendations (W16.04, docs/intelligence/CONTRACTS.md) join the list. Every entry
 * carries the stable reason code of the contract, so the same problem found by the browser and by the
 * server is one entry. No rule is decided here beyond what W15.18 already derived from the sources.
 */

import type { BuyOption, Coach } from "../api/types"

type BalanceForecast = { status: string; worst: number; after_sales?: number | null }

export function forecastReason(forecast: BalanceForecast): string {
  if (forecast.status === "ok") return "Auch bei allen Zuschlägen bleibt die Reserve gedeckt."
  if (forecast.status === "needs_sales") return "Bei allen Zuschlägen sichern erst Verkäufe die geplante Reserve."
  if (forecast.after_sales == null) return "Bei allen Zuschlägen fehlt Geld zur Reserve. Ob die geplanten Verkäufe reichen, ist offen."
  return forecast.after_sales < 0
    ? "Bei allen Zuschlägen bliebe selbst nach den möglichen Verkäufen ein Minus."
    : "Bei allen Zuschlägen bleibt das Konto nach möglichen Verkäufen im Plus oder bei null. Die Reserve wird aber unterschritten."
}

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
  coach?: Partial<Pick<Coach, "squad" | "rescue" | "bestFormation" | "lineupSource">> & { matchday: { deadline: string } | null; lineupOpen: boolean; budget: number | null; checks: Check[]; at?: string | null } | null
  buys?: BuyOption[]
  needs?: { label: string; state: string; missing: number }[]
  trader?: { at: string | null; paused?: boolean; blocked?: unknown[]; deadline_forecast?: BalanceForecast | null } | null
  quality?: { at: string; areas: { key: string; label: string; status: string; safety: boolean }[] } | null
  market?: { id: string; lastName: string; ownBid: number | null; price?: number | null; sellerId?: string | null; listedAt?: string | null; ownClubFull?: boolean; expiresAt: string | null }[] | null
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
  const currency = (n: number) => n.toLocaleString("de-DE") + " €"
  const squad = coach?.squad ?? []
  const rescue = coach?.rescue
  const sales = rescue?.sales.map(id => squad.find(p => p.id === id)?.lastName).filter(Boolean) ?? []
  const reliable = !syncFailed && !quality?.areas.some(a => ["squad", "budget", "deadline"].includes(a.key) && a.status !== "fresh")
  const saleTip = !reliable ? "" : rescue && sales.length && sales.length === rescue.sales.length && rescue.enough
    ? ` Verkauf von ${sales.join(", ")} prüfen. Voraussichtlich bleiben ${currency(rescue.budgetAfter)} bei rund ${Math.round(rescue.expectedLoss)} Punkten Verlust.`
    : rescue && !rescue.enough ? " Die vorgeschlagenen Verkäufe reichen nicht aus. Prüfe auch offene Gebote." : ""
  const add = squad.filter(p => p.inBest && !p.inLineup).map(p => p.lastName)
  const drop = squad.filter(p => !p.inBest && p.inLineup).map(p => p.lastName)
  const swap = reliable && add.length && coach?.lineupOpen && coach.lineupSource === "kickbase" && (coach.budget ?? -1) >= 0
    ? ` ${coach.bestFormation || "Startelf"} testen mit ${add.join(", ")}${drop.length ? " statt " + drop.join(", ") : ""}.` : ""
  const hasGap = coach?.checks.some(c => c.message.startsWith("Nur "))
  for (const check of coach?.checks ?? []) {
    if (check.level !== "error" && check.level !== "warn") continue
    const priority: Priority = check.level === "error" ? 1 : 2
    if (check.message.startsWith("Budget negativ")) out.push(item("balance", "BALANCE_NEGATIVE", 1, "Kontostand ins Plus bringen", check.message + saleTip, coachAt, "/spieltag", "Mein Team"))
    else if (check.message.startsWith("Nur ")) out.push(item("lineup-gaps", "LINEUP_GAPS", 1, "Startelf vervollständigen", check.message + swap, coachAt, "/planer", "Aufstellung"))
    else if (check.message.startsWith("Die beste Elf")) out.push(item("better-eleven", "BETTER_ELEVEN", 2, "Bessere Elf möglich", check.message + (hasGap ? "" : swap), coachAt, "/spieltag", "Mein Team"))
    else out.push(item(`check:${check.message}`, "LINEUP_CHECK", priority, "Startelf prüfen", check.message, coachAt, "/spieltag", "Mein Team"))
  }
  const deadline = coach?.matchday ? Date.parse(coach.matchday.deadline) : NaN
  if (coach?.lineupOpen && deadline > now && deadline - now <= 24 * HOUR) {
    const minutes = Math.ceil((deadline - now) / 60_000)
    const remaining = minutes < 60 ? `${minutes} Min.` : `${Math.floor(minutes / 60)} Std. ${minutes % 60} Min.`
    out.push(item("deadline", "DEADLINE_SOON", minutes <= 60 ? 1 : 3, `Deadline in ${remaining}`, "Aufstellung und Kontostand bis zum Anpfiff prüfen.", coachAt, "/spieltag", "Mein Team"))
  }
  const forecast = trader?.deadline_forecast
  if (forecast?.status === "short" || forecast?.status === "needs_sales") {
    const short = forecast.status === "short"
    const deficit = forecast.worst < 0 && short
    out.push(item("balance", deficit ? "BALANCE_NEGATIVE" : "SALES_NEEDED", deficit ? 1 : 2,
      deficit ? "Mögliches Minus absichern" : "Budgetreserve sichern", forecastReason(forecast), trader?.at ?? null, "/automatik", "Trader"))
  }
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
  if (reliable && quality?.areas.some(a => a.key === "squad" && a.status === "fresh")) {
    const gaps = input.needs?.filter(p => p.state === "gap" && p.missing > 0) ?? []
    const thin = input.needs?.filter(p => p.state === "thin") ?? []
    if (gaps.length) {
      out.push(item("position-gap", "POSITION_GAP", 2, "Startplätze absichern",
        `Für die geplante Formation fehlen Spieler in folgenden Bereichen: ${gaps.map(p => p.label + " (" + p.missing + ")").join(", ")}. Prüfe zuerst eine andere Formation, danach den Markt.`,
        quality.at, "/planer", "Formation prüfen"))
    } else if (thin.length && (coach?.budget ?? -1) >= 0) {
      out.push(item("position-thin", "POSITION_THIN", 3, "Reserve einplanen",
        `Ohne Ersatz bei einem Ausfall: ${thin.map(p => p.label).join(", ")}. Beobachte günstige Alternativen für diese Positionen.`,
        quality.at, "/markt", "Markt prüfen"))
    }
  }
  const available = (coach?.budget ?? 0) - (market ?? []).reduce((total, p) => total + (p.ownBid ?? 0), 0)
  const fresh = ["squad", "budget", "market", "deadline"].every(key => quality?.areas.some(a => a.key === key && a.status === "fresh"))
  if (fresh && !syncFailed && !stale.length && coach?.lineupOpen && deadline > now && available > 0 &&
      !["short", "needs_sales"].includes(forecast?.status ?? "") && !recommendations?.some(r => r.blocked_by.length || r.id === "balance")) {
    const listed = new Map(market?.map(p => [p.id, p]))
    const best = input.buys?.filter(o => {
      const p = listed.get(o.player.id)
      const end = Date.parse(p?.expiresAt ?? "")
      return p && p.ownBid == null && !p.ownClubFull && !o.blocked && o.starter && o.pointsGain > 0 &&
        o.bid > 0 && o.bid <= available && o.bid >= (p.price ?? 0) && end > now && end < deadline &&
        p.expiresAt === o.player.expiresAt && p.sellerId === o.player.sellerId && p.listedAt === o.player.listedAt
    }).sort((a, b) => b.pointsGain - a.pointsGain || a.bid - b.bid)[0]
    if (best) {
      const step = item("market-upgrade", "MARKET_UPGRADE", 3, `${best.player.lastName} für die Startelf prüfen`,
        `Im ${best.formation ?? "Team"}${best.replaces.length ? " statt " + best.replaces.join(", ") : ""} voraussichtlich +${best.pointsGain.toLocaleString("de-DE")} Punkte. Bei ${currency(best.bid)} Gebot bleiben nach offenen Geboten ${currency(available - best.bid)}.`,
        best.player.marketCheckedAt, "/markt", "Kauf prüfen")
      out.push({ ...step, evidence: "estimated" })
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
  const entries = [...merged.values()]
  const checks = entries.filter(a => a.code === "LINEUP_CHECK" && a.id.startsWith("check:"))
  if (checks.length > 1) {
    const first = checks[0]
    first.priority = checks.some(a => a.priority === 1) ? 1 : 2
    first.title = `Startelf prüfen · ${checks.length} Spieler`
    first.reason = checks.map(a => a.reason).join("\n")
    for (const other of checks.slice(1)) merged.delete(other.id)
  }
  const rank = (a: ActionItem) => a.id === "balance" ? 0 : a.code === "LINEUP_CHECK" ? 1 : 2
  return [...merged.values()].sort((a, b) => a.priority - b.priority || rank(a) - rank(b) || a.title.localeCompare(b.title, "de"))
}
