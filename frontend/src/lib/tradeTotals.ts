import type { Manager, Turnover } from "../api/types"

type Sale = Pick<Turnover, "managerId" | "starter" | "profit" | "manager">

export function tradeTotals(managers: Pick<Manager, "id" | "name" | "isSelf">[], sales: Sale[]) {
  const groups = new Map(managers.map(m => [m.id, { ...m, gains: 0, losses: 0, count: 0, excluded: 0 }]))
  let unmatched = 0
  for (const sale of sales) {
    if (sale.managerId && !groups.has(sale.managerId)) {
      groups.set(sale.managerId, { id: sale.managerId, name: sale.manager, isSelf: false, gains: 0, losses: 0, count: 0, excluded: 0 })
    }
    const row = sale.managerId ? groups.get(sale.managerId) : undefined
    if (!row) { unmatched++; continue }
    if (sale.starter || sale.profit == null) { row.excluded++; continue }
    row.count++
    if (sale.profit > 0) row.gains += sale.profit
    else row.losses += sale.profit
  }
  const rows = [...groups.values()].map(m => ({ ...m, net: m.count ? m.gains + m.losses : null }))
  rows.sort((a, b) => Number(a.net == null) - Number(b.net == null) || (b.net ?? 0) - (a.net ?? 0) || a.name.localeCompare(b.name, "de"))
  return { rows, unmatched }
}
