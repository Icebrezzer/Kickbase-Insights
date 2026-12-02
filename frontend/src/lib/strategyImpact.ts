/**
 * W15.14: what a strategy change means before it is applied: unit, direction of risk, and conflicts
 * (settings that do nothing or that remove a protection). Pure, so it is tested without the page.
 */

type Options = Record<string, number | boolean>

/** +1: a higher value takes more risk; -1: a higher value is more careful; 0: neither */
const RISK: Record<string, 1 | -1 | 0> = {
  minGain: -1, maxCostPerPoint: 1, minAvgEdge: -1, minPlay: -1, lineupShare: 1, profitShare: 1, reserve: -1,
  coverMaxPrice: 1, dailyBids: 1, dailySales: 1, stopLoss: 1, sellWindow: 0, starterLock: -1, minRoi: -1,
  creditMode: 1, trailingStop: 1, positionStop: 1, maxHoldDays: 1, creditUtilization: 1,
}

const UNITS: Record<string, string> = {
  minGain: "Pkt.", maxCostPerPoint: "€", minAvgEdge: "%", minPlay: "%", lineupShare: "%", profitShare: "%", reserve: "€",
  coverMaxPrice: "€", dailyBids: "/Tag", dailySales: "/Tag", stopLoss: "€", sellWindow: "Min.", starterLock: "Min.",
  minRoi: "%", trailingStop: "%", positionStop: "%", maxHoldDays: "Tage", creditUtilization: "%",
}

const CREDIT = ["kein Kredit", "Kredit nur für Startelf und Ersatz", "Kredit auch für Gewinnhandel"]

export type Change = { key: string; before: string; after: string; risk: "mehr Risiko" | "weniger Risiko" | "neutral" }

function show(key: string, value: number | boolean | undefined): string {
  if (value === undefined) return "–"
  if (typeof value === "boolean") return value ? "an" : "aus"
  if (key === "creditMode") return CREDIT[value] ?? String(value)
  const unit = UNITS[key] ?? ""
  return `${value.toLocaleString("de-DE")}${unit ? (unit.startsWith("/") ? unit : ` ${unit}`) : ""}`
}

export function changes(before: Options, after: Options, keys: string[]): Change[] {
  return keys
    .filter((key) => after[key] !== undefined && after[key] !== before[key])
    .map((key) => {
      const direction = RISK[key] ?? 0
      const delta = Number(after[key]) - Number(before[key])
      return { key, before: show(key, before[key]), after: show(key, after[key]), risk: direction === 0 || delta === 0 ? "neutral" : direction * delta > 0 ? "mehr Risiko" : "weniger Risiko" }
    })
}

/** More riskier than more careful changes: the overall direction in words */
export function verdict(list: Change[]): string {
  const up = list.filter((c) => c.risk === "mehr Risiko").length
  const down = list.filter((c) => c.risk === "weniger Risiko").length
  if (up === 0 && down === 0) return "kein Einfluss auf das Risiko"
  if (up > down) return `insgesamt riskanter (${up} von ${list.length} Werten)`
  if (down > up) return `insgesamt vorsichtiger (${down} von ${list.length} Werten)`
  return "gemischt: teils riskanter, teils vorsichtiger"
}

/** Settings that would do nothing, or remove a protection, given the switches; shown before applying */
export function conflicts(options: Options, switches: { profit: boolean; live: boolean }): string[] {
  const out: string[] = []
  if (!switches.profit && Number(options.profitShare) > 0) out.push("Gewinnhandel ist ausgeschaltet: Rendite, Stop-Loss und Haltedauer wirken nicht.")
  if (switches.profit && Number(options.profitShare) === 0) out.push("Gewinnhandel ist an, hat aber 0 % Budget: es wird nie für Gewinn geboten.")
  if (Number(options.creditMode) > 0 && Number(options.creditUtilization) === 0) out.push("Kredit erlaubt, aber Kreditauslastung 0 %: der Kredit wird nie genutzt.")
  if (Number(options.creditMode) === 2 && Number(options.stopLoss) === 0) out.push("Kredit für Gewinnhandel ohne Wochen-Stop-Loss: Verluste werden nicht begrenzt.")
  if (Number(options.dailyBids) === 0) out.push("0 Gebote pro Tag: der Trader kann nichts kaufen, auch nicht für die Startelf.")
  if (switches.live && Number(options.reserve) === 0 && Number(options.creditMode) === 2) out.push("Live ohne Reserve und mit Kredit für Gewinnhandel: das Konto darf bis an die Kreditgrenze sinken.")
  return out
}
