import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { AddRepository } from '@/components/add-repository'
import { LanguageBar } from '@/components/misc'
import { ScoreChip } from '@/components/score'
import { SeverityBar, SeverityMark } from '@/components/severity'
import { EmptyState, ErrorState, PageSkeleton, Panel } from '@/components/states'
import { Button } from '@/components/ui/button'
import { ago, location, number, plural } from '@/lib/format'
import { isActive, useDashboard } from '@/lib/queries'
import type { Repository } from '@/lib/types'

function RepositoryRow({ repository }: { repository: Repository }) {
  const { latest, current } = repository
  return (
    <li>
      <Link
        to={`/repositorios/${repository.id}`}
        className="grid items-center gap-x-6 gap-y-3 px-5 py-4 hover:bg-raised/50 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_72px]"
      >
        <div className="min-w-0">
          <p className="truncate font-medium">{repository.name}</p>
          <p className="mt-0.5 truncate text-[13px] text-faint">
            {isActive(current)
              ? `${current!.stage}, ${current!.progress}%`
              : current?.status === 'failed'
                ? 'A última análise falhou'
                : latest
                  ? `${plural(latest.sloc, 'linha', 'linhas')} · ${plural(latest.issue_count, 'achado', 'achados')} · ${ago(latest.created_at)}`
                  : 'Sem análise'}
          </p>
        </div>
        <div className="max-sm:hidden">
          {latest && <LanguageBar languages={latest.languages.slice(0, 3)} />}
        </div>
        <div className="sm:text-right">
          {latest && <ScoreChip score={latest.score} grade={latest.grade} />}
        </div>
      </Link>
    </li>
  )
}

export default function Dashboard() {
  const [adding, setAdding] = useState(false)
  const query = useDashboard()
  if (query.isPending) return <PageSkeleton />
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  const data = query.data
  const total = Object.values(data.severity).reduce((a, b) => a + b, 0)
  const measured = data.repositories.some((r) => r.latest)
  const add = (
    <Button onClick={() => setAdding(true)}>
      <Plus /> Adicionar repositório
    </Button>
  )
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Painel</h1>
        {data.repositories.length > 0 && add}
      </header>
      {data.repositories.length === 0 ? (
        <EmptyState title="Comece por um repositório" action={add}>
          Informe o endereço de um projeto público no GitHub ou envie um .zip. A análise mede complexidade,
          duplicação, segurança e dependências de código em Python, JavaScript e TypeScript.
        </EmptyState>
      ) : (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="min-w-0 space-y-6">
            <section className="rounded-2xl border bg-surface">
              <h2 className="border-b px-5 py-4 text-[15px] font-semibold">Repositórios</h2>
              <ul className="divide-y">
                {data.repositories.map((r) => (
                  <RepositoryRow key={r.id} repository={r} />
                ))}
              </ul>
            </section>
            {measured && (
              <Panel title="Achados mais graves" aside="Severidade crítica ou alta, fora de testes">
                {data.critical_issues.length === 0 ? (
                  <p className="text-sm text-soft">
                    Nenhum achado crítico ou alto nas análises mais recentes.
                  </p>
                ) : (
                  <ul className="-mx-2">
                    {data.critical_issues.map((issue) => (
                      <li key={issue.id}>
                        <Link
                          to={`/repositorios/${issue.repository_id}/achados?path=${encodeURIComponent(issue.path)}`}
                          className="flex items-start gap-3 rounded-lg px-2 py-2.5 hover:bg-raised/60"
                        >
                          <SeverityMark severity={issue.severity} compact />
                          <span className="min-w-0">
                            <span className="block text-sm font-medium">{issue.title}</span>
                            <span className="block truncate text-[13px] text-faint">
                              {issue.repository_name} · <span className="font-mono">{location(issue)}</span>
                            </span>
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
            )}
          </div>
          <div className="min-w-0 space-y-6">
            {measured && (
              <Panel title="Situação geral">
                <p className="flex items-baseline gap-2">
                  <span className="text-4xl font-semibold tracking-tight">{number(data.average_score)}</span>
                  <span className="text-sm text-soft">nota média</span>
                </p>
                <p className="mt-5 mb-3 text-sm text-soft">
                  {plural(total, 'achado em aberto', 'achados em aberto')}
                </p>
                <SeverityBar counts={data.severity} />
              </Panel>
            )}
            <Panel title="Atividade recente">
              <ul className="space-y-3.5">
                {data.activities.map((a) => (
                  <li key={a.id} className="text-sm leading-snug">
                    {a.repository_id ? (
                      <Link to={`/repositorios/${a.repository_id}`} className="hover:text-violet-ink">
                        {a.message}
                      </Link>
                    ) : (
                      a.message
                    )}
                    <span className="block text-[13px] text-faint">{ago(a.created_at)}</span>
                  </li>
                ))}
              </ul>
            </Panel>
          </div>
        </div>
      )}
      <AddRepository open={adding} onOpenChange={setAdding} />
    </div>
  )
}
