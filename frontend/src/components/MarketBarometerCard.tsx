import { useTeamMap } from "@/api/hooks"
import { notAvailable, useTradingIntelligence, type Concentration, type TradingIntelligence } from "@/api/tradingIntelligence"
import { Card, CardHeader, QueryState, StateNote, Stat } from "@/components/ui"
import { compactMoney } from "@/lib/format"
import { position } from "@/lib/kickbase"
import { HHI_HINT, hhiText, percentText, PHASE_LABEL, phaseDetail, playChanceHint } from "@/lib/tradingIntel"

const GROUPS_SHOWN = 3

/** W18.08: where the market stands in the matchday cycle (W18.03) and how concentrated the own squad's value is
 * (W18.04). Description only: no advice is derived here, nothing is bid or sold. */
export function MarketBarometerCard() {
  const query = useTradingIntelligence()
  return (
    <Card>
      <CardHeader
        title="Marktbarometer"
        description="Marktphase nach Spielplan und wie stark der Wert deines Kaders an einzelnen Spielern, Vereinen und Positionen hängt."
      />
      <div className="p-4 pt-3 sm:px-5">
        {notAvailable(query.error) ? (
          <StateNote state="unknown">Diese Auswertung liefert der Server noch nicht.</StateNote>
        ) : (
          <QueryState query={query}>{(intel) => <BarometerView intel={intel} />}</QueryState>
        )}
      </div>
    </Card>
  )
}

function BarometerView({ intel }: { intel: TradingIntelligence }) {
  const teams = useTeamMap()
  const phase = intel.market_phase
  const risk = intel.portfolio_risk
  const known = risk.status === "ready"
  const player = (id: string) => intel.names[id] ?? id
  const team = (id: string) => teams.get(id)?.name ?? id
  const role = (id: string) => position(Number(id)).plural
  return (
    <div className="space-y-4 text-sm">
      <section aria-label="Marktphase" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Marktphase" value={PHASE_LABEL[phase.phase] ?? phase.phase}
          hint={phase.evidence === "computed" ? phaseDetail(phase) : "Spielplan unbekannt"} className="col-span-2" />
        <Stat label="Kaderwert" value={known ? compactMoney(risk.market_value) : "–"} hint={`${risk.holdings} Spieler`} />
        <Stat label="Einsatzchance" value={percentText(risk.availability.known_value_weighted_play_probability)}
          hint={playChanceHint(risk.availability.unknown_probability_value_share)} />
      </section>

      {known ? (
        <>
          <section aria-label="Konzentration" className="grid gap-3 sm:grid-cols-3">
            <ConcentrationBlock title="Spieler" data={risk.player_concentration} label={player} />
            <ConcentrationBlock title="Vereine" data={risk.team_concentration} label={team} />
            <ConcentrationBlock title="Positionen" data={risk.position_concentration} label={role} />
          </section>
          <p className="text-xs text-muted">
            Wert mit Einsatzchance unter {percentText(risk.availability.unlikely_play_threshold)}:{" "}
            {percentText(risk.availability.low_probability_value_share)} · ohne bekannte Einsatzchance:{" "}
            {percentText(risk.availability.unknown_probability_value_share)}
          </p>
          <p className="text-xs text-muted">{HHI_HINT}</p>
        </>
      ) : (
        <p className="text-xs text-muted">Kaderwert unbekannt, die Konzentration lässt sich nicht berechnen.</p>
      )}
    </div>
  )
}

/** One concentration: the largest groups by value share and the index; unknown shares are named */
function ConcentrationBlock({ title, data, label }: { title: string; data: Concentration; label: (id: string) => string }) {
  const groups = [...data.groups].sort((a, b) => b.share - a.share).slice(0, GROUPS_SHOWN)
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-xs font-medium text-muted">
        {title} · Konzentration {hhiText(data.hhi)}
      </h3>
      <ul className="space-y-0.5 text-xs tabular-nums">
        {groups.map((group) => (
          <li key={group.id} className="flex justify-between gap-2">
            <span className="min-w-0 truncate">{label(group.id)}</span>
            <span className="shrink-0">{percentText(group.share)}</span>
          </li>
        ))}
        {data.unknown_value_share != null && data.unknown_value_share > 0 && (
          <li className="flex justify-between gap-2 text-muted">
            <span>unbekannt</span>
            <span>{percentText(data.unknown_value_share)}</span>
          </li>
        )}
      </ul>
    </div>
  )
}
