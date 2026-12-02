/**
 * Strategy studio, part 2 (waves 9-13): the configuration as a form, the rule editor, the comparison of
 * two versions, the finance view, the shadow portfolios, the learning and the auction intelligence.
 * Every panel only shows data or prepares a configuration; changes go through the same preview and
 * activation as the JSON editor.
 */

import { type ReactNode, useState } from "react"
import { useCoach, useTraderDashboard } from "@/api/hooks"
import {
  type ConfigPreview,
  type ConfigVersion,
  type RuleAction,
  type SchemaSetting,
  type StrategyRule,
  useAcceptProposal,
  useAuctionStats,
  useConfigDiff,
  useConfigPreview,
  useCreatePortfolio,
  useLearning,
  usePortfolios,
  useRuleTemplates,
  useReleaseHold,
  useStopPortfolio,
  useTraderSchema,
} from "@/api/strategy"
import { Badge, Button } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney, dateTime, share, signedMoney } from "@/lib/format"
import { evidenceText } from "@/lib/evidence"

type Json = Record<string, unknown>

const show = (value: unknown) =>
  typeof value === "number" ? value.toLocaleString("de-DE") : typeof value === "boolean" ? (value ? "ja" : "nein") : String(value)

export function Section({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <details className="rounded-xl border border-line px-3 py-2">
      <summary className="cursor-pointer text-sm font-medium">{title}</summary>
      <p className="mt-1 text-xs text-muted">{hint}</p>
      <div className="mt-2 min-w-0 text-sm">{children}</div>
    </details>
  )
}

function Row({ label, value, warn }: { label: ReactNode; value: ReactNode; warn?: boolean }) {
  return (
    <li className="flex items-baseline justify-between gap-3 py-0.5">
      <span className="min-w-0 break-words">{label}</span>
      <span className={cn("shrink-0 tabular-nums", warn && "text-down")}>{value}</span>
    </li>
  )
}

export function parseConfig(text: string): Json | null {
  try {
    const parsed: unknown = JSON.parse(text)
    return parsed !== null && typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Json) : null
  } catch {
    return null
  }
}

function readPath(data: Json, path: string): unknown {
  const [section, key] = path.split(".")
  const part = data[section]
  return part !== null && typeof part === "object" ? (part as Json)[key] : undefined
}

function writePath(data: Json, path: string, value: unknown): Json {
  const [section, key] = path.split(".")
  const part = data[section]
  const copy: Json = part !== null && typeof part === "object" ? { ...(part as Json) } : {}
  copy[key] = value
  return { ...data, [section]: copy }
}

const SECTIONS: Record<string, string> = {
  finance: "Finanzen",
  profit: "Gewinnhandel",
  sport: "Startelf",
  bench: "Ersatzbank",
  auction: "Auktionen",
  learning: "Lernen",
  matchday: "Spieltag",
  limits: "Limits",
}

// ---------------------------------------------------------------------------
// E02.09 part 2: the configuration as a form
// ---------------------------------------------------------------------------

function SettingInput({ setting, value, onChange }: { setting: SchemaSetting; value: unknown; onChange: (value: unknown) => void }) {
  const base = "h-9 w-28 shrink-0 rounded-xl border border-line bg-surface px-2 text-sm tabular-nums"
  if (setting.kind === "bool") {
    return <input type="checkbox" aria-label={setting.text} checked={value === true} onChange={(event) => onChange(event.target.checked)} className="size-5 shrink-0" />
  }
  if (setting.kind === "choice" && setting.choices) {
    return (
      <select aria-label={setting.text} value={String(value)} onChange={(event) => onChange(Number(event.target.value))} className={base}>
        {setting.choices.map((choice) => (
          <option key={choice} value={choice}>
            {choice}
          </option>
        ))}
      </select>
    )
  }
  return (
    <input
      type="number"
      aria-label={setting.text}
      value={typeof value === "number" ? value : ""}
      min={setting.min ?? undefined}
      max={setting.max ?? undefined}
      step={setting.kind === "float" ? 0.1 : setting.unit === "€" ? 10000 : 1}
      onChange={(event) => {
        if (event.target.value === "") return
        const number = Number(event.target.value)
        if (Number.isFinite(number)) onChange(setting.kind === "int" ? Math.round(number) : number)
      }}
      className={base}
    />
  )
}

export function ConfigForm({ text, setText }: { text: string; setText: (text: string) => void }) {
  const schema = useTraderSchema()
  const data = parseConfig(text)
  if (schema.error) return <p className="text-down">Schema konnte nicht geladen werden.</p>
  if (!schema.data) return <p className="text-muted">Lädt …</p>
  if (!data) return <p className="text-muted">Erst „Aktive Version laden“ oder gültiges JSON eingeben; das Formular bearbeitet denselben Entwurf.</p>
  const editable = schema.data.settings.filter((s) => !s.fixed)
  const groups = Object.keys(SECTIONS).filter((section) => editable.some((s) => s.path.startsWith(`${section}.`)))
  return (
    <div className="space-y-3">
      {groups.map((section) => (
        <div key={section}>
          <p className="text-xs font-medium text-muted">{SECTIONS[section]}</p>
          <ul className="divide-y divide-line">
            {editable
              .filter((s) => s.path.startsWith(`${section}.`))
              .map((setting) => {
                const current = readPath(data, setting.path)
                return (
                  <li key={setting.path} className="flex items-center justify-between gap-3 py-1.5">
                    <span className="min-w-0">
                      <span className="block break-words">{setting.text}</span>
                      <span className="block text-xs text-muted">
                        {setting.unit && `${setting.unit} · `}
                        {setting.min !== null && setting.max !== null && `${show(setting.min)}–${show(setting.max)} · `}
                        Standard {show(setting.default)}
                      </span>
                    </span>
                    <SettingInput
                      setting={setting}
                      value={current === undefined ? setting.default : current}
                      onChange={(value) => setText(JSON.stringify(writePath(data, setting.path, value), null, 2))}
                    />
                  </li>
                )
              })}
          </ul>
        </div>
      ))}
      <p className="text-xs text-muted">Feste Sicherheitsregeln stehen nicht im Formular; sie lassen sich nicht ändern.</p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// E08.01-E08.03: rules
// ---------------------------------------------------------------------------

const describeAction = (action: RuleAction) => ("notify" in action ? `Hinweis: ${action.notify}` : `${action.set} = ${show(action.value)}`)

export function RulesEditor({ text, setText }: { text: string; setText: (text: string) => void }) {
  const templates = useRuleTemplates()
  const [choice, setChoice] = useState("")
  const data = parseConfig(text)
  if (!data) return <p className="text-muted">Erst „Aktive Version laden“; die Regeln gehören zum Konfigurationsentwurf.</p>
  const rules: StrategyRule[] = Array.isArray(data.rules) ? (data.rules as StrategyRule[]) : []
  const save = (next: StrategyRule[]) => setText(JSON.stringify({ ...data, rules: next }, null, 2))
  const metrics = templates.data?.metrics ?? {}
  return (
    <div className="space-y-2">
      {rules.length === 0 && <p className="text-muted">Keine Regeln. Eine Vorlage hinzufügen oder im JSON schreiben.</p>}
      <ul className="divide-y divide-line">
        {rules.map((rule, index) => (
          <li key={`${rule.id}-${index}`} className="flex items-start justify-between gap-3 py-2">
            <span className="min-w-0">
              <span className={cn("block break-words font-medium", rule.enabled === false && "text-muted line-through")}>{rule.id}</span>
              <span className="block break-words text-xs text-muted">
                Wenn {rule.when.map((c) => `${metrics[c.metric] ?? c.metric} ${c.op} ${show(c.value)}`).join(" und ")}
              </span>
              <span className="block break-words text-xs">Dann {rule.then.map(describeAction).join(", ")}</span>
            </span>
            <span className="flex shrink-0 items-center gap-2">
              <input
                type="checkbox"
                aria-label={`Regel ${rule.id} an`}
                checked={rule.enabled !== false}
                onChange={(event) => save(rules.map((r, i) => (i === index ? { ...r, enabled: event.target.checked } : r)))}
                className="size-5"
              />
              <Button size="sm" variant="ghost" onClick={() => save(rules.filter((_, i) => i !== index))}>
                Entfernen
              </Button>
            </span>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="Regel-Vorlage"
          value={choice}
          onChange={(event) => setChoice(event.target.value)}
          className="h-9 min-w-0 max-w-full rounded-xl border border-line bg-surface px-2 text-sm"
        >
          <option value="">Vorlage wählen …</option>
          {Object.keys(templates.data?.templates ?? {}).map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        <Button
          size="sm"
          disabled={!choice || !templates.data}
          onClick={() => {
            const template = templates.data?.templates[choice]
            if (!template) return
            if (rules.some((r) => r.id === template.id)) {
              window.alert(`Eine Regel „${template.id}“ gibt es schon.`)
              return
            }
            save([...rules, template])
            setChoice("")
          }}
        >
          Hinzufügen
        </Button>
      </div>
      <p className="text-xs text-muted">
        Regeln wirken nur mit dem Flag „strategy_rules“; Verkaufsquote, Rettungsregel und Lern-Buchhaltung kann keine Regel ändern. Danach prüfen und übernehmen.
      </p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// E02.06: two versions side by side
// ---------------------------------------------------------------------------

export function VersionDiff({ history }: { history: ConfigVersion[] }) {
  const [from, setFrom] = useState<number | null>(history[1]?.version ?? null)
  const [to, setTo] = useState<number | null>(history[0]?.version ?? null)
  const diff = useConfigDiff(from, to)
  if (history.length < 2) return null
  const picker = (value: number | null, set: (v: number) => void, label: string) => (
    <select aria-label={label} value={value ?? ""} onChange={(event) => set(Number(event.target.value))} className="h-9 rounded-xl border border-line bg-surface px-2 text-sm">
      {history.map((v) => (
        <option key={v.version} value={v.version}>
          Version {v.version}
        </option>
      ))}
    </select>
  )
  return (
    <div className="mt-3">
      <p className="mb-1 text-xs font-medium text-muted">Versionen vergleichen</p>
      <div className="flex flex-wrap items-center gap-2">
        {picker(from, setFrom, "Ältere Version")}
        <span className="text-muted">→</span>
        {picker(to, setTo, "Neuere Version")}
      </div>
      {diff.error && <p className="text-down">{diff.error.message}</p>}
      {diff.data && (
        <ul className="mt-1 space-y-0.5 text-xs">
          {diff.data.changes.length === 0 && <li className="text-muted">Keine Unterschiede.</li>}
          {diff.data.changes.map((c) => (
            <li key={c.path} className="break-words">
              {c.text}: <span className="text-muted line-through">{show(c.before)}</span> → {show(c.after)} {c.unit}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// E04.11 part 2: finance view
// ---------------------------------------------------------------------------

const SCENARIO_LABEL: Record<string, string> = { optimistic: "Optimistisch", realistic: "Realistisch", pessimistic: "Pessimistisch" }
const COLLATERAL_KIND: Record<string, string> = { self: "sich selbst", replaced: "verdrängter Starter", rotate: "Kapitalrotation" }
const ROLE_LABEL: Record<string, string> = {
  core: "Stammkraft",
  starter: "Startelf",
  upgrade: "Upgrade",
  backup: "Absicherung",
  growth: "Wachstum",
  flip: "Gewinnhandel",
  liquidation: "verkaufbar",
  collateral: "Sicherheit",
}

export function FinanceSection() {
  const dashboard = useTraderDashboard()
  const coach = useCoach()
  const d = dashboard.data
  const names: Record<string, string> = {}
  for (const p of coach.data?.squad ?? []) names[p.id] = p.lastName
  for (const c of d?.candidates ?? []) if (c.name) names[c.id] = c.name
  const name = (id: string) => names[id] ?? id
  return (
    <Section title="Finanzen" hint="Aus der letzten Runde: Geld, Kredit und wie er zurückgezahlt würde. Nur Anzeige.">
      {!d?.at ? (
        <p className="text-muted">Noch keine Trader-Runde seit dem Start.</p>
      ) : (
        <div className="space-y-3">
          <ul>
            <Row label="Kontostand" value={compactMoney(d.budget)} warn={(d.budget ?? 0) < 0} />
            <Row label="Offene Gebote" value={compactMoney(d.open_bids)} />
            <Row label="Frei nach Reserve und Geboten" value={compactMoney(d.cash_free)} warn={(d.cash_free ?? 0) < 0} />
            <Row label="Freigegebener Kredit (intern)" value={compactMoney(d.credit)} />
            {d.money_check && <Row label="Kickbase-Maximalgebot, frei nach offenen Geboten" value={compactMoney(d.money_check.max_bid_free)} />}
            <Row label="Rückzahlbar durch Verkäufe heute / ganzer Tag" value={`${compactMoney(d.liquidation)} / ${compactMoney(d.liquidation_full_day)}`} />
          </ul>
          {d.finance && (
            <div>
              <p className="text-xs font-medium text-muted">
                Verkaufserlöse in Szenarien (Kredit aus: {d.finance.credit_from === "pessimistic" ? "pessimistisch" : "aktuell"})
              </p>
              <ul>
                {Object.entries(d.finance.scenarios).map(([key, value]) => (
                  <Row key={key} label={SCENARIO_LABEL[key] ?? key} value={compactMoney(value)} />
                ))}
              </ul>
            </div>
          )}
          {d.finance && Object.keys(d.finance.conditional).length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted">Bedingte Finanzierung (Verkauf erst nach Zuschlag)</p>
              <ul>
                {Object.entries(d.finance.conditional).map(([target, c]) => (
                  <Row
                    key={target}
                    label={`${name(target)} ← ${name(c.player_id)} (${COLLATERAL_KIND[c.kind] ?? c.kind}${c.applied ? "" : ", nur beobachtet"})`}
                    value={compactMoney(c.value)}
                  />
                ))}
              </ul>
            </div>
          )}
          {d.rotation && (Object.keys(d.rotation.planned).length > 0 || Object.keys(d.rotation.due).length > 0) && (
            <div>
              <p className="text-xs font-medium text-muted">Kapitalrotation</p>
              <ul>
                {Object.entries(d.rotation.planned).map(([target, r]) => (
                  <Row
                    key={target}
                    label={`${name(target)} statt ${name(r.held)} (Chance ${share(r.p_win)}${r.applied ? "" : ", nur beobachtet"})`}
                    value={signedMoney(r.advantage, true)}
                  />
                ))}
                {Object.entries(d.rotation.due).map(([held, target]) => (
                  <Row key={held} label={`${name(held)} fällig: ${name(target)} gewonnen`} value="Verkauf" />
                ))}
              </ul>
            </div>
          )}
          {d.deadline_forecast && (
            <div>
              <p className="text-xs font-medium text-muted">
                Tilgung bis zum Anpfiff
                {d.deadline ? ` (Deadline ${dateTime(d.deadline)}${d.repay_from ? `, Tilgung ab ${dateTime(d.repay_from)}` : ""})` : ""}
              </p>
              <ul>
                <Row label="Schlimmster Fall" value={compactMoney(d.deadline_forecast.worst)} warn={d.deadline_forecast.worst < 0} />
                <Row label="Erwartet" value={compactMoney(d.deadline_forecast.expected)} />
                <Row label="Verkäufe bis zur Tilgungsphase (pessimistisch)" value={compactMoney(d.deadline_forecast.capacity)} />
                <Row
                  label="Nach diesen Verkäufen"
                  value={compactMoney(d.deadline_forecast.after_sales)}
                  warn={d.deadline_forecast.status === "short"}
                />
              </ul>
            </div>
          )}
          {d.repayment_plan && (
            <div>
              <p className={cn("text-xs font-medium", d.repayment_plan.covered ? "text-muted" : "text-down")}>
                Tilgungsplan: {compactMoney(d.repayment_plan.need)} fehlen im schlimmsten Fall –{" "}
                {d.repayment_plan.covered ? "pessimistisch gedeckt" : `${compactMoney(d.repayment_plan.shortfall)} nicht gedeckt`}
              </p>
              <ul>
                {d.repayment_plan.steps.map((step) => (
                  <Row
                    key={step.player_id}
                    label={`${name(step.player_id)}: am ${dateTime(step.recommended)} (frühestens ${dateTime(step.earliest)}${step.rising ? ", steigt noch" : ""})`}
                    value={`${compactMoney(step.pessimistic)} · Rest ${compactMoney(step.debt_after)}`}
                  />
                ))}
              </ul>
              <p className="text-xs text-muted">Spätestens sicher: {dateTime(d.repayment_plan.latest_safe)}. Nur ein Plan; verkauft wird erst in der Tilgungsphase oder mit Rettung.</p>
            </div>
          )}
          {d.stress && (
            <p className="text-xs text-muted">
              Pessimistisch gerechnet mit {share(d.stress.rising)} (steigend) / {share(d.stress.falling)} (fallend) Abschlag je Update
              {d.stress.empirical ? ", aus den Prognosefehlern der Liga" : ", Startwerte (zu wenig Daten der Liga)"}.
            </p>
          )}
          {d.roles && Object.keys(d.roles).length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted">Rollen im Kader</p>
              <ul>
                {Object.entries(d.roles).map(([id, roles]) => (
                  <Row key={id} label={name(id)} value={roles.map((r) => ROLE_LABEL[r] ?? r).join(", ")} />
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Section>
  )
}

// ---------------------------------------------------------------------------
// E09.07: shadow portfolios
// ---------------------------------------------------------------------------

const VERDICT_TONE: Record<string, string> = { "besser als echt": "text-up", "schlechter als echt": "text-down" }

export function PortfoliosSection() {
  const overview = usePortfolios()
  const create = useCreatePortfolio()
  const stop = useStopPortfolio()
  const [preset, setPreset] = useState("conservative")
  const data = overview.data
  const shadows = data?.portfolios.filter((p) => p.kind === "shadow") ?? []
  const real = data?.portfolios.find((p) => p.kind === "real")
  const activeCount = shadows.filter((p) => p.active).length
  return (
    <Section
      title="Schattenportfolios"
      hint="Virtuelle Konten mit anderer Strategie, gestartet als Kopie von Kader und Kontostand. Sie handeln nur auf dem Papier; ein Urteil gibt es erst nach dem Mindestzeitraum."
    >
      {overview.error && <p className="text-down">Portfolios konnten nicht geladen werden.</p>}
      {(create.error ?? stop.error) && <p className="text-down">{(create.error ?? stop.error)?.message}</p>}
      {data && (
        <div className="space-y-3">
          {data.flag === "off" && <p className="text-xs text-muted">Das Flag „shadow_portfolios“ ist aus: Portfolios lassen sich anlegen, rechnen aber erst mit dem Flag.</p>}
          <div className="flex flex-wrap items-center gap-2">
            <select aria-label="Vorlage" value={preset} onChange={(event) => setPreset(event.target.value)} className="h-9 min-w-0 max-w-full rounded-xl border border-line bg-surface px-2 text-sm">
              {Object.entries(data.presets).map(([key, text]) => (
                <option key={key} value={key}>
                  {text}
                </option>
              ))}
            </select>
            <Button size="sm" loading={create.isPending} disabled={activeCount >= data.max_portfolios} onClick={() => create.mutate({ preset })}>
              Anlegen
            </Button>
            <span className="text-xs text-muted">
              {activeCount}/{data.max_portfolios} aktiv
            </span>
          </div>
          {real && real.metrics.days > 0 && (
            <p className="text-xs text-muted">
              Echtes Konto: {compactMoney(real.metrics.net_worth)} ({signedMoney(real.metrics.change, true)} seit Beginn, {real.metrics.days} Tage)
            </p>
          )}
          {shadows.length === 0 && <p className="text-muted">Noch keine Schattenportfolios.</p>}
          <ul className="space-y-2">
            {shadows.map((p) => (
              <li key={p.id} className="rounded-xl border border-line p-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="min-w-0 break-words font-medium">
                    {p.name} {!p.active && <Badge>gestoppt</Badge>}
                  </span>
                  {p.active && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="shrink-0"
                      loading={stop.isPending}
                      onClick={() => window.confirm(`„${p.name}“ stoppen? Die Zahlen bleiben.`) && stop.mutate(p.id)}
                    >
                      Stoppen
                    </Button>
                  )}
                </div>
                <p className="text-xs text-muted">
                  Seit {dateTime(p.started_at)}
                  {p.last_run_at ? ` · zuletzt ${dateTime(p.last_run_at)}` : ""}
                </p>
                <ul className="mt-1">
                  <Row label="Nettovermögen" value={compactMoney(p.metrics.net_worth)} />
                  <Row label="Veränderung" value={`${signedMoney(p.metrics.change, true)}${p.metrics.change_pct != null ? ` (${p.metrics.change_pct} %)` : ""}`} />
                  <Row label="Realisiert / Buchgewinn" value={`${signedMoney(p.metrics.realized, true)} / ${signedMoney(p.metrics.book, true)}`} />
                  <Row label="Größter Rückgang" value={compactMoney(p.metrics.max_drawdown)} />
                  <Row label="Tage im Minus" value={p.metrics.days_in_minus ?? 0} warn={(p.metrics.days_in_minus ?? 0) > 0} />
                  <Row label="Zuschlagsquote" value={share(p.metrics.win_rate)} />
                  {(p.metrics.unknown ?? 0) > 0 && <Row label="Auktionen mit unbekanntem Ausgang" value={p.metrics.unknown} />}
                  <Row label="Erwartete Punkte der Elf" value={p.metrics.points ?? "–"} />
                </ul>
                {p.comparison && (
                  <p className={cn("mt-1 text-xs", VERDICT_TONE[p.comparison.verdict])}>
                    Gegen echt: {p.comparison.verdict}
                    {p.comparison.days > 0 && p.comparison.mean_daily !== undefined
                      ? ` · im Mittel ${signedMoney(p.comparison.mean_daily, true)} je Tag (95 %: ${signedMoney(p.comparison.ci_low, true)} bis ${signedMoney(p.comparison.ci_high, true)}, ${p.comparison.days} Tage)`
                      : ""}
                  </p>
                )}
                {p.comparison?.days_in_minus && p.comparison.points_mean && (
                  <p className="text-xs text-muted">
                    Tage mit Minus-Risiko: echt {p.comparison.days_in_minus.real}, Portfolio {p.comparison.days_in_minus.challenger} · erwartete
                    Punkte: echt {p.comparison.points_mean.real}, Portfolio {p.comparison.points_mean.challenger}
                  </p>
                )}
                {(p.comparison?.limits ?? []).map((limit) => (
                  <p key={limit} className="text-xs text-down">
                    {limit}
                  </p>
                ))}
                {p.config_changes.length > 0 && (
                  <p className="mt-1 break-words text-xs text-muted">
                    Strategie: {p.config_changes.map((c) => `${c.text} ${show(c.after)}`).join(" · ")}
                  </p>
                )}
              </li>
            ))}
          </ul>
          <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted">
            {data.limits.map((limit) => (
              <li key={limit}>{limit}</li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  )
}

// ---------------------------------------------------------------------------
// E10.08: learning
// ---------------------------------------------------------------------------

const PRICE_CLASSES = ["< 5 Mio.", "5–15 Mio.", "≥ 15 Mio."]
const CAUSE_LABEL: Record<string, string> = { return: "Rendite/Marge zu niedrig", money: "Geld fehlte", forecast: "Prognose fiel" }

export function LearningSection() {
  const learning = useLearning()
  const preview = useConfigPreview()
  const accept = useAcceptProposal()
  const release = useReleaseHold()
  const [checked, setChecked] = useState<{ id: string; result: ConfigPreview } | null>(null)
  const data = learning.data
  return (
    <Section
      title="Lernen"
      hint="Wie weit der Trader seinen gelernten Werten traut, was er vorschlägt und was der begrenzte Lernmodus getan hat. Ein Vorschlag wirkt erst nach Prüfung und Freigabe."
    >
      {learning.error && <p className="text-down">Lernstand konnte nicht geladen werden.</p>}
      {(preview.error ?? accept.error) && <p className="text-down">{(preview.error ?? accept.error)?.message}</p>}
      {data && (
        <div className="space-y-3">
          <p className="text-xs text-muted">
            Daten seit {data.days ?? 0} Tagen (Mindestdauer {data.min_days}). Gate „learning_confidence“: {data.flags.learning_confidence}.
          </p>
          <ul className="divide-y divide-line">
            {Object.entries(data.confidence).map(([key, c]) => (
              <li key={key} className="flex items-baseline justify-between gap-3 py-1">
                <span className="min-w-0 break-words">
                  {c.text} <span className="text-xs text-muted">({Array.isArray(c.value) ? c.value.map((v) => show(v)).join(" / ") : show(c.value)})</span>
                </span>
                <span className="shrink-0 text-xs tabular-nums">
                  n {show(c.effective_n)} · {share(c.confidence)} {c.trusted ? <Badge>genutzt</Badge> : <Badge>zu wenig</Badge>}
                </span>
              </li>
            ))}
          </ul>
          {data.confidence.extra?.classes && (
            <p className="text-xs text-muted">
              Gebotsaufschlag je Preisklasse:{" "}
              {data.confidence.extra.classes.map((c, i) => `${PRICE_CLASSES[i] ?? i} ${c.trusted ? "genutzt" : "Startwert"} (n ${show(c.n)})`).join(" · ")}
            </p>
          )}
          {data.margin_bias && <p className="text-xs">{data.margin_bias.text}</p>}
          {data.auto.hold && (
            <div className="rounded-xl border border-line p-2 text-xs">
              <p className="text-down">Lernschritte ruhen: {data.auto.hold}</p>
              <Button size="sm" className="mt-1" loading={release.isPending} onClick={() => release.mutate({})}>
                Gesehen, wieder freigeben
              </Button>
            </div>
          )}
          {data.evidence && data.observed && (
            <div>
              <p className="text-xs font-medium text-muted">
                Datengrundlage: {data.observed.analysis} Auktionen aus der Shadow Intelligence, {data.observed.paper} ältere Papier-Trades (je Auktion einmal)
              </p>
              <ul>
                {Object.entries(data.evidence).map(([cause, e]) => (
                  <Row
                    key={cause}
                    label={`${CAUSE_LABEL[cause] ?? cause}: ${e.n} bewertbar (gewichtet ${show(e.effective_n)}), ${e.unfinanceable} nicht finanzierbar${e.evidence && evidenceText(e.evidence) ? ` – ${evidenceText(e.evidence)}` : ""}`}
                    value={e.missed_share == null ? "–" : `${share(e.missed_share)} verpasst`}
                  />
                ))}
              </ul>
              <p className="text-xs text-muted">
                Zusammenhänge, keine Beweise: Ein verpasster Gewinn auf dem Papier ist kein realisierter. Abgeleitete Ausgänge zählen für Vorschläge,
                nie für automatische Lernschritte.
              </p>
            </div>
          )}
          <div>
            <p className="text-xs font-medium text-muted">Vorschläge</p>
            {data.proposals.length === 0 && <p className="text-muted">Keine – die Daten geben gerade keinen Anlass.</p>}
            <ul className="space-y-2">
              {data.proposals.map((p) => (
                <li key={p.id} className="rounded-xl border border-line p-2">
                  <p className="break-words font-medium">
                    {p.path}: {show(p.before)} → {show(p.after)} {p.auto_allowed && <Badge>auch automatisch</Badge>}{" "}
                    {p.conflict && <Badge>widersprüchlich</Badge>} {p.hint && <Badge>nur Hinweis</Badge>}
                  </p>
                  <p className="break-words text-xs">{p.benefit}</p>
                  <p className="break-words text-xs text-muted">
                    Risiko: {p.risk}
                    {p.basis.n != null ? ` · Stichprobe ${p.basis.n}` : ""}
                  </p>
                  <div className="mt-1 flex flex-wrap gap-2">
                    <Button size="sm" loading={preview.isPending} onClick={() => preview.mutate({ config: p.config }, { onSuccess: (result) => setChecked({ id: p.id, result }) })}>
                      Vorschau
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      disabled={!(checked !== null && checked.id === p.id && checked.result.valid)}
                      loading={accept.isPending}
                      onClick={() => {
                        if (!window.confirm(`Vorschlag „${p.id}“ als neue Version übernehmen?`)) return
                        accept.mutate({ id: p.id, expected_version: data.config_version }, { onSuccess: () => setChecked(null) })
                      }}
                    >
                      Übernehmen
                    </Button>
                  </div>
                  {checked !== null && checked.id === p.id && (
                    <ul className="mt-1 space-y-0.5 text-xs">
                      {checked.result.errors.map((e) => (
                        <li key={e.path} className="break-words text-down">
                          {e.path}: {e.message}
                        </li>
                      ))}
                      {checked.result.changes.map((c) => (
                        <li key={c.path} className="break-words">
                          {c.text}: <span className="text-muted line-through">{show(c.before)}</span> → {show(c.after)} {c.unit}
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <p className="text-xs font-medium text-muted">
              Begrenzter Lernmodus ({data.auto.flag}): höchstens {share(data.auto.step_share)} je Schritt, {data.auto.cooldown_days} Tage Pause, {data.auto.watch_days} Tage Beobachtung gegen ein Referenzportfolio
            </p>
            {data.auto.active && (
              <p className="break-words text-xs">
                Läuft: {data.auto.active.path} {show(data.auto.active.before)} → {show(data.auto.active.after)} seit {dateTime(data.auto.active.at)} (Version {data.auto.active.to_version})
              </p>
            )}
            <ul className="space-y-0.5 text-xs text-muted">
              {data.auto.log.map((entry) => (
                <li key={entry.at + entry.text} className="break-words">
                  {dateTime(entry.at)}: {entry.text}
                </li>
              ))}
            </ul>
          </div>
          {data.model_versions.length > 0 && (
            <div>
              <p className="text-xs font-medium text-muted">Letzte Versionen der Lernzustände</p>
              <ul className="space-y-0.5 text-xs">
                {data.model_versions.map((v) => (
                  <li key={v.key + v.at} className="break-words">
                    {dateTime(v.at)} · {v.key === "trader" ? "global" : "Liga"} · Mindestmarge {compactMoney(v.min_margin)}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Section>
  )
}

// ---------------------------------------------------------------------------
// E07.03/E07.05: opponents and auction timing
// ---------------------------------------------------------------------------

export function AuctionIntelSection() {
  const stats = useAuctionStats()
  const data = stats.data
  return (
    <Section title="Gegner und Auktionszeitpunkte" hint="Nur aus den Transfers der Liga: wer wie oft kaufte und wie viel Aufschlag er zahlte. Keine geschätzten Kontostände.">
      {stats.error && <p className="text-down">Auktionsdaten konnten nicht geladen werden.</p>}
      {data && (
        <div className="space-y-3">
          <ul className="divide-y divide-line">
            {data.opponents.length === 0 && <li className="text-muted">Noch keine Käufe anderer Manager bekannt.</li>}
            {data.opponents.map((o) => (
              <li key={o.buyer} className="flex items-baseline justify-between gap-3 py-1">
                <span className="min-w-0 break-words">
                  {o.name ?? o.buyer} <span className="text-xs text-muted">({o.n} Käufe, {o.recent_30_days} in 30 Tagen)</span>
                </span>
                <span className="shrink-0 text-xs tabular-nums">{o.profile ? `Aufschlag ${share(o.median)} (oben ${share(o.p75)})` : "zu wenig Käufe"}</span>
              </li>
            ))}
          </ul>
          <div>
            <p className="text-xs font-medium text-muted">Tageszeit des Auktionsendes</p>
            <ul>
              {Object.entries(data.timing.daypart).map(([label, cell]) => (
                <Row key={label} label={`${label} (${cell.n})`} value={cell.verdict} />
              ))}
            </ul>
            {data.timing.recommendations.length > 0 && (
              <ul className="mt-1 text-xs">
                {data.timing.recommendations.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            )}
            <p className="mt-1 text-xs text-muted">{data.timing.note}</p>
            {data.sources && (
              <p className="mt-1 text-xs text-muted">
                Grundlage der Zuschlagschance: {data.sources.won_auctions} Auktionen mit Gewinnerpreis; {data.sources.no_buyer_confirmed} ohne Käufer und{" "}
                {data.sources.analysed_unclear} ungeklärte separat gezählt.
                {data.sources.evidence && evidenceText(data.sources.evidence) ? ` Evidenz: ${evidenceText(data.sources.evidence)}.` : ""} {data.sources.note}
              </p>
            )}
          </div>
        </div>
      )}
    </Section>
  )
}
