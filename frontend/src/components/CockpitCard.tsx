import { useCockpit } from "@/api/hooks"
import { Card, CardHeader, QueryState } from "@/components/ui"
import { cn } from "@/lib/cn"
import { dnaText, MODE_LABEL, ordered, recommendationText, stateText } from "@/lib/cockpit"
import { compactMoney, countdown } from "@/lib/format"
import { useNow } from "@/lib/hooks"
import { useLeague } from "@/lib/league"

/**
 * W15.22: every league of the user at a glance. W16.07: with its Manager DNA and open recommendations. Read only: a tap opens the league, nothing is switched.
 * Each row comes from that league alone; the live switch stays in each league's trader settings.
 */
export function CockpitCard() {
  const { league, leagues, setLeagueId } = useLeague()
  const query = useCockpit(leagues.length > 1)
  const now = useNow(60_000)
  if (leagues.length < 2) return null
  return (
    <Card>
      <CardHeader title="Deine Ligen" description="Jede Liga für sich. Handel und Live-Schalter stellst du je Liga ein." />
      <div className="p-2 pt-2 sm:px-3">
        <QueryState query={query}>
          {(rows) => (
            <ul className="divide-y divide-line">
              {ordered(rows).map((row) => (
                <li key={row.league_id}>
                  <button
                    type="button"
                    aria-current={row.league_id === league?.id ? "true" : undefined}
                    onClick={() => setLeagueId(row.league_id)}
                    className={cn(
                      "flex min-h-11 w-full items-start justify-between gap-3 rounded-lg px-2 py-2 text-left text-sm hover:bg-surface-2",
                      row.inactive && "opacity-60",
                    )}
                  >
                    <span className="min-w-0">
                      <span className="font-medium">{row.name}</span>
                      {row.league_id === league?.id && <span className="ml-1.5 text-xs text-muted">geöffnet</span>}
                      <span className={cn("block text-xs", row.attention.length && !row.inactive ? "text-down" : "text-muted")}>
                        {stateText(row)}
                      </span>
                      {!row.inactive && (dnaText(row.dna) || recommendationText(row.recommendations)) && (
                        <span className="block text-xs text-muted">
                          {[dnaText(row.dna), recommendationText(row.recommendations)].filter(Boolean).join(" · ")}
                        </span>
                      )}
                    </span>
                    <span className="shrink-0 text-right text-xs tabular-nums">
                      <span className={cn("block font-medium", row.mode === "live" && "text-up")}>{MODE_LABEL[row.mode]}</span>
                      <span className="block text-muted">
                        {row.budget != null ? compactMoney(row.budget) : "Konto ?"}
                        {row.deadline ? ` · ${countdown(row.deadline, now)}` : ""}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </QueryState>
      </div>
    </Card>
  )
}
