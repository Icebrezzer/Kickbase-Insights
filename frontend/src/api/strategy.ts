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
  useLeagueMutation<TraderFlags, { flags: Record<string, FlagStage>; confirm_live?: boolean }>("/automation/trader/flags", "PUT", ["trader-flags", "trader-dashboard"])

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
