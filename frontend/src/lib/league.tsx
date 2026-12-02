/**
 * League context and hooks for managing the user's selected league.
*/

import { createContext, type ReactNode, useContext, useMemo } from "react"
import type { League } from "@/api/types"
import { useStoredState } from "./hooks"
import { scopeKey } from "./scope"

type LeagueContextValue = {
  league: League | null
  leagues: League[]
  setLeagueId: (id: string) => void
  /** User and league together (W15.02): everything a page keeps locally belongs to this scope */
  scope: string
}

const LeagueContext = createContext<LeagueContextValue>({ league: null, leagues: [], setLeagueId: () => {}, scope: scopeKey(null, null) })

/** The league the user looks at. Remembered per browser, falls back to the user's preferred one. */
export function LeagueProvider({ leagues, userId, children }: { leagues: League[]; userId: string; children: ReactNode }) {
  const [stored, setStored] = useStoredState<string | null>(`kbi-league:${userId}`, null)
  const value = useMemo(() => {
    const league = leagues.find((l) => l.id === stored) ?? leagues.find((l) => !l.inactive) ?? leagues[0] ?? null
    return { league, leagues, setLeagueId: setStored, scope: scopeKey(userId, league?.id) }
  }, [leagues, stored, setStored, userId])
  return <LeagueContext.Provider value={value}>{children}</LeagueContext.Provider>
}

export const useLeague = () => useContext(LeagueContext)

export const useLeagueId = () => useContext(LeagueContext).league?.id ?? null

export const useScope = () => useContext(LeagueContext).scope
