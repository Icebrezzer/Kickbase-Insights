/**
 * W18: Trading Intelligence, GET /trading-intelligence (docs/intelligence/CONTRACTS.md, contract_version 1).
 * Read-only shadow analysis per league: nothing here places, stores or changes a bid or a sale.
 */

import { useQuery } from "@tanstack/react-query"
import { useLeagueId } from "@/lib/league"
import { ApiError, api } from "./client"
import { withLeague } from "./hooks"

export type MarketPhaseKey = "between_matchdays" | "pre_matchday" | "matchday" | "post_matchday" | "unknown"

export type MarketPhase = {
  phase: MarketPhaseKey
  evidence: "computed" | "unknown"
  as_of: string | null
  next_kickoff: string | null
  hours_to_next_kickoff: number | null
  matches_total: number | null
  matches_started: number | null
  matches_finished: number | null
  matches_pending: number | null
}

export type Concentration = {
  hhi: number | null
  top_share: number | null
  known_value_share: number | null
  unknown_value_share: number | null
  groups: { id: string; value: number; share: number }[]
}

export type PortfolioRisk = {
  status: "ready" | "unknown"
  market_value: number | null
  holdings: number
  player_concentration: Concentration
  team_concentration: Concentration
  position_concentration: Concentration
  availability: {
    unlikely_play_threshold: number
    low_probability_value_share: number | null
    unknown_probability_value_share: number | null
    known_value_weighted_play_probability: number | null
  }
}

export type CapitalAllocation = {
  status: "ready" | "unknown" | "reserve_unmet"
  budget: number | null
  reserve: number
  available: number | null
  reserve_shortfall: number | null
  allocated: number | null
  remaining: number | null
  risk_adjusted_points: number | null
  selected: { player_id: string; cost: number; expected_points: number; play_probability: number; risk: number }[]
}

export type CapitalEfficiency = {
  status: "ready" | "unknown"
  risk_adjusted_points_per_million: number | null
  capital_utilization: number | null
  unallocated: number | null
}

export type TradePriority = {
  priority: number
  player_id: string
  cost: number
  risk_adjusted_points: number | null
  risk_adjusted_points_per_million: number | null
  team_hhi_after: number | null
  position_hhi_after: number | null
  concentration_delta: number | null
  selected_for_shadow: boolean
  shadow_only: true
}

export type ExitOption = {
  player_id: string
  replacement_id: string
  reason_code: string
  sale_proceeds: number | null
  replacement_cost: number | null
  budget_after: number | null
  risk_adjusted_points_before: number | null
  risk_adjusted_points_after: number | null
  risk_adjusted_points_gain: number | null
  efficiency_before: number | null
  efficiency_after: number | null
  portfolio_risk_after: unknown
  selected: boolean
  shadow_only: true
}

export type ExitOptimization = {
  status: "ready" | "unknown"
  shadow_only: true
  mutually_exclusive: true
  budget: number | null
  reserve: number
  sale_ratio: number
  portfolio_risk_before: unknown
  options: ExitOption[]
  skipped: { player_id: string; reason_code: string }[]
}

export type TradingIntelligence = {
  contract_version: number
  league_id: string
  as_of: string
  stage: "shadow"
  shadow_only: true
  names: Record<string, string>
  market_phase: MarketPhase
  portfolio_risk: PortfolioRisk
  capital_allocation: CapitalAllocation
  capital_efficiency: CapitalEfficiency
  trade_priorities: TradePriority[]
  exit_optimization: ExitOptimization
}

/** The route arrives with W18.09; until then a 404 means "not available yet" and is not retried */
export const notAvailable = (error: unknown) => error instanceof ApiError && error.status === 404

export function useTradingIntelligence() {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: ["trading-intelligence", leagueId],
    queryFn: () => api<TradingIntelligence>(withLeague("/trading-intelligence", leagueId)),
    enabled: leagueId !== null,
    staleTime: 60_000,
    retry: (count, error) => !notAvailable(error) && count < 2,
  })
}
