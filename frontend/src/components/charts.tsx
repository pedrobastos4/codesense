import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { dateTime, number, plural } from '@/lib/format'
import type { AnalysisSummary } from '@/lib/types'

const axis = { stroke: 'var(--line-strong)', tick: { fill: 'var(--faint)', fontSize: 12 }, tickLine: false }

const Tip = ({ title, value }: { title: string; value: string }) => (
  <div className="rounded-lg border border-line-strong bg-surface px-3 py-2 text-[13px] shadow-lg">
    <p className="text-faint">{title}</p>
    <p className="font-medium">{value}</p>
  </div>
)

export function ScoreHistory({ analyses }: { analyses: AnalysisSummary[] }) {
  const points = analyses
    .filter((a) => a.status === 'completed' && a.score != null)
    .reverse()
    .map((a) => ({
      id: a.id,
      label: new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit' }).format(
        new Date(a.created_at),
      ),
      when: dateTime(a.created_at),
      score: a.score!,
      issues: a.issue_count,
    }))
  if (points.length < 2)
    return <p className="text-sm text-soft">A evolução aparece a partir da segunda análise com nota.</p>
  return (
    <div
      className="h-52"
      role="img"
      aria-label={`Evolução da nota: ${points.map((p) => number(p.score)).join(', ')}`}
    >
      <ResponsiveContainer>
        <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis
            dataKey="id"
            {...axis}
            tickFormatter={(id) => points.find((p) => p.id === id)?.label ?? ''}
          />
          <YAxis domain={[0, 100]} ticks={[0, 50, 65, 80, 90, 100]} interval={0} {...axis} axisLine={false} />
          <Tooltip
            cursor={{ stroke: 'var(--line-strong)' }}
            content={({ payload }) => {
              const point = payload?.[0]?.payload as (typeof points)[number] | undefined
              return point ? (
                <Tip
                  title={point.when}
                  value={`Nota ${number(point.score)}, ${plural(point.issues, 'achado', 'achados')}`}
                />
              ) : null
            }}
          />
          <Line
            dataKey="score"
            stroke="var(--violet)"
            strokeWidth={2}
            dot={{ r: 4, fill: 'var(--violet)', stroke: 'var(--surface)', strokeWidth: 2 }}
            activeDot={{ r: 6 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ComplexityChart({ data }: { data: { range: string; count: number }[] }) {
  return (
    <div
      className="h-52"
      role="img"
      aria-label={`Funções por complexidade: ${data.map((d) => `${d.range}: ${d.count}`).join('; ')}`}
    >
      <ResponsiveContainer>
        <BarChart data={data} margin={{ top: 18, right: 4, bottom: 0, left: 4 }} barCategoryGap="22%">
          <XAxis dataKey="range" {...axis} />
          <YAxis hide />
          <Tooltip
            cursor={{ fill: 'var(--raised)' }}
            content={({ payload }) => {
              const row = payload?.[0]?.payload as { range: string; count: number } | undefined
              return row ? (
                <Tip title={`Complexidade ${row.range}`} value={plural(row.count, 'função', 'funções')} />
              ) : null
            }}
          />
          <Bar
            dataKey="count"
            fill="var(--violet)"
            radius={[4, 4, 0, 0]}
            maxBarSize={56}
            isAnimationActive={false}
            label={{ position: 'top', fill: 'var(--soft)', fontSize: 12 }}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
