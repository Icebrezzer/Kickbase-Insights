/**
 * UI components for the frontend, including cards, headers, buttons, badges, segmented controls, and chips.
*/

import { AlertTriangle, CircleHelp, Clock, FlaskConical, Inbox, Loader2, PauseCircle, RefreshCw, Search, X } from "@/components/icons"
import type { ButtonHTMLAttributes, ComponentProps, CSSProperties, ReactNode } from "react"
import { ApiError } from "@/api/client"
import { cn } from "@/lib/cn"
import { STATE_LABEL, type UiState } from "@/lib/uiState"

export function Card({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("rounded-2xl border border-line bg-surface shadow-xs", className)} {...props} />
}

export function CardHeader({
  title,
  description,
  action,
  className,
}: {
  title: ReactNode
  description?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-3 px-4 pt-4 sm:px-5", className)}>
      <div className="min-w-0 flex-[1_1_12rem]">
        <h2 className="text-[15px] font-semibold tracking-tight">{title}</h2>
        {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function PageHeader({ title, description, action }: { title: string; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-[28px]">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      {action}
    </div>
  )
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost"
  size?: "sm" | "md"
  loading?: boolean
}

export function Button({ variant = "secondary", size = "md", loading, className, children, disabled, ...props }: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled || loading}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-8 px-3 text-sm" : "h-10 px-4 text-sm",
        variant === "primary" && "bg-accent text-accent-fg hover:brightness-110",
        variant === "secondary" && "border border-line bg-surface hover:bg-surface-2",
        variant === "ghost" && "hover:bg-surface-2",
        className,
      )}
      {...props}
    >
      {loading && <Loader2 className="size-4 animate-spin" />}
      {children}
    </button>
  )
}

export function Badge({ className, ...props }: ComponentProps<"span">) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md bg-surface-2 px-1.5 py-0.5 text-[11px] font-semibold leading-none text-muted",
        className,
      )}
      {...props}
    />
  )
}

export type Option<T extends string> = { value: T; label: ReactNode; count?: number }

/** A row of mutually exclusive choices. Scrolls sideways on narrow screens. */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  className,
}: {
  value: T
  options: Option<T>[]
  onChange: (value: T) => void
  className?: string
}) {
  return (
    <div className={className}>
      {/* Wraps on narrow screens instead of scrolling sideways, so every option stays in view */}
      {/* W15.17: the tab pattern: arrow keys, Home and End move the choice, Tab leaves the row */}
      <div
        role="tablist"
        className="inline-flex max-w-full flex-wrap gap-1 rounded-xl border border-line bg-surface-2 p-1"
        onKeyDown={(event) => {
          const index = options.findIndex((option) => option.value === value)
          const next = { ArrowRight: index + 1, ArrowDown: index + 1, ArrowLeft: index - 1, ArrowUp: index - 1, Home: 0, End: options.length - 1 }[event.key]
          if (next === undefined) return
          event.preventDefault()
          const target = options[(next + options.length) % options.length]
          onChange(target.value)
          const buttons = event.currentTarget.querySelectorAll<HTMLButtonElement>("[role=tab]")
          buttons[(next + options.length) % options.length]?.focus()
        }}
      >
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            role="tab"
            tabIndex={value === option.value ? 0 : -1}
            aria-selected={value === option.value}
            onClick={() => onChange(option.value)}
            className={cn(
                "flex min-h-11 items-center gap-1.5 rounded-lg px-3 text-sm font-medium whitespace-nowrap transition-colors",
              value === option.value ? "bg-surface text-fg shadow-sm" : "text-muted hover:text-fg",
            )}
          >
            {option.label}
            {option.count !== undefined && (
              <span className={cn("text-xs tabular-nums", value === option.value ? "text-muted" : "opacity-70")}>
                {option.count}
              </span>
            )}
          </button>
        ))}
      </div>
    </div>
  )
}

/** Toggle chips, several can be active. An empty selection means "all". */
export function Chips<T extends string | number>({
  options,
  selected,
  onChange,
}: {
  options: { value: T; label: ReactNode }[]
  selected: T[]
  onChange: (selected: T[]) => void
}) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((option) => {
        const active = selected.includes(option.value)
        return (
          <button
            key={String(option.value)}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(active ? selected.filter((v) => v !== option.value) : [...selected, option.value])}
            className={cn(
              "h-8 rounded-full border px-3 text-sm font-medium transition-colors",
              active ? "border-accent bg-accent-soft text-fg" : "border-line bg-surface text-muted hover:text-fg",
            )}
          >
            {option.label}
          </button>
        )
      })}
    </div>
  )
}

export function SearchInput({
  value,
  onChange,
  placeholder = "Suchen …",
  className,
}: {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  className?: string
}) {
  return (
    <label className={cn("relative block", className)}>
      <span className="sr-only">{placeholder}</span>
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="h-10 w-full rounded-xl border border-line bg-surface pr-9 pl-9 text-sm placeholder:text-muted focus:border-accent focus:outline-none [&::-webkit-search-cancel-button]:hidden"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange("")}
          aria-label="Suche leeren"
          className="absolute top-1/2 right-2 grid size-6 -translate-y-1/2 place-items-center rounded-md text-muted hover:bg-surface-2"
        >
          <X className="size-4" />
        </button>
      )}
    </label>
  )
}

export function Select<T extends string>({
  value,
  onChange,
  options,
  label,
  className,
}: {
  value: T
  onChange: (value: T) => void
  options: { value: T; label: string }[]
  label: string
  className?: string
}) {
  return (
    <label className={cn("block", className)}>
      <span className="sr-only">{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value as T)}
        className="h-10 w-full rounded-xl border border-line bg-surface px-3 text-sm focus:border-accent focus:outline-none"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  )
}

export function Skeleton({ className, style }: { className?: string; style?: CSSProperties }) {
  return <div className={cn("animate-pulse rounded-lg bg-surface-2", className)} style={style} />
}

export function TableSkeleton({ rows = 8 }: { rows?: number }) {
  return (
    <div className="space-y-2 p-4">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-10" />
      ))}
    </div>
  )
}

export function EmptyState({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 grid size-11 place-items-center rounded-full bg-surface-2 text-muted">
        {icon ?? <Inbox className="size-5" />}
      </div>
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 max-w-sm text-sm text-muted">{children}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (error instanceof ApiError && error.noDataYet) {
    return (
      <EmptyState title="Noch keine Daten" icon={<RefreshCw className="size-5 animate-spin" />}>
        Der erste Abgleich mit Kickbase läuft noch. Die Seite aktualisiert sich automatisch, sobald fertig.
      </EmptyState>
    )
  }
  return (
    <EmptyState title="Daten konnten nicht geladen werden" icon={<AlertTriangle className="size-5 text-down" />}>
      <p>{error instanceof Error ? error.message : String(error)}</p>
      {onRetry && (
        <Button size="sm" className="mt-3" onClick={onRetry}>
          Erneut versuchen
        </Button>
      )}
    </EmptyState>
  )
}

const STATE_ICON = { stale: Clock, paused: PauseCircle, unknown: CircleHelp, demo: FlaskConical, error: AlertTriangle } as const

/** W15.16: a state of the shown data in words and with an icon, never by colour alone */
export function StateNote({ state, children, action, className }: {
  state: "stale" | "paused" | "unknown" | "demo" | "error"
  children: ReactNode
  action?: ReactNode
  className?: string
}) {
  const Icon = STATE_ICON[state]
  return (
    <div role={state === "error" || state === "stale" ? "status" : undefined}
      className={cn("flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border px-3 py-2 text-sm",
        state === "error" ? "border-down/40 text-down" : state === "demo" ? "border-line text-muted" : "border-amber-500/40 text-amber-800 dark:text-amber-200", className)}>
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="font-semibold">{STATE_LABEL[state as UiState]}:</span>
      <span className="min-w-0">{children}</span>
      {action}
    </div>
  )
}

/** Renders loading and error states of a query, and `children` once the data is there. W15.16: when a
 *  refresh failed, the last data stays visible but is marked as outdated, with a retry */
export function QueryState<T>({
  query,
  children,
  skeleton,
}: {
  query: { data: T | undefined; error: unknown; isPending: boolean; refetch: () => unknown }
  children: (data: T) => ReactNode
  skeleton?: ReactNode
}) {
  if (query.data !== undefined && query.error) {
    return (
      <>
        <StateNote state="stale" className="mb-3" action={<Button size="sm" onClick={() => query.refetch()}>Erneut versuchen</Button>}>
          Aktualisierung fehlgeschlagen, angezeigt wird der letzte geladene Stand.
        </StateNote>
        {children(query.data)}
      </>
    )
  }
  if (query.data !== undefined) return <>{children(query.data)}</>
  if (query.error) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  return <>{skeleton ?? <TableSkeleton />}</>
}

export function Stat({
  label,
  value,
  hint,
  className,
}: {
  label: ReactNode
  value: ReactNode
  hint?: ReactNode
  className?: string
}) {
  return (
    <div className={cn("min-w-0", className)}>
      <div className="text-xs font-medium text-muted">{label}</div>
      <div className="mt-1 break-words text-xl font-medium tabular-nums sm:text-2xl">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  )
}
