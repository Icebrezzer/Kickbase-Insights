export type Portrait = {
  team: string; number?: number | null; revision?: string; local?: string; backup?: string | null
  missing?: boolean; pool?: boolean; stale?: boolean; checked?: boolean
}
export type PortraitIndex = { players: Record<string, Portrait>; demo: boolean; total: number; bytes: number }

export function portraitSources(id: string | undefined, src: string | null, row: Portrait | undefined,
  league: string | null, demo: boolean, cdn: (path: string) => string | null) {
  const valid = id && /^[0-9]+$/.test(id)
  const local = valid && row?.local && league ? `/api/portraits/${id}?league=${encodeURIComponent(league)}&v=${encodeURIComponent(row.local)}` : null
  const primary = src && row?.revision && !src.includes("?") && src.startsWith("https://kickbase.b-cdn.net/")
    ? src + "?v=" + row.revision : src
  const preferred = row?.missing || row?.stale || row?.pool || !src
  const paths = [preferred && local, !row?.missing && primary, local, row?.backup && cdn(row.backup)]
  if (valid && !demo && !row?.missing) {
    for (const pool of ["playersbig", "players"]) {
      const url = cdn(`pool/${pool}/${id}.png`)
      if (url !== src) paths.push(url)
    }
  }
  return [...new Set(paths.filter((s): s is string => !!s))]
}
