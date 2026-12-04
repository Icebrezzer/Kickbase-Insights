import { useSquadIntelligence, type SquadIntelligence } from "@/api/intelligence"
import { Badge, Card, CardHeader, QueryState } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney } from "@/lib/format"
import { position } from "@/lib/kickbase"
import { BUDGET_STATUS_LABEL, chainGainText, chainMoneyText, reasonText, stepTargetText } from "@/lib/squadIntel"
import { blockedText, comboText } from "@/lib/whatIf"

const CHAINS_SHOWN = 5

/** W17.08: what to do about the weak spots (W17.05) and how sales could pay for buys (W17.06). Both come
 * ranked from the server (core/squad_intel.py). A what-if only: nothing is bid, sold or set. */
export function SquadPlannerCard() {
  const query = useSquadIntelligence()
  return (
    <Card>
      <CardHeader title="Kaderplaner" description="Schritte gegen die Schwachstellen und Transferketten als Was-wäre-wenn. Es wird nichts geboten oder verkauft." />
      <div className="p-4 pt-3 sm:px-5">
        <QueryState query={query}>{(intel) => <PlannerView intel={intel} />}</QueryState>
      </div>
    </Card>
  )
}

function PlannerView({ intel }: { intel: SquadIntelligence }) {
  const plan = intel.development_plan
  const chains = intel.transfer_chains
  const name = (id: string) => intel.names[id] ?? "Unbekannt"
  const scenarios = chains.scenarios.slice(0, CHAINS_SHOWN)
  return (
    <div className="space-y-4 text-sm">
      <section aria-label="Entwicklungsplan">
        <h3 className="mb-1.5 text-xs font-medium text-muted">
          Entwicklungsplan{plan.budget != null ? ` · Kontostand ${compactMoney(plan.budget)}` : " · Kontostand unbekannt"}
        </h3>
        {plan.steps.length === 0 ? (
          <p className="text-xs text-muted">Keine Schwachstelle, nichts zu tun.</p>
        ) : (
          <ol className="space-y-1.5">
            {plan.steps.map((step) => (
              <li key={step.rank} className="flex gap-2">
                <span className="w-5 shrink-0 text-xs font-semibold tabular-nums text-muted">{step.rank}.</span>
                <span className="min-w-0">
                  {step.position != null && <span className="mr-1.5 text-xs text-muted">{position(step.position).short}</span>}
                  {step.reason}
                  <span className={cn("block text-xs tabular-nums", step.target_ids.length ? "text-muted" : "text-amber-800 dark:text-amber-200")}>
                    {stepTargetText(step, intel.names, plan.horizon, compactMoney)}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section aria-label="Transferketten">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Transferketten · Verkauf finanziert Kauf</h3>
        {chains.blocked.length > 0 ? (
          <p className="text-xs text-amber-800 dark:text-amber-200">
            Nicht berechnet: {chains.blocked.map(reasonText).join(", ")} bei einem eigenen Spieler.
          </p>
        ) : scenarios.length === 0 ? (
          <p className="text-xs text-muted">Keine Kette verbessert deine Elf.</p>
        ) : (
          <ul className="divide-y divide-line">
            {scenarios.map((s) => (
              <li key={s.rank} className="py-1.5">
                <div className="flex items-start justify-between gap-3">
                  <span className="min-w-0">{comboText({ buys: s.buy_ids, sells: s.sell_ids }, intel.names)}</span>
                  <span className="shrink-0 text-xs tabular-nums">{chainGainText(s.expected_gain)}</span>
                </div>
                <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs tabular-nums text-muted">
                  <span>{chainMoneyText(s, compactMoney)}</span>
                  <Badge className={cn(!s.feasible && "bg-warn/15 text-amber-800 dark:text-amber-200")}>
                    {s.feasible ? BUDGET_STATUS_LABEL[s.budget_status] : `nicht möglich: ${blockedText(s.blocked)}`}
                  </Badge>
                </div>
              </li>
            ))}
          </ul>
        )}
        {chains.excluded_targets.length > 0 && (
          <p className="mt-1 text-[11px] text-muted">
            Ohne Bewertung: {chains.excluded_targets.map((t) => `${name(t.player_id)} (${t.reasons.map(reasonText).join(", ")})`).join(" · ")}
          </p>
        )}
        <p className="mt-1 text-[11px] text-muted">Annahmen: {[...plan.assumptions, ...chains.assumptions].join(" · ")}</p>
      </section>
    </div>
  )
}
