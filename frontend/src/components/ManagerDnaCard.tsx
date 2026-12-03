import { useEffect, useState } from "react"
import { ApiError } from "@/api/client"
import { type Dna, type DnaMapping, useDnaMapping, useDnaSchema, useManagerDna, useSaveDna } from "@/api/intelligence"
import { useConfigActivate } from "@/api/strategy"
import { Button, Card, CardHeader, QueryState } from "@/components/ui"
import { cn } from "@/lib/cn"
import { inScope, scoped, type Scoped } from "@/lib/scope"
import { useScope } from "@/lib/league"

/**
 * W16.05: the Manager DNA of this league. Presets for a quick start, sliders for the details, and a
 * preview of what the DNA would change in the strategy. Saving the DNA changes no trading; taking the
 * proposal over is a separate, confirmed step that creates a new strategy version (W16.03).
 * The draft belongs to one user and league (W15.02): switching the league drops it.
 */
export function ManagerDnaCard() {
  const schema = useDnaSchema()
  const view = useManagerDna()
  const save = useSaveDna()
  const mapping = useDnaMapping()
  const activate = useConfigActivate()
  const scope = useScope()
  const [draftEntry, setDraft] = useState<Scoped<Dna> | null>(null)
  const [previewEntry, setPreview] = useState<Scoped<{ dna: string; result: DnaMapping }> | null>(null)
  const [advanced, setAdvanced] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const stored = view.data?.dna ?? null
  const draft = inScope(draftEntry, scope) ?? stored
  const preview = inScope(previewEntry, scope)
  const dirty = draft !== null && stored !== null && JSON.stringify(draft) !== JSON.stringify(stored)
  const previewCurrent = preview !== null && draft !== null && preview.dna === JSON.stringify(draft)

  // Unsaved changes are not lost silently when the tab is closed
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [dirty])

  const change = (next: Dna) => {
    setNotice(null)
    setDraft(scoped(scope, next))
  }

  const onSave = () => {
    if (!draft || !view.data) return
    save.mutate(
      { dna: draft, expected_version: view.data.version },
      {
        onSuccess: () => {
          setDraft(null)
          setNotice("Gespeichert. Am Handel ändert sich dadurch nichts.")
        },
        onError: (error) => {
          if (error instanceof ApiError && error.status === 409) {
            setDraft(null)
            setNotice("Die Manager-DNA wurde inzwischen an anderer Stelle geändert. Die aktuelle Fassung ist geladen, bitte die Änderung prüfen.")
          }
        },
      },
    )
  }

  const onPreview = () => {
    if (!draft) return
    const key = JSON.stringify(draft)
    mapping.mutate(draft, { onSuccess: (result) => setPreview(scoped(scope, { dna: key, result })) })
  }

  const onApply = () => {
    if (!preview || !preview.result.config) return
    const riskier = preview.result.changes.filter((c) => c.riskier).length
    const text = `${preview.result.changes.length} Strategie-Einstellung(en) als neue Version übernehmen?${riskier ? ` ${riskier} davon sind riskanter als bisher.` : ""} Sie wirken ab der nächsten Trader-Runde.`
    if (!window.confirm(text)) return
    activate.mutate(
      { config: preview.result.config, expected_version: preview.result.base_version, note: "Aus der Manager-DNA" },
      {
        onSuccess: () => {
          setPreview(null)
          setNotice("Als neue Strategie-Version übernommen.")
        },
      },
    )
  }

  const error = save.error && !(save.error instanceof ApiError && save.error.status === 409) ? save.error : (mapping.error ?? activate.error)

  return (
    <Card>
      <CardHeader
        title="Manager-DNA"
        description="Deine Ziele und Vorlieben in dieser Liga. Sie machen Empfehlungen persönlicher und ändern den Handel erst, wenn du den Vorschlag selbst übernimmst."
      />
      <div className="space-y-4 p-4 sm:p-5">
        <QueryState query={schema}>
          {(definition) =>
            !draft ? (
              <QueryState query={view}>{() => null}</QueryState>
            ) : (
              <>
                <p className="text-xs text-muted">
                  {view.data?.stored ? `Version ${view.data.version} · ${view.data.label}` : "Noch nicht gespeichert: es gelten neutrale Werte."}
                  {dirty && <span className="ml-2 font-medium text-amber-800 dark:text-amber-200">Ungespeicherte Änderungen</span>}
                </p>

                <fieldset>
                  <legend className="text-sm font-medium">Profil</legend>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {definition.presets.map((preset) => {
                      const selected = definition.traits.every((t) => draft[t.key] === preset.dna[t.key]) && draft.goal === preset.dna.goal
                      return (
                        <Button key={preset.key} size="sm" variant={selected ? "primary" : "secondary"} aria-pressed={selected} onClick={() => change(preset.dna)}>
                          {preset.label}
                        </Button>
                      )
                    })}
                  </div>
                </fieldset>

                <label className="block text-sm">
                  <span className="font-medium">Saisonziel</span>
                  <select
                    value={draft.goal}
                    onChange={(event) => change({ ...draft, goal: event.target.value })}
                    className="mt-1 block min-h-11 w-full rounded-lg border border-line bg-surface px-2 sm:w-72"
                  >
                    {definition.goals.map((goal) => (
                      <option key={goal.key} value={goal.key}>
                        {goal.label}
                      </option>
                    ))}
                  </select>
                </label>

                <div>
                  <Button size="sm" variant="ghost" aria-expanded={advanced} onClick={() => setAdvanced(!advanced)}>
                    {advanced ? "Einstellungen ausblenden" : "Einstellungen im Detail"}
                  </Button>
                  {advanced && (
                    <ul className="mt-2 space-y-4">
                      {definition.traits.map((trait) => (
                        <li key={trait.key}>
                          <label className="block text-sm">
                            <span className="flex items-baseline justify-between gap-3">
                              <span className="font-medium">{trait.label}</span>
                              <span className="tabular-nums text-muted">{draft[trait.key]}</span>
                            </span>
                            <input
                              type="range"
                              min={trait.min}
                              max={trait.max}
                              step={5}
                              value={draft[trait.key]}
                              onChange={(event) => change({ ...draft, [trait.key]: Number(event.target.value) })}
                              className="mt-1 h-11 w-full accent-[var(--accent)]"
                            />
                            <span className="flex justify-between text-xs text-muted">
                              <span>{trait.low}</span>
                              <span>{trait.high}</span>
                            </span>
                            <span className="mt-1 block text-xs text-muted">{trait.text}</span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {notice && <p className="text-sm text-muted" role="status">{notice}</p>}
                {error && <p className="text-sm text-down">{error.message}</p>}

                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="primary" disabled={!dirty && view.data?.stored} loading={save.isPending} onClick={onSave}>
                    Speichern
                  </Button>
                  {dirty && (
                    <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>
                      Verwerfen
                    </Button>
                  )}
                  <Button size="sm" loading={mapping.isPending} onClick={onPreview}>
                    Auswirkung auf die Strategie
                  </Button>
                </div>

                {previewCurrent && preview && <MappingPreview result={preview.result} applying={activate.isPending} onApply={onApply} />}
              </>
            )
          }
        </QueryState>
      </div>
    </Card>
  )
}

function MappingPreview({ result, applying, onApply }: { result: DnaMapping; applying: boolean; onApply: () => void }) {
  return (
    <div className="rounded-xl border border-line p-3 text-sm">
      <p className="font-medium">Vorschlag für deine Strategie (Version {result.base_version} als Basis)</p>
      {result.conflicts.length > 0 && (
        <ul className="mt-2 space-y-1">
          {result.conflicts.map((conflict) => (
            <li key={conflict.code} className="text-amber-800 dark:text-amber-200">
              {conflict.text}
            </li>
          ))}
        </ul>
      )}
      {result.changes.length === 0 ? (
        <p className="mt-2 text-muted">Deine Strategie passt bereits zu dieser DNA.</p>
      ) : (
        <ul className="mt-2 divide-y divide-line">
          {result.changes.map((change) => (
            <li key={change.path} className="flex items-baseline justify-between gap-3 py-1.5">
              <span className="min-w-0">
                {change.text}
                {change.overrides_manual && <span className="ml-1 text-xs text-muted">(von dir gesetzt)</span>}
              </span>
              <span className={cn("shrink-0 tabular-nums", change.riskier && "text-down")}>
                {String(change.before)} → {String(change.after)} {change.unit}
                {change.riskier && <span className="ml-1 text-xs">riskanter</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-xs text-muted">Kredit, Tageslimits und Sperren bleiben unverändert.</p>
      {!result.valid && <p className="mt-2 text-down">Der Vorschlag ist ungültig und kann nicht übernommen werden.</p>}
      {result.valid && result.changes.length > 0 && (
        <Button className="mt-3" size="sm" variant="primary" loading={applying} onClick={onApply}>
          Als neue Strategie-Version übernehmen
        </Button>
      )}
    </div>
  )
}
