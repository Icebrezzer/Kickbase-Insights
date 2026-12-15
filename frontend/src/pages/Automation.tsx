/**
 * What the app may do on its own, push messages on this device, the quality of the market value
 * forecast and a log of everything the automation did.
 */

import { Bell, BellOff, CheckCircle2, Smartphone, XCircle } from "@/components/icons"
import { type ReactNode, useEffect, useState } from "react"
import { useLocation, useNavigate } from "react-router"
import {
  useAutomationEvents,
  useAutomationSettings,
  useForecastQuality,
  useLearning,
  usePushKey,
  useAutomationForm,
  useBacktest,
  useDataQuality,
  useTrader,
  useTraderDashboard,
  useTraderImport,
  useTraderProfiles,
  withLeague,
  type TraderDashboard,
} from "@/api/hooks"
import { ShadowIntelligence } from "@/components/ShadowIntelligence"
import { WhatIfPanel } from "@/components/WhatIfPanel"
import { ManagerDnaCard } from "@/components/ManagerDnaCard"
import { StrategyStudio } from "@/components/StrategyStudio"
import { useLeagueId } from "@/lib/league"
import type { AutomationSettings, TraderOptions } from "@/api/types"
import { Badge, Button, Card, CardHeader, EmptyState, PageHeader, QueryState, Segmented, Stat } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney, dateTime, decimal, number, share } from "@/lib/format"
import { useNow } from "@/lib/hooks"
import { changes as impactOf, conflicts, verdict } from "@/lib/strategyImpact"
import { nextRoundText, searchFor, tabFrom, TRADER_TABS, type TraderTab } from "@/lib/traderTabs"
import { currentSubscription, disablePush, enablePush, isIos, isStandalone, pushSupported, testPush } from "@/lib/push"

export default function Automation() {
  const settings = useAutomationSettings()
  const location = useLocation()
  const navigate = useNavigate()
  const tab = tabFrom(location.search)
  const open = (next: TraderTab) => navigate({ search: searchFor(next, location.search) }, { replace: true })
  return (
    <>
      <PageHeader title="Auto-Trader" description="Was die App für dich erledigt – pro Liga, jederzeit abschaltbar." />
      {/* W15.13: the state that matters before anything else, on every part */}
      <ControlSummary onOpen={open} />
      <Segmented className="mb-4" value={tab} options={TRADER_TABS.map(({ value, label }) => ({ value, label }))} onChange={open} />
      <div className="space-y-4" role="tabpanel" aria-label={TRADER_TABS.find((entry) => entry.value === tab)?.label}>
        {tab === "overview" && (
          <>
            <TraderDashboardCard />
            <EventsCard />
          </>
        )}
        {tab === "trading" && (
          <>
            <QueryState query={settings}>{(data) => <SettingsCard initial={data} />}</QueryState>
            <TraderCard />
            {/* Push belongs to the alerts above: it is the device they are sent to */}
            <PushCard />
          </>
        )}
        {tab === "strategy" && (
          <>
            <ManagerDnaCard />
            <StrategyStudio />
          </>
        )}
        {tab === "learning" && (
          <>
            <LearningCard />
            <ForecastCard />
          </>
        )}
        {tab === "expert" && (
          <>
            <WhatIfPanel />
            <ShadowIntelligence />
          </>
        )}
      </div>
    </>
  )
}

/** W15.13: trading mode, pause, risk and data, next round, open commitments; read-only, switches stay in "Handel" */
function ControlSummary({ onOpen }: { onOpen: (tab: TraderTab) => void }) {
  const settings = useAutomationSettings().data
  const dashboard = useTraderDashboard().data
  const quality = useDataQuality().data
  const now = useNow()
  const on = !!settings?.trader && settings.traderOnServer !== false
  const mode = !settings ? "…" : !on ? "Aus" : settings.traderLive ? "Live" : "Probelauf"
  const blocked = dashboard?.blocked?.length ?? 0
  const stale = (quality?.blocking ?? []).map((key) => quality?.areas.find((area) => area.key === key)?.label ?? key)
  const short = dashboard?.deadline_forecast?.status === "short"
  const risk = stale.length ? `Daten veraltet: ${stale.join(", ")}` : short ? "Minus zum Anpfiff trotz geplanter Verkäufe"
    : blocked ? `${blocked} Aktion${blocked === 1 ? "" : "en"} blockiert` : "keine Blockade"
  return (
    <Card className="mb-4">
      <div className="grid grid-cols-2 gap-4 p-4 sm:p-5 lg:grid-cols-5">
        <Stat label="Modus" value={<span className={mode === "Live" ? "text-up" : ""}>{mode}</span>}
          hint={settings?.traderOnServer === false ? "auf dem Server abgeschaltet" : on ? (settings?.traderLive ? "bietet und verkauft wirklich" : "nur protokolliert") : "kein Handel"} />
        <Stat label="Gewinnhandel" value={!on ? "–" : dashboard?.paused ? <span className="text-down">pausiert</span> : settings?.traderProfit ? "aktiv" : "aus"}
          hint={dashboard?.paused ? "Stop-Loss oder unzuverlässige Prognose" : undefined} />
        <Stat label="Risiko & Daten" value={<span className={stale.length || short || blocked ? "text-down" : ""}>{stale.length ? "eingeschränkt" : short ? "Spieltag gefährdet" : blocked ? "blockiert" : "in Ordnung"}</span>} hint={risk} />
        <Stat label="Nächste Runde" value={on && dashboard?.at ? nextRoundText(dashboard.next_round, now) : "–"}
          hint={dashboard?.at ? `letzte ${dateTime(dashboard.at)}` : "noch keine Runde"} />
        <Stat label="Offene Gebote" value={dashboard?.open_bids == null ? "–" : compactMoney(dashboard.open_bids)}
          hint={dashboard?.worst_case == null ? undefined : `schlimmster Fall ${compactMoney(dashboard.worst_case)}`} />
      </div>
      <p className="border-t border-line px-4 py-2 text-xs text-muted sm:px-5">
        Ein- und Ausschalten, Live-Handel und Notfallregel:{" "}
        <button type="button" className="min-h-11 font-medium text-accent hover:underline" onClick={() => onOpen("trading")}>Handel</button>
      </p>
    </Card>
  )
}

function Switch({ checked, onChange, label, hint }: { checked: boolean; onChange: (value: boolean) => void; label: ReactNode; hint?: ReactNode }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 py-3">
      <span className="min-w-0">
        <span className="block text-sm font-medium">{label}</span>
        {hint && <span className="mt-0.5 block text-xs text-muted">{hint}</span>}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={cn("relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors", checked ? "bg-accent" : "bg-surface-3")}
      >
        <span className={cn("absolute top-0.5 left-0.5 size-5 rounded-full bg-white shadow transition-transform", checked && "translate-x-5")} />
      </button>
    </label>
  )
}

function SettingsCard({ initial }: { initial: AutomationSettings }) {
  const { form, change, status } = useAutomationForm(initial)
  const [threshold, setThreshold] = useState(String(initial.scoutThreshold))
  // W15.03: the text field follows the stored value (after a conflict, an error or another tab)
  useEffect(() => setThreshold(String(form.scoutThreshold)), [form.scoutThreshold])
  const opts = form.traderOptions
  const setOption = (patch: Partial<TraderOptions>) => change({ traderOptions: { ...form.traderOptions, ...patch } })
  const commitThreshold = () => {
    const value = Number(threshold.replace(/\D/g, ""))
    if (Number.isFinite(value) && value !== form.scoutThreshold) change({ scoutThreshold: value })
  }

  return (
    <Card>
      <CardHeader
        title="Automatik in dieser Liga"
        description={
          form.usesServiceAccount
            ? "Läuft dauerhaft über das Server-Konto."
            : form.sessionExpiresAt
              ? `Läuft, solange deine Anmeldung gilt (bis ${dateTime(form.sessionExpiresAt)}). Danach bitte neu anmelden.`
              : "Läuft, solange du angemeldet bist."
        }
        action={status.state === "saving" ? <Badge>speichert …</Badge> : status.state === "error" ? <Badge className="text-down">nicht gespeichert</Badge> : null}
      />
      {status.state === "error" && (
        <p role="alert" className="mx-4 mb-2 rounded-xl border border-down/40 p-2 text-sm text-down sm:mx-5">
          Nicht gespeichert: {status.text} Angezeigt wird der gespeicherte Stand.
        </p>
      )}
      <div className="divide-y divide-line px-4 pb-2 sm:px-5">
        <Switch
          checked={form.autoLineup}
          onChange={(autoLineup) => change({ autoLineup })}
          label="Beste Elf automatisch aufstellen"
          hint="Nach jedem Transfer und bis zur Deadline alle 5–30 Minuten: Form, Gesundheit und Gegner entscheiden, wer spielt."
        />
        <Switch
          checked={form.deadlineAlerts}
          onChange={(deadlineAlerts) => change({ deadlineAlerts })}
          label="Deadline-Warnungen"
          hint="Push 3 Std., 60 und 15 Min. vor dem ersten Anpfiff, wenn das Budget negativ ist oder die Elf Lücken hat."
        />
        <Switch
          checked={form.listingAlerts}
          onChange={(listingAlerts) => change({ listingAlerts })}
          label="Markt-Alarm"
          hint="Push, wenn ein Transferziel oder ein Schnäppchen unter Marktwert gelistet wird, und wenn ein Konkurrent kurz vor der Deadline im Minus steht."
        />
        <Switch
          checked={form.sellAlerts}
          onChange={(sellAlerts) => change({ sellAlerts })}
          label="Tägliche Verkaufsempfehlung"
          hint="Um 20 Uhr: Spieler, die bis zum Spieltag voraussichtlich an Wert verlieren – rechtzeitig vor dem Update um 22 Uhr."
        />
        <Switch
          checked={form.autoScout}
          onChange={(autoScout) => change({ autoScout })}
          label="Transferziele automatisch auf die Scoutingliste"
          hint="Spieler, deren Prognose fürs nächste Marktwert-Update die Schwelle erreicht. Fallen sie darunter, nimmt die App sie wieder runter – deine eigenen Einträge bleiben."
        />
        <div className={cn("grid gap-3 py-3 sm:grid-cols-2", !form.autoScout && "opacity-50")}>
          <label className="text-sm">
            <span className="mb-1 block text-xs font-medium text-muted">Schwelle (€ Plus beim nächsten Update)</span>
            <input
              inputMode="numeric"
              value={Number(threshold.replace(/\D/g, "") || 0).toLocaleString("de-DE")}
              onChange={(event) => setThreshold(event.target.value)}
              onBlur={commitThreshold}
              disabled={!form.autoScout}
              className="h-10 w-full rounded-xl border border-line bg-surface px-3 tabular-nums"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-xs font-medium text-muted">Höchstens so viele Spieler</span>
            <input
              type="number"
              min={1}
              max={100}
              value={form.scoutLimit}
              onChange={(event) => change({ scoutLimit: Math.max(1, Math.min(100, Number(event.target.value) || 1)) })}
              disabled={!form.autoScout}
              className="h-10 w-full rounded-xl border border-line bg-surface px-3 tabular-nums"
            />
          </label>
        </div>
        <Switch
          checked={form.trader}
          onChange={(trader) => change({ trader })}
          label="Autotrader"
          hint={
            form.traderOnServer === false
              ? "Auf dem Server abgeschaltet (KBI_AUTOMATION__TRADER)."
              : "Bietet für eine bessere Startelf und für Marktwert-Gewinne, verkauft Verletzte, Nicht-Stammspieler und schwache Steigerer – immer mit einem Ersatz pro Position."
          }
        />
        <div className={cn("pb-2", !form.trader && "pointer-events-none opacity-50")}>
          <Switch
            checked={form.traderLive}
            onChange={(traderLive) => {
              if (traderLive && !window.confirm("Ab jetzt bietet und verkauft der Autotrader wirklich bei Kickbase. Verkäufe lassen sich nicht rückgängig machen. Fortfahren?")) return
              change({ traderLive })
            }}
            label="Live handeln"
            hint="Aus: Probelauf – protokolliert und meldet nur, was er tun würde."
          />
          <Switch
            checked={form.traderProfit}
            onChange={(traderProfit) => change({ traderProfit })}
            label="Gewinnhandel zwischen den Spieltagen"
            hint="Kauft Spieler mit steigender Prognose und verkauft sie, sobald die Prognose dreht. Pausiert nach dem Wochen-Stop-Loss."
          />
          <Switch
            checked={opts.shadow}
            onChange={(shadow) => setOption({ shadow })}
            label="Schattentransfers"
            hint="Verfolgt ausgelassene Käufe und echte Verkäufe auf dem Papier weiter: Hätte das Gebot gereicht, was brachte der Spieler, was tat der Marktwert nach dem Verkauf? Daraus lernt er Gebotshöhe, Prognose-Vertrauen und Tausch-Schwelle."
          />
          <Switch
            checked={opts.rescueOverride}
            onChange={(rescueOverride) => {
              if (
                rescueOverride &&
                !window.confirm(
                  "Notfallregel einschalten? Reicht der Verkauf von Bankspielern nicht, um das Minus vor dem Anpfiff auszugleichen, darf der Autotrader dann auch gesperrte Stammspieler und frische Käufe sofort verkaufen. Das kostet Punkte, verhindert aber 0 Punkte am Spieltag.",
                )
              )
                return
              setOption({ rescueOverride })
            }}
            label="Notfallregel: Stammspieler für Minus-Rettung verkaufen"
            hint="Aus: Rettungsverkäufe lassen gesperrte Spieler stehen, reicht das nicht, kommt eine Push-Warnung."
          />
          <details className="py-3">
            <summary className="cursor-pointer text-sm font-medium">Feineinstellungen</summary>
            <div className="mt-3 space-y-4">
              <ProfilePicker current={opts} onApply={(next) => setOption(next)} switches={{ profit: form.traderProfit, live: form.traderLive }} />
              <OptionGroup title="Startelf">
                <OptionField label="Mindest-Plus erwartete Punkte der Elf" value={opts.minGain} min={0} max={100} decimals onCommit={(minGain) => setOption({ minGain })} />
                <OptionField label="Höchster Mehrpreis je zusätzlichem Punkt (€)" hint="Gebot minus Marktwert des verdrängten Spielers, geteilt durch das Punkte-Plus" value={opts.maxCostPerPoint} min={0} max={50_000_000} money onCommit={(maxCostPerPoint) => setOption({ maxCostPerPoint })} />
                <OptionField label="Punkteschnitt mindestens besser (%)" value={opts.minAvgEdge} min={0} max={200} onCommit={(minAvgEdge) => setOption({ minAvgEdge })} />
                <OptionField label="Mindest-Einsatzquote letzte 5 Spiele (%)" value={opts.minPlay} min={0} max={100} onCommit={(minPlay) => setOption({ minPlay })} />
                <Switch
                  checked={opts.upgradeCrossPosition}
                  onChange={(upgradeCrossPosition) => setOption({ upgradeCrossPosition })}
                  label="Formationswechsel nach Punkten bewerten"
                  hint="Verdrängt ein Neuzugang einen Spieler anderer Position (neue Formation), zählen die erwarteten Punkte am nächsten Spieltag und in den nächsten 3 Spielen statt des Punkteschnitts des Verdrängten."
                />
                <OptionField label="Anteil des freien Budgets je Startelf-Gebot (%)" value={opts.lineupShare} min={10} max={100} onCommit={(lineupShare) => setOption({ lineupShare })} />
                <OptionField label="Gebotsaufschlag nach Platzverkauf (Faktor)" hint="0,6 = bis zu 60 % zusätzlich. Wirkt nur mit strategy_parameters ab dry_run; off und shadow behalten den Code-Standard." value={opts.roomBidExtra} min={0} max={1} decimals onCommit={(roomBidExtra) => setOption({ roomBidExtra })} />
              </OptionGroup>
              <OptionGroup title="Gewinnhandel">
                <OptionField label="Sofortverkauf bringt (% des Marktwerts)" hint="Kickbase zahlt beim Verkauf an Kickbase den vollen Marktwert (100). 90 ist die frühere vorsichtige Annahme. Gilt auch für Kredit und Rettung" value={opts.sellRatio} min={50} max={100} onCommit={(sellRatio) => setOption({ sellRatio })} />
                <OptionField label="Höchstens gebunden in Gewinnhandel (% von Teamwert + Kontostand)" hint="Alle Gewinnkäufe und offenen Gewinn-Gebote zusammen" value={opts.profitShare} min={10} max={100} onCommit={(profitShare) => setOption({ profitShare })} />
                <OptionField label="Mindestrendite netto (%)" hint="Nach Sofortverkauf zur eingestellten Verkaufsquote, bezogen auf das Gebot" value={opts.minRoi} min={0} max={100} decimals onCommit={(minRoi) => setOption({ minRoi })} />
                <OptionField label="Wochen-Stop-Loss (€, 0 = aus)" hint="Realisierte Verluste des Gewinnhandels plus Buchverluste offener Positionen" value={opts.stopLoss} min={0} max={100_000_000} money onCommit={(stopLoss) => setOption({ stopLoss })} />
                <OptionField label="Verkauf bei Verlust je Position (%, 0 = aus)" hint="Netto nach Sofortverkauf, gemessen am Kaufpreis, solange die Prognose nicht steigt" value={opts.positionStop} min={0} max={100} onCommit={(positionStop) => setOption({ positionStop })} />
                <OptionField label="Trailing-Stop unter dem Höchststand (%, 0 = aus)" hint="Sichert einen Gewinn, wenn der Marktwert vom Höchststand seit dem Kauf so weit fällt" value={opts.trailingStop} min={0} max={50} onCommit={(trailingStop) => setOption({ trailingStop })} />
                <OptionField label="Höchstens halten ohne Aussicht (Tage, 0 = aus)" value={opts.maxHoldDays} min={0} max={60} onCommit={(maxHoldDays) => setOption({ maxHoldDays })} />
                <OptionField label="Verkauf bei Prognoserückgang (%)" hint="Wird erst mit strategy_parameters ab dry_run wirksam; off und shadow behalten den Code-Standard." value={opts.turnSharePct} min={0} max={5} decimals onCommit={(turnSharePct) => setOption({ turnSharePct })} />
              </OptionGroup>
              <OptionGroup title="Sicherheit">
                <OptionField label="Budget-Reserve, nie ausgegeben (€)" value={opts.reserve} min={0} max={500_000_000} money onCommit={(reserve) => setOption({ reserve })} />
                <label className="text-sm">
                  <span className="mb-1 block text-xs font-medium text-muted">Kreditrahmen nutzen</span>
                  <select
                    value={opts.creditMode}
                    onChange={(event) => {
                      const creditMode = Number(event.target.value)
                      if (
                        creditMode === 2 &&
                        !window.confirm(
                          "Kredit auch für Gewinnhandel? Der Trader darf dann ins Minus gehen, um auf steigende Marktwerte zu spekulieren. Er zahlt es vor dem Spieltag zurück, notfalls mit Verlust. Riskanter als die Standard-Einstellung.",
                        )
                      )
                        return
                      setOption({ creditMode })
                    }}
                    className="h-10 w-full rounded-xl border border-line bg-surface px-3"
                  >
                    <option value={0}>Nie</option>
                    <option value={1}>Für Startelf und Ersatz</option>
                    <option value={2}>Auch für Gewinnhandel</option>
                  </select>
                  <span className="mt-0.5 block text-xs text-muted">Nur so weit, wie verkaufbare Bankspieler ihn bis zum Spieltag zurückzahlen</span>
                </label>
                <label className="text-sm">
                  <span className="mb-1 block text-xs font-medium text-muted">Ersatzbank</span>
                  <select
                    value={opts.benchStrategy}
                    onChange={(event) => setOption({ benchStrategy: Number(event.target.value) })}
                    className="h-10 w-full rounded-xl border border-line bg-surface px-3"
                  >
                    <option value={0}>Volle Absicherung jeder Position</option>
                    <option value={1}>Minimal: Ersatztorwart und ein Feldspieler</option>
                    <option value={2}>Keine Bank zwischen den Spieltagen</option>
                  </select>
                  <span className="mt-0.5 block text-xs text-muted">
                    Wirkt erst mit dem Feature Flag „flexible_bench“. Ab 24 Std. vor dem Spieltag gilt bei „Keine Bank“ wieder volle Absicherung.
                  </span>
                </label>
                <OptionField
                  label="Höchstens so viel des freigegebenen Kredits nutzen (%)"
                  hint="100 = den ganzen Kredit, den Verkäufe bis zum Spieltag decken. Weniger lässt einen Puffer"
                  value={opts.creditUtilization}
                  min={0}
                  max={100}
                  onCommit={(creditUtilization) => setOption({ creditUtilization })}
                />
                <OptionField label="Höchstpreis für einen Ersatzspieler (€)" value={opts.coverMaxPrice} min={0} max={50_000_000} money onCommit={(coverMaxPrice) => setOption({ coverMaxPrice })} />
                <OptionField label="Neue Snapshots pro Runde" value={opts.snapshotLimit} min={1} max={200} onCommit={(snapshotLimit) => setOption({ snapshotLimit })} />
                <OptionField label="Snapshot-Aufbewahrung (Tage)" value={opts.snapshotDays} min={7} max={365} onCommit={(snapshotDays) => setOption({ snapshotDays })} />
                <OptionField label="Gebote pro Tag" value={opts.dailyBids} min={0} max={30} onCommit={(dailyBids) => setOption({ dailyBids })} />
                <OptionField label="Verkäufe pro Tag" value={opts.dailySales} min={0} max={30} onCommit={(dailySales) => setOption({ dailySales })} />
                <OptionField label="Verkauf für Platz: Minuten vor Auktionsende" value={opts.sellWindow} min={5} max={180} onCommit={(sellWindow) => setOption({ sellWindow })} />
                <OptionField label="Stammspieler-Sperre: Minuten vor dem 1. Anpfiff" hint="Bis 5 Min. nach dem ersten Anpfiff des Spieltags" value={opts.starterLock} min={0} max={1440} onCommit={(starterLock) => setOption({ starterLock })} />
              </OptionGroup>
            </div>
          </details>
        </div>
      </div>
    </Card>
  )
}

function OptionGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <div className="mb-2 text-xs font-semibold tracking-wide text-muted uppercase">{title}</div>
      <div className="grid gap-3 sm:grid-cols-2">{children}</div>
    </div>
  )
}

/** A number that is saved when the field is left, clamped to the server's bounds. */
function OptionField({
  label,
  hint,
  value,
  min,
  max,
  money,
  decimals,
  onCommit,
}: {
  label: string
  hint?: string
  value: number
  min: number
  max: number
  money?: boolean
  decimals?: boolean
  onCommit: (value: number) => void
}) {
  const [text, setText] = useState(String(value))
  useEffect(() => setText(String(value)), [value])
  const parse = (raw: string) => (money ? Number(raw.replace(/\D/g, "") || 0) : Number(raw.replace(",", ".")))
  const commit = () => {
    const parsed = parse(text)
    const next = Number.isFinite(parsed) ? Math.max(min, Math.min(max, decimals ? parsed : Math.round(parsed))) : value
    setText(String(next))
    if (next !== value) onCommit(next)
  }
  return (
    <label className="text-sm">
      <span className="mb-1 block text-xs font-medium text-muted">{label}</span>
      <input
        inputMode={money ? "numeric" : "decimal"}
        value={money ? parse(text).toLocaleString("de-DE") : text}
        onChange={(event) => setText(event.target.value)}
        onBlur={commit}
        className="h-10 w-full rounded-xl border border-line bg-surface px-3 tabular-nums"
      />
      {hint && <span className="mt-0.5 block text-xs text-muted">{hint}</span>}
    </label>
  )
}

const PURPOSE_LABELS: Record<string, string> = {
  lineup: "Startelf",
  cover: "Ersatz",
  near: "knapp verworfen",
  profit: "Gewinn",
  room: "Platz",
  rescue: "Budget",
  turn: "Prognose",
  exit: "Ausstieg",
}
const STATUS_LABELS: Record<string, string> = {
  planned: "Probelauf",
  open: "offen",
  won: "gewonnen",
  lost: "verloren",
  expired: "abgelaufen",
  sold: "verkauft",
  pending: "wird gesendet",
  unknown: "unklar, wird abgeglichen",
  failed: "fehlgeschlagen",
  watching: "Auktion läuft",
  holding: "gehalten",
  done: "ausgewertet",
}

/** W15.14: what each profile stands for, in one sentence */
const PROFILE_HINTS: Record<string, string> = {
  conservative: "Konservativ: höhere Reserve, strengere Kaufschwellen, kleiner Gewinnhandel, früher Stop-Loss.",
  balanced: "Ausgewogen: die Standardwerte.",
  aggressive: "Offensiv: keine Reserve, Kredit auch für Gewinnhandel, mehr Gebote, späterer Stop-Loss.",
}

const PROFILE_LABELS: Record<string, string> = {
  conservative: "Konservativ",
  balanced: "Ausgewogen (Standard)",
  aggressive: "Offensiv",
}
const OPTION_LABELS: Record<string, string> = {
  minGain: "Mindest-Plus der Elf",
  maxCostPerPoint: "Preis je Punkt",
  minAvgEdge: "Schnitt besser",
  minPlay: "Einsatzquote",
  lineupShare: "Budget je Startelf-Gebot",
  profitShare: "Gewinnhandel gesamt",
  reserve: "Reserve",
  coverMaxPrice: "Ersatz höchstens",
  dailyBids: "Gebote",
  dailySales: "Verkäufe",
  stopLoss: "Wochen-Stop-Loss",
  sellWindow: "Verkaufsfenster",
  starterLock: "Stammspieler-Sperre",
  minRoi: "Mindestrendite",
  creditMode: "Kredit",
  trailingStop: "Trailing-Stop",
  positionStop: "Positions-Stop",
  maxHoldDays: "Haltedauer",
  shadow: "Schattentransfers",
  rescueOverride: "Notfallregel",
  sellRatio: "Verkaufsquote %",
  upgradeCrossPosition: "Formationswechsel nach Punkten",
  benchStrategy: "Ersatzbank",
  creditUtilization: "Kreditauslastung",
  snapshotDays: "Snapshot-Aufbewahrung",
  snapshotLimit: "Neue Snapshots pro Runde",
  roomBidExtra: "Gebotsaufschlag nach Platzverkauf",
  turnSharePct: "Verkauf bei Prognoserückgang",
}

/** A strategy profile as a starting point: shows what would change, applies only after a confirmation.
 *  The switches (shadow trades, emergency rule) stay as they are. */
/** Profiles never change these: switches and facts about Kickbase, not strategy */
const PROFILE_KEEPS: (keyof TraderOptions)[] = ["shadow", "rescueOverride", "sellRatio", "upgradeCrossPosition", "benchStrategy", "creditUtilization", "snapshotDays", "snapshotLimit", "roomBidExtra", "turnSharePct"]

function ProfilePicker({ current, onApply, switches }: { current: TraderOptions; onApply: (next: TraderOptions) => void; switches: { profit: boolean; live: boolean } }) {
  const profiles = useTraderProfiles()
  const [name, setName] = useState("")
  const chosen = name && profiles.data ? profiles.data[name] : null
  const changed = chosen
    ? (Object.keys(chosen) as (keyof TraderOptions)[]).filter(
        (key) => !PROFILE_KEEPS.includes(key) && chosen[key] !== current[key],
      )
    : []
  // W15.14: unit and direction of risk per value, the overall direction and conflicts, before applying
  const impact = chosen ? impactOf(current, chosen, changed) : []
  const next = chosen ? { ...chosen, ...Object.fromEntries(PROFILE_KEEPS.map((key) => [key, current[key]])) } as TraderOptions : null
  const problems = next ? conflicts(next, switches) : []
  return (
    <div className="rounded-xl border border-line p-3 text-sm">
      <label className="block">
        <span className="mb-1 block text-xs font-medium text-muted">Strategieprofil als Ausgangspunkt</span>
        <select value={name} onChange={(event) => setName(event.target.value)} className="h-10 w-full rounded-xl border border-line bg-surface px-3">
          <option value="">Profil wählen …</option>
          {Object.keys(profiles.data ?? {}).map((key) => (
            <option key={key} value={key}>
              {PROFILE_LABELS[key] ?? key}
            </option>
          ))}
        </select>
      </label>
      {chosen && (
        <div className="mt-2 space-y-2">
          {impact.length === 0 ? (
            <p className="text-muted">Deine Einstellungen entsprechen schon diesem Profil.</p>
          ) : (
            <>
              <p className="text-xs font-medium">{PROFILE_HINTS[name] ?? ""} Gegenüber jetzt: {verdict(impact)}.</p>
              <ul className="space-y-0.5 text-xs">
                {impact.map((c) => (
                  <li key={c.key}>
                    {OPTION_LABELS[c.key] ?? c.key}: <span className="text-muted line-through">{c.before}</span> → {c.after}{" "}
                    <span className={cn("text-muted", c.risk === "mehr Risiko" && "text-down")}>({c.risk})</span>
                  </li>
                ))}
              </ul>
              {problems.length > 0 && (
                <ul role="alert" className="space-y-0.5 rounded-lg border border-down/40 p-2 text-xs text-down">
                  {problems.map((text) => <li key={text}>Konflikt: {text}</li>)}
                </ul>
              )}
              <p className="text-xs text-muted">Schalter (Schattentransfers, Notfallregel, Live) und Sicherheitsprüfungen bleiben unverändert.</p>
              <Button
                size="sm"
                onClick={() => {
                  if (!next) return
                  if (problems.length && !window.confirm(`Trotz ${problems.length} Konflikt${problems.length === 1 ? "" : "en"} übernehmen?\n\n${problems.join("\n")}`)) return
                  onApply(next)
                  setName("")
                }}
              >
                {impact.length} Werte übernehmen
              </Button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

const STRATEGY_LABELS: Record<string, string> = {
  none: "Kein Handel",
  reference: "Alte Regel (vor dem Sicherheits-Patch)",
  conservative: "Konservativ",
  balanced: "Ausgewogen",
  aggressive: "Offensiv",
}

/** The profit trading strategies replayed on this league's real auctions, on request */
function BacktestPanel() {
  const run = useBacktest()
  const data = run.data
  return (
    <details className="rounded-xl border border-line px-3 py-2">
      <summary className="cursor-pointer text-sm font-medium">Strategien im Rückblick vergleichen (Backtest)</summary>
      <div className="space-y-3 py-3 text-sm">
        <p className="text-muted">
          Spielt den Gewinnhandel auf den echten Kickbase-Auktionen dieser Liga nach: gekauft nur, wenn das Gebot über dem echten
          Gewinnerpreis lag, mit dem Wissen von damals. Startelf und Spieltage sind nicht enthalten. Kein Versprechen für die Zukunft.
        </p>
        <Button size="sm" onClick={() => run.mutate()} disabled={run.isPending}>
          {run.isPending ? "rechnet …" : data ? "Erneut berechnen" : "Backtest starten"}
        </Button>
        {run.error && <p className="text-down">{run.error.message}</p>}
        {data && (
          <>
            <p className="text-xs text-muted">
              {data.data.auctions} Auktionen, {data.windows.length} Testzeiträume, je{" "}
              {compactMoney(data.data.start_capital_per_window ?? 0)} Startkapital
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-sm tabular-nums">
                <thead className="text-left text-xs text-muted">
                  <tr>
                    <th className="py-1 pr-3 font-medium">Strategie</th>
                    <th className="py-1 pr-3 font-medium">Ergebnis</th>
                    <th className="hidden py-1 pr-3 font-medium sm:table-cell">Max. Rückgang</th>
                    <th className="py-1 pr-3 font-medium">Käufe</th>
                    <th className="hidden py-1 font-medium sm:table-cell">Verlusttrades</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {data.results.map((r) => (
                    <tr key={r.strategy}>
                      <td className="py-1.5 pr-3">{STRATEGY_LABELS[r.strategy] ?? r.strategy}</td>
                      <td className={cn("py-1.5 pr-3", r.net_profit > 0 ? "text-up" : r.net_profit < 0 ? "text-down" : "")}>
                        {compactMoney(r.net_profit)}
                      </td>
                      <td className="hidden py-1.5 pr-3 sm:table-cell">{compactMoney(r.max_drawdown)}</td>
                      <td className="py-1.5 pr-3">
                        {r.won} / {r.bids}
                      </td>
                      <td className="hidden py-1.5 sm:table-cell">{r.losing_trades}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {data.results.every((r) => r.bids === 0) && (
              <p className="text-xs text-muted">Keine Strategie hätte geboten: Keine Auktion erfüllte die Mindestmarge.</p>
            )}
          </>
        )}
      </div>
    </details>
  )
}

/** Debug export for an AI review, and the import of the values it suggests, without a new build */
function TraderTuning() {
  const leagueId = useLeagueId()
  const [days, setDays] = useState(7)
  const importer = useTraderImport()
  const [error, setError] = useState<string | null>(null)

  async function upload(file: File) {
    setError(null)
    try {
      importer.mutate(JSON.parse(await file.text()))
    } catch {
      setError("Die Datei ist kein gültiges JSON.")
    }
  }

  return (
    <details className="rounded-xl border border-line px-3 py-2">
      <summary className="cursor-pointer text-sm font-medium">Debug-Export und Import</summary>
      <div className="space-y-3 py-3 text-sm">
        <p className="text-muted">
          Der Export enthält Einstellungen, gelernte Werte, Gebote, Verkäufe, Schattentransfers und für jede Runde die Begründung je
          Spieler – zum Prüfen mit einer KI. Deren Vorschlag als JSON <code>{'{"options": {…}, "learned": {…}}'}</code> importieren:
          nur die genannten Werte ändern sich, alles wird auf die Grenzen begrenzt. Gelernte Werte gelten für alle Ligen.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={days}
            onChange={(event) => setDays(Number(event.target.value))}
            aria-label="Zeitraum des Exports"
            className="h-9 rounded-lg border border-line bg-surface px-2"
          >
            {[1, 3, 7, 14, 21].map((d) => (
              <option key={d} value={d}>
                letzte {d} {d === 1 ? "Tag" : "Tage"}
              </option>
            ))}
          </select>
          <a
            href={`/api${withLeague(`/automation/trader/export?days=${days}`, leagueId)}`}
            download={`autotrader-${leagueId ?? "liga"}-${new Date().toISOString().slice(0, 10)}.json`}
            className="inline-flex h-9 items-center rounded-lg border border-line px-3 font-medium hover:bg-surface-2"
          >
            Exportieren
          </a>
          <label className="inline-flex h-9 cursor-pointer items-center rounded-lg border border-line px-3 font-medium hover:bg-surface-2">
            Importieren…
            <input
              type="file"
              accept="application/json,.json"
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0]
                event.target.value = ""
                if (file) void upload(file)
              }}
            />
          </label>
        </div>
        {(error || importer.error) && <p className="text-down">{error ?? importer.error?.message}</p>}
        {importer.data && (
          <p className="text-up">
            Übernommen.
            {importer.data.ignored.length > 0 && <span className="text-muted"> Unbekannt und ignoriert: {importer.data.ignored.join(", ")}</span>}
          </p>
        )}
      </div>
    </details>
  )
}

const PHASE_LABELS: Record<string, string> = {
  normal: "Normaler Handel",
  prepare: "Vorbereitung (24 Std. vor dem Spieltag)",
  repay: "Rückzahlung vor dem Spieltag",
  final: "Letzte Stunde vor dem Spieltag",
}
const RISK_LABELS: Record<string, string> = {
  KILL_SWITCH: "Autotrader ausgeschaltet",
  BID_INVALID: "ungültiges Gebot",
  AUCTION_EXPIRED: "Auktion abgelaufen",
  AUCTION_UNKNOWN: "Auktionsende unbekannt",
  NOT_LISTED: "nicht mehr auf dem Markt",
  OVER_BUDGET: "Budget reicht nicht, wenn alle Gebote gewinnen",
  SQUAD_FULL: "Kader wäre voll",
  CLUB_FULL: "Vereinslimit",
  CLUB_UNKNOWN: "Verein unbekannt",
  DATA_STALE: "Spielplan veraltet",
  DAILY_BIDS: "Tageslimit Gebote",
  DAILY_SALES: "Tageslimit Verkäufe",
  BLOCKED: "gesperrt (Rückkauf oder unklarer Aufruf)",
  PROFIT_NEGATIVE: "netto kein Gewinn",
  PHASE: "zu nah am Spieltag",
  NOT_OWNED: "nicht im Kader",
  LOCKED: "gesperrt",
  STARTER: "Stammspieler",
  BREAKS_COVER: "letzter Ersatz der Position",
  NEW_GAP: "würde eine Lücke reißen",
  MANUAL_BID: "eigenes Gebot, bleibt",
  NOT_OPEN: "kein offenes Gebot",
}
const VERDICT_LABELS: Record<string, string> = {
  SPORT: "verkaufen: fällt aus",
  STOP: "verkaufen: Verlustgrenze",
  TRAIL: "verkaufen: Trailing-Stop",
  TURN: "verkaufen: Prognose dreht",
  TAKE: "verkaufen: Gewinn mitnehmen",
  TIME: "verkaufen: zu lange gehalten",
  halten: "halten",
}

const MONEY_PURPOSES: [string, string][] = [
  ["lineup", "Startelf und Ersatz"],
  ["profit", "Gewinnhandel"],
]

/** Why the trader buys or does not (E01.05): the Kickbase max bid next to the money it releases, with
 *  every limit in between, the most frequent reasons of the last 7 days and how good the forecast is */
function TraderDiagnosis({ d }: { d: TraderDashboard }) {
  const check = d.money_check
  const week = d.rejections?.d7
  const forecast = d.forecast_quality?.h1
  if (!check && !week) return null
  const text = (code: string) => d.reason_texts?.[code] ?? code
  const top = week ? Object.entries(week.primary).filter(([code]) => code !== "BID_PLANNED").slice(0, 5) : []
  const behind = week ? Object.entries(week.secondary).slice(0, 3) : []
  return (
    <details open className="rounded-xl border border-line px-3 py-2">
      <summary className="cursor-pointer text-sm font-medium">Warum kauft der Trader – oder nicht?</summary>
      <div className="space-y-3 py-2 text-sm">
        {check && (
          <div>
            <p className="text-xs text-muted">
              Kickbase erlaubt Gebote bis {compactMoney(check.max_bid)}
              {check.open_bids ? `, nach offenen Geboten ${compactMoney(check.max_bid_free)}` : ""}. Der Trader gibt davon frei:
            </p>
            <ul className="mt-1 space-y-1.5">
              {MONEY_PURPOSES.map(([key, label]) => {
                const released = check.released[key]
                const limits = Object.entries(check.limits[key] ?? {}).sort((a, b) => b[1] - a[1])
                return (
                  <li key={key}>
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="min-w-0">{label}</span>
                      <span className={cn("shrink-0 tabular-nums", released != null && released <= 0 && "text-down")}>{compactMoney(released)}</span>
                    </div>
                    {limits.length > 0 && (
                      <p className="text-xs text-muted">weniger durch: {limits.map(([code, amount]) => `${text(code)} ${compactMoney(amount)}`).join(" · ")}</p>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        )}
        {week && (
          <div>
            <p className="text-xs text-muted">
              Letzte 7 Tage: {week.checked} Spieler geprüft, {week.with_bid} mit Gebot. Häufigste Gründe ohne Gebot (je Spieler und Tag einmal gezählt):
            </p>
            {top.length > 0 ? (
              <ul className="mt-1 space-y-0.5">
                {top.map(([code, count]) => (
                  <li key={code} className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0">{text(code)}</span>
                    <span className="shrink-0 tabular-nums text-muted">{count}×</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted">Noch keine Gründe gezählt.</p>
            )}
            {behind.length > 0 && (
              <p className="mt-1 text-xs text-muted">Dahinter oft: {behind.map(([code, count]) => `${text(code)} (${count}×)`).join(" · ")}</p>
            )}
          </div>
        )}
        {d.deadline_forecast && (
          <div>
            <p className="text-xs text-muted">Kontostand zum Anpfiff (alle offenen Gebote, die vorher enden, gewonnen):</p>
            <ul className="mt-1 space-y-0.5">
              {[
                ["Schlimmster Fall", d.deadline_forecast.worst],
                ["Erwartet (nach Zuschlagschance)", d.deadline_forecast.expected],
                ["Pessimistisch nach möglichen Verkäufen", d.deadline_forecast.after_sales],
              ].map(([label, value]) => (
                <li key={String(label)} className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0">{label}</span>
                  <span className={cn("shrink-0 tabular-nums", typeof value === "number" && value < 0 && "text-down")}>
                    {typeof value === "number" ? compactMoney(value) : "–"}
                  </span>
                </li>
              ))}
            </ul>
            <p className={cn("mt-1 text-xs", d.deadline_forecast.status === "short" ? "text-down" : "text-muted")}>
              {d.deadline_forecast.status === "ok"
                ? "Auch im schlimmsten Fall kein Minus zum Anpfiff."
                : d.deadline_forecast.status === "needs_sales"
                  ? "Im schlimmsten Fall nötig: Verkäufe bis zur Tilgungsphase decken es."
                  : "Gefährdet: Selbst alle möglichen Verkäufe bis zur Tilgungsphase reichen pessimistisch nicht."}
            </p>
          </div>
        )}
        {forecast && forecast.n > 0 && (
          <p className="text-xs text-muted">
            Marktwertprognose: Richtung des nächsten Updates in {share(forecast.hit_rate)} der Fälle richtig, im Mittel{" "}
            {forecast.mae_pct == null ? "–" : `${decimal(forecast.mae_pct)} %`} des Marktwerts daneben ({forecast.n} Beobachtungen,{" "}
            {d.forecast_quality?.days ?? 0} Tage).
          </p>
        )}
      </div>
    </details>
  )
}

/** The trader now: money and risk, the eleven, its positions and protections, and why it bought or
 *  passed on the market players of its latest round */
function TraderDashboardCard() {
  const query = useTraderDashboard()
  const d = query.data
  if (!d?.at) return null
  const signed = (v: number | null | undefined) => (v == null ? "–" : compactMoney(v))
  const tone = (v: number | null | undefined) => (v == null || v === 0 ? "" : v > 0 ? "text-up" : "text-down")
  return (
    <Card>
      <CardHeader
        title="Autotrader jetzt"
        description={`${PHASE_LABELS[d.phase ?? "normal"] ?? d.phase} · Stand ${dateTime(d.at)}${d.deadline ? ` · Spieltag ${dateTime(d.deadline)}` : ""}`}
        action={<Badge className={d.live ? "text-up" : ""}>{d.live ? "Live" : "Probelauf"}</Badge>}
      />
      <div className="space-y-4 p-4 sm:p-5">
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Kontostand" value={signed(d.budget)} hint={`offene Gebote ${signed(d.open_bids)}`} />
          <Stat
            label="Frei verfügbar"
            value={<span className={tone(d.cash_free)}>{signed(d.cash_free)}</span>}
            hint={
              d.credit_mode === 0
                ? "Kredit ausgeschaltet"
                : `+ Kredit bis ${signed(d.credit)} (${d.credit_mode === 2 ? "auch Gewinnhandel" : "nur Startelf und Ersatz"})`
            }
          />
          <Stat
            label="Schlimmster Fall"
            value={<span className={tone(d.worst_case)}>{signed(d.worst_case)}</span>}
            hint="Kontostand, wenn alle offenen Gebote gewinnen"
          />
          <Stat
            label="Startelf-Lücken"
            value={`${d.gaps_confirmed ?? "–"}`}
            hint={`mit allen offenen Geboten: ${d.gaps_projected ?? "–"}`}
          />
          <Stat label="Offene Positionen" value={<span className={tone(d.unrealized)}>{signed(d.unrealized)}</span>} hint="netto, wenn jetzt verkauft" />
          <Stat
            label="Gewinnhandel"
            value={signed(d.stats.trading_result)}
            hint="Realisierte Ausstiege und Umschichtungen"
          />
          <Stat label="Kaderumbau" value={signed(d.stats.squad_result)} hint="Platzbeschaffung und Rettungsverkäufe" />
          <Stat
            label="Alle Verkäufe netto"
            value={<span className={tone(d.stats.realized)}>{signed(d.stats.realized)}</span>}
            hint={d.stats.unknown_profits ? `${d.stats.unknown_profits} Verkäufe mit unbekanntem Gewinn nicht enthalten` : `${d.stats.sales} Verkäufe`}
          />
          <Stat
            label="Auktionen"
            value={d.stats.win_rate == null ? "–" : share(d.stats.win_rate)}
            hint={`${d.stats.auctions_won} gewonnen, ${d.stats.auctions_lost} verloren · Ø Aufschlag ${d.stats.avg_markup == null ? "–" : share(d.stats.avg_markup)}`}
          />
          <Stat
            label="Abgewehrt"
            value={`${d.stats.blocked_this_week}`}
            hint={`riskante Aktionen diese Woche · Spieltage gefährdet ${d.stats.matchdays_at_risk}, gerettet ${d.stats.matchdays_rescued}`}
          />
        </div>

        <TraderDiagnosis d={d} />

        {d.protections && d.protections.length > 0 && (
          <div>
            <p className="mb-1 text-xs font-medium text-muted">Aktive Schutzregeln</p>
            <ul className="flex flex-wrap gap-1.5">
              {d.protections.map((p) => (
                <li key={p}>
                  <Badge>{p}</Badge>
                </li>
              ))}
            </ul>
          </div>
        )}

        {d.positions && d.positions.length > 0 && (
          <div>
            <p className="mb-1 text-xs font-medium text-muted">Gewinnpositionen</p>
            <ul className="divide-y divide-line text-sm">
              {d.positions.map((p) => (
                <li key={p.player_id} className="flex items-center justify-between gap-3 py-1.5">
                  <span className="min-w-0 truncate">{p.name ?? p.player_id}</span>
                  <span className="shrink-0 text-right tabular-nums">
                    <span className={tone(p.net_now)}>{signed(p.net_now)}</span>
                    <span className="block text-xs text-muted">{VERDICT_LABELS[(p.verdict ?? "").split(",")[0]] ?? p.verdict}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {d.actions && d.actions.length > 0 && (
          <div>
            <p className="mb-1 text-xs font-medium text-muted">Geplant in dieser Runde</p>
            <ul className="space-y-1 text-sm">
              {d.actions.map((a) => (
                <li key={`${a.kind}-${a.name}`}>
                  {_verbLabel(a.kind)} {a.name} {a.kind === "bid" ? compactMoney(a.price) : ""} <span className="text-muted">– {a.reason}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {d.blocked && d.blocked.length > 0 && (
          <div>
            <p className="mb-1 text-xs font-medium text-muted">Von der Risikoprüfung blockiert</p>
            <ul className="space-y-1 text-sm">
              {d.blocked.map((b) => (
                <li key={`${b.kind}-${b.player_id}`}>
                  {_verbLabel(b.kind)} {b.name}: <span className="text-down">{RISK_LABELS[b.code] ?? b.code}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {d.candidates && d.candidates.length > 0 && (
          <details className="rounded-xl border border-line px-3 py-2">
            <summary className="cursor-pointer text-sm font-medium">Warum gekauft oder nicht – die Marktspieler der letzten Runde</summary>
            <ul className="divide-y divide-line py-2 text-sm">
              {d.candidates.map((c) => (
                <li key={c.id} className="py-2">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0 truncate font-medium">{c.name ?? c.id}</span>
                    <span className="shrink-0 tabular-nums">{compactMoney(c.value)}</span>
                  </div>
                  <p className="text-xs">{c.decision}</p>
                  {c.chain && <p className="text-xs">Verkauf {c.chain.sale} für {signed(c.chain.proceeds)} · Ergebnis {signed(c.chain.result)} · erwartete Marge nach Wechselkosten {signed(c.chain.net)}</p>}
                  {c.shadow_estimate && <p className="text-xs text-muted">
                    Vergleich ohne Handelswirkung · {c.shadow_estimate.days} Tage · Wertänderung {signed(c.shadow_estimate.gain)} · historische Fehlerspanne P5–P95 {signed(c.shadow_estimate.low)} bis {signed(c.shadow_estimate.high)} ({c.shadow_estimate.samples} Fälle)
                  </p>}
                  <p className="text-xs text-muted">
                    Netto beim Mindestgebot{" "}
                    <span className={tone(c.net_at_low)}>{signed(c.net_at_low)}</span>
                    {c.p_win_at_low != null && ` · Zuschlag dort ${share(c.p_win_at_low)}`}
                    {` · erw. ${decimal(c.expected)} Pkt.`}
                    {c.ahead != null && ` (nächste 3: Ø ${decimal(c.ahead)})`}
                    {c.samples != null && ` · Daten ${c.samples}/5 Spiele`}
                  </p>
                </li>
              ))}
            </ul>
          </details>
        )}

        <p className="text-xs text-muted">
          Rendite je gebundenem Euro und Tag {d.stats.return_per_euro_day == null ? "–" : share(d.stats.return_per_euro_day)} · Ø Haltedauer{" "}
          {d.stats.avg_hold_days ?? "–"} Tage · Datenvollständigkeit {d.stats.data_completeness == null ? "–" : share(d.stats.data_completeness)}
          {d.runtime_ms != null && ` · Runde ${d.runtime_ms} ms`}
        </p>
      </div>
    </Card>
  )
}

function _verbLabel(kind: string) {
  return kind === "bid" ? "Gebot" : kind === "sell" ? "Verkauf" : "Gebot zurückziehen"
}

function TraderCard() {
  const query = useTrader()
  return (
    <Card>
      <CardHeader
        title="Autotrader"
        description="Wochenbilanz, letzte Gebote und Verkäufe. Gelernt wird aus allen Ligen gemeinsam."
        action={
          query.data?.pauseReason ? (
            <Badge className="text-down" title={query.data.pauseReason}>Live-Handel pausiert</Badge>
          ) : query.data?.paused ? (
            <Badge className="text-down">Gewinnhandel pausiert</Badge>
          ) : query.data?.learned.forecastPaused ? (
            <Badge className="text-down">Gewinnhandel pausiert: Prognose unzuverlässig</Badge>
          ) : null
        }
      />
      <QueryState query={query}>
        {(tr) => {
          const week = tr.weeks[0]
          const auctions = tr.learned.won + tr.learned.lost
          return (
            <div className="space-y-4 p-4 sm:p-5">
              {tr.pauseReason && <p role="status" className="text-sm text-down">{tr.pauseReason}</p>}
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <Stat label="Gewinn diese Woche" value={week ? compactMoney(week.profit) : "–"} hint={week ? `${week.sales} Verkäufe, ${compactMoney(week.received)} erlöst` : "noch kein Handel"} />
                <Stat label="Gebote diese Woche" value={week ? `${week.won} / ${week.bids}` : "–"} hint={week ? `gewonnen · ${week.planned} im Probelauf` : undefined} />
                <Stat label="Zuschlagsquote" value={auctions ? share(tr.learned.won / auctions) : "–"} hint={`aus ${number(auctions)} Auktionen`} />
                <Stat label="Mindest-Gewinn" value={compactMoney(tr.learned.minMargin)} hint={`Gebotshöhe je Preisklasse ${tr.learned.extra.map((x) => decimal(x * 100)).join(" / ")} %`} />
                <Stat
                  label="Schattentransfers"
                  value={tr.shadowSummary.done ? compactMoney(tr.shadowSummary.profit) : "–"}
                  hint={`${tr.shadowSummary.done} ausgewertet, ${tr.shadowSummary.open} laufen · Trefferquote ${share(tr.shadowSummary.hitRate)}`}
                />
                <Stat
                  label="Prognose-Vertrauen"
                  value={share(tr.learned.gainScale)}
                  hint={
                    tr.learned.gainSamples >= 10
                      ? `aus ${tr.learned.gainSamples} Verläufen · Richtung ${share(tr.learned.directionRate)} getroffen`
                      : `lernt ab 10 Verläufen (${tr.learned.gainSamples})`
                  }
                />
                <Stat
                  label="Tausch-Schwelle"
                  value={compactMoney(tr.learned.swapEdge)}
                  hint={`mehr Prognose pro Tag als der Verkaufte · nach Verkauf gestiegen: ${share(tr.shadowSummary.soldThenRose)}`}
                />
                <Stat label="Auktionen auf dem Papier" value={`${tr.learned.shadowWon} / ${tr.learned.shadowWon + tr.learned.shadowLost}`} hint="hätte das Gebot gereicht" />
              </div>
              <BacktestPanel />
              <TraderTuning />

              {tr.weeks.length > 0 && (
                <div className="overflow-x-auto">
                  {/* Phones get the five columns that matter, the rest from sm on */}
                  <table className="w-full text-sm tabular-nums">
                    <thead className="text-left text-xs text-muted">
                      <tr>
                        <th className="py-1 pr-3 font-medium">Woche</th>
                        <th className="hidden py-1 pr-3 font-medium sm:table-cell">Gebote</th>
                        <th className="py-1 pr-3 font-medium">Gekauft</th>
                        <th className="py-1 pr-3 font-medium">Verkauft</th>
                        <th className="hidden py-1 pr-3 font-medium sm:table-cell">Ausgaben</th>
                        <th className="hidden py-1 pr-3 font-medium sm:table-cell">Erlöse</th>
                        <th className="py-1 pr-3 font-medium">Gewinn</th>
                        <th className="hidden py-1 pr-3 font-medium sm:table-cell">+Punkte</th>
                        <th className="py-1 font-medium">Schatten</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {tr.weeks.map((w) => (
                        <tr key={w.week}>
                          <td className="py-1.5 pr-3">{w.week.replace(/^\d{4}-/, "")}</td>
                          <td className="hidden py-1.5 pr-3 sm:table-cell">{w.bids}</td>
                          <td className="py-1.5 pr-3">{w.won}</td>
                          <td className="py-1.5 pr-3">{w.sales}</td>
                          <td className="hidden py-1.5 pr-3 sm:table-cell">{compactMoney(w.spent)}</td>
                          <td className="hidden py-1.5 pr-3 sm:table-cell">{compactMoney(w.received)}</td>
                          <td className={cn("py-1.5 pr-3", w.profit > 0 ? "text-up" : w.profit < 0 ? "text-down" : "")}>{compactMoney(w.profit)}</td>
                          <td className="hidden py-1.5 pr-3 sm:table-cell">{decimal(w.pointsGain)}</td>
                          <td className="py-1.5">{w.shadowTrades ? compactMoney(w.shadowProfit) : "–"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {tr.trades.length === 0 ? (
                <EmptyState title="Noch kein Handel" />
              ) : (
                <div className="divide-y divide-line">
                  {tr.trades.map((trade) => (
                    <div key={trade.id} className="flex items-start justify-between gap-3 py-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                          <Badge>{trade.kind === "bid" ? "Gebot" : "Verkauf"}</Badge>
                          <Badge>{PURPOSE_LABELS[trade.purpose] ?? trade.purpose}</Badge>
                          {dateTime(trade.at)}
                        </div>
                        <p className="mt-0.5 text-sm break-words">
                          {trade.name ?? trade.playerId} · {compactMoney(trade.price)}
                          {trade.reason && <span className="text-muted"> – {trade.reason}</span>}
                        </p>
                      </div>
                      <div className="shrink-0 text-right text-sm tabular-nums">
                        <div className="text-xs text-muted">{trade.awaitingResult ? "Auktion beendet · Ergebnis ausstehend" : STATUS_LABELS[trade.status] ?? trade.status}</div>
                        {trade.profit != null && <div className={trade.profit >= 0 ? "text-up" : "text-down"}>{compactMoney(trade.profit)}</div>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {tr.shadows.length > 0 && (
                <div>
                  <div className="mb-1.5 text-xs font-medium text-muted">Schattentransfers – nur auf dem Papier</div>
                  <div className="divide-y divide-line">
                    {tr.shadows.map((s) => (
                      <div key={s.id} className="flex items-start justify-between gap-3 py-2 text-sm">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                            <Badge>{s.kind === "buy" ? "Kauf" : "nach Verkauf"}</Badge>
                            <Badge>{PURPOSE_LABELS[s.purpose] ?? s.purpose}</Badge>
                            {dateTime(s.at)}
                          </div>
                          <p className="mt-0.5 break-words">
                            {s.name ?? s.playerId}
                            {s.kind === "buy" && ` · Gebot ${compactMoney(s.bid)}`}
                            {s.winnerPrice != null && <span className="text-muted"> · Zuschlag bei {compactMoney(s.winnerPrice)}</span>}
                          </p>
                        </div>
                        <div className="shrink-0 text-right tabular-nums">
                          <div className="text-xs text-muted">{STATUS_LABELS[s.status] ?? s.status}</div>
                          {s.result != null && <div className={s.result >= 0 ? "text-up" : "text-down"}>{compactMoney(s.result)}</div>}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )
        }}
      </QueryState>
    </Card>
  )
}

function PushCard() {
  const key = usePushKey()
  const [subscribed, setSubscribed] = useState<boolean | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const supported = pushSupported()

  useEffect(() => {
    currentSubscription().then((sub) => setSubscribed(sub !== null)).catch(() => setSubscribed(false))
  }, [])

  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      setMessage({ ok: true, text: success })
      setSubscribed((await currentSubscription()) !== null)
      key.refetch()
    } catch (error) {
      setMessage({ ok: false, text: error instanceof Error ? error.message : String(error) })
    } finally {
      setBusy(false)
    }
  }

  let body: ReactNode
  if (key.data && !key.data.publicKey) {
    body = <p className="text-sm text-muted">Push ist auf dem Server nicht eingerichtet. Dafür muss KBI_PUSH__SUBJECT gesetzt sein.</p>
  } else if (!supported) {
    body =
      isIos() && !isStandalone() ? (
        <ol className="list-decimal space-y-1 pl-5 text-sm text-muted">
          <li>In Safari auf „Teilen“ tippen und „Zum Home-Bildschirm“ wählen.</li>
          <li>Die App vom Home-Bildschirm öffnen und hierher zurückkommen.</li>
          <li>„Auf diesem Gerät aktivieren“ tippen und Mitteilungen erlauben.</li>
        </ol>
      ) : (
        <p className="text-sm text-muted">Dieser Browser unterstützt keine Push-Mitteilungen.</p>
      )
  } else {
    body = (
      <div className="flex flex-wrap items-center gap-2">
        {subscribed ? (
          <>
            <Button loading={busy} onClick={() => run(testPush, "Testnachricht gesendet.")}>
              <Bell className="size-4" /> Testnachricht
            </Button>
            <Button variant="ghost" loading={busy} onClick={() => run(disablePush, "Auf diesem Gerät abgeschaltet.")}>
              <BellOff className="size-4" /> Abschalten
            </Button>
          </>
        ) : (
          <Button variant="primary" loading={busy} disabled={!key.data?.publicKey} onClick={() => run(() => enablePush(key.data!.publicKey!), "Push ist aktiv.")}>
            <Smartphone className="size-4" /> Auf diesem Gerät aktivieren
          </Button>
        )}
      </div>
    )
  }

  return (
    <Card>
      <CardHeader
        title="Push-Mitteilungen"
        description={key.data?.subscribed ? `${key.data.subscribed} Gerät(e) angemeldet` : "Warnungen vor der Deadline und neue Transferziele aufs Handy."}
      />
      <div className="space-y-3 p-4 sm:p-5">
        {body}
        {message && (
          <p className={cn("inline-flex items-center gap-1.5 text-sm", message.ok ? "text-up" : "text-down")}>
            {message.ok ? <CheckCircle2 className="size-4" /> : <XCircle className="size-4" />} {message.text}
          </p>
        )}
      </div>
    </Card>
  )
}

function ForecastCard() {
  const query = useForecastQuality()
  return (
    <Card>
      <CardHeader
        title="Marktwert-Prognose"
        description="Lernt jeden Abend aus den Marktwerten aller Spieler. Jede Prognose wird mit dem echten Update verglichen."
      />
      <QueryState query={query}>
        {(q) => (
          <div className="grid grid-cols-2 gap-4 p-4 sm:p-5 lg:grid-cols-4">
            <Stat
              label="Modell"
              value={q.learned ? "gelernt" : "Startwerte"}
              hint={q.learned ? `${number(q.trainingRows)} Tage × Spieler` : "Lernt, sobald genug Verlauf gespeichert ist"}
            />
            <Stat
              label="Fehler vs. „wie gestern“"
              value={q.error != null && q.naiveError != null ? `${share(1 - q.error / q.naiveError)} besser` : "–"}
              hint="auf den Trainingsdaten"
            />
            <Stat label="Richtung getroffen" value={share(q.directionHits)} hint={`${number(q.checked)} Prognosen geprüft`} />
            <Stat label="Treffer bei Transferzielen" value={share(q.flagPrecision)} hint="Prognose ≥ Schwelle und wirklich gestiegen" />
          </div>
        )}
      </QueryState>
    </Card>
  )
}

function LearningCard() {
  const query = useLearning()
  return (
    <Card>
      <CardHeader title="Lernstand" description="Was die App aus den Daten deiner Liga gelernt hat. Alles passt sich laufend selbst an." />
      <QueryState query={query}>
        {(l) => {
          const e = l.expectation
          const mode = l.achievementMode.mode ?? "matchday"
          const compared = l.achievements.filter((a) => a.kickbase != null)
          return (
            <div className="space-y-4 p-4 sm:p-5">
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
                <Stat
                  label="Erwartete Punkte"
                  value={e.rows ? "gelernt" : "Startwerte"}
                  hint={
                    e.error != null && e.defaultError != null
                      ? `Fehler ${decimal(e.error)} statt ${decimal(e.defaultError)} Pkt. · ${number((e.historyRows ?? 0) + (e.loggedRows ?? 0))} Spiele`
                      : `${number(e.historyRows ?? 0)} vergangene Spiele, ${number(l.expectationChecked)} geprüfte Vorhersagen`
                  }
                />
                <Stat
                  label="Gewichte"
                  value={`${decimal((e.form ?? 0.6) * 100)} / ${decimal((e.average ?? 0.4) * 100)}`}
                  hint={`Form / Schnitt · Quoten ${decimal(e.win ?? 0.4)} · Tabelle ${decimal(e.table ?? 0.15)}`}
                />
                <Stat
                  label="Bieter-Modell"
                  value={l.bidder.weights?.length ? "gelernt" : `${l.auctionsResolved} / 50`}
                  hint={l.bidder.weights?.length ? `aus ${l.bidder.auctions} Auktionen` : `Auktionen ausgewertet, ${l.auctionsLogged} erfasst`}
                />
                <Stat
                  label="Budget-Korrektur"
                  value={l.balanceCorrection?.members ? compactMoney(l.balanceCorrection.amount) : "–"}
                  hint={l.balanceCorrection?.members ? `aus ${l.balanceCorrection.members} echten Kontoständen` : "braucht einen echten Kontostand"}
                />
                <Stat
                  label="Sofortverkauf"
                  value={l.sellRatio.ratio ? share(l.sellRatio.ratio) : "–"}
                  hint={l.sellRatio.ratio ? `vom Marktwert, aus ${l.sellRatio.sales} Verkäufen` : "lernt beim ersten Verkauf"}
                />
                <Stat
                  label="Spieler-Erfolge"
                  value={mode === "player" ? "je Spieler" : "je Spieltag"}
                  hint={`Stimmen ${l.achievementMode.votesMatchday ?? 0} : ${l.achievementMode.votesPlayer ?? 0} (Spieltag : Spieler)`}
                />
              </div>
              {compared.length > 0 && (
                <div>
                  <div className="mb-1.5 text-xs font-medium text-muted">
                    Deine Erfolge: Kickbase-Zähler (alle Saisons) und App (diese Saison)
                    {l.achievementsCheckedAt && ` · Stand ${dateTime(l.achievementsCheckedAt)}`}
                  </div>
                  <div className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
                    {compared.map((a) => (
                      <div key={a.key} className="flex justify-between gap-3">
                        <span className="truncate">{a.name}</span>
                        <span className={cn("tabular-nums", a.app != null && a.kickbase != null && a.app > a.kickbase && "text-warn")}>
                          {a.kickbase} / {a.app ?? "–"}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )
        }}
      </QueryState>
    </Card>
  )
}

const KIND_LABELS: Record<string, string> = {
  lineup: "Aufstellung",
  scout: "Scouting",
  alert: "Deadline",
  sell: "Verkauf",
  push: "Hinweis",
  trader: "Autotrader",
}

function EventsCard() {
  const query = useAutomationEvents()
  return (
    <Card>
      <CardHeader title="Protokoll" description="Alles, was die Automatik getan oder versucht hat." />
      <QueryState query={query}>
        {(events) =>
          events.length === 0 ? (
            <EmptyState title="Noch nichts passiert" />
          ) : (
            <div className="divide-y divide-line px-1 pt-2 pb-2">
              {events.map((event) => (
                <div key={event.id} className="flex items-start gap-3 px-3 py-2.5 sm:px-4">
                  {event.ok ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-up" /> : <XCircle className="mt-0.5 size-4 shrink-0 text-down" />}
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                      <Badge>{KIND_LABELS[event.kind] ?? event.kind}</Badge>
                      {dateTime(event.at)}
                    </div>
                    <p className="mt-0.5 text-sm break-words">{event.message}</p>
                  </div>
                </div>
              ))}
            </div>
          )
        }
      </QueryState>
    </Card>
  )
}
