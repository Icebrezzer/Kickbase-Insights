/**
 * W16: Manager Intelligence data. Manager DNA (W16.02), its mapping onto the strategy (W16.03) and the
 * recommendations (W16.04). Shapes as in docs/intelligence/CONTRACTS.md. All per league.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useLeagueId } from "@/lib/league"
import { api } from "./client"
import { withLeague } from "./hooks"
import type { ConfigError } from "./strategy"

export type Dna = { dna_version: number; goal: string; risk: number; points_focus: number; capital_growth: number; squad_stability: number }
export type TraitKey = "risk" | "points_focus" | "capital_growth" | "squad_stability"
export type DnaTrait = { key: TraitKey; label: string; low: string; high: string; text: string; min: number; max: number; default: number }
export type DnaSchema = {
  dna_version: number
  goals: { key: string; label: string }[]
  traits: DnaTrait[]
  presets: { key: string; label: string; dna: Dna }[]
  mapped: { path: string; trait: TraitKey; inverse: boolean }[]
  not_mapped: string[]
}
export type DnaConflict = { code: string; text: string; paths?: string[] }
export type DnaView = {
  version: number
  stored: boolean
  dna: Dna
  label: string
  conflicts: DnaConflict[]
  history: { version: number; created_at: string; created_by: string; note: string; active: boolean }[]
}
export type DnaChange = {
  path: string
  text: string
  unit: string
  before: unknown
  after: unknown
  trait: TraitKey
  riskier: boolean
  overrides_manual: boolean
}
export type DnaMapping = {
  base_version: number
  config: Record<string, unknown> | null
  valid: boolean
  errors: ConfigError[]
  changes: DnaChange[]
  conflicts: DnaConflict[]
  not_mapped: string[]
}

export type EvidenceLevel = "confirmed" | "computed" | "estimated" | "unknown"
export type RecommendationTarget = { route: string; params: Record<string, string>; label: string }
export type Recommendation = {
  contract_version: number
  id: string
  scope: { user_id: string; league_id: string; season: string | null }
  kind: string
  reason_code: string
  priority: 1 | 2 | 3
  title: string
  reason: string
  as_of: string | null
  valid_until: string | null
  evidence: EvidenceLevel
  expected_effect: { money: number | null; points: number | null } | null
  uncertainty: string | null
  alternatives: { title: string; reason: string; target: RecommendationTarget }[]
  blocked_by: string[]
  depends_on: string[]
  config_version: number | null
  dna_version: number | null
  target: RecommendationTarget | null
}

const json = (method: string, body: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })

export function useDnaSchema() {
  return useQuery({ queryKey: ["manager-dna-schema"], queryFn: () => api<DnaSchema>("/manager-dna/schema"), staleTime: Infinity })
}

export function useManagerDna() {
  const leagueId = useLeagueId()
  return useQuery({ queryKey: ["manager-dna", leagueId], queryFn: () => api<DnaView>(withLeague("/manager-dna", leagueId)), enabled: leagueId !== null })
}

export function useRecommendations() {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: ["recommendations", leagueId],
    queryFn: () => api<Recommendation[]>(withLeague("/recommendations", leagueId)),
    enabled: leagueId !== null,
    staleTime: 60_000,
  })
}

/** Saving is versioned: a 409 means another tab or device saved first */
export function useSaveDna() {
  const leagueId = useLeagueId()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { dna: Dna; expected_version: number; created_by?: "editor" | "preset"; note?: string }) =>
      api<DnaView>(withLeague("/manager-dna", leagueId), json("PUT", body)),
    onSettled: () => ["manager-dna", "cockpit", "recommendations"].forEach((key) => client.invalidateQueries({ queryKey: [key] })),
  })
}

/** A preview only: nothing is stored or activated */
export function useDnaMapping() {
  const leagueId = useLeagueId()
  return useMutation({ mutationFn: (dna: Dna) => api<DnaMapping>(withLeague("/manager-dna/mapping", leagueId), json("POST", { dna })) })
}

/** W17.01-W17.04: shapes of GET /api/squad-intelligence (docs/intelligence/CONTRACTS.md) */
export type SquadWeakness = { code: string; severity: 1 | 2 | 3; text: string; position?: number; team_id?: string; players?: string[] }
export type SquadForecast = { matchdays: number; points: number | null; per_matchday: number | null; missing_matches: number; complete: boolean }
export type SquadTarget = {
  player_id: string
  position: number
  team_id: string | null
  tier: 0 | 1 | 2 | 3
  reasons: string[]
  points: number | null
  gain: number | null
  price: number | null
  listed: boolean
  priority: number | null
  play_probability: number | null
  gain_per_million: number | null
}
/** W17.05: one step per weak spot, with the best matching known target */
export type SquadDevelopmentPlan = {
  horizon: number
  budget: number | null
  steps: { rank: number; code: string; position: number | null; reason: string; target_ids: string[]; estimated_gain: number | null; estimated_cost: number | null }[]
  assumptions: string[]
}
/** W17.06: buy/sell what-if chains for the next matchday (W15.23 bounds), nothing is executed */
export type SquadTransferChains = {
  horizon: number
  blocked: string[]
  excluded_targets: { player_id: string; reasons: string[] }[]
  scenarios: {
    rank: number
    buy_ids: string[]
    sell_ids: string[]
    total_cost: number | null
    sale_proceeds: number | null
    net_cost: number | null
    expected_gain: number | null
    budget_after: number | null
    budget_status: "within_budget" | "over_budget" | "unknown"
    feasible: boolean
    blocked: string[]
  }[]
  assumptions: string[]
}
export type SquadIntelligence = {
  assessment: {
    formation: string
    eleven: string[]
    empty_slots: number
    points: number
    reliability: { mean_play_probability: number | null; unsure: string[]; unknown: number }
    coverage: { position: number; available: number; needed: number; state: "gap" | "thin" | "ok" }[]
    value: { squad: number; eleven: number; bench_share: number | null; points_per_million: number | null }
    certainty: "hoch" | "mittel" | "niedrig" | "unbekannt"
    thin_data: string[]
  }
  weaknesses: SquadWeakness[]
  forecast: SquadForecast[]
  targets: SquadTarget[]
  development_plan: SquadDevelopmentPlan
  transfer_chains: SquadTransferChains
  rank_horizon: number
  assumptions: string[]
  names: Record<string, string>
  teams: Record<string, string>
  at: string
}

export function useSquadIntelligence() {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: ["squad-intelligence", leagueId],
    queryFn: () => api<SquadIntelligence>(withLeague("/squad-intelligence", leagueId)),
    enabled: leagueId !== null,
    staleTime: 60_000,
  })
}
