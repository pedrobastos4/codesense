import { useMutation, useQueryClient } from '@tanstack/react-query'
import { LayoutGrid, LogOut, Moon, Plus, Settings, Sun } from 'lucide-react'
import { Suspense, useState } from 'react'
import { Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { AddRepository } from '@/components/add-repository'
import { Logo } from '@/components/misc'
import { ErrorState, PageSkeleton } from '@/components/states'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { scoreColor } from '@/lib/format'
import { isActive, useMe, useRepositories } from '@/lib/queries'
import { toggleTheme, useTheme } from '@/lib/theme'
import { cn } from '@/lib/utils'

const link = ({ isActive }: { isActive: boolean }) =>
  cn(
    'flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors [&_svg]:size-4',
    isActive ? 'bg-raised font-medium text-ink' : 'text-soft hover:bg-raised/60 hover:text-ink',
  )

export function AppShell() {
  const me = useMe()
  const location = useLocation()
  if (me.isPending) return <div role="status" aria-label="Carregando" className="min-h-screen" />
  if (me.isError)
    return (
      <div className="mx-auto max-w-lg p-8">
        <ErrorState error={me.error} onRetry={() => me.refetch()} />
      </div>
    )
  if (!me.data) return <Navigate to="/entrar" state={{ from: location.pathname }} replace />
  return <Shell name={me.data.name} email={me.data.email} />
}

function Shell({ name, email }: { name: string; email: string }) {
  const [adding, setAdding] = useState(false)
  const repositories = useRepositories()
  const theme = useTheme()
  const client = useQueryClient()
  const navigate = useNavigate()
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: () => {
      client.clear()
      navigate('/')
    },
  })
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
      <a
        href="#conteudo"
        className="sr-only z-50 rounded-lg bg-violet-fill px-4 py-2 text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Ir para o conteúdo
      </a>
      <aside className="flex flex-wrap items-center gap-2 border-b bg-surface p-3 lg:sticky lg:top-0 lg:h-screen lg:flex-col lg:flex-nowrap lg:items-stretch lg:gap-0 lg:border-r lg:border-b-0 lg:p-4">
        <div className="px-1 lg:mb-6">
          <Logo to="/painel" />
        </div>
        <nav aria-label="Principal" className="order-3 flex w-full gap-1 lg:order-none lg:flex-col">
          <NavLink to="/painel" className={link}>
            <LayoutGrid /> Painel
          </NavLink>
          <NavLink to="/configuracoes" className={link}>
            <Settings /> Configurações
          </NavLink>
        </nav>
        <div className="mt-7 hidden min-h-0 flex-1 flex-col lg:flex">
          <div className="mb-1 flex items-center justify-between pl-3">
            <h2 className="text-[13px] font-medium tracking-normal text-faint">Repositórios</h2>
            <Button
              variant="ghost"
              size="icon"
              className="size-7"
              aria-label="Adicionar repositório"
              onClick={() => setAdding(true)}
            >
              <Plus />
            </Button>
          </div>
          <ul className="space-y-0.5 overflow-y-auto">
            {repositories.data?.map((r) => (
              <li key={r.id}>
                <NavLink to={`/repositorios/${r.id}`} className={link}>
                  <span
                    className={cn('size-2 shrink-0 rounded-full', isActive(r.current) && 'animate-pulse')}
                    style={{
                      background: isActive(r.current) ? 'var(--violet)' : scoreColor(r.latest?.score),
                    }}
                  />
                  <span className="truncate" title={r.name}>
                    {r.name}
                  </span>
                  <span className="ml-auto text-xs text-faint tabular-nums">
                    {r.latest?.score != null && Math.round(r.latest.score)}
                  </span>
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
        <div className="ml-auto flex items-center gap-1 lg:mt-3 lg:ml-0 lg:border-t lg:pt-3">
          <div className="hidden min-w-0 flex-1 px-1 lg:block">
            <p className="truncate text-sm font-medium">{name}</p>
            <p className="truncate text-xs text-faint">{email}</p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={toggleTheme}
            aria-label={theme === 'dark' ? 'Usar tema claro' : 'Usar tema escuro'}
          >
            {theme === 'dark' ? <Sun /> : <Moon />}
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Sair"
            onClick={() => logout.mutate()}
            disabled={logout.isPending}
          >
            <LogOut />
          </Button>
        </div>
      </aside>
      <main id="conteudo" className="mx-auto w-full max-w-[1320px] px-4 py-6 sm:px-8 sm:py-8">
        <Suspense fallback={<PageSkeleton />}>
          <Outlet />
        </Suspense>
      </main>
      <AddRepository open={adding} onOpenChange={setAdding} />
    </div>
  )
}
