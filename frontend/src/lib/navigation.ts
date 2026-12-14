export type Area = { key: string; label: string; home: string; paths: string[] }

export const AREAS: Area[] = [
  { key: "today", label: "Heute", home: "/", paths: ["/"] },
  { key: "team", label: "Team", home: "/spieltag", paths: ["/spieltag", "/planer", "/kaderplanung"] },
  { key: "market", label: "Markt", home: "/markt", paths: ["/markt", "/spieler", "/merkliste", "/vergleich", "/fair-value"] },
  { key: "trader", label: "Auto-Trader", home: "/automatik", paths: ["/automatik"] },
  { key: "league", label: "Liga", home: "/liga", paths: ["/liga", "/konkurrenz"] },
]

export const EXTRA_PATHS = ["/live", "/transfers", "/status"]
export const MOBILE = AREAS.filter(area => area.key !== "league")
export const MORE = ["/live", "/transfers", "/liga", "/konkurrenz", "/status"]

function matches(pathname: string, path: string): boolean {
  return path === "/" ? pathname === "/" : pathname === path || pathname.startsWith(`${path}/`)
}

/** The area a URL belongs to, null for pages outside them (status, unknown) */
export function areaOf(pathname: string): Area | null {
  return AREAS.find((area) => area.paths.some((path) => matches(pathname, path))) ?? null
}

export function leagueDestination(path: string) {
  return path.startsWith("/liga/manager/") ? "/liga" : path
}
