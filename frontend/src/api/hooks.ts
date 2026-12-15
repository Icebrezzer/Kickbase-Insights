import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useMemo, useState } from "react"
import { useLeagueId } from "@/lib/league"
import { SaveQueue } from "@/lib/saveQueue"
import { api, ApiError } from "./client"
import type {
  AutomationEvent,
  AutomationSettings,
  BidResult,
  BuyOption,
  CockpitLeague,
  Learning,
  ManagerDetail,
  Rivals,
  SquadPlan,
  Coach,
  ForecastQuality,
  LineupApplied,
  PushKey,
  ScoutRun,
  SellResult,
  Trader,
  TraderOptions,
  Battle,
  FairValues,
  Fixtures,
  Lineups,
  Live,
  LivePlayer,
  Manager,
  MarketPlayer,
  MatchdayCharts,
  Me,
  Overpay,
  Player,
  PlayerDetail,
  PlayerMatches,
  RevenueChart,
  Status,
  SyncRun,
  SyncTrigger,
  Team,
  Transfer,
  Turnover,
  WatchedPlayer,
} from "./types"

/** Adds the selected league to an API path */
export function withLeague(path: string, leagueId: string | null): string {
  if (!leagueId) return path
  return `${path}${path.includes("?") ? "&" : "?"}league=${encodeURIComponent(leagueId)}`
}

// ---------------------------------------------------------------------------
// Account
// ---------------------------------------------------------------------------

export const useMe = () =>
  useQuery({
    queryKey: ["me"],
    queryFn: () => api<Me>("/auth/me"),
    retry: false,
    staleTime: 5 * 60_000,
  })

export function useLogin() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (credentials: { email: string; password: string }) =>
      api<Me>("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(credentials),
      }),
    onSuccess: (me) => {
      // Nothing of a previous user may survive the switch
      client.clear()
      client.setQueryData(["me"], me)
    },
  })
}

export function useLogout() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    onSuccess: () => {
      client.clear()
      client.setQueryData(["me"], null)
    },
  })
}

export function useLeaguePreference() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...settings }: { id: string; inactive?: boolean; analysisSquadLimit?: number; analysisClubLimit?: number }) =>
      api<Me>(withLeague("/leagues/preference", id), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(settings),
      }),
    onSuccess: (me) => {
      client.setQueryData(["me"], me)
      void client.invalidateQueries()
    },
  })
}

export function useWealthChart() {
  return useLeagueQuery<RevenueChart>(["wealth"], "/charts/wealth")
}

// ---------------------------------------------------------------------------
// League data
// ---------------------------------------------------------------------------

/** A query against the selected league. The league is part of the key, so switching refetches. */
function useLeagueQuery<T>(key: unknown[], path: string, options: { refetchInterval?: number | false; staleTime?: number } = {}) {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: [...key, leagueId],
    queryFn: () => api<T>(withLeague(path, leagueId)),
    enabled: leagueId !== null,
    ...options,
  })
}

export function useStatus() {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: ["status", leagueId],
    queryFn: () => api<Status>(withLeague("/status", leagueId)),
    // Poll quickly while a sync runs, so the UI picks up the fresh data right away
    refetchInterval: (query) => (query.state.data?.sync.running ? 3_000 : 30_000),
    staleTime: 5_000,
  })
}

export const useTeams = () => useLeagueQuery<Team[]>(["teams"], "/teams")
export const usePlayers = () => useLeagueQuery<Player[]>(["players"], "/players")
export const usePortraits = () => useLeagueQuery<import("@/lib/portraits").PortraitIndex>(
  ["portraits"], "/portraits", { staleTime: 300_000, refetchInterval: 900_000 },
)
export const useMarket = () => useLeagueQuery<MarketPlayer[]>(["market"], "/market", { refetchInterval: 60_000 })
export const useManagers = () => useLeagueQuery<Manager[]>(["managers"], "/managers")
export const useBattles = () => useLeagueQuery<Battle[]>(["battles"], "/battles")
export const useTransfers = () => useLeagueQuery<Transfer[]>(["transfers"], "/transfers")
export const useTurnovers = () => useLeagueQuery<Turnover[]>(["turnovers"], "/turnovers")
export const useOverpay = () => useLeagueQuery<Overpay>(["overpay"], "/overpay")
export const useFairValues = () => useLeagueQuery<FairValues>(["fair-value"], "/fair-value")
export const useRevenueChart = () => useLeagueQuery<RevenueChart>(["charts", "revenue"], "/charts/revenue")
export const useMatchdayCharts = () => useLeagueQuery<MatchdayCharts>(["charts", "matchdays"], "/charts/matchdays")
export const useSyncRuns = () => useLeagueQuery<SyncRun[]>(["sync-runs"], "/sync/runs", { refetchInterval: 30_000 })
export const useFixtures = (day?: number) =>
  useLeagueQuery<Fixtures>(["fixtures", day ?? "current"], day ? `/fixtures?day=${day}` : "/fixtures")
export const useLineups = () => useLeagueQuery<Lineups>(["lineups"], "/lineups", { staleTime: 120_000 })
/**
 * Live points. Kickbase only has new ones while a match runs, so only then the page refreshes every minute.
 * Otherwise the server keeps its last answer without asking Kickbase, and is only checked now and then to notice the kick-off.
 * `runningIntervalMs` is how often to ask while a match runs, the server still asks Kickbase at most every `cacheSeconds`.
 */
export function useLive(autoRefresh: boolean, runningIntervalMs = 60_000) {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: ["live", leagueId],
    queryFn: () => api<Live>(withLeague("/live", leagueId)),
    enabled: leagueId !== null,
    refetchInterval: (query) => (!autoRefresh ? false : query.state.data?.matchRunning ? runningIntervalMs : 5 * 60_000),
    staleTime: 30_000,
  })
}

/** Asks Kickbase for new live points right away, also when no match runs */
export function useRefreshLive() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  return useMutation({
    mutationFn: () => api<Live>(withLeague("/live?refresh=true", leagueId)),
    onSuccess: (live) => client.setQueryData(["live", leagueId], live),
  })
}

const playerMatchesQuery = (id: string | null, leagueId: string | null) => ({
  queryKey: ["player-matches", id, leagueId],
  queryFn: () => api<PlayerMatches>(withLeague(`/players/${id}/matches`, leagueId)),
  enabled: id !== null && leagueId !== null,
  staleTime: 5 * 60_000,
})

/** A player's matches of the current season, fetched from Kickbase when the player screen opens */
export function usePlayerMatches(id: string | null) {
  return useQuery(playerMatchesQuery(id, useLeagueId()))
}

/** The matches of several players at once, for the comparison */
export function usePlayerMatchesList(ids: string[]) {
  const leagueId = useLeagueId()
  return useQueries({ queries: ids.map((id) => playerMatchesQuery(id, leagueId)) })
}

/** Places, changes and withdraws offers at Kickbase, in the name of whoever is logged in */
export function useBid() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  // The new offer shows on the market and in the budget figures right away
  const refresh = () =>
    Promise.all(["market", "managers"].map((key) => client.invalidateQueries({ queryKey: [key] })))
  const place = useMutation({
    mutationFn: ({ playerId, price }: { playerId: string; price: number }) =>
      api<BidResult>(withLeague(`/market/${playerId}/bid`, leagueId), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ price }),
      }),
    onSuccess: refresh,
  })
  const withdraw = useMutation({
    mutationFn: (playerId: string) =>
      api<BidResult>(withLeague(`/market/${playerId}/bid`, leagueId), { method: "DELETE" }),
    onSuccess: refresh,
  })
  return { place, withdraw }
}

/** Live points of any player of the matchday, for the search on the live page. Refreshed only while a match runs. */
export function useLivePlayer(id: string | null, matchRunning: boolean, day: number | null) {
  const leagueId = useLeagueId()
  return useQuery({
    queryKey: ["live-player", id, leagueId, day],
    queryFn: () => api<LivePlayer>(withLeague(`/live/players/${id}`, leagueId)),
    enabled: id !== null && leagueId !== null,
    refetchInterval: matchRunning ? 60_000 : false,
    refetchOnWindowFocus: matchRunning,
    staleTime: 30_000,
  })
}

const playerQuery = (id: string | null, leagueId: string | null) => ({
  queryKey: ["player", id, leagueId],
  queryFn: () => api<PlayerDetail>(withLeague(`/players/${id}`, leagueId)),
  enabled: id !== null && leagueId !== null,
})

export function usePlayer(id: string | null) {
  return useQuery(playerQuery(id, useLeagueId()))
}

/** The details of several players at once, for the comparison */
export function usePlayerDetails(ids: string[]) {
  const leagueId = useLeagueId()
  return useQueries({ queries: ids.map((id) => playerQuery(id, leagueId)) })
}

export const useWatchlist = () => useLeagueQuery<WatchedPlayer[]>(["watchlist"], "/watchlist")

/** Marks a player for the logged in user, or removes the mark */
export function useWatch() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["watchlist"] })
    client.invalidateQueries({ queryKey: ["squad-plan"] })
  }
  const change = (method: "PUT" | "DELETE") => (playerId: string) =>
    api<{ watched: boolean }>(withLeague(`/watchlist/${playerId}`, leagueId), { method })
  const add = useMutation({ mutationFn: change("PUT"), onSuccess: refresh })
  const remove = useMutation({ mutationFn: change("DELETE"), onSuccess: refresh })
  return { add, remove }
}

/** W15.22: all leagues of the user at a glance; only loaded with two or more leagues */
export function useCockpit(enabled: boolean) {
  const userId = useMe().data?.user.id ?? null
  return useQuery({ queryKey: ["cockpit", userId], queryFn: () => api<CockpitLeague[]>("/cockpit"), enabled: enabled && userId !== null, staleTime: 60_000 })
}

export const useSquadPlan = () => useLeagueQuery<SquadPlan>(["squad-plan"], "/squad-plan")

/** W15.21: the personal priority of a wish player, stored in the app only */
export function useTargetPriority() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  return useMutation({
    mutationFn: ({ playerId, priority }: { playerId: string; priority: number }) =>
      api<{ priority: number }>(withLeague(`/squad-plan/targets/${playerId}`, leagueId), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ priority }),
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["squad-plan", leagueId] }),
  })
}

export function useTriggerSync() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  return useMutation({
    mutationFn: () => api<SyncTrigger>(withLeague("/sync", leagueId), { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["status"] }),
  })
}

// ---------------------------------------------------------------------------
// Lookups shared by many components
// ---------------------------------------------------------------------------

export function useTeamMap() {
  const { data } = useTeams()
  return useMemo(() => new Map((data ?? []).map((team) => [team.id, team])), [data])
}

export function useManagerMap() {
  const { data } = useManagers()
  return useMemo(() => new Map((data ?? []).map((manager) => [manager.id, manager])), [data])
}

export function useOwnManager() {
  const { data } = useManagers()
  return useMemo(() => data?.find((manager) => manager.isSelf) ?? null, [data])
}

// ---------------------------------------------------------------------------
// Manager tools
// ---------------------------------------------------------------------------

/** The viewer's next matchday, asked from Kickbase live: squad, budget, saved lineup */
export const useCoach = () => useLeagueQuery<Coach>(["coach"], "/coach", { staleTime: 60_000, refetchInterval: 5 * 60_000 })

export function useApplyLineup() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  return useMutation({
    mutationFn: () => api<LineupApplied>(withLeague("/coach/lineup", leagueId), { method: "POST" }),
    onSuccess: () => Promise.all(["coach", "lineups", "automation-events"].map((key) => client.invalidateQueries({ queryKey: [key] }))),
  })
}

/** Sells a player of the viewer to Kickbase right away */
export function useSell() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  return useMutation({
    mutationFn: (playerId: string) => api<SellResult>(withLeague(`/squad/${playerId}/sell`, leagueId), { method: "POST" }),
    onSuccess: () =>
      Promise.all(
        ["coach", "managers", "market", "players", "automation-events", "status"].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  })
}

export const useAutomationSettings = () => useLeagueQuery<AutomationSettings>(["automation-settings"], "/automation/settings")
export const useAutomationEvents = () =>
  useLeagueQuery<AutomationEvent[]>(["automation-events"], "/automation/events", { refetchInterval: 60_000 })
export const useTrader = () => useLeagueQuery<Trader>(["trader"], "/automation/trader", { refetchInterval: 60_000 })
export const useForecastQuality = () => useLeagueQuery<ForecastQuality>(["forecast-quality"], "/automation/forecast", { staleTime: 10 * 60_000 })

export type SaveStatus = { state: "idle" | "saving" | "error"; text?: string }

/**
 * W15.03: the settings form of one league. Changes are saved one after another with the revision the
 * server answered (lost updates from two quick changes or a second tab end in a conflict, not in silently
 * undone settings). A failed save puts the form back to what is stored and says so.
 */
export function useAutomationForm(initial: AutomationSettings) {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  const [form, setForm] = useState(initial)
  const [status, setStatus] = useState<SaveStatus>({ state: "idle" })
  const [queue] = useState(() => {
    let confirmed = initial
    const key = ["automation-settings", leagueId]
    const q = new SaveQueue<AutomationSettings, AutomationSettings & { revision: number }>(
      initial.revision ?? 0,
      (settings, revision) =>
        api<AutomationSettings & { revision: number }>(withLeague("/automation/settings", leagueId), {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...settings, expectedRevision: revision }),
        }),
      {
        saved: (data, settled) => {
          confirmed = data
          client.setQueryData(key, data)
          if (settled) {
            setForm(data)
            setStatus({ state: "idle" })
          }
        },
        failed: (error) => {
          setForm(confirmed)
          const conflict = error instanceof ApiError && error.status === 409
          setStatus({ state: "error", text: error instanceof Error ? error.message : "Nicht gespeichert." })
          // The stored state wins; reload it so the form shows what really applies
          if (conflict) void client.invalidateQueries({ queryKey: key })
        },
      },
    )
    return Object.assign(q, { confirm: (data: AutomationSettings) => { confirmed = data } })
  })
  // Fresh data from the server (reload, other tab, conflict) replaces the form, but never mid-save
  useEffect(() => {
    if (queue.busy) return
    queue.revision = initial.revision ?? 0
    queue.confirm(initial)
    setForm(initial)
  }, [initial, queue])
  const change = (patch: Partial<AutomationSettings>) => {
    const next = { ...form, ...patch }
    setForm(next)
    setStatus({ state: "saving" })
    queue.submit(next)
  }
  return { form, change, status }
}

export const useTraderProfiles = () =>
  useLeagueQuery<Record<string, TraderOptions>>(["trader-profiles"], "/automation/trader/profiles", { staleTime: Infinity })

export type TraderCandidate = {
  expires_at?: string | null
  chain?: { sale: string; proceeds: number; bid: number; result: number | null; opportunity: number; net: number } | null
  shadow_estimate?: { days: number; samples: number; gain: number; low: number; high: number } | null
  id: string
  name: string | null
  pos: number
  value: number
  price: number
  bid_low: number
  net_at_low: number | null
  p_win_at_low: number | null
  expected: number
  ahead: number | null
  samples: number | null
  quality: number | null
  forecast: number
  gain: number
  money: number | null
  decision: string
}
export type TraderDashboard = {
  at: string | null
  live?: boolean
  /** W15.13: profit trading paused (stop-loss or unreliable forecast), and when the next round is due */
  paused?: boolean
  next_round?: string | null
  phase?: string
  deadline?: string | null
  budget?: number
  open_bids?: number
  cash_free?: number
  credit?: number
  credit_mode?: number
  liquidation?: number
  worst_case?: number
  profit_room?: number
  gaps_confirmed?: number
  gaps_projected?: number
  unrealized?: number
  week_profit?: number
  positions?: { player_id: string; name: string | null; cost: number; net_now: number; verdict: string | null }[]
  protections?: string[]
  candidates?: TraderCandidate[]
  blocked?: { kind: string; purpose: string; player_id: string; name: string; price: number; code: string }[]
  actions?: { kind: string; purpose: string; name: string; price: number; reason: string }[]
  runtime_ms?: number | null
  /** E01.04: the Kickbase max bid next to the money the trader releases, with what makes up the gap */
  money_check?: {
    max_bid: number
    open_bids: number
    max_bid_free: number
    released: Record<string, number>
    gap: Record<string, number>
    limits: Record<string, Record<string, number>>
  } | null
  /** E01.03: why market players were not bought, per window ("d1", "d7", "d21") */
  rejections?: Record<string, { rounds: number; checked: number; with_bid: number; without_bid: number; primary: Record<string, number>; secondary: Record<string, number> }>
  /** German text of every reason code */
  reason_texts?: Record<string, string>
  /** E04.08: the balance at kick-off */
  deadline_forecast?: { worst: number; expected: number; capacity: number | null; after_sales: number | null; status: "ok" | "needs_sales" | "short" }
  /** E04.11: scenarios, conditional financing, rotation (E06.03) and roles (E05.01) of the latest round */
  repay_from?: string | null
  reserve?: number
  liquidation_full_day?: number
  finance?: {
    scenarios: Record<string, number>
    credit_from: string
    conditional: Record<string, { kind: string; player_id: string; value: number; sell_until: string; applied: boolean }>
    claimed_before: string[]
  } | null
  rotation?: {
    flag: string
    planned: Record<string, { held: string; advantage: number; p_win: number; value: number; applied: boolean; bid?: number }>
    due: Record<string, string>
  } | null
  roles?: Record<string, string[]> | null
  /** W14: the day-by-day repayment of a minus, the stress used, what each sale counts for, the max bid left */
  repayment_plan?: {
    need: number
    covered: boolean
    shortfall: number
    latest_safe: string
    sales_possible: number
    steps: { player_id: string; earliest: string; recommended: string; latest_safe: string; pessimistic: number; expected: number; debt_after: number; rising: boolean }[]
  } | null
  stress?: { rising: number; falling: number; empirical: boolean } | null
  register?: Record<string, string> | null
  max_bid_left?: number | null
  /** E10.00: forecast quality on every observed player */
  forecast_quality?: { observations: number; days: number; h1?: { n: number; hit_rate: number | null; mae_pct: number | null } }
  stats: {
    trading_result: number
    squad_result: number
    realized: number
    sales: number
    unknown_profits: number
    data_completeness: number | null
    by_purpose: Record<string, { sales: number; profit: number; unknown: number }>
    auctions_won: number
    auctions_lost: number
    win_rate: number | null
    avg_markup: number | null
    avg_hold_days: number | null
    return_per_euro_day: number | null
    blocked_this_week: number
    matchdays_at_risk: number
    matchdays_rescued: number
  }
}
/** W15.10: freshness, source and completeness of every data area of the league */
export type DataQualityArea = {
  key: string
  label: string
  source: string
  status: "fresh" | "stale" | "incomplete" | "missing"
  safety: boolean
  at: string | null
  age_minutes: number | null
  max_age_minutes: number
  complete: boolean | null
  text: string
}
export type DataQuality = { at: string; areas: DataQualityArea[]; blocking: string[] }
export const useDataQuality = () => useLeagueQuery<DataQuality>(["data-quality"], "/data-quality", { staleTime: 60_000 })

export const useTraderDashboard = () =>
  useLeagueQuery<TraderDashboard>(["trader-dashboard"], "/automation/trader/dashboard", { refetchInterval: 60_000 })

export type BacktestResult = {
  strategy: string
  net_profit: number
  return_pct: number | null
  max_drawdown: number
  bids: number
  won: number
  lost: number
  trades: number
  losing_trades: number
  avg_hold_days: number | null
  exits: Record<string, number>
}
export type Backtest = {
  windows: { from_day: number; to_day: number; model_rows: number }[]
  results: BacktestResult[]
  data: { auctions: number; players: number; start_capital_per_window?: number }
  note: string
}

/** Replays the profit trading strategies on the league's real auctions; on demand, it takes a moment */
export function useBacktest() {
  const leagueId = useLeagueId()
  return useMutation({ mutationFn: () => api<Backtest>(withLeague("/automation/trader/backtest", leagueId)) })
}

/** Imports tuned trader options (this league) and learned values (all leagues) from an export review */
export function useTraderImport() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  return useMutation({
    mutationFn: (body: unknown) =>
      api<{ options: Record<string, unknown>; learned: Record<string, unknown>; ignored: string[] }>(
        withLeague("/automation/trader/import", leagueId),
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      ),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["automation-settings"] })
      client.invalidateQueries({ queryKey: ["trader"] })
    },
  })
}

/** Compares the scouting list with the forecasts. Called when the market opens, the server throttles it. */
export function useRunScout() {
  const client = useQueryClient()
  const leagueId = useLeagueId()
  return useMutation({
    mutationFn: () => api<ScoutRun>(withLeague("/automation/scout", leagueId), { method: "POST" }),
    onSuccess: (run) => {
      if (run.added.length || run.removed.length) {
        client.invalidateQueries({ queryKey: ["watchlist"] })
        client.invalidateQueries({ queryKey: ["automation-events"] })
      }
    },
  })
}

export const usePushKey = () =>
  useQuery({ queryKey: ["push-key"], queryFn: () => api<PushKey>("/push/key"), staleTime: 10 * 60_000 })

export const useRivals = () => useLeagueQuery<Rivals>(["rivals"], "/rivals")
export const useBuyPlanner = () => useLeagueQuery<BuyOption[]>(["buys"], "/planner/buys", { refetchInterval: 60_000 })

export const useManagerDetail = (id: string, day: number | null) =>
  useLeagueQuery<ManagerDetail>(["manager-detail", id, day ?? "current"], `/managers/${id}/detail${day ? `?day=${day}` : ""}`, {
    staleTime: 60_000,
  })

export const useLearning = () => useLeagueQuery<Learning>(["learning"], "/learning", { staleTime: 10 * 60_000 })

type ShadowStats = { count: number; sum: number | null; median: number | null }
export type ShadowReport = {
  observed: number; days: number; limit: number
  categories: Record<string, number>; feasible: Record<string, number>; realized: ShadowStats
  /** W15.07: auctions per evidence class */
  evidence?: Record<string, number>
  reasons: (ShadowStats & { reason: string; category: string; finance: string })[]
  bids: Record<string, Record<string, number>>
  sales: Record<string, ShadowStats>
  learning: { samples: number; weight: number; rate: number | null }
}
export const useShadowReport = () =>
  useLeagueQuery<ShadowReport>(["shadow-intelligence"], "/automation/trader/shadow-intelligence", { staleTime: 60_000 })
