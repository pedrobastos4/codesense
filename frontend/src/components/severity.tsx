import { ChevronDown, ChevronsUp, ChevronUp, Equal, Info } from 'lucide-react'
import { SEVERITIES, SEVERITY_LABEL } from '@/lib/format'
import type { Severity } from '@/lib/types'

const ICON = { critical: ChevronsUp, high: ChevronUp, medium: Equal, low: ChevronDown, info: Info }

/** Ícone, cor e texto: a severidade nunca depende só da cor. */
export function SeverityMark({ severity, compact }: { severity: Severity; compact?: boolean }) {
  const Icon = ICON[severity]
  return (
    <span
      className="inline-flex shrink-0 items-center gap-1.5 text-[13px] font-medium"
      title={SEVERITY_LABEL[severity]}
    >
      <span
        className="grid size-5 place-items-center rounded-[5px]"
        style={{
          color: `var(--${severity})`,
          background: `color-mix(in srgb, var(--${severity}) 16%, transparent)`,
        }}
      >
        <Icon className="size-3.5" strokeWidth={2.6} />
      </span>
      {compact ? <span className="sr-only">{SEVERITY_LABEL[severity]}</span> : SEVERITY_LABEL[severity]}
    </span>
  )
}

export function SeverityBar({ counts }: { counts: Partial<Record<Severity, number>> }) {
  const present = SEVERITIES.filter((s) => counts[s])
  if (!present.length) return <p className="text-sm text-soft">Nenhum achado.</p>
  return (
    <div>
      <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full" aria-hidden>
        {present.map((s) => (
          <div
            key={s}
            title={`${SEVERITY_LABEL[s]}: ${counts[s]}`}
            style={{ flexGrow: counts[s], background: `var(--${s})` }}
            className="min-w-1"
          />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
        {present.map((s) => (
          <li key={s} className="flex items-center gap-2 text-sm">
            <SeverityMark severity={s} />
            <span className="font-mono text-soft tabular-nums">{counts[s]}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
