import { Loader2 } from 'lucide-react'
import { Link } from 'react-router'
import { percent } from '@/lib/format'
import type { AnalysisSummary, LanguageShare } from '@/lib/types'
import { cn } from '@/lib/utils'

export const Logo = ({ to = '/' }: { to?: string }) => (
  <Link to={to} className="inline-flex items-center gap-2.5 text-[17px] font-semibold tracking-tight">
    <img src="/favicon.svg" alt="" className="size-7" />
    CodeSense
  </Link>
)

/** Até cinco linguagens com cor fixa por posição; o restante vira "Outras". */
export function LanguageBar({ languages, legend = true }: { languages: LanguageShare[]; legend?: boolean }) {
  const code = languages.filter((l) => l.is_code && l.share > 0)
  if (!code.length) return <p className="text-sm text-soft">Nenhuma linguagem de programação identificada.</p>
  const main = code
    .slice(0, 5)
    .map((l, i) => ({ name: l.name, share: l.share, color: `var(--lang-${i + 1})` }))
  const rest = code.slice(5).reduce((sum, l) => sum + l.share, 0)
  if (rest > 0) main.push({ name: 'Outras', share: rest, color: 'var(--faint)' })
  return (
    <div>
      <div className="flex h-2 gap-0.5 overflow-hidden rounded-full" aria-hidden>
        {main.map((l) => (
          <div
            key={l.name}
            title={`${l.name} ${percent(l.share)}`}
            style={{ flexGrow: l.share, background: l.color }}
            className="min-w-1"
          />
        ))}
      </div>
      <ul className={cn('mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-soft', !legend && 'sr-only')}>
        {main.map((l) => (
          <li key={l.name} className="inline-flex items-center gap-1.5">
            <span className="size-2 rounded-full" style={{ background: l.color }} />
            {l.name} <span className="text-faint tabular-nums">{percent(l.share)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function CodeBlock({
  code,
  start,
  highlight,
}: {
  code: string
  start?: number | null
  highlight?: boolean
}) {
  return (
    <pre
      className="overflow-x-auto rounded-lg border bg-bg py-3 font-mono text-[12.5px] leading-[1.65]"
      tabIndex={0}
    >
      {code.split('\n').map((line, i) => (
        <div key={i} className={cn('flex min-w-max pr-4', highlight && 'bg-violet/5')}>
          {start != null && (
            <span className="w-14 shrink-0 pr-4 text-right text-faint select-none">
              {line === '…' ? '' : start + i}
            </span>
          )}
          <code className={start == null ? 'pl-4 whitespace-pre' : 'whitespace-pre'}>{line || ' '}</code>
        </div>
      ))}
    </pre>
  )
}

export function AnalysisProgress({ analysis }: { analysis: AnalysisSummary }) {
  return (
    <div className="rounded-2xl border border-violet/40 bg-surface p-5" role="status">
      <p className="flex items-center gap-2.5 text-sm font-medium">
        <Loader2 className="size-4 animate-spin text-violet-ink" />
        {analysis.stage}
        <span className="ml-auto text-faint tabular-nums">{analysis.progress}%</span>
      </p>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-raised">
        <div
          className="h-full rounded-full bg-violet transition-[width] duration-500"
          style={{ width: `${Math.max(3, analysis.progress)}%` }}
        />
      </div>
    </div>
  )
}
