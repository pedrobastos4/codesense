import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  Download,
  ExternalLink,
  FileJson,
  FileText,
  MoreHorizontal,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import { Suspense, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useNavigate, useOutletContext, useParams } from 'react-router'
import { AnalysisProgress } from '@/components/misc'
import { EmptyState, ErrorState, PageSkeleton } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'
import { FormError } from '@/components/ui/form'
import { Menu, MenuItem, MenuLink } from '@/components/ui/menu'
import { api } from '@/lib/api'
import { ago, dateTime } from '@/lib/format'
import { isActive, useRepository } from '@/lib/queries'
import type { AnalysisSummary, Repository } from '@/lib/types'
import { cn } from '@/lib/utils'

export interface RepositoryContext {
  repository: Repository
  analysis: AnalysisSummary
}
export const useRepositoryContext = () => useOutletContext<RepositoryContext>()

const TABS = [
  { to: '', label: 'Visão geral' },
  { to: 'achados', label: 'Achados' },
  { to: 'arquitetura', label: 'Arquitetura' },
  { to: 'revisao', label: 'Revisão com IA' },
  { to: 'chat', label: 'Chat' },
]
const SOURCE = { github: 'GitHub', upload: 'Arquivo enviado', local: 'Pasta no servidor' }

export function RepositoryLayout() {
  const { repositoryId = '' } = useParams()
  const query = useRepository(repositoryId)
  const client = useQueryClient()
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)
  const repository = query.data
  const active = isActive(repository?.current)

  // Quando a análise termina, as listas que mostram a nota precisam ser atualizadas.
  const wasActive = useRef(active)
  useEffect(() => {
    if (wasActive.current && !active) {
      void client.invalidateQueries({ queryKey: ['repositories'] })
      void client.invalidateQueries({ queryKey: ['dashboard'] })
      void client.invalidateQueries({ queryKey: ['analyses', repositoryId] })
    }
    wasActive.current = active
  }, [active, client, repositoryId])

  const refresh = () => client.invalidateQueries({ queryKey: ['repository', repositoryId] })
  const start = useMutation({ mutationFn: () => api.startAnalysis(repositoryId), onSettled: refresh })
  const remove = useMutation({
    mutationFn: () => api.deleteRepository(repositoryId),
    onSuccess: () => {
      navigate('/painel')
      void client.invalidateQueries({ queryKey: ['repositories'] })
      void client.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })

  if (query.isPending) return <PageSkeleton />
  if (query.isError || !repository) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  const { latest, current } = repository

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start gap-x-6 gap-y-4">
        <div className="min-w-0 flex-1 basis-72">
          <h1 className="text-2xl font-semibold break-words">{repository.name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-soft">
            {repository.source_url ? (
              <a
                href={repository.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 hover:text-ink"
              >
                {SOURCE[repository.source_type]} <ExternalLink className="size-3.5" />
              </a>
            ) : (
              <span>{SOURCE[repository.source_type]}</span>
            )}
            {latest?.commit_sha && (
              <span className="font-mono text-[13px]">
                {latest.branch ? `${latest.branch}@` : ''}
                {latest.commit_sha.slice(0, 7)}
              </span>
            )}
            {latest && <span title={dateTime(latest.created_at)}>analisado {ago(latest.created_at)}</span>}
          </p>
        </div>
        <div className="flex gap-2">
          {latest && (
            <Menu
              trigger={
                <Button variant="outline">
                  <Download /> Relatório
                </Button>
              }
            >
              <MenuLink href={api.reportUrl(latest.id, 'pdf')}>
                <FileText /> Baixar PDF
              </MenuLink>
              <MenuLink href={api.reportUrl(latest.id, 'json')}>
                <FileJson /> Baixar JSON
              </MenuLink>
            </Menu>
          )}
          <Button variant="outline" onClick={() => start.mutate()} disabled={active || start.isPending}>
            <RefreshCw className={cn(active && 'animate-spin')} />{' '}
            {active ? 'Analisando' : 'Analisar de novo'}
          </Button>
          <Menu
            trigger={
              <Button variant="ghost" size="icon" className="size-10" aria-label="Mais ações">
                <MoreHorizontal />
              </Button>
            }
          >
            <MenuItem danger onSelect={() => setConfirming(true)}>
              <Trash2 /> Excluir repositório
            </MenuItem>
          </Menu>
        </div>
      </header>

      {start.isError && <FormError>{start.error.message}</FormError>}
      {current && active && <AnalysisProgress analysis={current} />}
      {current?.status === 'failed' && (
        <p
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-critical/40 bg-surface px-4 py-3 text-sm"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-critical" />
          <span>
            A última análise falhou: {current.error}
            {latest && <span className="text-soft"> Os resultados abaixo são da análise anterior.</span>}
          </span>
        </p>
      )}

      {latest ? (
        <>
          <nav
            aria-label="Seções do repositório"
            className="-mx-4 overflow-x-auto overflow-y-hidden [scrollbar-width:none] border-b px-4 sm:mx-0 sm:px-0"
          >
            <ul className="flex gap-6">
              {TABS.map((t) => (
                <li key={t.to}>
                  <NavLink
                    to={t.to}
                    end={t.to === ''}
                    className={({ isActive }) =>
                      cn(
                        '-mb-px inline-block border-b-2 py-2.5 text-sm whitespace-nowrap',
                        isActive
                          ? 'border-violet font-medium text-ink'
                          : 'border-transparent text-soft hover:text-ink',
                      )
                    }
                  >
                    {t.label}
                    {t.to === 'achados' && (
                      <span className="ml-2 font-mono text-xs text-faint">{latest.issue_count}</span>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
          <Suspense fallback={<PageSkeleton />}>
            <Outlet context={{ repository, analysis: latest } satisfies RepositoryContext} />
          </Suspense>
        </>
      ) : (
        !active && (
          <EmptyState
            title="Ainda não há resultados"
            action={
              <Button onClick={() => start.mutate()} disabled={start.isPending}>
                Analisar agora
              </Button>
            }
          >
            Rode uma análise para ver nota, achados e arquitetura deste repositório.
          </EmptyState>
        )
      )}

      <Dialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Excluir ${repository.name}?`}
        description="As análises, revisões e conversas deste repositório serão apagadas. Não é possível desfazer."
      >
        {remove.isError && <FormError>{remove.error.message}</FormError>}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirming(false)}>
            Cancelar
          </Button>
          <Button variant="danger" onClick={() => remove.mutate()} disabled={remove.isPending}>
            Excluir repositório
          </Button>
        </div>
      </Dialog>
    </div>
  )
}
