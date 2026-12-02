/**
 * W15.16: one vocabulary for the states of shown data. Every state has a word and an icon, never only a
 * colour: loading, empty, error, stale, paused, unknown, demo.
 */

export type UiState = "loading" | "empty" | "error" | "stale" | "paused" | "unknown" | "demo"

export const STATE_LABEL: Record<UiState, string> = {
  loading: "Wird geladen",
  empty: "Keine Einträge",
  error: "Fehler",
  stale: "Veraltet",
  paused: "Pausiert",
  unknown: "Unbekannt",
  demo: "Demo",
}

type Area = { key: string; label: string; status: string; safety: boolean; age_minutes: number | null }

/** The notice above every page when the league's data is outdated: safety-relevant areas first */
export function staleNotice(areas: Area[] | undefined): string | null {
  const behind = (areas ?? []).filter((area) => area.status !== "fresh" && ["deadline", "squad", "market"].includes(area.key))
  if (!behind.length) return null
  const age = behind.map((area) => area.age_minutes).find((minutes) => minutes != null)
  const since = age == null ? "noch nie synchronisiert" : `letzter vollständiger Stand vor ${age >= 120 ? `${Math.round(age / 60)} Std.` : `${age} Min.`}`
  const names = [...new Set(behind.map((area) => area.label))].join(", ")
  const trader = behind.some((area) => area.safety) ? " Der Trader bietet bis dahin nicht auf Gewinn." : ""
  return `${names}: ${since}${since.endsWith(".") ? "" : "."}${trader}`
}
