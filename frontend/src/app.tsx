import { lazy, Suspense } from 'react'
import { Link, Route, Routes } from 'react-router'
import { PageSkeleton } from './components/states'
import { Button } from './components/ui/button'
import { AppShell } from './layouts/app-shell'
import { RepositoryLayout } from './layouts/repository-layout'
import { AuthPage } from './pages/auth'
import { Landing } from './pages/landing'

const Dashboard = lazy(() => import('./pages/dashboard'))
const Overview = lazy(() => import('./pages/overview'))
const Issues = lazy(() => import('./pages/issues'))
const Architecture = lazy(() => import('./pages/architecture'))
const Review = lazy(() => import('./pages/review'))
const Chat = lazy(() => import('./pages/chat'))
const Settings = lazy(() => import('./pages/settings'))

function NotFound() {
  return (
    <main className="mx-auto max-w-lg space-y-4 px-6 py-24">
      <h1 className="text-3xl font-semibold">Página não encontrada</h1>
      <p className="text-soft">O endereço pode ter mudado ou o repositório foi removido.</p>
      <Button asChild>
        <Link to="/painel">Ir para o painel</Link>
      </Button>
    </main>
  )
}

export function App() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <Routes>
        <Route index element={<Landing />} />
        <Route path="entrar" element={<AuthPage mode="login" />} />
        <Route path="cadastro" element={<AuthPage mode="register" />} />
        <Route element={<AppShell />}>
          <Route path="painel" element={<Dashboard />} />
          <Route path="configuracoes" element={<Settings />} />
          <Route path="repositorios/:repositoryId" element={<RepositoryLayout />}>
            <Route index element={<Overview />} />
            <Route path="achados" element={<Issues />} />
            <Route path="arquitetura" element={<Architecture />} />
            <Route path="revisao" element={<Review />} />
            <Route path="chat" element={<Chat />} />
          </Route>
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  )
}
