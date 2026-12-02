import { useCombinations } from "@/api/strategy"
import { Card, CardHeader, QueryState } from "@/components/ui"
import { cn } from "@/lib/cn"
import { compactMoney, decimal } from "@/lib/format"
import { blockedText, comboText } from "@/lib/whatIf"

/**
 * W15.23–26: the What-if analyses of the expert view. Each one is computed only while its feature flag is
 * not off, and none of them trades: they show what the trader could do, never what it does.
 */
export function WhatIfPanel() {
  return <CombinationsCard />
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
