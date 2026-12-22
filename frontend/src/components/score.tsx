import { number, scoreColor } from '@/lib/format'
import type { CategoryScore } from '@/lib/types'

const BANDS = [
  { grade: 'E', from: 0, to: 50 },
  { grade: 'D', from: 50, to: 65 },
  { grade: 'C', from: 65, to: 80 },
  { grade: 'B', from: 80, to: 90 },
  { grade: 'A', from: 90, to: 100 },
]

/** A nota sobre uma régua de 0 a 100, com as faixas de conceito visíveis. */
export function ScoreRuler({ score, grade }: { score: number | null; grade: string | null }) {
  if (score == null)
    return (
      <p className="text-sm leading-relaxed text-soft">
        Sem nota: não há código em Python, JavaScript ou TypeScript para medir.
      </p>
    )
  return (
    <div>
      <div className="flex items-end gap-3">
        <span className="text-6xl leading-none font-semibold tracking-[-0.04em]" data-testid="score">
          {Math.round(score)}
        </span>
        <span className="pb-1 text-sm text-soft">
          de 100
          <br />
          conceito <strong className="text-ink">{grade}</strong>
        </span>
      </div>
      <div
        className="relative mt-6 h-9"
        role="img"
        aria-label={`Nota ${number(score)} de 100, conceito ${grade}`}
      >
        <div className="absolute inset-x-0 top-0 h-1.5 rounded-full bg-raised" />
        <div
          className="absolute top-0 left-0 h-1.5 rounded-full"
          style={{ width: `${score}%`, background: scoreColor(score) }}
        />
        <div
          className="absolute -top-1 h-3.5 w-1 -translate-x-1/2 rounded-full bg-ink"
          style={{ left: `${score}%` }}
        />
        {BANDS.map((band) => (
          <div
            key={band.grade}
            className="absolute top-3.5 border-l border-line-strong pl-1.5"
            style={{ left: `${band.from}%`, width: `${band.to - band.from}%` }}
          >
            <span
              className={`font-mono text-xs ${band.grade === grade ? 'font-semibold text-ink' : 'text-faint'}`}
            >
              {band.grade}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function ScoreChip({ score, grade }: { score: number | null; grade: string | null }) {
  return (
    <span className="inline-flex items-baseline gap-1.5 tabular-nums">
      <span className="size-2 self-center rounded-full" style={{ background: scoreColor(score) }} />
      <span className="text-lg font-semibold">{score == null ? '–' : Math.round(score)}</span>
      {grade && <span className="font-mono text-xs text-faint">{grade}</span>}
    </span>
  )
}

export function CategoryBars({ categories }: { categories: CategoryScore[] }) {
  return (
    <ul className="space-y-4">
      {categories.map((c) => (
        <li key={c.key}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className="font-medium">{c.label}</span>
            <span className="text-[13px] text-faint tabular-nums">
              {c.score == null
                ? 'sem dados'
                : `peso ${Math.round(c.weight * 100)}% · tira ${number(c.lost_points)} pts`}
              <strong className="ml-3 inline-block w-9 text-right text-sm text-ink">{number(c.score)}</strong>
            </span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-raised">
            <div
              className="h-full rounded-full"
              style={{ width: `${c.score ?? 0}%`, background: scoreColor(c.score) }}
            />
          </div>
          <p className="mt-1.5 text-[13px] leading-snug text-faint">{c.measure}</p>
        </li>
      ))}
    </ul>
  )
}
