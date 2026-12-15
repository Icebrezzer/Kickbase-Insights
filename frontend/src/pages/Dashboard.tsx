import { MixArt } from "@/components/MixArt"
import { ArrowRight, Clock, ArrowLeftRight, CalendarClock, Store, Trophy, LayoutDashboard } from "@/components/icons"
import { Fragment, type ReactNode, useMemo, useState } from "react"
import { Link } from "react-router"
import { useBattles, useBuyPlanner, useCoach, useDataQuality, useFixtures, useManagers, useMarket, usePlayers, useSquadPlan, useStatus, useTraderDashboard, useTransfers, useTurnovers } from "@/api/hooks"
import { useRecommendations } from "@/api/intelligence"
import type { Manager, Player } from "@/api/types"
import { Avatar, Delta, PlayerCell, TeamLogo } from "@/components/kickbase"
import { CockpitCard } from "@/components/CockpitCard"
import { MatchRow } from "@/components/matches"
import { usePlayerSheet } from "@/components/PlayerSheet"
import { Badge, Card, CardHeader, EmptyState, ErrorState, QueryState, Segmented, Skeleton, Stat } from "@/components/ui"
import { tradeTotals } from "@/lib/tradeTotals"
import { cn } from "@/lib/cn"
import { actions, BLOCKED_TEXT, EVIDENCE_TEXT, PRIORITY_LABEL } from "@/lib/actions"
import { compactMoney, countdown, number, relativeTime, time } from "@/lib/format"
import { position } from "@/lib/kickbase"
import { useMediaQuery, useNow } from "@/lib/hooks"

export default function Dashboard() {
  const status = useStatus()
  const managers = useManagers()
  const own = managers.data?.find((m) => m.isSelf)
  const league = status.data?.league

  if (managers.error) return <ErrorState error={managers.error} onRetry={() => managers.refetch()} />

  return (
    <div className="space-y-4 sm:space-y-6">
      <div className="mix-hero">
        <div className="mix-caption">Manager Mix · {league?.currentDay ? `${league.currentDay}. Spieltag` : "Saison"} {league?.seasonName}</div>
        <h1>Heute <span>entscheiden</span></h1>
        <MixArt />
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)] xl:gap-6">
        <ActionCenter />
        <OwnStats own={own} total={managers.data?.length} loading={managers.isPending} />
      </div>

      <nav aria-label="Managerentscheidungen" className="grid gap-3 sm:grid-cols-3">
        {[
          { to: "/markt", title: "Wen lohnt es sich zu kaufen?", detail: "Startelf, Wertanlagen und Positionsbedarf" },
          { to: "/spieltag", title: "Ist deine Elf bereit?", detail: "Aufstellung, Ausfälle und Budget prüfen" },
          { to: "/transfers?tab=turnovers", title: "Wer verdient am Handel?", detail: "Gewinne und Verluste aller Manager vergleichen" },
        ].map((item) => <Link key={item.to} to={item.to} className="group flex min-h-24 items-center justify-between gap-4 rounded-xl border border-line bg-surface p-4 transition-colors hover:bg-surface-2">
          <span><span className="block font-medium">{item.title}</span><span className="mt-1 block text-sm text-muted">{item.detail}</span></span>
          <ArrowRight className="size-4 shrink-0 text-muted transition-transform group-hover:translate-x-1" />
        </Link>)}
      </nav>

      <CockpitCard />

      <CardColumns
        cards={{
          movers: <Movers ownId={own?.id} />,
          table: <MiniTable managers={managers.data} />,
          expiring: <ExpiringSoon />,
          matchday: <Matchday />,
          recent: <RecentTransfers />,
          battles: <BattleLeaders />,
        }}
      />
    </div>
  )
}

/** W15.18: what needs doing today, most urgent first, each with its reason, data time and where to act.
 *  Only shows and links; nothing is executed from here */
function ActionCenter() {
  const coach = useCoach()
  const buys = useBuyPlanner()
  const plan = useSquadPlan()
  const trader = useTraderDashboard()
  const quality = useDataQuality()
  const market = useMarket()
  const status = useStatus()
  const recommendations = useRecommendations()
  const now = useNow()
  const run = status.data?.sync.lastRun
  const items = actions({
    now,
    coach: coach.data ? { ...coach.data, at: new Date(coach.dataUpdatedAt).toISOString() } : null,
    trader: trader.data,
    quality: quality.data,
    market: market.data,
    needs: plan.isError ? undefined : plan.data?.positions.map(p => ({ label: position(p.position).long, state: p.state, missing: p.needed - 1 - p.available })),
    buys: market.isError || quality.isError || buys.isError || coach.isError || trader.isError || recommendations.isError ? undefined : buys.data,
    syncFailed: run?.status === "failed" ? { at: run.finishedAt ?? run.startedAt } : null,
    recommendations: recommendations.data,
  })
  const sources = [coach, trader, quality, market, recommendations, buys, plan]
  const loading = sources.some(q => q.isPending)
  const [expanded, setExpanded] = useState(false)
  const limit = Math.max(3, items.filter(i => i.priority === 1).length)
  const visible = expanded ? items : items.slice(0, limit)
  const tone = { 1: "bg-down/15 text-down", 2: "bg-amber-500/15 text-amber-800 dark:text-amber-200", 3: "bg-surface-2 text-muted" } as const
  return (
    <Card className="mix-tasks">
      <CardHeader title="Heute zu tun" className="mb-3" action={items.length > 0 && <span className="text-xs">{items.length === 1 ? "1 Aufgabe" : `${items.length} Aufgaben`}</span>} />
      <div className="px-4 pb-4 sm:px-5">
        {sources.some(q => q.isError) && <p className="mb-2 text-sm text-muted" role="status">Einige Daten fehlen. Prüfe vor Änderungen den <Link to="/status" className="text-accent underline">Datenstand</Link>.</p>}
        {loading && items.length === 0 ? (
          <Skeleton className="h-16" />
        ) : items.length === 0 ? (
          <p className="text-sm text-muted">{coach.error ? "Aufstellung und Kontostand konnten nicht geprüft werden." : "Aus den verfügbaren Daten ergibt sich aktuell keine dringende Aufgabe."}</p>
        ) : (
          <>
            <ul id="daily-actions" className="divide-y divide-line">
              {visible.map((item, index) => (
                <li key={item.id} className="mix-task">
                  {item.id === "balance" ? <ArrowLeftRight /> : item.link === "/markt" ? <Store /> : item.link === "/spieltag" || item.link === "/planer" ? <CalendarClock /> : <LayoutDashboard />}
                  <Link to={item.link} className={cn("group block rounded-xl py-3 focus-visible:outline-2 focus-visible:outline-accent", index === 0 ? "mb-2 bg-surface-2 p-4" : "hover:bg-surface-2")}>
                    <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                      <span className={cn("rounded-md px-2 py-1 font-semibold", tone[item.priority])}>{PRIORITY_LABEL[item.priority]}</span>
                      {item.at && <span>Stand {time(item.at)}</span>}
                      {item.evidence && <span>· {EVIDENCE_TEXT[item.evidence] ?? item.evidence}</span>}
                    </span>
                    <strong className={cn("mt-2 block font-semibold", index === 0 && "text-lg")}>{item.title}</strong>
                    <span className="mt-1 block whitespace-pre-line text-sm leading-relaxed text-muted">{item.reason}</span>
                    {item.blockedBy.length > 0 && <span className="mt-1 block text-xs text-down">Blockiert durch {item.blockedBy.map(code => BLOCKED_TEXT[code] ?? code).join(", ")}</span>}
                    <span className="mt-2 inline-flex items-center gap-1 text-sm font-medium text-accent group-hover:underline">
                      {item.linkLabel === "Mein Team" ? "Team prüfen" : item.linkLabel === "Markt" && (item.code === "BID_ENDING" || item.code === "BIDS_OVER_BALANCE") ? "Gebote prüfen" : item.linkLabel}
                      <ArrowRight aria-hidden="true" className="size-4" />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            {items.length > limit && <button type="button" aria-controls="daily-actions" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
              className="min-h-11 w-full rounded-lg border border-line text-sm font-medium hover:bg-surface-2">
              {expanded ? "Weniger anzeigen" : `Alle ${items.length} Aufgaben anzeigen`}
            </button>}
          </>
        )}
      </div>
    </Card>
  )
}

type CardKey = "movers" | "table" | "expiring" | "matchday" | "recent" | "battles"

/** Which card goes into which column, chosen so the columns end at about the same height */
const LAYOUTS: Record<"one" | "two" | "three", CardKey[][]> = {
  one: [["movers", "table", "expiring", "matchday", "recent", "battles"]],
  two: [
    ["movers", "expiring", "battles"],
    ["table", "matchday", "recent"],
  ],
  three: [
    ["movers", "recent"],
    ["table", "battles"],
    ["matchday", "expiring"],
  ],
}

function CardColumns({ cards }: { cards: Record<CardKey, ReactNode> }) {
  const wide = useMediaQuery("(min-width: 96rem)")
  const medium = useMediaQuery("(min-width: 64rem)")
  const layout = LAYOUTS[wide ? "three" : medium ? "two" : "one"]
  return (
    <div className={cn("grid items-start gap-4 sm:gap-6", wide ? "grid-cols-3" : medium ? "grid-cols-2" : "grid-cols-1")}>
      {layout.map((column) => (
        <div key={column.join()} className="min-w-0 space-y-4 sm:space-y-6">
          {column.map((key) => (
            <Fragment key={key}>{cards[key]}</Fragment>
          ))}
        </div>
      ))}
    </div>
  )
}

function OwnStats({ own, total, loading }: { own?: Manager; total?: number; loading: boolean }) {
  const players = usePlayers()
  const trades = useTurnovers()
  const squadToday = useMemo(() => {
    if (!own || !players.data) return null
    return players.data.filter((p) => p.ownerId === own.id).reduce((sum, p) => sum + (p.today ?? 0), 0)
  }, [own, players.data])

  if (loading) return <Skeleton className="h-28" />
  if (!own) return null
  const result = trades.data && tradeTotals([own], trades.data).rows.find(m => m.id === own.id)
  const balance = own.budget ?? own.estimatedBalance
  return (
    <Card className="mix-ticket">
      <CardHeader title="Dein Team" action={<Trophy />} />
      <div className="grid grid-cols-2 gap-x-4 gap-y-5 p-4 sm:grid-cols-3 sm:p-5 xl:grid-cols-2">
      <Stat label="Platzierung" value={own.placement ? `${own.placement}. von ${total}` : "–"} hint={`${number(own.points)} Punkte`} />
      <Stat
        label="Teamwert"
        value={compactMoney(own.teamValue)}
        hint={
          squadToday !== null ? (
            <span>
              Heute <Delta value={squadToday} compact />
            </span>
          ) : undefined
        }
      />
      <Stat label="Kontostand" value={compactMoney(balance)} hint={own.budget != null ? "laut Kickbase" : "geschätzt"} />
      <Stat label="Max. Gebot" value={compactMoney(own.maxBid)} hint={`${own.squadSize} Spieler im Kader`} />
      <Stat
        label="Ø Punkte"
        value={number(own.averagePoints)}
        hint={own.matchdayWins ? `${own.matchdayWins} Spieltagssiege` : "pro Spieltag"}
      />
      <Stat
        label="Handelsbilanz"
        value={<Delta value={result?.net} compact />}
        hint={result ? result.count ? `${result.count} gewertet` : result.excluded ? "Kaufpreise fehlen" : "Noch keine Verkäufe" : trades.isError ? "Daten fehlen" : "Wird geladen"}
      />
      </div>
      <Link to="/transfers?tab=turnovers" className="mix-stub">Zur Bilanz <ArrowRight /></Link>
    </Card>
  )
}

type MoverView = "up" | "down" | "mine"

function Movers({ ownId }: { ownId?: string }) {
  const query = usePlayers()
  const { open } = usePlayerSheet()
  const [view, setView] = useState<MoverView>("up")

  const list = useMemo(() => {
    const players = (query.data ?? []).filter((p) => p.today != null)
    if (view === "mine") return players.filter((p) => p.ownerId === ownId).sort((a, b) => (b.today ?? 0) - (a.today ?? 0))
    const sorted = [...players].sort((a, b) => (b.today ?? 0) - (a.today ?? 0))
    return view === "up" ? sorted.slice(0, 6) : sorted.reverse().slice(0, 6)
  }, [query.data, view, ownId])

  return (
    <Card>
      <CardHeader
        title="Marktwerte heute"
        description="Die größten Veränderungen seit gestern"
        action={
          <Link to="/spieler" className="hidden text-sm font-medium text-accent hover:underline sm:inline">
            Alle Spieler
          </Link>
        }
      />
      <div className="px-4 pt-3 sm:px-5">
        <Segmented
          value={view}
          onChange={setView}
          options={[
            { value: "up", label: "Gewinner" },
            { value: "down", label: "Verlierer" },
            ...(ownId ? [{ value: "mine" as const, label: "Mein Kader" }] : []),
          ]}
        />
      </div>
      <QueryState query={query} skeleton={<ListSkeleton />}>
        {() =>
          list.length ? (
            <ul className="mt-2 divide-y divide-line">
              {list.map((player) => (
                <PlayerRow key={player.id} player={player} onClick={() => open(player.id)} />
              ))}
            </ul>
          ) : (
            <EmptyState title="Keine Daten" />
          )
        }
      </QueryState>
    </Card>
  )
}

function PlayerRow({ player, onClick }: { player: Player; onClick: () => void }) {
  return (
    <li>
      <button type="button" onClick={onClick} className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left hover:bg-surface-2/70 sm:px-5">
        <PlayerCell player={player} sub={<span>{compactMoney(player.marketValue)}</span>} />
        <Delta value={player.today} compact className="shrink-0 text-sm font-semibold" />
      </button>
    </li>
  )
}

function ExpiringSoon() {
  const query = useMarket()
  const { open } = usePlayerSheet()
  const now = useNow(30_000)
  const soon = useMemo(
    () =>
      (query.data ?? [])
        .filter((p) => p.expiresAt && new Date(p.expiresAt).getTime() > now)
        .sort((a, b) => new Date(a.expiresAt!).getTime() - new Date(b.expiresAt!).getTime())
        .slice(0, 5),
    [query.data, now],
  )

  return (
    <Card>
      <CardHeader
        title="Läuft bald ab"
        description="Spieler von Kickbase mit der kürzesten Restzeit"
        action={
          <Link to="/markt" className="text-sm font-medium text-accent hover:underline">
            Transfermarkt
          </Link>
        }
      />
      <QueryState query={query} skeleton={<ListSkeleton />}>
        {() =>
          soon.length ? (
            <ul className="mt-3 divide-y divide-line">
              {soon.map((player) => (
                <li key={player.id}>
                  <button
                    type="button"
                    onClick={() => open(player.id)}
                    className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left hover:bg-surface-2/70 sm:px-5"
                  >
                    <PlayerCell
                      player={player}
                      sub={
                        <span className="flex items-center gap-1">
                          {compactMoney(player.price ?? player.marketValue)}
                          {player.ownBid != null && <Badge className="bg-accent-soft text-fg">Gebot</Badge>}
                        </span>
                      }
                    />
                    <span className="flex shrink-0 items-center gap-1 text-sm text-muted tabular-nums">
                      <Clock className="size-3.5" />
                      {countdown(player.expiresAt!, now)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="Gerade läuft nichts ab" />
          )
        }
      </QueryState>
    </Card>
  )
}

function MiniTable({ managers }: { managers?: Manager[] }) {
  return (
    <Card>
      <CardHeader
        title="Tabelle"
        action={
          <Link to="/liga" className="inline-flex min-h-6 items-center gap-1 text-sm font-medium text-accent hover:underline">
            Liga <ArrowRight className="size-3.5" />
          </Link>
        }
      />
      {managers ? (
        <ol className="mt-3 divide-y divide-line">
          {managers.map((manager, index) => (
            <li key={manager.id} className={cn("flex items-center gap-3 px-4 py-2.5 sm:px-5", manager.isSelf && "bg-accent-soft/50")}>
              <span className="w-5 text-right text-sm font-semibold text-muted tabular-nums">{manager.placement ?? index + 1}</span>
              <Avatar name={manager.name} image={manager.image} size={28} />
              <Link to={`/liga/manager/${manager.id}`} className="min-h-6 min-w-0 flex-1 truncate py-0.5 text-sm font-medium hover:text-accent">
                {manager.name}
              </Link>
              <span className="text-right text-sm tabular-nums">
                <span className="font-semibold">{number(manager.points)}</span>
                {index > 0 && manager.pointsBehind ? <span className="ml-1.5 text-xs text-muted">−{number(manager.pointsBehind)}</span> : null}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <ListSkeleton />
      )}
    </Card>
  )
}

function Matchday() {
  const query = useFixtures()
  return (
    <Card>
      <CardHeader
        title={query.data?.day ? `${query.data.day}. Spieltag` : "Spieltag"}
        action={
          <Link to="/live" className="inline-flex min-h-6 items-center gap-1 text-sm font-medium text-accent hover:underline">
            Live <ArrowRight className="size-3.5" />
          </Link>
        }
      />
      <QueryState query={query} skeleton={<ListSkeleton />}>
        {(fixtures) =>
          fixtures.matches.length ? (
            <ul className="mt-3 divide-y divide-line">
              {fixtures.matches.map((match) => (
                <MatchRow key={match.id} match={match} />
              ))}
            </ul>
          ) : (
            <EmptyState title="Keine Spiele" />
          )
        }
      </QueryState>
    </Card>
  )
}

function RecentTransfers() {
  const query = useTransfers()
  const { open } = usePlayerSheet()
  const now = useNow(60_000)
  return (
    <Card>
      <CardHeader
        title="Letzte Transfers"
        action={
          <Link to="/transfers?tab=feed" className="inline-flex min-h-6 items-center gap-1 text-sm font-medium text-accent hover:underline">
            Alle <ArrowRight className="size-3.5" />
          </Link>
        }
      />
      <QueryState query={query} skeleton={<ListSkeleton />}>
        {(transfers) =>
          transfers.length ? (
            <ul className="mt-3 divide-y divide-line">
              {transfers.slice(0, 6).map((transfer) => (
                <li key={transfer.id}>
                  <button
                    type="button"
                    onClick={() => open(transfer.playerId)}
                    className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-surface-2/70 sm:px-5"
                  >
                    <TeamLogo teamId={transfer.teamId} size={26} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">{transfer.playerName}</span>
                      <span className="block truncate text-xs text-muted">
                        {transfer.seller ?? "Kickbase"} → {transfer.buyer ?? "Kickbase"}
                      </span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className="block text-sm font-semibold tabular-nums">{compactMoney(transfer.price)}</span>
                      <span className="block text-xs text-muted">{relativeTime(transfer.date, now)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="Noch keine Transfers" />
          )
        }
      </QueryState>
    </Card>
  )
}

function BattleLeaders() {
  const query = useBattles()
  return (
    <Card>
      <CardHeader
        title="Battles"
        description="Wer gerade vorne liegt"
        action={
          <Link to="/liga?tab=battles" className="inline-flex min-h-6 items-center gap-1 text-sm font-medium text-accent hover:underline">
            Alle <ArrowRight className="size-3.5" />
          </Link>
        }
      />
      <QueryState query={query} skeleton={<ListSkeleton />}>
        {(battles) =>
          battles.length ? (
            <ul className="mt-3 divide-y divide-line">
              {battles.map((battle) => {
                const leader = battle.entries[0]
                return (
                  <li key={battle.type} className="flex items-center gap-3 px-4 py-2.5 sm:px-5">
                    {leader && <Avatar name={leader.name} image={leader.image} size={28} />}
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">{battle.name}</span>
                      <span className="block truncate text-xs text-muted">{leader?.name ?? "–"}</span>
                    </span>
                    {leader?.value != null && <span className="text-sm font-semibold tabular-nums">{number(leader.value)}</span>}
                  </li>
                )
              })}
            </ul>
          ) : (
            <EmptyState title="Keine Battles" />
          )
        }
      </QueryState>
    </Card>
  )
}

function ListSkeleton() {
  return (
    <div className="space-y-2 p-4 sm:px-5">
      {Array.from({ length: 5 }, (_, i) => (
        <Skeleton key={i} className="h-9" />
      ))}
    </div>
  )
}

