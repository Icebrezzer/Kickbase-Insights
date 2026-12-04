import { notAvailable, useTradingIntelligence, type TradingIntelligence } from "@/api/tradingIntelligence"
import { Badge, Card, CardHeader, QueryState, StateNote, Stat } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney } from "@/lib/format"
import {
  ALLOCATION_STATUS_LABEL,
  concentrationText,
  exitGainText,
  exitReasonText,
  percentText,
  perMillionText,
  pointsText,
} from "@/lib/tradingIntel"

const PRIORITIES_SHOWN = 8
const EXITS_SHOWN = 3

/** W18.07: market chances ranked by risk-adjusted points per million, the shadow allocation of the budget
 * and one-for-one exit ideas (core/trade_priorities.py, core/exit_optimizer.py). Shadow analysis only:
 * nothing is bid, sold or handed to the trader. */
export function OpportunityScannerCard() {
  const query = useTradingIntelligence()
  return (
    <Card>
      <CardHeader
        title="Opportunity Scanner"
        description="Marktchancen nach risikobereinigten Punkten je Million, mit Budget und Streuung. Nur Analyse, es wird nichts geboten oder verkauft."
      />
      <div className="p-4 pt-3 sm:px-5">
        {notAvailable(query.error) ? (
          <StateNote state="unknown">Diese Auswertung liefert der Server noch nicht.</StateNote>
        ) : (
          <QueryState query={query}>{(intel) => <ScannerView intel={intel} />}</QueryState>
        )}
      </div>
    </Card>
  )
}

function ScannerView({ intel }: { intel: TradingIntelligence }) {
  const name = (id: string) => intel.names[id] ?? id
  const plan = intel.capital_allocation
  const efficiency = intel.capital_efficiency
  const priorities = intel.trade_priorities.slice(0, PRIORITIES_SHOWN)
  const exits = intel.exit_optimization
  const options = [...exits.options].sort((a, b) => Number(b.selected) - Number(a.selected)).slice(0, EXITS_SHOWN)
  return (
    <div className="space-y-4 text-sm">
      <section aria-label="Budget im Schattenplan" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Verfügbar" value={compactMoney(plan.available)}
          hint={plan.status === "ready" ? `Reserve ${compactMoney(plan.reserve)}` : ALLOCATION_STATUS_LABEL[plan.status] ?? plan.status} />
        <Stat label="Schattenplan" value={compactMoney(plan.allocated)}
          hint={`${plan.selected.length} Spieler · ${pointsText(plan.risk_adjusted_points)}`} />
        <Stat label="Effizienz" value={perMillionText(efficiency.risk_adjusted_points_per_million)}
          hint={`Budget genutzt ${percentText(efficiency.capital_utilization)}`} />
        <Stat label="Übrig" value={compactMoney(plan.remaining)}
          hint={plan.reserve_shortfall ? `Reserve fehlt ${compactMoney(plan.reserve_shortfall)}` : "nach dem Schattenplan"} />
      </section>

      <section aria-label="Marktchancen">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Marktchancen · nach Punkten je Million</h3>
        {priorities.length === 0 ? (
          <p className="text-xs text-muted">Keine Spieler auf dem Markt mit bekannten Werten.</p>
        ) : (
          <ol className="divide-y divide-line">
            {priorities.map((row) => (
              <li key={row.player_id} className="py-1.5">
                <div className="flex items-center justify-between gap-3">
                  <span className="min-w-0 truncate">
                    <span className="mr-1.5 text-xs tabular-nums text-muted">{row.priority}.</span>
                    {name(row.player_id)}
                    {row.selected_for_shadow && <Badge className="ml-1.5">im Schattenplan</Badge>}
                  </span>
                  <span className="shrink-0 text-xs tabular-nums">{compactMoney(row.cost)}</span>
                </div>
                <div className="mt-0.5 text-xs text-muted">
                  {perMillionText(row.risk_adjusted_points_per_million)} · {pointsText(row.risk_adjusted_points)} ·{" "}
                  <span className={cn(row.concentration_delta != null && row.concentration_delta >= 0.005 && "text-amber-800 dark:text-amber-200")}>
                    {concentrationText(row.concentration_delta)}
                  </span>
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section aria-label="Tauschideen">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Tauschideen · je eine, schließen sich gegenseitig aus</h3>
        {exits.status === "unknown" ? (
          <p className="text-xs text-muted">Kontostand oder Kaderdaten unbekannt, keine Tauschideen berechnet.</p>
        ) : options.length === 0 ? (
          <p className="text-xs text-muted">Kein Tausch bringt mehr risikobereinigte Punkte.</p>
        ) : (
          <ul className="space-y-1.5">
            {options.map((option) => (
              <li key={`${option.player_id}-${option.replacement_id}`} className={cn(option.selected && "font-medium")}>
                {name(option.player_id)} → {name(option.replacement_id)}
                {option.selected && <Badge className="ml-1.5">beste Idee</Badge>}
                <div className="text-xs font-normal text-muted">
                  {exitGainText(option.risk_adjusted_points_gain)} · Erlös {compactMoney(option.sale_proceeds)} · Kauf{" "}
                  {compactMoney(option.replacement_cost)} · danach {compactMoney(option.budget_after)}
                </div>
              </li>
            ))}
          </ul>
        )}
        {exits.skipped.length > 0 && (
          <p className="mt-1.5 text-[11px] text-muted">
            Nicht betrachtet: {exits.skipped.slice(0, 6).map((s) => `${name(s.player_id)} (${exitReasonText(s.reason_code)})`).join(", ")}
            {exits.skipped.length > 6 && ` und ${exits.skipped.length - 6} weitere`}
          </p>
        )}
      </section>
    </div>
  )
}
