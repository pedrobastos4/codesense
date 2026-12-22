import { useMemo, useState, type CSSProperties } from 'react'
import { number, plural, SEVERITY_LABEL } from '@/lib/format'
import type { FileInfo } from '@/lib/types'
import { cn } from '@/lib/utils'

export type SpectrumFile = Pick<
  FileInfo,
  'path' | 'sloc' | 'issue_count' | 'worst_severity' | 'max_complexity'
>
const MAX_BARS = 160

/** Cor quente = severidade do pior achado; cor fria = arquivo sem achado relevante. */
export function barColor(file: SpectrumFile) {
  if (file.worst_severity && ['critical', 'high', 'medium'].includes(file.worst_severity))
    return `var(--${file.worst_severity})`
  return file.issue_count > 0 ? 'var(--blue)' : 'var(--violet)'
}

/** Um arquivo por barra, na ordem do projeto: altura é tamanho, cor é o pior achado. */
export function Spectrum({
  files,
  onSelect,
  animate,
  className,
}: {
  files: SpectrumFile[]
  onSelect?: (path: string) => void
  animate?: boolean
  className?: string
}) {
  const [active, setActive] = useState<SpectrumFile | null>(null)
  const shown = useMemo(() => {
    if (files.length <= MAX_BARS) return files
    const largest = new Set([...files].sort((a, b) => b.sloc - a.sloc).slice(0, MAX_BARS))
    return files.filter((f) => largest.has(f))
  }, [files])
  const tallest = Math.sqrt(Math.max(1, ...shown.map((f) => f.sloc)))
  if (!shown.length) return null
  return (
    <figure className={className} onMouseLeave={() => setActive(null)}>
      <div className="relative flex h-36 items-center gap-px overflow-hidden sm:gap-0.5">
        <div className="pointer-events-none absolute inset-x-0 top-1/2 h-px bg-line" />
        {shown.map((file, index) => {
          const style: CSSProperties = {
            height: `${Math.max(5, (Math.sqrt(file.sloc) / tallest) * 100)}%`,
            background: barColor(file),
            opacity: active && active !== file ? 0.35 : 1,
            animation: animate
              ? `rise 0.5s cubic-bezier(.2,.8,.3,1) ${(index / shown.length) * 600}ms backwards`
              : undefined,
          }
          const label = `${file.path}: ${plural(file.sloc, 'linha', 'linhas')}, ${plural(file.issue_count, 'achado', 'achados')}`
          const common = {
            onMouseEnter: () => setActive(file),
            onFocus: () => setActive(file),
            className: 'group flex h-full min-w-0 flex-1 items-center',
          }
          const bar = <span className="block w-full max-w-3 rounded-full transition-opacity" style={style} />
          return onSelect ? (
            <button
              key={file.path}
              type="button"
              aria-label={label}
              onClick={() => onSelect(file.path)}
              {...common}
            >
              {bar}
            </button>
          ) : (
            <span key={file.path} {...common}>
              {bar}
            </span>
          )
        })}
      </div>
      <figcaption
        className={cn(
          'mt-3 flex min-h-10 flex-wrap items-center justify-between gap-x-6 gap-y-1 text-[13px] text-faint',
        )}
      >
        {active ? (
          <span className="min-w-0 truncate font-mono text-ink">
            {active.path}
            <span className="ml-3 font-sans text-soft">
              {plural(active.sloc, 'linha', 'linhas')} · complexidade máx. {number(active.max_complexity)} ·{' '}
              {active.worst_severity
                ? `${plural(active.issue_count, 'achado', 'achados')}, pior: ${SEVERITY_LABEL[active.worst_severity].toLowerCase()}`
                : 'sem achados'}
            </span>
          </span>
        ) : (
          <>
            <span>
              Cada barra é um arquivo de código; a altura indica o tamanho.
              {files.length > MAX_BARS && ` Exibindo os ${MAX_BARS} maiores de ${files.length}.`}
            </span>
            <span className="flex flex-wrap gap-x-4 gap-y-1">
              <Key color="var(--violet)">sem achados</Key>
              <Key color="var(--blue)">só baixa ou info</Key>
              <Key color="var(--medium)">média</Key>
              <Key color="var(--high)">alta</Key>
              <Key color="var(--critical)">crítica</Key>
            </span>
          </>
        )}
      </figcaption>
    </figure>
  )
}

const Key = ({ color, children }: { color: string; children: string }) => (
  <span className="inline-flex items-center gap-1.5">
    <span className="h-3 w-1 rounded-full" style={{ background: color }} />
    {children}
  </span>
)
