import { useSquadIntelligence, type SquadIntelligence } from "@/api/intelligence"
import { Badge, Card, CardHeader, QueryState, Stat } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney } from "@/lib/format"
import { position } from "@/lib/kickbase"
import { CAUTION, CERTAINTY_LABEL, forecastText, gainText, reasonText, shareText } from "@/lib/squadIntel"

const TARGETS_SHOWN = 8

/** W17.07: the own squad at a glance. Assessment, weak spots, the forecast and the transfer targets the
 * server ranked (core/squad_intel.py). Analytic only: nothing is bid, sold or set. */
export function SquadCockpitCard() {
  const query = useSquadIntelligence()
  return (
    <Card>
      <CardHeader title="Squad-Cockpit" description="Bewertung deines Kaders, Schwachstellen, Prognose und passende Transferziele. Es wird nichts geboten." />
      <div className="p-4 pt-3 sm:px-5">
        <QueryState query={query}>{(intel) => <CockpitView intel={intel} />}</QueryState>
      </div>
    </Card>
  )
}

function CockpitView({ intel }: { intel: SquadIntelligence }) {
  const a = intel.assessment
  const name = (id: string) => intel.names[id] ?? "Unbekannt"
  const targets = intel.targets.slice(0, TARGETS_SHOWN)
  return (
    <div className="space-y-4 text-sm">
      <section aria-label="Kaderbewertung" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label={`Beste Elf ${a.formation}`} value={`${Math.round(a.points).toLocaleString("de-DE")} Pkt.`}
          hint={a.empty_slots ? `${a.empty_slots} Plätze leer` : "nächster Spieltag"} />
        <Stat label="Datenlage" value={CERTAINTY_LABEL[a.certainty] ?? a.certainty}
          hint={a.thin_data.length ? `${a.thin_data.length} mit wenigen Einsätzen` : "genug Einsätze"} />
        <Stat label="Einsatzchance" value={shareText(a.reliability.mean_play_probability)}
          hint={a.reliability.unknown ? `${a.reliability.unknown} ohne Daten` : `${a.reliability.unsure.length} unsicher`} />
        <Stat label="Punkte je Mio." value={a.value.points_per_million == null ? "–" : a.value.points_per_million.toLocaleString("de-DE")}
          hint={`Bank ${shareText(a.value.bench_share)} des Kaderwerts`} />
      </section>

      <section aria-label="Prognose">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Prognose der heutigen Elf</h3>
        <ul className="space-y-0.5 text-xs tabular-nums">
          {intel.forecast.map((row) => (
            <li key={row.matchdays} className={cn(!row.complete && "text-amber-800 dark:text-amber-200")}>{forecastText(row)}</li>
          ))}
        </ul>
        <p className="mt-1 text-[11px] text-muted">Annahmen: {intel.assumptions.join(" · ")}</p>
      </section>

      <section aria-label="Schwachstellen">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Schwachstellen</h3>
        {intel.weaknesses.length === 0 ? (
          <p className="text-xs text-muted">Keine gefunden.</p>
        ) : (
          <ul className="space-y-1 text-xs">
            {intel.weaknesses.map((w, index) => (
              <li key={`${w.code}-${index}`} className={cn(w.severity === 1 && "text-down")}>
                {w.text}
                {w.team_id && intel.teams[w.team_id] && ` (${intel.teams[w.team_id]})`}
                {w.players && w.players.length > 0 && w.players.length <= 4 && <span className="text-muted"> · {w.players.map(name).join(", ")}</span>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-label="Transferziele">
        <h3 className="mb-1.5 text-xs font-medium text-muted">Transferziele · Markt und Watchlist</h3>
        {targets.length === 0 ? (
          <p className="text-xs text-muted">Kein Spieler auf Markt oder Watchlist verbessert deinen Kader.</p>
        ) : (
          <ul className="divide-y divide-line">
            {targets.map((t) => (
              <li key={t.player_id} className="py-1.5">
                <div className="flex items-center justify-between gap-3">
                  <span className="min-w-0 truncate">
                    <span className="mr-1.5 text-xs text-muted">{position(t.position).short}</span>
                    {name(t.player_id)}
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-muted">
                    {gainText(t.gain, intel.rank_horizon)}
                    {t.price != null && ` · ${compactMoney(t.price)}${t.listed ? "" : " (MW)"}`}
                  </span>
                </div>
                <div className="mt-0.5 flex flex-wrap gap-1">
                  {t.reasons.map((code) => (
                    <Badge key={code} className={cn(CAUTION.has(code) && "bg-warn/15 text-amber-800 dark:text-amber-200")}>{reasonText(code)}</Badge>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        )}
        {intel.targets.length > TARGETS_SHOWN && <p className="mt-1 text-[11px] text-muted">{intel.targets.length - TARGETS_SHOWN} weitere Ziele nicht angezeigt.</p>}
      </section>
    </div>
  )
}
