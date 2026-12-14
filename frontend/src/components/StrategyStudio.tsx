/**
 * Strategy studio (wave 8): switch new trader functions per league, protect players, and change the
 * versioned configuration with a strict preview, a what-if on the latest round, and a rollback.
 */

import { useState } from "react"
import { useCoach } from "@/api/hooks"
import {
  type ConfigPreview,
  type FlagStage,
  type WhatIf,
  useConfigActivate,
  useConfigPreview,
  useConfigRollback,
  usePlayerRules,
  useSetPlayerRules,
  useSetTraderFlags,
  useStrategyConfig,
  useTraderFlags,
  useWhatIf,
} from "@/api/strategy"
import {
  AuctionIntelSection,
  ConfigForm,
  FinanceSection,
  LearningSection,
  PortfoliosSection,
  RulesEditor,
  Section,
  VersionDiff,
} from "@/components/StrategyPanels"
import { Badge, Button, Card, CardHeader } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney, dateTime } from "@/lib/format"
import { useScope } from "@/lib/league"
import { inScope, type Scoped, scoped } from "@/lib/scope"

const STAGES: { value: FlagStage; label: string }[] = [
  { value: "off", label: "Aus" },
  { value: "shadow", label: "Beobachten (shadow)" },
  { value: "dry_run", label: "Probelauf (dry_run)" },
  { value: "live", label: "Live" },
]
const STAGE_LABEL: Record<string, string> = Object.fromEntries(STAGES.map((s) => [s.value, s.label]))
const SOURCES: Record<string, string> = {
  migration: "aus den bisherigen Einstellungen",
  settings: "Einstellungsseite",
  import: "Import",
  config: "Konfiguration",
  rollback: "Rollback",
  learning: "Lernsystem",
}
const POSITIONS: Record<number, string> = { 1: "TW", 2: "ABW", 3: "MF", 4: "ST" }

const show = (value: unknown) => (typeof value === "number" ? value.toLocaleString("de-DE") : String(value))

export function StrategyStudio() {
  return (
    <Card>
      <CardHeader
        title="Strategy Studio"
        description="Neue Funktionen je Liga freischalten, Spieler schützen, die Strategie mit Vorschau ändern und sehen, was Finanzen, Schattenportfolios und Lernen sagen."
      />
      <div className="space-y-3 p-4 sm:p-5">
        <FlagsSection />
        <PlayerRulesSection />
        <ConfigSection />
        <FinanceSection />
        <PortfoliosSection />
        <LearningSection />
        <AuctionIntelSection />
      </div>
    </Card>
  )
}

function FlagsSection() {
  const flags = useTraderFlags()
  const save = useSetTraderFlags()
  return (
    <Section
      title="Feature Flags"
      hint="Aus: wie bisher. Beobachten: rechnet mit und protokolliert, ändert nichts. Probelauf: plant damit, sendet nichts. Live wirkt nur, wenn „Live handeln“ an ist, sonst als Probelauf."
    >
      {flags.error && <p className="text-down">Flags konnten nicht geladen werden.</p>}
      {save.error && <p className="text-down">{save.error.message}</p>}
      <ul className="divide-y divide-line">
        {Object.entries(flags.data ?? {}).map(([name, flag]) => (
          <li key={name} className="flex items-center justify-between gap-3 py-2">
            <span className="min-w-0">
              <span className="block break-words">{flag.text}</span>
              <span className="block text-xs text-muted">
                {name}
                {flag.effective !== flag.stage && ` · wirkt als ${STAGE_LABEL[flag.effective]}`}
              </span>
            </span>
            <select
              aria-label={flag.text}
              value={flag.stage}
              disabled={save.isPending}
              onChange={(event) => {
                const stage = event.target.value as FlagStage
                if (stage === "live" && !window.confirm(`„${flag.text}“ live schalten? Die Funktion kann dann echte Gebote und Verkäufe beeinflussen.`)) return
                save.mutate({ flags: { [name]: stage }, confirm_live: stage === "live" })
              }}
              className="h-9 shrink-0 rounded-xl border border-line bg-surface px-2 text-sm"
            >
              {STAGES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </li>
        ))}
      </ul>
    </Section>
  )
}

function PlayerRulesSection() {
  const coach = useCoach()
  const rules = usePlayerRules()
  const save = useSetPlayerRules()
  const squad = [...(coach.data?.squad ?? [])].sort((a, b) => a.position - b.position || b.marketValue - a.marketValue)
  return (
    <Section
      title="Spieler schützen"
      hint="„Nie verkaufen“ gilt auch für Rettungsverkäufe vor dem Spieltag. „Nur zur Rettung“ erlaubt einen Verkauf nur, wenn sonst ein Minus zum Anpfiff bliebe."
    >
      {save.error && <p className="text-down">{save.error.message}</p>}
      {squad.length === 0 && <p className="text-muted">Kein Kader geladen.</p>}
      <ul className="divide-y divide-line">
        {squad.map((p) => (
          <li key={p.id} className="flex items-center justify-between gap-3 py-1.5">
            <span className="min-w-0 truncate">
              <span className="text-xs text-muted">{POSITIONS[p.position] ?? ""}</span> {p.lastName}{" "}
              <span className="text-xs text-muted">{compactMoney(p.marketValue)}</span>
            </span>
            <select
              aria-label={`Regel für ${p.lastName}`}
              value={rules.data?.rules[p.id] ?? ""}
              disabled={save.isPending || !rules.data}
              onChange={(event) => save.mutate({ rules: { [p.id]: event.target.value || null } })}
              className={cn("h-9 shrink-0 rounded-xl border border-line bg-surface px-2 text-sm", rules.data?.rules[p.id] && "font-medium")}
            >
              <option value="">keine Regel</option>
              <option value="never_sell">Nie verkaufen</option>
              <option value="rescue_only">Nur zur Rettung</option>
            </select>
          </li>
        ))}
      </ul>
    </Section>
  )
}

function ConfigSection() {
  const config = useStrategyConfig()
  const preview = useConfigPreview()
  const activate = useConfigActivate()
  const rollback = useConfigRollback()
  const whatIf = useWhatIf()
  const scope = useScope()
  const [text, setText] = useState("")
  // W15.02: a check or simulation counts only in the league (and for the user) it was made for
  const [checkedEntry, setChecked] = useState<Scoped<{ text: string; result: ConfigPreview }> | null>(null)
  const [simulatedEntry, setSimulated] = useState<Scoped<WhatIf> | null>(null)
  const checked = inScope(checkedEntry, scope)
  const simulated = inScope(simulatedEntry, scope)
  const [parseError, setParseError] = useState<string | null>(null)
  const [mode, setMode] = useState<"form" | "rules" | "json">("form")
  const active = config.data?.active

  const parse = (): unknown | undefined => {
    try {
      setParseError(null)
      return JSON.parse(text)
    } catch {
      setParseError("Kein gültiges JSON.")
      return undefined
    }
  }
  const valid = checked !== null && checked.text === text && checked.result.valid && checked.result.changes.length > 0
  const error = preview.error ?? activate.error ?? rollback.error ?? whatIf.error

  return (
    <Section
      title="Konfiguration"
      hint="Jede Änderung ist eine neue Version. Erst prüfen, dann übernehmen; sie wirkt ab der nächsten Runde. Der Was-wäre-wenn-Vergleich plant die letzte Runde neu, ohne etwas zu senden oder zu speichern."
    >
      {active && (
        <p className="text-xs text-muted">
          Aktiv: Version {active.version} vom {dateTime(active.created_at)} ({SOURCES[active.created_by] ?? active.created_by})
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button size="sm" onClick={() => active && setText(JSON.stringify(active.data, null, 2))} disabled={!active}>
          Aktive Version laden
        </Button>
        <Button size="sm" disabled={!active || whatIf.isPending} onClick={() => {
          setSimulated(null)
          whatIf.mutate({ config: {
            schema_version: active?.schema_version,
            finance: { reserve: 2_000_000, max_utilization_pct: 65 },
            profit: { max_total_share_pct: 65, min_roi_pct: 2, max_hold_days: 5 },
            limits: { daily_sales: 4 },
          } }, { onSuccess: result => setSimulated(scoped(scope, result)) })
        }}>Reserve-Szenario simulieren</Button>
        <p className="text-xs text-muted">Nur Vergleich · 2 Mio. Reserve, 65 % Kreditnutzung und Gewinnanteil, 2 % Mindestrendite, 5 Tage Haltedauer, 4 Verkäufe täglich. Gebotslimit unverändert.</p>
      </div>
      <div className="mt-2 flex flex-wrap gap-1">
        {([
          ["form", "Formular"],
          ["rules", "Regeln"],
          ["json", "JSON"],
        ] as const).map(([value, label]) => (
          <Button key={value} size="sm" variant={mode === value ? "primary" : "ghost"} aria-pressed={mode === value} onClick={() => setMode(value)}>
            {label}
          </Button>
        ))}
      </div>
      <div className="mt-2">
        {mode === "form" && <ConfigForm text={text} setText={setText} />}
        {mode === "rules" && <RulesEditor text={text} setText={setText} />}
        {mode === "json" && (
          <textarea
            aria-label="Konfiguration als JSON"
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder='{"schema_version": 1, "finance": {"reserve": 0}}'
            spellCheck={false}
            className="h-40 w-full rounded-xl border border-line bg-surface p-2 font-mono text-xs"
          />
        )}
      </div>
      {parseError && <p className="text-down">{parseError}</p>}
      {error && <p className="text-down">{error.message}</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button
          size="sm"
          loading={preview.isPending}
          onClick={() => {
            const parsed = parse()
            if (parsed !== undefined) preview.mutate({ config: parsed }, { onSuccess: (result) => setChecked(scoped(scope, { text, result })) })
          }}
        >
          Prüfen
        </Button>
        <Button
          size="sm"
          loading={whatIf.isPending}
          onClick={() => {
            const parsed = parse()
            if (parsed !== undefined) whatIf.mutate({ config: parsed }, { onSuccess: (result) => setSimulated(scoped(scope, result)) })
          }}
        >
          Was wäre wenn
        </Button>
        <Button
          size="sm"
          variant="primary"
          disabled={!valid}
          loading={activate.isPending}
          onClick={() => {
            const parsed = parse()
            if (parsed === undefined || !checked) return
            if (!window.confirm(`${checked.result.changes.length} Änderung(en) als neue Version übernehmen?`)) return
            activate.mutate(
              { config: parsed, expected_version: checked.result.base_version },
              { onSuccess: () => { setChecked(null); setSimulated(null) } },
            )
          }}
        >
          Übernehmen
        </Button>
      </div>

      {checked && checked.text === text && (
        <div className="mt-2">
          {checked.result.errors.length > 0 ? (
            <ul className="space-y-0.5 text-down">
              {checked.result.errors.map((e) => (
                <li key={e.path} className="break-words">
                  {e.path}: {e.message}
                </li>
              ))}
            </ul>
          ) : checked.result.changes.length === 0 ? (
            <p className="text-muted">Keine Änderung gegenüber Version {checked.result.base_version}.</p>
          ) : (
            <ul className="space-y-0.5 text-xs">
              {checked.result.changes.map((c) => (
                <li key={c.path} className="break-words">
                  {c.text}: <span className="text-muted line-through">{show(c.before)}</span> → {show(c.after)} {c.unit}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {simulated && (
        <div className="mt-2 rounded-xl border border-line p-2 text-xs">
          <p className="font-medium">Letzte Runde ({dateTime(simulated.inputs_at)}) neu geplant</p>
          <p className="text-muted">
            Bisher {simulated.actions_before.length} Aktion(en), mit der Änderung {simulated.actions_after.length}.
          </p>
          <ul className="mt-1 space-y-0.5">
            {simulated.actions_after.map((a) => (
              <li key={`${a.kind}-${a.player_id}`} className="break-words">
                {a.kind === "bid" ? "Gebot" : a.kind === "sell" ? "Verkauf" : "Rückzug"} {a.name} {a.kind === "bid" ? compactMoney(a.price) : ""}
              </li>
            ))}
          </ul>
          {simulated.changed_decisions.length > 0 && (
            <p className="mt-1 text-muted">{simulated.changed_decisions.length} Marktspieler mit anderem Grund.</p>
          )}
        </div>
      )}

      {config.data && <VersionDiff history={config.data.history} />}
      {config.data && config.data.history.length > 1 && (
        <div className="mt-3">
          <p className="mb-1 text-xs font-medium text-muted">Versionen</p>
          <ul className="divide-y divide-line">
            {config.data.history.map((v) => (
              <li key={v.version} className="flex items-center justify-between gap-3 py-1.5">
                <span className="min-w-0">
                  <span className="block">
                    Version {v.version} {v.active && <Badge>aktiv</Badge>}
                  </span>
                  <span className="block truncate text-xs text-muted">
                    {dateTime(v.created_at)} · {SOURCES[v.created_by] ?? v.created_by}
                    {v.note ? ` · ${v.note}` : ""}
                  </span>
                </span>
                {!v.active && active && (
                  <Button
                    size="sm"
                    className="shrink-0"
                    loading={rollback.isPending}
                    onClick={() => {
                      if (window.confirm(`Zu Version ${v.version} zurückkehren? Sie wird als neue Version übernommen.`))
                        rollback.mutate({ version: v.version, expected_version: active.version })
                    }}
                  >
                    Zurück
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  )
}
