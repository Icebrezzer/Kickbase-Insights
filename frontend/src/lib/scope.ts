/**
 * W15.02: drafts, previews, simulations and confirmations belong to one user and one league. A value
 * remembers the scope it was made in and is only handed out again in that same scope, so a preview of
 * league A can never be applied to league B, even when both are at the same config version.
 */

export type Scoped<T> = { scope: string; value: T }

/** One key per user and league */
export const scopeKey = (userId: string | null | undefined, leagueId: string | null | undefined) => `${userId ?? "-"}:${leagueId ?? "-"}`

export const scoped = <T>(scope: string, value: T): Scoped<T> => ({ scope, value })

/** The value, but only in the scope it was made in */
export function inScope<T>(entry: Scoped<T> | null | undefined, scope: string): T | null {
  return entry && entry.scope === scope ? entry.value : null
}
