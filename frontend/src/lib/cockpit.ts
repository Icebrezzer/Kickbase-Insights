/** W15.22: words for the multi-league cockpit. Inactive leagues are shown and marked, never hidden. */

export const MODE_LABEL: Record<string, string> = { off: "Trader aus", dry_run: "Probelauf", live: "Live" }

type Row = { inactive: boolean; mode: string; attention: string[]; dataStale?: string[] }

/** Active leagues with something to do first, inactive ones last; the order of the user otherwise */
export function ordered<T extends Row>(rows: T[]): T[] {
  const rank = (row: T) => (row.inactive ? 2 : row.attention.length ? 0 : 1)
  return rows.map((row, index) => ({ row, index })).sort((a, b) => rank(a.row) - rank(b.row) || a.index - b.index).map((x) => x.row)
}

export function stateText(row: Row): string {
  if (row.inactive) return "Für dich inaktiv"
  if (row.attention.length) return row.attention.join(" · ")
  return "Nichts offen"
}
