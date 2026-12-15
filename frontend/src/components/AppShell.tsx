/**
 * AppShell component that provides the main layout for the application, including the sidebar, top bar, bottom navigation, and sheets.
*/

import { useQueryClient } from "@tanstack/react-query"
import {
  Activity,
  ArrowLeftRight,
  BadgeEuro,
  Bot,
  CalendarClock,
  Check,
  ChevronsUpDown,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  type LucideIcon,
  Menu,
  Moon,
  Radio,
  Scale,
  Star,
  Store,
  Sun,
  Swords,
  Trophy,
  Users,
} from "@/components/icons"
import { Suspense, useEffect, useRef, useState } from "react"
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router"
import { PortraitContext } from "./Portrait"
import { useDataQuality, usePortraits, useLeaguePreference, useLogout, useMe, useStatus } from "@/api/hooks"
import type { League } from "@/api/types"
import { cn } from "@/lib/cn"
import { relativeTime } from "@/lib/format"
import { useNow } from "@/lib/hooks"
import { useLeague } from "@/lib/league"
import { AREAS, areaOf, EXTRA_PATHS, MOBILE, MORE, leagueDestination } from "@/lib/navigation"
import { staleNotice } from "@/lib/uiState"
import { type Theme, useTheme } from "@/lib/theme"
import { Avatar, KickbaseMark } from "./kickbase"
import { PlayerSheet } from "./PlayerSheet"
import { Sheet } from "./Sheet"
import { Badge, Skeleton, StateNote } from "./ui"

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean }

const NAV: NavItem[] = [
  { to: "/", label: "Heute", icon: LayoutDashboard, end: true },
  { to: "/spieltag", label: "Mein Team", icon: CalendarClock },
  { to: "/markt", label: "Transfermarkt", icon: Store },
  { to: "/live", label: "Live", icon: Radio },
  { to: "/liga", label: "Liga", icon: Trophy },
  { to: "/konkurrenz", label: "Konkurrenz", icon: Swords },
  { to: "/spieler", label: "Spieler", icon: Users },
  { to: "/merkliste", label: "Watchlist", icon: Star },
  { to: "/vergleich", label: "Vergleich", icon: Scale },
  { to: "/fair-value", label: "Fair Value", icon: BadgeEuro },
  { to: "/transfers", label: "Finanzen", icon: ArrowLeftRight },
  { to: "/kaderplanung", label: "Kaderplanung", icon: Users },
  { to: "/planer", label: "Aufstellungsplaner", icon: ClipboardList },
  { to: "/automatik", label: "Auto-Trader", icon: Bot },
  { to: "/status", label: "Status", icon: Activity },
]

const item = (path: string) => NAV.find((entry) => entry.to === path)!

/** The pages of the current area, as tabs above the page (W15.12) */
function SectionNav() {
  const { pathname } = useLocation()
  const area = areaOf(pathname)
  if (!area || area.paths.length < 2) return null
  return (
    <nav aria-label={`Bereich ${area.label}`} className="mb-6 flex flex-wrap gap-2 lg:hidden">
      {area.paths.map(item).map((entry) => (
        <NavLink key={entry.to} to={entry.to} end={entry.to !== "/liga"} className={({ isActive }) => cn(
          "inline-flex min-h-11 items-center gap-2 rounded-lg border px-3 text-sm transition-colors",
          isActive ? "border-line bg-surface-2 text-fg" : "border-transparent text-muted hover:bg-surface",
        )}><entry.icon size={16} strokeWidth={1.5} />{entry.label}{entry.to === "/live" && <LiveDot className="ml-1" />}</NavLink>
      ))}
    </nav>
  )
}

export function AppShell() {
  const portraits = usePortraits()
  const [moreOpen, setMoreOpen] = useState(false)
  const [leaguesOpen, setLeaguesOpen] = useState(false)
  const location = useLocation()
  const { league, scope } = useLeague()
  const calm = location.pathname === "/live" || areaOf(location.pathname)?.key === "trader"
  useSyncWatcher()

  // Close the sheets whenever navigation happens or the league changes
  useEffect(() => {
    setMoreOpen(false)
    setLeaguesOpen(false)
  }, [location.pathname, league?.id])

  // A new page starts at the top, the window would otherwise keep the scroll position of the previous one
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" })
  }, [location.pathname])

  return (
    <PortraitContext.Provider value={portraits.data}>
    <div className="min-h-dvh">
      <Sidebar />
      <TopBar onLeagues={() => setLeaguesOpen(true)} />

      <main className="px-4 pt-4 pb-28 sm:px-6 lg:ml-64 lg:px-8 lg:pt-8 lg:pb-12 2xl:px-10">
        <div className="mx-auto max-w-[1760px]">
          <SectionNav />
          <StaleLeagueNote />
          {/* W15.02: a league switch starts the page afresh, so no draft, preview or open dialog carries over */}
          {/* W15.17: no entrance animation in the live and trading views, they refresh while being watched */}
          <div key={`${location.pathname}|${scope}`} className={cn(!calm && "animate-page-enter")}>
          <Suspense fallback={<PageSkeleton />}>
            <Outlet />
          </Suspense>
          </div>
          <p className="mt-10 text-center text-xs text-muted">
            This is a hobby project and not affiliated with Kickbase in any way.
          </p>
        </div>
      </main>

      <BottomNav onMore={() => setMoreOpen(true)} />
      <Sheet open={moreOpen} onClose={() => setMoreOpen(false)} title="Mehr">
        <nav className="grid gap-1 p-3">
          {MORE.map(item).map((item) => (
            <NavLink
              onClick={() => setMoreOpen(false)}
              key={item.to}
              end={item.to !== "/liga"}
              to={item.to}
              className={({ isActive }) =>
                cn(
                  "flex h-12 items-center gap-3 rounded-xl px-3 font-medium",
                  (item.to === "/liga" || item.to === "/status") && "mt-2 border-t border-line",
                  isActive ? "bg-accent-soft text-fg" : "hover:bg-surface-2",
                )
              }
            >
              <item.icon className="size-5 text-muted" />
              {item.label}
              {item.to === "/live" && <LiveDot />}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-3 border-t border-line p-4">
          <h3 className="text-sm font-medium">Einstellungen</h3>
          <ThemeSwitch />
          <UserRow />
        </div>
      </Sheet>
      <Sheet open={leaguesOpen} onClose={() => setLeaguesOpen(false)} title="Liga wechseln">
        <div className="p-3">
          <LeagueList close={() => setLeaguesOpen(false)} />
        </div>
      </Sheet>

      <PlayerSheet />
    </div>
    </PortraitContext.Provider>
  )
}

function SideLink({ path }: { path: string }) {
  const entry = item(path)
  return <NavLink to={path} end={path !== "/liga"} className={({ isActive }) => cn(
    "flex h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium",
    isActive ? "bg-accent-soft text-fg" : "text-muted hover:bg-surface-2 hover:text-fg",
  )}>
    <entry.icon size={18} />{entry.label}{path === "/live" && <LiveDot label />}
  </NavLink>
}

function Sidebar() {
  const { data: status } = useStatus()
  const { pathname } = useLocation()
  const current = areaOf(pathname)
  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-line bg-surface lg:flex">
      <Link to="/" className="mix-logo" aria-label="Kickbase Insights">
        <KickbaseMark className="size-10" />
        Kickbase <span>Insights</span>
      </Link>
      <div className="px-3 pb-3">
        <LeagueSwitcher />
      </div>
      <nav aria-label="Hauptnavigation" className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {AREAS.map(area => area.paths.length === 1
          ? <SideLink key={area.key} path={area.home} />
          : <details key={area.key} open={current?.key === area.key}>
              <summary className="mix-summary cursor-pointer px-3 py-2 text-sm font-semibold hover:bg-surface-2">
                {area.key === "team" ? <CalendarClock /> : area.key === "market" ? <Store /> : <Trophy />}
                {area.label}
              </summary>
              <div className="pl-3">{area.paths.map(path => <SideLink key={path} path={path} />)}</div>
            </details>)}
        <div className="my-2 border-t border-line" />
        {EXTRA_PATHS.map(path => <SideLink key={path} path={path} />)}
      </nav>
      <div className="space-y-3 border-t border-line p-4">
        <SyncIndicator />
        <ThemeSwitch />
        <UserRow />
        <div className="flex items-center gap-2 text-xs text-muted">
          <span>v{status?.version ?? "…"}</span>
          {status?.demo && <Badge className="bg-amber-500/15 text-amber-700 dark:text-amber-300">Demo</Badge>}
        </div>
      </div>
    </aside>
  )
}

function LeagueAvatar({ league, size = 32 }: { league: League | null; size?: number }) {
  return <Avatar name={league?.name ?? "?"} image={league?.image} size={size} className="rounded-xl" />
}

/** The current league, and a menu to switch when the user is in more than one */
function LeagueSwitcher() {
  const { league, leagues } = useLeague()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const close = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node)) setOpen(false)
    }
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false)
    }
    document.addEventListener("mousedown", close)
    document.addEventListener("keydown", escape)
    return () => {
      document.removeEventListener("mousedown", close)
      document.removeEventListener("keydown", escape)
    }
  }, [open])

  // Picking a league closes the menu
  useEffect(() => setOpen(false), [league?.id])

  const switchable = leagues.length > 1
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => switchable && setOpen(!open)}
        aria-haspopup={switchable ? "listbox" : undefined}
        aria-expanded={switchable ? open : undefined}
        className={cn(
          "flex w-full items-center gap-3 rounded-xl border border-line bg-surface-2/60 p-2 text-left",
          switchable ? "hover:bg-surface-2" : "cursor-default",
        )}
      >
        <LeagueAvatar league={league} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-semibold">{league?.name ?? "Keine Liga"}</span>
          <span className="block truncate text-xs text-muted">
            {league?.currentDay ? `${league.currentDay}. Spieltag` : "Wird geladen …"}
            {league?.seasonName ? ` · ${league.seasonName}` : ""}
          </span>
        </span>
        {switchable && <ChevronsUpDown className="size-4 shrink-0 text-muted" />}
      </button>
      {open && (
        <div className="absolute inset-x-0 top-full z-40 mt-1.5 rounded-xl border border-line bg-surface p-1.5 shadow-xl">
          <LeagueList close={() => setOpen(false)} />
        </div>
      )}
    </div>
  )
}

function LeagueList({ close }: { close: () => void }) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { league: current, leagues, setLeagueId } = useLeague()
  const preference = useLeaguePreference()
  return (
    <div>
    <p className="mb-3 px-2 text-xs text-muted">Inaktiv gilt nur für dich. Die Liga bleibt erreichbar.</p>
    {preference.error && <p role="alert" className="mb-3 text-sm text-down">Die Einstellung konnte nicht gespeichert werden.</p>}
    <ul aria-label="Ligen" className="space-y-3">
      {leagues.map((league) => (
        <li key={league.id} className="rounded-xl border border-line p-2">
          <button
            type="button"
            aria-pressed={league.id === current?.id}
            onClick={() => {
              const next = leagueDestination(pathname)
              if (league.id !== current?.id && next !== pathname) navigate(next, { replace: true })
              setLeagueId(league.id)
              close()
            }}
            className="flex w-full items-center gap-3 rounded-lg p-2 text-left hover:bg-surface-2"
          >
            <LeagueAvatar league={league} size={28} />
            <span className="min-w-0 flex-1 text-sm font-medium">
              <span className="block">{league.name}</span>
              <span className="mt-1 block text-xs font-normal text-muted">Liga {league.id} · {league.seasonName ?? "Saison unbekannt"}</span>
              <span className="mt-1 block text-xs font-normal text-muted">{league.inactive ? "Für dich inaktiv" : "Für dich aktiv"}</span>
            </span>
            {league.id === current?.id && <Check className="size-4 text-accent" />}
          </button>
          <button type="button" disabled={preference.isPending} onClick={() => preference.mutate({ id: league.id, inactive: !league.inactive })}
            className="min-h-11 w-full rounded-lg px-2 text-left text-xs text-muted hover:bg-surface-2 disabled:opacity-50">
            {league.inactive ? "Für mich aktivieren" : "Für mich als inaktiv markieren"}
          </button>
          <form className="mt-2 border-t border-line p-2" key={`${league.analysisSquadLimit}-${league.analysisClubLimit}`}
            onSubmit={(event) => {
              event.preventDefault()
              const form = new FormData(event.currentTarget)
              preference.mutate({ id: league.id, analysisSquadLimit: Number(form.get("squad")), analysisClubLimit: Number(form.get("club")) })
            }}>
            <p className="mb-3 text-xs text-muted">Persönliche Analyse-Regeln · keine Änderung in Kickbase</p>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-xs text-muted">Kaderplätze<input name="squad" type="number" min={11} max={100} required defaultValue={league.analysisSquadLimit}
                className="mt-1 min-h-11 w-full rounded-lg border border-line bg-surface px-3 text-sm text-fg" /></label>
              <label className="text-xs text-muted">Pro Verein<input name="club" type="number" min={1} max={100} required defaultValue={league.analysisClubLimit}
                className="mt-1 min-h-11 w-full rounded-lg border border-line bg-surface px-3 text-sm text-fg" /></label>
            </div>
            <button type="submit" disabled={preference.isPending} className="mt-2 min-h-11 rounded-lg px-3 text-sm text-accent hover:bg-surface-2 disabled:opacity-50">Regeln speichern</button>
          </form>
        </li>
      ))}
    </ul>
    </div>
  )
}

function UserRow() {
  const { data: me } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  if (!me) return null
  return (
    <div className="flex items-center gap-2.5">
      <Avatar name={me.user.name} image={me.user.image} size={30} />
      <span className="min-w-0 flex-1 truncate text-sm font-medium">{me.user.name}</span>
      <button
        type="button"
        onClick={() => logout.mutate(undefined, { onSuccess: () => navigate("/login", { replace: true }) })}
        disabled={logout.isPending}
        title="Abmelden"
        aria-label="Abmelden"
        className="grid size-8 place-items-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg"
      >
        <LogOut className="size-4" />
      </button>
      {logout.error && <span role="alert" className="text-xs text-down">Abmelden fehlgeschlagen. Bitte erneut versuchen.</span>}
    </div>
  )
}

function TopBar({ onLeagues }: { onLeagues: () => void }) {
  const [theme, setTheme] = useTheme()
  const themeLabel = theme === "dark" ? "Helles Design" : "Dunkles Design"
  const { league, leagues } = useLeague()
  const { data: status } = useStatus()
  const switchable = leagues.length > 1
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg/85 backdrop-blur-lg lg:hidden [@media(max-height:500px)]:static">
      <div className="flex h-14 items-center justify-between gap-3 px-4 sm:px-6">
        <button
          type="button"
          onClick={() => switchable && onLeagues()}
          className={cn("flex min-w-0 items-center gap-2.5 text-left", !switchable && "cursor-default")}
          aria-label={switchable ? "Liga wechseln" : undefined}
        >
          <LeagueAvatar league={league} size={30} />
          <span className="min-w-0 leading-tight">
            <span className="flex items-center gap-1 truncate text-sm font-semibold">
              {league?.name ?? "Kickbase Insights"}
              {switchable && <ChevronsUpDown className="size-3.5 shrink-0 text-muted" />}
            </span>
            {league?.currentDay && (
              <span className="block text-[11px] text-muted">
                {league.currentDay}. Spieltag{status?.demo ? " · Demo" : ""}
              </span>
            )}
          </span>
        </button>
        <div className="flex shrink-0 items-center">
          {status?.liveNow && <Link to="/live" className="flex items-center gap-1 px-2 py-3 text-sm font-medium"><LiveDot />Live</Link>}
          <SyncIndicator compact />
          <button type="button" className="grid size-11 place-items-center text-accent" aria-label={themeLabel} title={themeLabel}
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
            {theme === "dark" ? <Sun size={21} /> : <Moon size={21} />}
          </button>
        </div>
      </div>
    </header>
  )
}

function BottomNav({ onMore }: { onMore: () => void }) {
  const { pathname } = useLocation()
  const current = areaOf(pathname)
  return (
    <nav aria-label="Hauptnavigation" className="pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/90 backdrop-blur-lg lg:hidden">
      {/* W15.15: a phone held sideways keeps the bar, one line high, so it covers less of the page */}
      <div className="mx-auto flex h-16 max-w-lg [@media(max-height:500px)]:h-12">
        {MOBILE.map((area) => {
          const Icon = item(area.home).icon
          const active = current?.key === area.key
          return (
            <Link key={area.key} to={area.home} aria-current={active ? "page" : undefined}
              className={cn("flex min-w-0 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium [@media(max-height:500px)]:flex-row [@media(max-height:500px)]:gap-1.5", active ? "text-accent" : "text-muted")}>
              <Icon className="size-[22px]" />
              {area.label}
            </Link>
          )
        })}
        <button type="button" onClick={onMore} className={cn("flex flex-1 flex-col items-center justify-center gap-1 text-[11px] [@media(max-height:500px)]:flex-row", current?.key === "league" || EXTRA_PATHS.includes(pathname) ? "text-accent" : "text-muted")}>
          <Menu size={22} />Mehr
        </button>
      </div>
    </nav>
  )
}

/** W15.16: outdated league data is said above every page, not only on the status page */
function StaleLeagueNote() {
  const quality = useDataQuality()
  const text = staleNotice(quality.data?.areas)
  if (!text) return null
  return <StateNote state="stale" className="mb-4">{text} <Link to="/status" className="font-medium underline">Status</Link></StateNote>
}

/** Pulses while a real match of the current matchday is running; `label` names it for screen readers */
function LiveDot({ className, label }: { className?: string; label?: boolean }) {
  const { data } = useStatus()
  if (!data?.liveNow) return null
  return (
    <span className={cn("relative ml-auto flex size-2", className)} role={label ? "img" : undefined} aria-label={label ? "Live: ein Spiel läuft" : undefined}>
      <span className="absolute inline-flex size-full animate-ping rounded-full bg-down opacity-60" />
      <span className="relative inline-flex size-2 rounded-full bg-down" />
    </span>
  )
}

function SyncIndicator({ compact }: { compact?: boolean }) {
  const { data: status } = useStatus()
  const now = useNow()
  if (!status) return compact ? null : <Skeleton className="h-9" />

  const run = status.sync.lastRun
  const state = status.sync.running ? "running" : run?.status === "failed" ? "failed" : status.sync.lastSuccessAt ? "ok" : "none"
  const dot = {
    running: "bg-amber-400 animate-pulse",
    failed: "bg-down",
    ok: "bg-up",
    none: "bg-surface-3",
  }[state]
  const label =
    state === "running"
      ? "Synchronisiert …"
      : state === "failed"
        ? "Sync fehlgeschlagen"
        : status.sync.lastSuccessAt
          ? `Aktualisiert ${relativeTime(status.sync.lastSuccessAt, now)}`
          : "Noch nicht synchronisiert"

  return (
    <Link
      to="/status"
      title={label}
      className={cn(
        "flex items-center gap-2 rounded-xl text-xs text-muted hover:text-fg",
        compact ? "h-9 px-2" : "h-9 border border-line px-3",
      )}
    >
      <span className={cn("size-2 shrink-0 rounded-full", dot)} />
      {/* W15.16: the state in words for screen readers too, the dot alone is only a colour */}
      <span className={cn("truncate", compact && "sr-only sm:not-sr-only")}>{label}</span>
    </Link>
  )
}

function ThemeSwitch() {
  const [theme, setTheme] = useTheme()
  const options: { value: Theme; label: string; icon: LucideIcon }[] = [
    { value: "light", label: "Hell", icon: Sun },
    { value: "dark", label: "Dunkel", icon: Moon },
  ]
  return (
    <div className="grid grid-cols-2 gap-1 rounded-xl border border-line bg-surface-2 p-1" role="radiogroup" aria-label="Farbschema">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="radio"
          aria-checked={theme === option.value}
          onClick={() => setTheme(option.value)}
          className={cn(
            "flex h-7 items-center justify-center gap-1.5 rounded-lg text-xs font-medium",
            theme === option.value ? "bg-surface text-fg shadow-sm" : "text-muted hover:text-fg",
          )}
        >
          <option.icon className="size-3.5" />
          {option.label}
        </button>
      ))}
    </div>
  )
}

/** Refetch everything once a sync finishes, so no page shows stale data */
function useSyncWatcher() {
  const client = useQueryClient()
  const { data } = useStatus()
  const lastSeen = useRef<string | null>(null)
  const leagueId = data?.league?.id ?? null
  const fingerprint = data
    ? `${leagueId}|${data.sync.lastRun?.id ?? 0}|${data.sync.lastRun?.status ?? ""}|${data.league?.syncedAt ?? ""}`
    : null

  useEffect(() => {
    if (fingerprint === null) return
    const sameLeague = lastSeen.current?.startsWith(`${leagueId}|`)
    if (lastSeen.current !== null && lastSeen.current !== fingerprint && sameLeague) {
      // Refetch what belongs to the league that was just synced
      client.invalidateQueries({
        predicate: (query) =>
          !["status", "me", "releases"].includes(String(query.queryKey[0])) && query.queryKey.at(-1) === leagueId,
      })
    }
    lastSeen.current = fingerprint
  }, [fingerprint, client])
}

function PageSkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-9 w-48" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <Skeleton className="h-96" />
    </div>
  )
}
