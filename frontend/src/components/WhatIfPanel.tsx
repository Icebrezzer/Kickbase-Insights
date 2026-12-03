import { useCapital, useCombinations, useExitPlans, useStrategyHealth, useTraderFlags } from "@/api/strategy"
import { Card, CardHeader, QueryState } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney, decimal } from "@/lib/format"
import { activeWhatIf, BUCKET_LABEL, blockedText, comboText, perDayText } from "@/lib/whatIf"

/**
 * W15.23–26: the What-if analyses of the expert view. Each one is computed only while its feature flag is
 * not off, and none of them trades: they show what the trader could do, never what it does.
 */
export function WhatIfPanel() {
  // W15.27: one flags request (shared with the strategy tab) instead of one per analysis; a card and its
  // query exist only while its flag is on
  const flags = useTraderFlags()
  const active = activeWhatIf(flags.data)
  return (
    <>
      {active.has("strategy_health") && <HealthCard />}
      {active.has("transfer_combinations") && <CombinationsCard />}
      {active.has("capital_efficiency") && <CapitalCard />}
      {active.has("exit_strategies") && <ExitsCard />}
    </>
  )
}

function ExitsCard() {
  const query = useExitPlans()
  if (query.data?.stage === "off") return null
  return (
    <Card>
      <CardHeader title="Rollen und Ausstiege" description="What-if aus der letzten Runde: welche Regel für wen gilt und wo sie greifen würde." />
      <div className="p-4 pt-3 sm:px-5">
        <QueryState query={query}>
          {(data) =>
            !data.at ? (
              <p className="text-sm text-muted">Noch keine Trader-Runde in dieser Liga.</p>
            ) : (
              <ul className="divide-y divide-line text-sm">
                {(data.players ?? []).map((p) => (
                  <li key={p.player_id} className="py-2">
                    <div className="flex justify-between gap-3">
                      <span className="font-medium">{p.name ?? "Unbekannt"}</span>
                      {p.protected && <span className="shrink-0 text-xs text-muted">geschützt</span>}
                    </div>
                    <p className="text-xs text-muted">{p.strategy}</p>
                    {p.triggers.length > 0 && (
                      <ul className="mt-0.5 text-xs">
                        {p.triggers.map((trigger) => (
                          <li key={trigger.code} className={cn(trigger.code === "SPORT" || (trigger.days_left ?? 1) <= 0 ? "text-down" : undefined)}>
                            {trigger.text}
                            {trigger.distance != null ? ` · noch ${compactMoney(trigger.distance)} Abstand` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            )
          }
        </QueryState>
      </div>
    </Card>
  )
}

function CapitalCard() {
  const query = useCapital()
  if (query.data?.stage === "off") return null
  return (
    <Card>
      <CardHeader title="Kapitaleffizienz" description="What-if: wo dein Kapital steckt und wie stark Gewinnpositionen arbeiten. Nur Anzeige." />
      <div className="space-y-3 p-4 pt-3 text-sm sm:px-5">
        <QueryState query={query}>
          {(data) => (
            <>
              <ul className="grid grid-cols-1 gap-x-6 gap-y-1 text-xs tabular-nums sm:grid-cols-2">
                {(data.buckets ?? []).map((bucket) => (
                  <li key={bucket.key} className="flex justify-between gap-2">
                    <span className="text-muted">{BUCKET_LABEL[bucket.key] ?? bucket.key}</span>
                    <span className={cn(bucket.value != null && bucket.value < 0 && "text-down")}>
                      {bucket.value != null ? compactMoney(bucket.value) : "unbekannt"}
                      {bucket.share != null ? ` · ${Math.round(bucket.share * 100)} %` : ""}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-muted">Realisierte Rendite bisher: {perDayText(data.realized_per_euro_day)}</p>
              {(data.positions ?? []).length > 0 && (
                <ul className="divide-y divide-line">
                  {data.positions!.map((p) => (
                    <li key={p.player_id} className="flex justify-between gap-3 py-1.5 text-xs">
                      <span>
                        {data.names?.[p.player_id] ?? "Unbekannt"} · {decimal(p.days)} Tage
                        {p.in_eleven && <span className="ml-1 text-muted">· in der Startelf</span>}
                        {p.slow && <span className="ml-1 text-down">langsamer als bisher realisiert</span>}
                      </span>
                      <span className="shrink-0 tabular-nums">
                        {compactMoney(p.unrealized)} · {perDayText(p.per_euro_day)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {(data.surplus ?? []).length > 0 && (
                <p className="text-xs text-muted">Überhang (über Startelf und Reserve): {data.surplus!.map((id) => data.names?.[id] ?? "Unbekannt").join(", ")}</p>
              )}
            </>
          )}
        </QueryState>
      </div>
    </Card>
  )
}

const HEALTH_LABEL = { ok: "Unauffällig", note: "Hinweise", warn: "Prüfen" } as const

function HealthCard() {
  const query = useStrategyHealth()
  if (query.data?.stage === "off") return null
  return (
    <Card>
      <CardHeader title="Strategie-Gesundheit" description="Befunde aus deinen Statistiken. Es wird nichts verstellt, Sicherheitsgrenzen bleiben." />
      <div className="p-4 pt-3 text-sm sm:px-5">
        <QueryState query={query}>
          {(data) => (
            <>
              <p className={cn("font-medium", data.state === "warn" ? "text-down" : data.state === "ok" ? "text-up" : undefined)}>
                {HEALTH_LABEL[data.state ?? "ok"]}
              </p>
              <ul className="mt-1 space-y-1.5">
                {(data.findings ?? []).map((finding) => (
                  <li key={finding.code}>
                    <span className={cn(finding.severity === "warn" && "text-down")}>{finding.text}</span>
                    <span className="block text-xs text-muted">{finding.check}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </QueryState>
      </div>
    </Card>
  )
}

function CombinationsCard() {
  const query = useCombinations()
  if (query.data?.stage === "off") return null
  return (
    <Card>
      <CardHeader title="Transferkombinationen" description="What-if: bis zu 2 Käufe mit bis zu 2 Verkäufen. Wird nie gehandelt." />
      <div className="p-4 pt-3 sm:px-5">
        <QueryState query={query}>
          {(data) =>
            data.combinations.length === 0 ? (
              <p className="text-sm text-muted">Keine Kombination verbessert die Elf.</p>
            ) : (
              <ul className="divide-y divide-line text-sm">
                {data.combinations.map((combo) => (
                  <li key={[...combo.buys, "|", ...combo.sells].join(",")} className="flex items-start justify-between gap-3 py-2">
                    <span className="min-w-0">
                      {comboText(combo, data.names)}
                      <span className={cn("block text-xs", combo.feasible ? "text-muted" : "text-down")}>
                        {combo.feasible ? "machbar" : `nicht machbar: ${blockedText(combo.blocked)}`}
                        {combo.budget_after != null ? ` · Konto danach ${compactMoney(combo.budget_after)}` : ""}
                      </span>
                    </span>
                    <span className="shrink-0 text-right text-xs tabular-nums">
                      <span className="block font-medium text-up">+{decimal(combo.points_gain)} Pkt./Spiel</span>
                      <span className="block text-muted">netto {compactMoney(combo.net)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )
          }
        </QueryState>
      </div>
    </Card>
  )
}
