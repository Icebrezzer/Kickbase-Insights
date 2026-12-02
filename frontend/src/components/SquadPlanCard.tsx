import { useSquadPlan, useTargetPriority } from "@/api/hooks"
import type { SquadPlan } from "@/api/types"
import { Card, CardHeader, QueryState } from "@/components/ui"
import { compactMoney } from "@/lib/format"
import { position } from "@/lib/kickbase"
import { capitalText, fitText, PRIORITY_LABEL, STATE_LABEL } from "@/lib/squadPlan"
import { cn } from "@/lib/cn"

/** W15.21: target positions, wish players by priority, capital need and replacements. Analytic only. */
export function SquadPlanCard() {
  const query = useSquadPlan()
  return (
    <Card>
      <CardHeader title="Kaderplanung" description="Analyse aus deinem Kader und der Watchlist. Es wird nichts geboten." />
      <div className="p-4 pt-3 sm:px-5">
        <QueryState query={query}>{(plan) => <PlanView plan={plan} />}</QueryState>
      </div>
    </Card>
  )
}

function PlanView({ plan }: { plan: SquadPlan }) {
  const priority = useTargetPriority()
  const name = (id: string | null) => (id ? (plan.names[id] ?? "Unbekannt") : null)
  return (
    <div className="space-y-4 text-sm">
      <section aria-label="Zielpositionen">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Positionen · beste Elf {plan.formation}</h3>
        <ul className="flex flex-wrap gap-1.5">
          {plan.positions.map((row) => (
            <li
              key={row.position}
              className={cn(
                "rounded-lg px-2 py-1 text-xs",
                row.state === "gap" ? "bg-down/15 text-down" : row.state === "thin" ? "bg-warn/15" : "bg-surface-2",
                plan.targetPositions.includes(row.position) && "font-semibold",
              )}
            >
              {position(row.position).short} {STATE_LABEL[row.state]} · {row.available} fit · Soll {row.needed}
              {plan.targetPositions.includes(row.position) && " · Ziel"}
            </li>
          ))}
        </ul>
      </section>

      <section aria-label="Kapitalbedarf">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Kapitalbedarf{plan.budget != null ? ` · Kontostand ${compactMoney(plan.budget)}` : ""}</h3>
        <ul className="space-y-0.5 text-xs tabular-nums">
          {plan.capital.map((row) => (
            <li key={row.priority} className={cn(row.shortfall != null && row.shortfall > 0 && "text-down")}>
              {capitalText(row, compactMoney)}
            </li>
          ))}
        </ul>
      </section>

      {plan.targets.length > 0 && (
        <section aria-label="Transferziele">
          <h3 className="mb-1.5 text-xs font-medium text-muted">Transferziele</h3>
          <ul className="divide-y divide-line">
            {plan.targets.map((target) => (
              <li key={target.playerId} className="flex items-center justify-between gap-3 py-1.5">
                <span className="min-w-0 truncate">
                  {name(target.playerId)}
                  <span className="ml-1.5 text-xs text-muted tabular-nums">
                    {fitText(target.fit)}
                    {target.price != null && ` · ${compactMoney(target.price)}${target.listed ? "" : " (MW)"}`}
                    {!target.available && " · fällt aus"}
                  </span>
                </span>
                <select
                  aria-label={`Priorität ${name(target.playerId)}`}
                  className="min-h-6 shrink-0 rounded-lg border border-line bg-surface px-1.5 text-xs"
                  value={target.priority}
                  disabled={priority.isPending}
                  onChange={(event) => priority.mutate({ playerId: target.playerId, priority: Number(event.target.value) })}
                >
                  {[1, 2, 3].map((level) => (
                    <option key={level} value={level}>
                      {PRIORITY_LABEL[level]}
                    </option>
                  ))}
                </select>
              </li>
            ))}
          </ul>
          {priority.isError && <p className="mt-1 text-xs text-down">Priorität nicht gespeichert.</p>}
        </section>
      )}

      {plan.replacements.length > 0 && (
        <section aria-label="Ersatz">
          <h3 className="mb-1.5 text-xs font-medium text-muted">Ersatz für Ausfälle</h3>
          <ul className="space-y-0.5 text-xs">
            {plan.replacements.map((row) => (
              <li key={row.playerId}>
                {name(row.playerId)}: Bank {name(row.benchId) ?? "–"} · Watchlist {name(row.targetId) ?? "–"}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
