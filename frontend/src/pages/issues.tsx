import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Search, SlidersHorizontal, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { IssueCard } from '@/components/issue-card'
import { SeverityMark } from '@/components/severity'
import { EmptyState, ErrorState, Skeleton } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/form'
import { useRepositoryContext } from '@/layouts/repository-layout'
import { api } from '@/lib/api'
import { CATEGORY_LABEL, CONFIDENCE_LABEL, plural, SEVERITIES } from '@/lib/format'
import { useSettings } from '@/lib/queries'
import type { Category, Confidence } from '@/lib/types'
import { cn } from '@/lib/utils'

export default function Issues() {
  const { analysis } = useRepositoryContext()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(params.get('search') ?? '')
  const [filtering, setFiltering] = useState(false)
  const settings = useSettings()

  const change = (edit: (next: URLSearchParams) => void) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        edit(next)
        next.delete('page')
        return next
      },
      { replace: true },
    )
  const toggle = (name: string, value: string) =>
    change((next) => (next.has(name, value) ? next.delete(name, value) : next.append(name, value)))

  useEffect(() => {
    const timer = setTimeout(() => {
      if (search !== (params.get('search') ?? ''))
        change((next) => (search ? next.set('search', search) : next.delete('search')))
    }, 300)
    return () => clearTimeout(timer)
    // A URL só muda por causa do texto digitado.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search])

  const sent = new URLSearchParams(params)
  if (settings.data?.hide_info && !params.has('severity'))
    SEVERITIES.slice(0, 4).forEach((s) => sent.append('severity', s))
  const query = useQuery({
    queryKey: ['issues', analysis.id, sent.toString()],
    queryFn: () => api.issues(analysis.id, sent),
    placeholderData: keepPreviousData,
    enabled: !settings.isPending,
  })
  const page = Number(params.get('page') ?? 1)
  const pages = query.data ? Math.ceil(query.data.total / query.data.page_size) : 1
  const pinned = (['path', 'rule'] as const).filter((name) => params.has(name))

  const option = (name: string, value: string, count: number, label: React.ReactNode) => (
    <li key={value}>
      <label
        className={cn(
          'flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm hover:bg-raised/60',
          !count && !params.has(name, value) && 'opacity-45',
        )}
      >
        <input
          type="checkbox"
          className="size-4 accent-[var(--violet-fill)]"
          checked={params.has(name, value)}
          onChange={() => toggle(name, value)}
        />
        {label}
        <span className="ml-auto font-mono text-xs text-faint">{count}</span>
      </label>
    </li>
  )
  const facets = query.data?.facets
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[230px_minmax(0,1fr)]">
      <Button
        variant="outline"
        className="lg:hidden"
        aria-expanded={filtering}
        aria-controls="filtros"
        onClick={() => setFiltering(!filtering)}
      >
        <SlidersHorizontal /> Filtros
      </Button>
      <aside
        id="filtros"
        className={cn(
          'gap-5 sm:grid-cols-3 lg:sticky lg:top-6 lg:grid lg:grid-cols-1',
          filtering ? 'grid' : 'hidden',
        )}
        aria-label="Filtros"
      >
        <fieldset>
          <legend className="mb-1.5 px-2 text-sm font-medium">Severidade</legend>
          <ul>
            {SEVERITIES.map((s) =>
              option('severity', s, facets?.severity[s] ?? 0, <SeverityMark severity={s} />),
            )}
          </ul>
        </fieldset>
        <fieldset>
          <legend className="mb-1.5 px-2 text-sm font-medium">Categoria</legend>
          <ul>
            {(Object.keys(CATEGORY_LABEL) as Category[]).map((c) =>
              option('category', c, facets?.category[c] ?? 0, CATEGORY_LABEL[c]),
            )}
          </ul>
        </fieldset>
        <div className="space-y-5">
          <fieldset>
            <legend className="mb-1.5 px-2 text-sm font-medium">Confiança</legend>
            <ul>
              {(Object.keys(CONFIDENCE_LABEL) as Confidence[]).map((c) =>
                option(
                  'confidence',
                  c,
                  facets?.confidence[c] ?? 0,
                  <span className="capitalize">{CONFIDENCE_LABEL[c]}</span>,
                ),
              )}
            </ul>
          </fieldset>
          <div>
            {(
              [
                ['hide_tests', 'Ocultar testes'],
                ['only_new', 'Só os novos'],
              ] as const
            ).map(([name, label]) => (
              <label
                key={name}
                className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm hover:bg-raised/60"
              >
                <input
                  type="checkbox"
                  className="size-4 accent-[var(--violet-fill)]"
                  checked={params.get(name) === 'true'}
                  onChange={(e) => change((n) => (e.target.checked ? n.set(name, 'true') : n.delete(name)))}
                />
                {label}
              </label>
            ))}
          </div>
        </div>
      </aside>
      <div className="min-w-0 space-y-4">
        <div className="relative">
          <Search className="pointer-events-none absolute top-3 left-3 size-4 text-faint" />
          <Input
            type="search"
            aria-label="Buscar achados"
            placeholder="Buscar por título, arquivo ou regra"
            className="bg-surface pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="flex min-h-8 flex-wrap items-center gap-2 text-sm">
          <span className="mr-2 text-soft" role="status">
            {query.data && plural(query.data.total, 'achado', 'achados')}
          </span>
          {pinned.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => change((n) => n.delete(name))}
              className="inline-flex max-w-full items-center gap-1.5 rounded-lg bg-raised px-2.5 py-1 font-mono text-[13px]"
            >
              <span className="truncate">{params.get(name)}</span>{' '}
              <X className="size-3.5 shrink-0" aria-label="Remover filtro" />
            </button>
          ))}
          {params.size > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setSearch('')
                setParams({}, { replace: true })
              }}
            >
              Limpar filtros
            </Button>
          )}
        </div>
        {query.isError ? (
          <ErrorState error={query.error} onRetry={() => query.refetch()} />
        ) : !query.data ? (
          <Skeleton className="h-96" />
        ) : query.data.total === 0 ? (
          <EmptyState title={params.size ? 'Nada corresponde aos filtros' : 'Nenhum achado'}>
            {params.size
              ? 'Remova um filtro ou mude a busca.'
              : 'As ferramentas não apontaram problemas. Confira na visão geral quais rodaram e as limitações da análise.'}
          </EmptyState>
        ) : (
          <ul
            className={cn(
              'overflow-hidden rounded-2xl border bg-surface transition-opacity',
              query.isPlaceholderData && 'opacity-60',
            )}
          >
            {query.data.items.map((issue) => (
              <IssueCard key={issue.id} issue={issue} />
            ))}
          </ul>
        )}
        {pages > 1 && (
          <nav aria-label="Paginação" className="flex items-center justify-between">
            {(
              [
                ['Anterior', page - 1],
                ['Próxima', page + 1],
              ] as const
            ).map(([label, target], i) => (
              <Button
                key={label}
                variant="outline"
                size="sm"
                className={i ? 'order-3' : ''}
                disabled={target < 1 || target > pages}
                onClick={() => {
                  setParams((c) => {
                    const n = new URLSearchParams(c)
                    n.set('page', String(target))
                    return n
                  })
                  scrollTo({ top: 0 })
                }}
              >
                {label}
              </Button>
            ))}
            <span className="order-2 text-sm text-soft tabular-nums">
              Página {page} de {pages}
            </span>
          </nav>
        )}
      </div>
    </div>
  )
}
