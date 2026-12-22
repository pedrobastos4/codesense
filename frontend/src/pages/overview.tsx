import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, CircleSlash, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import { ComplexityChart, ScoreHistory } from '@/components/charts'
import { LanguageBar } from '@/components/misc'
import { CategoryBars, ScoreRuler } from '@/components/score'
import { SeverityBar } from '@/components/severity'
import { Spectrum } from '@/components/spectrum'
import { ErrorState, PageSkeleton, Panel, Skeleton } from '@/components/states'
import { useRepositoryContext } from '@/layouts/repository-layout'
import { api } from '@/lib/api'
import { bytes, dateTime, number, percent, plural } from '@/lib/format'
import { useAnalysis, useFiles } from '@/lib/queries'
import type { AnalysisDetail, DebtSource, FileInfo } from '@/lib/types'

const Metric = ({ label, value, note }: { label: string; value: ReactNode; note?: string }) => (
  <div className="flex items-baseline justify-between gap-4 border-b py-2.5 last:border-0">
    <dt className="text-sm text-soft">{label}</dt>
    <dd className="text-right text-sm font-medium tabular-nums">
      {value}
      {note && <span className="block text-xs font-normal text-faint">{note}</span>}
    </dd>
  </div>
)

function Debt({ sources, linkFor }: { sources: DebtSource[]; linkFor: (key: string) => string }) {
  const largest = Math.max(...sources.map((s) => s.share), 0.0001)
  if (!sources.length) return <p className="text-sm text-soft">Nenhuma penalidade registrada.</p>
  return (
    <ul className="space-y-1">
      {sources.slice(0, 6).map((s) => (
        <li key={s.key}>
          <Link to={linkFor(s.key)} className="-mx-2 block rounded-lg px-2 py-1.5 hover:bg-raised/60">
            <span className="flex items-baseline justify-between gap-3 text-sm">
              <span
                className={s.kind === 'file' ? 'truncate font-mono text-[13px]' : 'truncate'}
                title={s.label}
              >
                {s.label}
              </span>
              <span className="shrink-0 text-[13px] text-faint tabular-nums">
                {s.count}× · {percent(s.share)}
              </span>
            </span>
            <span className="mt-1.5 block h-1 rounded-full bg-raised">
              <span
                className="block h-full rounded-full bg-violet"
                style={{ width: `${(s.share / largest) * 100}%` }}
              />
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function Directories({ files }: { files: FileInfo[] }) {
  const groups = new Map<string, { files: number; sloc: number; issues: number }>()
  for (const file of files) {
    const parts = file.path.split('/')
    const key = parts.length === 1 ? '(raiz)' : parts.slice(0, Math.min(2, parts.length - 1)).join('/')
    const group = groups.get(key) ?? { files: 0, sloc: 0, issues: 0 }
    group.files++
    group.sloc += file.sloc
    group.issues += file.issue_count
    groups.set(key, group)
  }
  const rows = [...groups].sort((a, b) => b[1].sloc - a[1].sloc)
  return (
    <div className="max-h-72 overflow-auto" tabIndex={0}>
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-surface text-left text-[13px] text-faint">
          <tr>
            <th className="pb-2 font-normal">Diretório</th>
            <th className="pb-2 pl-3 text-right font-normal">Arquivos</th>
            <th className="pb-2 pl-3 text-right font-normal">Linhas</th>
            <th className="pb-2 pl-3 text-right font-normal">Achados</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, g]) => (
            <tr key={name} className="border-t tabular-nums">
              <td className="w-full max-w-0 truncate py-2 font-mono text-[13px]" title={name}>
                {name}
              </td>
              <td className="pl-3 text-right">{g.files}</td>
              <td className="pl-3 text-right">{number(g.sloc)}</td>
              <td className="pl-3 text-right">{g.issues}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const TOOL = {
  ok: { icon: CheckCircle2, color: 'text-good', label: 'executado' },
  skipped: { icon: CircleSlash, color: 'text-faint', label: 'não se aplica' },
  failed: { icon: TriangleAlert, color: 'text-medium', label: 'falhou' },
  unavailable: { icon: TriangleAlert, color: 'text-medium', label: 'indisponível' },
} as const

function Provenance({ data }: { data: AnalysisDetail }) {
  return (
    <Panel title="Como esta análise foi feita" className="lg:col-span-2">
      <div className="grid gap-6 md:grid-cols-[280px_1fr]">
        <ul className="space-y-2.5">
          {data.tools.map((tool) => {
            const state = TOOL[tool.status as keyof typeof TOOL] ?? TOOL.failed
            return (
              <li key={tool.name} className="flex items-start gap-2.5 text-sm">
                <state.icon className={`mt-0.5 size-4 shrink-0 ${state.color}`} />
                <span>
                  {tool.name} <span className="font-mono text-xs text-faint">{tool.version}</span>
                  <span className="block text-[13px] text-faint">
                    {state.label}
                    {tool.detail && `: ${tool.detail}`}
                  </span>
                </span>
              </li>
            )
          })}
        </ul>
        <div>
          <h3 className="text-sm font-medium">Limitações</h3>
          <ul className="mt-2 max-w-prose list-disc space-y-1.5 pl-4 text-sm leading-relaxed text-soft">
            {data.limitations.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </div>
      </div>
    </Panel>
  )
}

export default function Overview() {
  const { analysis, repository } = useRepositoryContext()
  const detail = useAnalysis(analysis.id)
  const files = useFiles(analysis.id)
  const functions = useQuery({
    queryKey: ['functions', analysis.id],
    queryFn: () => api.functions(analysis.id),
  })
  const history = useQuery({
    queryKey: ['analyses', repository.id],
    queryFn: () => api.analyses(repository.id),
  })
  const navigate = useNavigate()
  if (detail.isPending) return <PageSkeleton />
  if (detail.isError) return <ErrorState error={detail.error} onRetry={() => detail.refetch()} />
  const data = detail.data
  const m = data.metrics
  const byPath = (path: string) => `achados?path=${encodeURIComponent(path)}`
  const code = files.data?.filter((f) => f.analyzed) ?? []
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Panel className="lg:col-span-2">
        <div className="grid gap-8 lg:grid-cols-[260px_minmax(0,1fr)]">
          <div>
            <h2 className="mb-4 text-[15px] font-semibold">Quality Score</h2>
            <ScoreRuler score={data.score} grade={data.grade} />
            {data.new_issue_count != null && (
              <p className="mt-5 text-sm text-soft">
                Desde a análise anterior: {plural(data.new_issue_count, 'achado novo', 'achados novos')} e{' '}
                {plural(data.resolved_issue_count ?? 0, 'resolvido', 'resolvidos')}.
              </p>
            )}
          </div>
          <div className="min-w-0">
            <h2 className="mb-4 text-[15px] font-semibold">Espectro do código</h2>
            {files.isPending ? (
              <Skeleton className="h-44" />
            ) : code.length ? (
              <Spectrum files={code} animate onSelect={(path) => navigate(byPath(path))} />
            ) : (
              <p className="text-sm text-soft">Nenhum arquivo de código analisado em profundidade.</p>
            )}
          </div>
        </div>
      </Panel>
      <div className="min-w-0 space-y-6">
        <Panel
          title="Composição da nota"
          aside={
            <Link to="/#nota" className="hover:text-ink">
              Como é calculada
            </Link>
          }
        >
          <CategoryBars categories={data.quality?.categories ?? []} />
        </Panel>
        <Panel title="Projeto">
          <LanguageBar languages={data.languages} />
          <dl className="mt-4">
            <Metric
              label="Arquivos e diretórios"
              value={`${number(data.file_count)} em ${number(data.dir_count)}`}
              note={`${number(m.analyzed_files)} analisados em profundidade`}
            />
            <Metric
              label="Linhas de código"
              value={number(data.sloc)}
              note={`${percent(m.comment_ratio)} de comentários`}
            />
            <Metric label="Tamanho" value={bytes(data.size_bytes)} />
            <Metric
              label="Frameworks e ferramentas"
              value={data.frameworks.map((f) => f.name).join(', ') || 'nenhum identificado'}
            />
            <Metric
              label="Arquivos de configuração"
              value={<span title={data.config_files.join('\n')}>{data.config_files.length}</span>}
            />
            <Metric
              label="Dependências externas"
              value={
                <span title={data.external_dependencies.map((d) => d.name).join('\n')}>
                  {data.external_dependencies.length}
                </span>
              }
            />
          </dl>
        </Panel>
        <Panel title="Métricas">
          <dl>
            <Metric
              label="Funções"
              value={number(m.function_count)}
              note={`${number(m.avg_function_length)} linhas em média`}
            />
            <Metric
              label="Complexidade média"
              value={number(m.avg_complexity)}
              note={`máxima ${number(m.max_complexity)}`}
            />
            <Metric
              label="Código duplicado"
              value={percent(m.duplication_ratio)}
              note={plural(m.duplicated_lines, 'linha', 'linhas')}
            />
            <Metric
              label="Maintainability Index"
              value={number(m.maintainability_index)}
              note="Radon, só arquivos Python"
            />
            <Metric
              label="Dependências internas"
              value={number(m.dependency_count)}
              note={plural(m.cycle_count, 'ciclo', 'ciclos')}
            />
            <Metric label="Arquivos de teste" value={number(m.test_files)} />
          </dl>
        </Panel>
      </div>
      <div className="min-w-0 space-y-6">
        <Panel
          title="Achados por severidade"
          aside={
            <Link to="achados" className="hover:text-ink">
              Ver todos
            </Link>
          }
        >
          <SeverityBar counts={data.severity} />
        </Panel>
        <Panel title="Regras que mais pesam" aside="parte da penalidade total">
          <Debt
            sources={data.quality?.debt_by_rule ?? []}
            linkFor={(key) => `achados?rule=${encodeURIComponent(key)}`}
          />
        </Panel>
        <Panel title="Arquivos que mais pesam" aside="parte da penalidade total">
          <Debt sources={data.quality?.debt_by_file ?? []} linkFor={byPath} />
        </Panel>
      </div>
      <Panel
        title="Evolução da nota"
        aside={history.data && plural(history.data.length, 'análise', 'análises')}
      >
        {history.isPending ? (
          <Skeleton className="h-52" />
        ) : history.isError ? (
          <ErrorState error={history.error} />
        ) : (
          <>
            <ScoreHistory analyses={history.data} />
            <details className="mt-4 text-sm">
              <summary className="cursor-pointer text-soft hover:text-ink">Histórico de análises</summary>
              <ul className="mt-2 divide-y">
                {history.data.map((a) => (
                  <li key={a.id} className="flex flex-wrap justify-between gap-x-4 py-2 tabular-nums">
                    <span>
                      {dateTime(a.created_at)}{' '}
                      <span className="font-mono text-xs text-faint">{a.commit_sha?.slice(0, 7)}</span>
                    </span>
                    <span className="text-soft">
                      {a.status === 'completed'
                        ? `nota ${number(a.score)}, ${plural(a.issue_count, 'achado', 'achados')}`
                        : a.status === 'failed'
                          ? `falhou: ${a.error}`
                          : 'em andamento'}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          </>
        )}
      </Panel>
      <Panel title="Funções por complexidade" aside="complexidade ciclomática">
        {m.function_count ? (
          <ComplexityChart data={m.complexity_distribution} />
        ) : (
          <p className="text-sm text-soft">Nenhuma função encontrada.</p>
        )}
      </Panel>
      <Panel title="Estrutura">
        {files.data ? <Directories files={files.data} /> : <Skeleton className="h-48" />}
      </Panel>
      <Panel title="Funções mais complexas">
        {functions.data?.length === 0 && <p className="text-sm text-soft">Nenhuma função encontrada.</p>}
        <ul className="divide-y">
          {functions.data?.map((f) => (
            <li key={`${f.path}:${f.start_line}:${f.name}`}>
              <Link
                to={byPath(f.path)}
                className="-mx-2 flex items-center gap-4 rounded-lg px-2 py-2 hover:bg-raised/60"
              >
                <span className="w-8 text-right text-sm font-semibold tabular-nums">{f.complexity}</span>
                <span className="min-w-0">
                  <span className="block truncate font-mono text-[13px]">{f.name}</span>
                  <span className="block truncate text-[13px] text-faint">
                    {f.path}:{f.start_line} · {plural(f.length, 'linha', 'linhas')}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </Panel>
      <Provenance data={data} />
    </div>
  )
}
