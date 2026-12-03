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

/** W16.07: open recommendations of a league in words, most urgent first; "" when nothing is open or unknown */
export function recommendationText(counts: Partial<Record<"1" | "2" | "3", number>> | undefined): string {
  if (!counts) return ""
  const parts: string[] = []
  if (counts["1"]) parts.push(`${counts["1"]} dringend`)
  if (counts["2"]) parts.push(`${counts["2"]} wichtig`)
  if (counts["3"]) parts.push(`${counts["3"]} ${counts["3"] === 1 ? "Hinweis" : "Hinweise"}`)
  return parts.join(" · ")
}

/** W16.07: the league's Manager DNA in words; an unsaved DNA is named, not hidden */
export function dnaText(dna: { stored: boolean; label: string; goal_label: string } | undefined): string {
  if (!dna) return ""
  return dna.stored ? `${dna.label} · ${dna.goal_label}` : "Manager-DNA offen"
}
