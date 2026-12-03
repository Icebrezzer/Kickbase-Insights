/**
 * The strategy studio's data (wave 8): feature flags, rules per player, the versioned configuration with
 * preview, activation, comparison and rollback, and the what-if planning. All per league.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useLeagueId } from "@/lib/league"
import { api } from "./client"
import { withLeague } from "./hooks"

export type FlagStage = "off" | "shadow" | "dry_run" | "live"
export type TraderFlags = Record<string, { stage: FlagStage; effective: FlagStage; text: string }>
export type PlayerRules = { rules: Record<string, string>; choices: Record<string, string> }
export type ConfigVersion = { version: number; active: boolean; created_at: string; created_by: string; note: string; schema_version: number }
export type StrategyConfigView = { active: ConfigVersion & { data: Record<string, unknown> }; history: ConfigVersion[] }
export type ConfigChange = { path: string; text: string; unit: string; before: unknown; after: unknown }
export type ConfigError = { path: string; message: string }
export type ConfigPreview = { base_version: number; valid: boolean; errors: ConfigError[]; changes: ConfigChange[] }
export type WhatIfAction = { kind: string; purpose: string; player_id: string; name: string; price: number; reason: string }
export type WhatIf = {
  inputs_at: string
  base_version: number
  actions_before: WhatIfAction[]
  actions_after: WhatIfAction[]
  changed_decisions: { id: string; name: string | null; before: string | null; after: string | null; decision_after: string | null }[]
  changes: ConfigChange[]
}

/** W15.23: buys with sales as a What-if, only computed while the flag is not off */
export type Combination = {
  buys: string[]
  sells: string[]
  points_gain: number
  cost: number
  proceeds: number
  net: number
  budget_after: number | null
  feasible: boolean
  blocked: string[]
}
export type Combinations = { stage: FlagStage; combinations: Combination[]; names: Record<string, string> }

/** W15.24: where the capital is; values in euros, shares of the total, unknown stays null */
export type CapitalView = {
  stage: FlagStage
  buckets?: { key: string; value: number | null; share: number | null }[]
  total?: number
  realized_per_euro_day?: number | null
  positions?: { player_id: string; paid: number; market_value: number; unrealized: number; days: number; per_euro_day: number | null; slow: boolean; in_eleven?: boolean }[]
  surplus?: string[]
  names?: Record<string, string>
}

/** W15.25: role and exit strategy per squad player from the latest round */
export type ExitTrigger = { code: string; text: string; at_value?: number; distance?: number; days_left?: number }
export type ExitPlans = {
  stage: FlagStage
  at?: string | null
  players?: { player_id: string; name: string | null; value: number | null; verdict: string | null; role: string; strategy: string; triggers: ExitTrigger[]; protected: boolean }[]
}

/** W15.26: findings only; nothing here changes a setting */
export type StrategyHealth = {
  stage: FlagStage
  state?: "ok" | "note" | "warn"
  findings?: { code: string; severity: "note" | "warn"; text: string; check: string }[]
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
})

function useLeague<T>(key: string, path: string) {
  const leagueId = useLeagueId()
  return useQuery({ queryKey: [key, leagueId], queryFn: () => api<T>(withLeague(path, leagueId)), enabled: leagueId !== null })
}

/** A change that every view of the trader depends on refreshes them all */
function useLeagueMutation<T, B>(path: string, method: string, refresh: string[]) {
  const leagueId = useLeagueId()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: B) => api<T>(withLeague(path, leagueId), json(method, body)),
    onSuccess: () => refresh.forEach((key) => client.invalidateQueries({ queryKey: [key] })),
  })
}

const AFTER_CONFIG = ["trader-config", "automation-settings", "trader", "trader-dashboard"]

export const useTraderFlags = () => useLeague<TraderFlags>("trader-flags", "/automation/trader/flags")
export const useSetTraderFlags = () =>
  useLeagueMutation<TraderFlags, { flags: Record<string, FlagStage>; confirm_live?: boolean }>("/automation/trader/flags", "PUT", [
    "trader-flags",
    "trader-dashboard",
    "trader-whatif",
    "trader-whatif-capital",
    "trader-whatif-exits",
    "trader-whatif-health",
  ])

/** W15.23–26: the What-if analyses share one key prefix, so a flag change refreshes them */
export const useStrategyHealth = () => useLeague<StrategyHealth>("trader-whatif-health", "/automation/trader/health")
export const useExitPlans = () => useLeague<ExitPlans>("trader-whatif-exits", "/automation/trader/exits")
export const useCapital = () => useLeague<CapitalView>("trader-whatif-capital", "/automation/trader/capital")
export const useCombinations = () => useLeague<Combinations>("trader-whatif", "/automation/trader/combinations")

export const usePlayerRules = () => useLeague<PlayerRules>("player-rules", "/automation/trader/player-rules")
export const useSetPlayerRules = () =>
  useLeagueMutation<PlayerRules, { rules: Record<string, string | null> }>("/automation/trader/player-rules", "PUT", ["player-rules"])

export const useStrategyConfig = () => useLeague<StrategyConfigView>("trader-config", "/automation/trader/config")
export const useConfigPreview = () => useLeagueMutation<ConfigPreview, { config: unknown }>("/automation/trader/config/preview", "POST", [])
export const useConfigActivate = () =>
  useLeagueMutation<ConfigVersion, { config: unknown; expected_version: number; note?: string }>("/automation/trader/config/activate", "POST", AFTER_CONFIG)
export const useConfigRollback = () =>
  useLeagueMutation<ConfigVersion, { version: number; expected_version: number }>("/automation/trader/config/rollback", "POST", AFTER_CONFIG)
export const useWhatIf = () => useLeagueMutation<WhatIf, { config: unknown }>("/automation/trader/whatif", "POST", [])

// ---------------------------------------------------------------------------
// Part 2 (waves 9-13): schema form, rules, version diff, shadow portfolios, learning, auctions
// ---------------------------------------------------------------------------

export type SchemaSetting = {
  path: string
  kind: "int" | "float" | "bool" | "choice"
  unit: string
  text: string
  default: number | boolean
  fixed: boolean
  min: number | null
  max: number | null
  choices: number[] | null
  option: string | null
}
export type TraderSchema = { schema_version: number; settings: SchemaSetting[] }
export type RuleCondition = { metric: string; op: string; value: number | string }
export type RuleAction = { set: string; value: number | boolean } | { notify: string }
export type StrategyRule = { id: string; when: RuleCondition[]; then: RuleAction[]; enabled?: boolean }
export type RuleTemplates = { metrics: Record<string, string>; targets: string[]; operators: string[]; templates: Record<string, StrategyRule> }
export type ConfigDiff = { from: ConfigVersion; to: ConfigVersion; changes: ConfigChange[] }

export type PortfolioMetrics = {
  days: number
  net_worth?: number
  change?: number
  change_pct?: number | null
  per_day?: number
  realized?: number
  book?: number
  capital_tied?: number
  max_drawdown?: number
  days_in_minus?: number
  win_rate?: number | null
  turnover?: number
  points?: number | null
  points_mean?: number
  unknown?: number
}
export type PortfolioComparison = {
  days: number
  mean_daily?: number
  ci_low?: number
  ci_high?: number
  total?: number
  ranked: boolean
  verdict: string
  days_in_minus?: { real: number; challenger: number }
  points_mean?: { real: number; challenger: number }
  limits?: string[]
}
export type Portfolio = {
  id: number
  kind: "shadow" | "real"
  name: string
  active: boolean
  started_at: string
  last_run_at: string | null
  budget: number
  config_changes: ConfigChange[]
  flags: Record<string, string>
  metrics: PortfolioMetrics
  comparison: PortfolioComparison | null
  open_bids: { player_id: string; bid: number; purpose: string }[]
}
export type PortfolioOverview = {
  portfolios: Portfolio[]
  limits: string[]
  presets: Record<string, string>
  max_portfolios: number
  min_days: number
  run_every_minutes: number
  flag: FlagStage
}

export type LearnedConfidence = {
  value: unknown
  n: number
  effective_n: number
  confidence: number
  trusted: boolean
  text: string
  classes?: { n: number; confidence: number; trusted: boolean }[]
}
export type CauseEvidence = {
  n: number
  effective_n: number
  missed_share: number | null
  median_net: number | null
  sources: Record<string, number>
  unfinanceable: number
  evidence?: Record<string, number>
}
export type LearningProposal = {
  id: string
  path: string
  before: number
  after: number
  benefit: string
  risk: string
  basis: { n?: number | null }
  auto_allowed: boolean
  config: Record<string, unknown>
  conflict?: boolean
  hint?: boolean
}
export type LearningOverview = {
  days: number | null
  min_days: number
  config_version: number
  confidence: Record<string, LearnedConfidence>
  margin_bias: { value: number; start: number; text: string } | null
  proposals: LearningProposal[]
  auto: {
    flag: FlagStage
    parameters: string[]
    step_share: number
    cooldown_days: number
    watch_days: number
    active: { path: string; before: number; after: number; at: string; from_version: number; to_version: number } | null
    pending?: { path: string } | null
    hold?: string | null
    log: { at: string; text: string }[]
  }
  evidence?: Record<string, CauseEvidence>
  observed?: { analysis: number; paper: number }
  flags: Record<string, FlagStage>
  model_versions: { key: string; at: string; min_margin: number | null; gain_ratio: number | null; version: number | null }[]
}

export type Opponent = {
  buyer: string
  name: string | null
  n: number
  share: number
  last: string
  recent_30_days: number
  profile: boolean
  median?: number
  p75?: number
}
export type TimingCell = { n: number; verdict: string; gap?: number; low?: number; high?: number }
export type AuctionStats = {
  all: { n: number; median: number | null }
  opponents: Opponent[]
  timing: { daypart: Record<string, TimingCell>; weekday: Record<string, TimingCell>; recommendations: string[]; note: string }
  sources?: {
    won_auctions: number
    no_buyer_confirmed: number
    analysed_with_winner: number
    analysed_unclear: number
    note: string
    evidence?: Record<string, number>
  }
}

export const useTraderSchema = () => useLeague<TraderSchema>("trader-schema", "/automation/trader/schema")
export const useRuleTemplates = () => useLeague<RuleTemplates>("rule-templates", "/automation/trader/rule-templates")
export function useConfigDiff(from: number | null, to: number | null) {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: ["trader-config-diff", leagueId, from, to],
    queryFn: () => api<ConfigDiff>(withLeague(`/automation/trader/config/diff?from_version=${from}&to_version=${to}`, leagueId)),
    enabled: leagueId !== null && from !== null && to !== null && from !== to,
  })
}

export const usePortfolios = () => useLeague<PortfolioOverview>("trader-portfolios", "/automation/trader/portfolios")
export const useCreatePortfolio = () =>
  useLeagueMutation<{ id: number; name: string }, { preset: string; name?: string }>("/automation/trader/portfolios", "POST", ["trader-portfolios"])
export function useStopPortfolio() {
  const leagueId = useLeagueId()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<{ stopped: number }>(withLeague(`/automation/trader/portfolios/${id}/stop`, leagueId), json("POST", {})),
    onSuccess: () => client.invalidateQueries({ queryKey: ["trader-portfolios"] }),
  })
}

export const useLearning = () => useLeague<LearningOverview>("trader-learning", "/automation/trader/learning")
export const useAcceptProposal = () =>
  useLeagueMutation<{ version: number; created_by: string }, { id: string; expected_version: number }>(
    "/automation/trader/learning/accept",
    "POST",
    [...AFTER_CONFIG, "trader-learning"],
  )
export const useReleaseHold = () =>
  useLeagueMutation<{ released: boolean }, Record<string, never>>("/automation/trader/learning/release-hold", "POST", ["trader-learning"])
export const useAuctionStats = () => useLeague<AuctionStats>("trader-auction-stats", "/automation/trader/auction-stats")
