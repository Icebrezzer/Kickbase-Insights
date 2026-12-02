/**
 * W15.12: the navigation in five areas. Mobile shows the areas in the bottom bar, the desktop sidebar the
 * same areas with their pages. Every existing URL stays; an area is only a grouping of pages.
 */

export type Area = { key: string; label: string; home: string; paths: string[] }

export const AREAS: Area[] = [
  { key: "today", label: "Heute", home: "/", paths: ["/"] },
  { key: "team", label: "Team", home: "/spieltag", paths: ["/spieltag", "/planer", "/live"] },
  { key: "market", label: "Markt", home: "/markt", paths: ["/markt", "/spieler", "/merkliste", "/vergleich", "/fair-value", "/transfers"] },
  { key: "trader", label: "Trader", home: "/automatik", paths: ["/automatik"] },
  { key: "league", label: "Liga", home: "/liga", paths: ["/liga", "/konkurrenz"] },
]

/** Pages outside the areas, reachable from the menu (and the sync indicator) */
export const EXTRA_PATHS = ["/status"]

/** Finances stay one tap away on mobile: first entry of the menu, next to the market pages */
export const QUICK_PATHS = ["/transfers"]

function matches(pathname: string, path: string): boolean {
  return path === "/" ? pathname === "/" : pathname === path || pathname.startsWith(`${path}/`)
}

/** The area a URL belongs to, null for pages outside them (status, unknown) */
export function areaOf(pathname: string): Area | null {
  return AREAS.find((area) => area.paths.some((path) => matches(pathname, path))) ?? null
}

/** The live indicator belongs to the area with the live page, which the bottom bar always shows */
export function showsLive(area: Area): boolean {
  return area.paths.includes("/live")
}
