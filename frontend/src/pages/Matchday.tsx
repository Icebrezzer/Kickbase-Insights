/**
 * The viewer's next matchday: deadline, checks, best eleven by expected points, and the sales that
 * bring a negative budget back to zero. Everything here is asked from Kickbase live.
 */

import { AlertTriangle, BadgeEuro, CheckCircle2, Info, Lock, Save, ShieldAlert, TrendingDown, XCircle } from "@/components/icons"
import { useMemo, useState } from "react"
import { useApplyLineup, useCoach, useSell, useTeamMap } from "@/api/hooks"
import type { Check, Coach, Readiness, SquadPlayer } from "@/api/types"
import { Dialog } from "@/components/Dialog"
import { Avatar, Money, PlayerAvatar, PlayerCell, TeamLogo } from "@/components/kickbase"
import { PitchLines } from "@/components/Pitch"
import { usePlayerSheet } from "@/components/PlayerSheet"
import { Badge, Button, Card, CardHeader, PageHeader, QueryState, Stat } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney, countdown, decimal, money, weekdayTime } from "@/lib/format"
import { useNow } from "@/lib/hooks"
import { playerName, POSITIONS } from "@/lib/kickbase"

export default function Matchday() {
  const query = useCoach()
  return (
    <>
      <PageHeader title="Dein Team für den Spieltag" description="Aufstellung, Ausfälle und Budget gemeinsam im Blick" />
      <QueryState query={query}>{(coach) => <MatchdayView coach={coach} />}</QueryState>
    </>
  )
}

function MatchdayView({ coach }: { coach: Coach }) {
  const now = useNow(15_000)
  const [selling, setSelling] = useState<SquadPlayer | null>(null)
  const byId = useMemo(() => new Map(coach.squad.map((p) => [p.id, p])), [coach.squad])
  const deadline = coach.matchday ? new Date(coach.matchday.deadline).getTime() : null
  const minutesLeft = deadline ? (deadline - now) / 60_000 : null

  return (
    <div className="space-y-4">
      <Card className="grid grid-cols-2 gap-4 p-4 sm:p-5 lg:grid-cols-4">
        <Stat
          label={coach.matchday ? `Deadline Spieltag ${coach.matchday.day}` : "Deadline"}
          value={
            <span className={cn(minutesLeft != null && minutesLeft < 60 && "text-down", minutesLeft != null && minutesLeft < 360 && minutesLeft >= 60 && "text-warn")}>
              {coach.matchday ? countdown(coach.matchday.deadline, now) : "–"}
            </span>
          }
          hint={coach.matchday ? `${weekdayTime(coach.matchday.deadline)} Uhr · Anpfiff ${weekdayTime(coach.matchday.firstKickoff)}` : "Kein Spieltag geplant"}
        />
        <Stat
          label="Budget"
          value={<span className={cn(coach.budget != null && coach.budget < 0 ? "text-down" : "text-up")}>{compactMoney(coach.budget)}</span>}
          hint={coach.budget == null ? "Budget nicht verfügbar" : coach.budget < 0 ? "Bis zur Deadline ausgleichen" : "Budget ausgeglichen"}
        />
        <Stat label="Erwartete Punkte" value={decimal(coach.savedExpected)} hint={coach.lineupSource === "ranking" ? "Elf aus der Rangliste · Ersatzquelle" : "deine gespeicherte Elf"} />
        <Stat
          label="Beste Elf"
          value={decimal(coach.bestExpected)}
          hint={`${coach.bestFormation} · ${coach.bestExpected - coach.savedExpected >= 0 ? "+" : ""}${decimal(coach.bestExpected - coach.savedExpected)}`}
        />
      </Card>

      {coach.readiness && <ReadinessCard readiness={coach.readiness} />}

      <Checks checks={coach.checks} />

      {coach.rescue && <Rescue coach={coach} byId={byId} onSell={setSelling} />}

      <LineupCard coach={coach} byId={byId} />

      {coach.sellAdvice.length > 0 && <SellAdviceCard coach={coach} byId={byId} onSell={setSelling} />}

      <LeagueForecast coach={coach} />

      <SquadCard coach={coach} onSell={setSelling} />

      <SellDialog player={selling} budget={coach.budget} ratio={coach.sellRatio} onClose={() => setSelling(null)} />
    </div>
  )
}

const READINESS_LABEL = { critical: "Nicht bereit", limited: "Eingeschränkt bereit", ready: "Bereit" } as const

/** W15.19: the matchday readiness. Hard risks first and apart; no score while one of them is open */
function ReadinessCard({ readiness }: { readiness: Readiness }) {
  const { state, score, hard, soft } = readiness
  return (
    <Card>
      <CardHeader
        title={
          <span className="inline-flex items-center gap-2">
            {state === "critical" ? <XCircle className="size-4 text-down" /> : state === "limited" ? <AlertTriangle className="size-4 text-warn" /> : <CheckCircle2 className="size-4 text-up" />}
            Spieltagsbereitschaft: {READINESS_LABEL[state]}
          </span>
        }
        description={score == null ? "Harte Risiken offen – kein Gesamtwert, bis sie behoben sind." : `${score} von 100${soft.length ? ` · ${soft.length} Einschränkung${soft.length === 1 ? "" : "en"}` : ""}`}
      />
      {(hard.length > 0 || soft.length > 0) && (
        <div className="space-y-3 px-4 pb-4 text-sm sm:px-5">
          {hard.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold text-down">Harte Risiken</p>
              <ul className="space-y-1">{hard.map((item) => <li key={item.code} className="flex gap-2"><XCircle className="mt-0.5 size-4 shrink-0 text-down" aria-hidden />{item.text}</li>)}</ul>
            </div>
          )}
          {soft.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold text-muted">Einschränkungen</p>
              <ul className="space-y-1">{soft.map((item) => <li key={item.code} className="flex gap-2"><AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn" aria-hidden />{item.text}</li>)}</ul>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}

const CHECK_STYLE: Record<Check["level"], { icon: typeof Info; tone: string }> = {
  ok: { icon: CheckCircle2, tone: "text-up" },
  info: { icon: Info, tone: "text-muted" },
  warn: { icon: AlertTriangle, tone: "text-warn" },
  error: { icon: XCircle, tone: "text-down" },
}

function Checks({ checks }: { checks: Check[] }) {
  return (
    <Card className="divide-y divide-line">
      {checks.map((check, index) => {
        const { icon: Icon, tone } = CHECK_STYLE[check.level] ?? CHECK_STYLE.info
        return (
          <div key={index} className="flex items-start gap-3 px-4 py-3 sm:px-5">
            <Icon className={cn("mt-0.5 size-5 shrink-0", tone)} />
            <p className="text-sm">{check.message}</p>
          </div>
        )
      })}
    </Card>
  )
}

function Rescue({ coach, byId, onSell }: { coach: Coach; byId: Map<string, SquadPlayer>; onSell: (p: SquadPlayer) => void }) {
  const rescue = coach.rescue!
  return (
    <Card>
      <CardHeader
        title={
          <span className="inline-flex items-center gap-2">
            <ShieldAlert className="size-4 text-down" /> Budget-Retter
          </span>
        }
        description={
          rescue.enough
            ? `Diese Verkäufe bringen dich auf ca. ${compactMoney(rescue.budgetAfter)} und kosten voraussichtlich ${decimal(rescue.expectedLoss)} Punkte.`
            : "Selbst mit allen Verkäufen wird das Budget nicht positiv."
        }
      />
      <div className="divide-y divide-line px-1 pb-2">
        {rescue.sales.map((id) => {
          const player = byId.get(id)
          if (!player) return null
          return (
            <div key={id} className="flex items-center justify-between gap-3 px-3 py-2.5 sm:px-4">
              <PlayerCell player={player} sub={<span>{player.inLineup ? "Startelf" : "Bank"} · {decimal(player.expected.expected)} erw.</span>} />
              <div className="flex items-center gap-3">
                <span className="text-sm tabular-nums">ca. {compactMoney(player.marketValue)}</span>
                <Button size="sm" onClick={() => onSell(player)}>
                  Verkaufen
                </Button>
              </div>
            </div>
          )
        })}
      </div>
      <p className="px-4 pb-4 text-xs text-muted sm:px-5">
        Kickbase nennt den Sofortverkaufspreis vorher nicht, gerechnet wird mit dem Marktwert. Verkauft wird nur auf deinen Klick.
      </p>
    </Card>
  )
}

function LineupCard({ coach, byId }: { coach: Coach; byId: Map<string, SquadPlayer> }) {
  const apply = useApplyLineup()
  const { open } = usePlayerSheet()
  const same = coach.bestLineup.length === coach.savedLineup.length && coach.bestLineup.every((id) => coach.savedLineup.includes(id))
  const rows = [1, 2, 3, 4].map((position) => ({
    position,
    players: coach.bestLineup.map((id) => byId.get(id)).filter((p): p is SquadPlayer => p?.position === position),
  }))
  return (
    <Card>
      <CardHeader
        title={`Beste Elf · ${coach.bestFormation}`}
        description={
          same
            ? "Entspricht deiner gespeicherten Aufstellung."
            : `${coach.savedFormation ?? "Gespeichert"}: ${decimal(coach.savedExpected)} → beste Elf: ${decimal(coach.bestExpected)} erwartete Punkte`
        }
        action={
          coach.lineupOpen ? (
            <Button variant="primary" size="sm" loading={apply.isPending} disabled={same} onClick={() => apply.mutate()}>
              <Save className="size-4" /> In Kickbase speichern
            </Button>
          ) : (
            <Badge>
              <Lock className="size-3" /> gesperrt
            </Badge>
          )
        }
      />
      {apply.error && <p className="px-4 pt-2 text-sm text-down sm:px-5">{apply.error.message}</p>}
      {apply.data && (
        <p className={cn("px-4 pt-2 text-sm sm:px-5", apply.data.confirmed ? "text-up" : "text-warn")}>
          {apply.data.confirmed ? "Gespeichert – Kickbase bestätigt die neue Aufstellung." : "Gesendet, aber Kickbase meldet eine andere Aufstellung zurück. Bitte in der App prüfen."}
        </p>
      )}
      <div className="grid gap-6 p-4 sm:p-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="relative mx-auto flex aspect-[68/92] w-full max-w-lg flex-col justify-around overflow-hidden rounded-xl px-2 py-4">
          <PitchLines />
          {[...rows].reverse().map(({ position, players }) => <div key={position} className="relative z-10 flex justify-evenly gap-1">
            {players.map((player) => <button key={player.id} type="button" onClick={() => open(player.id)}
              aria-label={`${playerName(player)}, ${decimal(player.expected.expected)} erwartete Punkte`}
              className="flex min-h-16 min-w-0 flex-1 flex-col items-center rounded-lg px-1 text-white transition-colors hover:bg-black/20">
              <PlayerAvatar playerId={player.id} pos={player.position} image={player.image} teamId={player.teamId} size={36} />
              <span className="mt-1 max-w-full rounded bg-black/65 px-1 text-center text-[11px] leading-4">{player.lastName}</span>
              <span className="mt-1 rounded bg-black/65 px-2 text-xs font-medium tabular-nums">{decimal(player.expected.expected)}</span>
            </button>)}
            {players.length === 0 && <span className="rounded bg-black/65 px-3 py-2 text-xs text-white">{POSITIONS[position].plural}: unbesetzt</span>}
          </div>)}
        </div>
        <div className="grid content-start gap-4">
        {rows.map(({ position, players }) => (
          <div key={position}>
            <div className="mb-1.5 text-xs font-medium text-muted">{POSITIONS[position].plural}</div>
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {players.map((player) => (
                <LineupPlayer key={player.id} player={player} />
              ))}
            </div>
          </div>
        ))}
        </div>
      </div>
    </Card>
  )
}

function LineupPlayer({ player }: { player: SquadPlayer }) {
  return (
    <div className={cn("flex min-w-0 items-center justify-between gap-2 rounded-xl border border-line px-3 py-2", !player.inLineup && "border-accent/50 bg-accent-soft/30")}>
      <PlayerCell player={player} size={32} className="flex-1" sub={<Opponent player={player} />} />
      <ExpectedBadge player={player} note={player.inLineup ? "gespeichert" : "neu"} />
    </div>
  )
}

/** Expected points on the right of a row, with the chance to play below */
function ExpectedBadge({ player, note }: { player: SquadPlayer; note?: string }) {
  const e = player.expected
  const chance = e.playProbability
  return (
    <div className="shrink-0 text-right" title={e.reasons.join(", ") || undefined}>
      <div className={cn("text-sm font-semibold tabular-nums", e.availability === 0 && "text-down")}>{decimal(e.expected)}</div>
      <div className={cn("text-[11px] tabular-nums", chance != null && chance < 0.5 ? "text-warn" : "text-muted")}>
        {e.availability === 0 ? (e.reasons[0] ?? "fällt aus") : chance != null ? `spielt ${Math.round(chance * 100)} %` : note}
      </div>
    </div>
  )
}

/** Opponent of the next match, kept to one line */
function Opponent({ player }: { player: SquadPlayer }) {
  const teams = useTeamMap()
  const e = player.expected
  if (!e.opponentId) return <span className="truncate text-down">{e.reasons.join(", ") || "kein Spiel"}</span>
  const team = teams.get(e.opponentId)
  return (
    <span className="flex min-w-0 items-center gap-1">
      <span className="shrink-0">{e.home ? "vs" : "@"}</span>
      <TeamLogo teamId={e.opponentId} size={14} />
      <span className="truncate">{team?.name ?? "?"}</span>
      {e.winProbability != null && <span className="shrink-0 text-muted">· {Math.round(e.winProbability * 100)} %</span>}
    </span>
  )
}

function SellAdviceCard({ coach, byId, onSell }: { coach: Coach; byId: Map<string, SquadPlayer>; onSell: (p: SquadPlayer) => void }) {
  return (
    <Card>
      <CardHeader
        title={
          <span className="inline-flex items-center gap-2">
            <TrendingDown className="size-4 text-down" /> Verkaufen vor dem Wertverlust
          </span>
        }
        description={`Prognose bis zur Deadline (${coach.updatesToMatchday} Marktwert-Updates). Verkauft wird vor 22 Uhr zum heutigen Wert.`}
      />
      <div className="divide-y divide-line px-1 pt-2 pb-2">
        {coach.sellAdvice.map((advice) => {
          const player = byId.get(advice.playerId)
          if (!player) return null
          return (
            <div key={advice.playerId} className="flex items-center justify-between gap-3 px-3 py-2.5 sm:px-4">
              <PlayerCell player={player} sub={<span className="truncate">{advice.reason}</span>} />
              <div className="flex shrink-0 items-center gap-3">
                <span className="text-sm font-semibold text-down tabular-nums">{compactMoney(advice.expectedDrop)}</span>
                <Button size="sm" onClick={() => onSell(player)}>
                  Verkaufen
                </Button>
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

function LeagueForecast({ coach }: { coach: Coach }) {
  if (coach.leagueForecast.length === 0) return null
  const top = Math.max(...coach.leagueForecast.map((m) => m.expected), 1)
  return (
    <Card>
      <CardHeader title="Spieltagsprognose der Liga" description="Erwartete Punkte der gespeicherten Elf jedes Managers." />
      <div className="space-y-2 p-4 sm:p-5">
        {coach.leagueForecast.map((manager, index) => (
          <div key={manager.managerId} className="flex items-center gap-3 text-sm">
            <span className="w-5 text-right text-xs text-muted tabular-nums">{index + 1}</span>
            <Avatar name={manager.name} image={manager.image} size={24} />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className={cn("truncate", manager.isSelf && "font-semibold")}>{manager.name}</span>
                <span className="shrink-0 tabular-nums">
                  {decimal(manager.expected)}
                  {(manager.fielded < 11 || manager.unavailable > 0) && (
                    <span className="ml-1.5 text-xs text-warn">
                      {manager.fielded < 11 ? `${manager.fielded}/11` : ""}
                      {manager.unavailable > 0 ? ` ${manager.unavailable} fällt aus` : ""}
                    </span>
                  )}
                </span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-surface-2">
                <div className={cn("h-full rounded-full", manager.isSelf ? "bg-accent" : "bg-muted/40")} style={{ width: `${(manager.expected / top) * 100}%` }} />
              </div>
            </div>
          </div>
        ))}
      </div>
    </Card>
  )
}

function SquadCard({ coach, onSell }: { coach: Coach; onSell: (p: SquadPlayer) => void }) {
  return (
    <Card>
      <CardHeader title={`Kader · ${coach.squad.length} Spieler`} description="Erwartete Punkte aus Form (letzte 5 Spiele), Saisonschnitt, Status und Gegnerstärke." />
      <div className="divide-y divide-line px-1 pt-2 pb-2">
        {coach.squad.map((player) => (
          <div key={player.id} className="flex items-center justify-between gap-2 px-3 py-2.5 sm:px-4">
            <PlayerCell player={player} size={32} className="flex-1" sub={<Opponent player={player} />} />
            <div className="hidden text-right text-xs sm:block">
              <div className="text-muted">Form</div>
              <div className="tabular-nums">{decimal(player.expected.form)}</div>
            </div>
            <div className="hidden text-right text-xs md:block">
              <div className="text-muted">MW</div>
              <Money value={player.marketValue} />
            </div>
            <ExpectedBadge player={player} />
            <Button size="sm" variant="ghost" onClick={() => onSell(player)} title="Sofort an Kickbase verkaufen" className="px-2">
              <BadgeEuro className="size-4" />
              <span className="hidden sm:inline">Verkaufen</span>
            </Button>
          </div>
        ))}
      </div>
    </Card>
  )
}

function SellDialog({
  player,
  budget,
  ratio,
  onClose,
}: {
  player: SquadPlayer | null
  budget: number | null
  ratio: number | null
  onClose: () => void
}) {
  const sell = useSell()
  const confirm = async () => {
    if (!player) return
    try {
      await sell.mutateAsync(player.id)
      onClose()
    } catch {
      // Shown below
    }
  }
  return (
    <Dialog open={player !== null} onClose={onClose} title="Sofortverkauf" size="small">
      {player && (
        <div className="space-y-4 p-6">
          <h2 className="pr-10 text-lg font-semibold">{playerName(player)} sofort verkaufen?</h2>
          <p className="text-sm text-muted">
            Der Spieler geht sofort an Kickbase. Das lässt sich <strong className="text-fg">nicht rückgängig machen</strong>. Marktwert: {money(player.marketValue)}
            {ratio != null && <> · Kickbase zahlte bisher ca. {Math.round(ratio * 100)} % davon</>}
            {budget != null && <> · Budget danach ca. {compactMoney(budget + Math.round(player.marketValue * (ratio ?? 1)))}</>}.
          </p>
          {player.inLineup && <p className="text-sm text-warn">Er steht in deiner Startelf – die Lücke wird bei aktivierter Automatik neu besetzt.</p>}
          {sell.error && <p className="text-sm text-down">{sell.error.message}</p>}
          <div className="flex justify-end gap-2">
            <Button onClick={onClose}>Abbrechen</Button>
            <Button loading={sell.isPending} onClick={confirm} className="border-down/50 font-semibold text-down">
              Verkaufen
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  )
}
