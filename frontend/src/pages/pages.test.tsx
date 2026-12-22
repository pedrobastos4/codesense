import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import { beforeEach, expect, it, vi } from 'vitest'
import { App } from '@/app'
import type { AnalysisSummary, Issue, Message, Repository, Review } from '@/lib/types'
import Chat from './chat'
import Issues from './issues'
import ReviewPage from './review'
import SettingsPage from './settings'

const routes = new Map<string, (init?: RequestInit) => [number, unknown]>()
const calls: { method: string; path: string; body: unknown }[] = []
const on = (method: string, path: string, body: unknown, status = 200) =>
  routes.set(`${method} ${path}`, () => [status, body])

const settings = {
  ai_provider: 'default',
  ai_model: '',
  ai_base_url: '',
  has_api_key: false,
  embedding_provider: 'local',
  embedding_model: '',
  hide_info: false,
  ai_available: false,
  active_model: null,
  installation_provider: 'none',
  usage: { reviews: 0, chat_answers: 0, input_tokens: 0, output_tokens: 0 },
}
const issue: Issue = {
  id: 7,
  tool: 'semgrep',
  rule_id: 'python-sql-injection',
  category: 'security',
  severity: 'critical',
  confidence: 'high',
  path: 'app/db.py',
  start_line: 12,
  end_line: 12,
  title: 'Consulta SQL montada com texto',
  message: 'Entrada concatenada.',
  recommendation: 'Use parâmetros.',
  evidence: 'cursor.execute(query + name)',
  cwe: 'CWE-89',
  in_test: false,
  is_new: true,
  also_detected_by: ['ruff'],
}
const page = (items: Issue[]) => ({
  items,
  total: items.length,
  page: 1,
  page_size: 50,
  facets: {
    severity: { critical: items.length },
    category: { security: items.length },
    confidence: { high: items.length },
  },
})
const repository = { id: 'r1', name: 'dono/projeto' } as Repository
const analysis = { id: 'a1' } as AnalysisSummary

beforeEach(() => {
  routes.clear()
  calls.length = 0
  on('GET', '/settings', settings)
  on('GET', '/auth/me', { error: { code: 'unauthorized', message: 'Entre.' } }, 401)
  on('GET', '/meta', { registration_enabled: true, version: '0', engine_version: '0', max_upload_bytes: 1 })
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const path = url.replace('/api/v1', '')
    const method = init?.method ?? 'GET'
    calls.push({ method, path, body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined })
    const handler = routes.get(`${method} ${path}`) ?? routes.get(`${method} ${path.split('?')[0]}`)
    if (!handler) throw new Error(`sem resposta simulada para ${method} ${path}`)
    const [status, body] = handler(init)
    return new Response(status === 204 ? null : JSON.stringify(body), { status })
  })
})

function open(element: ReactElement, at = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[at]}>{element}</MemoryRouter>
    </QueryClientProvider>,
  )
}
const inRepository = (element: ReactElement, at = '/') =>
  open(
    <Routes>
      <Route element={<Outlet context={{ repository, analysis }} />}>
        <Route path="*" element={element} />
      </Route>
    </Routes>,
    at,
  )

it('leva visitante de rota protegida para o login e volta depois de entrar', async () => {
  on('POST', '/auth/login', { id: 'u', name: 'Ana', email: 'ana@example.com', created_at: '' })
  on('GET', '/repositories', [])
  open(<App />, '/configuracoes')
  await userEvent.type(await screen.findByLabelText('E-mail'), 'ana@example.com')
  await userEvent.type(screen.getByLabelText('Senha'), 'senha-qualquer')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  expect(await screen.findByRole('heading', { name: 'Configurações' }, { timeout: 5000 })).toBeInTheDocument()
})

it('mostra o erro do servidor no login', async () => {
  on('POST', '/auth/login', { error: { code: 'unauthorized', message: 'E-mail ou senha incorretos.' } }, 401)
  open(<App />, '/entrar')
  await userEvent.type(await screen.findByLabelText('E-mail'), 'ana@example.com')
  await userEvent.type(screen.getByLabelText('Senha'), 'errada')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('E-mail ou senha incorretos.')
})

it('abre um achado com evidência e origem', async () => {
  on('GET', '/analyses/a1/issues', page([issue]))
  inRepository(<Issues />)
  await userEvent.click(await screen.findByRole('button', { name: /Consulta SQL/ }))
  expect(screen.getByText('cursor.execute(query + name)')).toBeInTheDocument()
  expect(screen.getByText('Detectado por semgrep')).toBeInTheDocument()
  expect(screen.getByText('também apontado por ruff')).toBeInTheDocument()
})

it('filtra pela URL e volta para a primeira página', async () => {
  on('GET', '/analyses/a1/issues', page([issue]))
  inRepository(<Issues />, '/?page=3')
  await userEvent.click(await screen.findByRole('checkbox', { name: /Crítica/, hidden: true }))
  await waitFor(() => expect(calls.at(-1)!.path).toBe('/analyses/a1/issues?severity=critical'))
})

it('a preferência de ocultar informativos muda a consulta', async () => {
  on('GET', '/settings', { ...settings, hide_info: true })
  on('GET', '/analyses/a1/issues', page([]))
  inRepository(<Issues />)
  await screen.findByText('Nenhum achado')
  expect(calls.at(-1)!.path).toBe(
    '/analyses/a1/issues?severity=critical&severity=high&severity=medium&severity=low',
  )
})

const review = (extra: Partial<Review>): Review => ({
  id: 'v',
  status: 'completed',
  provider: 'anthropic',
  model: 'modelo-x',
  summary: 'Comece pelo banco.',
  error: null,
  issues_sent: 3,
  discarded: 1,
  created_at: '2026-01-01T00:00:00Z',
  finished_at: null,
  recommendations: [],
  ...extra,
})

it('sem provedor de IA, a revisão explica o que falta', async () => {
  on('GET', '/analyses/a1/review', { ai_available: false, review: null })
  inRepository(<ReviewPage />)
  expect(await screen.findByRole('link', { name: 'Abrir configurações' })).toHaveAttribute(
    'href',
    '/configuracoes',
  )
})

it('separa o texto da IA da evidência das ferramentas', async () => {
  on('GET', '/analyses/a1/review', {
    ai_available: true,
    review: review({
      recommendations: [
        {
          id: 1,
          priority: 1,
          title: 'Parametrize a consulta',
          explanation: 'Veja ![x](https://mau.example/p.png)',
          consequence: '',
          recommendation: 'Troque a concatenação.',
          example: 'cursor.execute(sql, [name])',
          confidence: 'medium',
          issue,
          related_issue_ids: [],
        },
      ],
    }),
  })
  const { container } = inRepository(<ReviewPage />)
  expect(await screen.findByText(/Escrito por modelo-x/)).toHaveTextContent('1 item descartado')
  expect(screen.getByText('Evidência, detectada por semgrep')).toBeInTheDocument()
  expect(screen.getByText('Exemplo escrito pela IA, não testado')).toBeInTheDocument()
  // Imagem em resposta de IA seria um canal de vazamento.
  expect(container.querySelector('img')).toBeNull()
})

const reply = (extra: Partial<Message>): Message => ({
  id: 2,
  role: 'assistant',
  content: 'A sessão nasce no login [S1].',
  kind: 'answer',
  model: 'anthropic/modelo-x',
  created_at: '',
  citations: [
    {
      id: 'S1',
      kind: 'code',
      label: 'app/auth.py:1-2',
      content: 'def login():\n    pass',
      path: 'app/auth.py',
      start_line: 1,
      end_line: 2,
      symbol: 'login',
    },
  ],
  ...extra,
})

it('pergunta no chat e mostra as fontes', async () => {
  on('GET', '/repositories/r1/conversations', [])
  on('POST', '/repositories/r1/conversations', { id: 'c1', title: 'Como entra?' })
  on('POST', '/conversations/c1/messages', [])
  on('GET', '/conversations/c1', {
    id: 'c1',
    messages: [reply({ id: 1, role: 'user', content: 'Como entra?', citations: [] }), reply({})],
  })
  inRepository(<Chat />)
  await userEvent.type(await screen.findByLabelText('Sua pergunta'), 'Como entra?{Enter}')
  expect(await screen.findByText('A sessão nasce no login [S1].')).toBeInTheDocument()
  expect(screen.getByText('app/auth.py:1-2')).toBeInTheDocument()
})

it('assinala quando falta evidência', async () => {
  on('GET', '/repositories/r1/conversations', [])
  on('GET', '/conversations/c1', {
    id: 'c1',
    messages: [reply({ kind: 'insufficient', content: 'Não encontrei.', citations: [] })],
  })
  inRepository(<Chat />, '/?conversa=c1')
  expect(await screen.findByText('Evidência insuficiente no repositório')).toBeInTheDocument()
})

it('se a primeira pergunta falha, não deixa conversa vazia e mantém o texto', async () => {
  on('GET', '/repositories/r1/conversations', [])
  on('POST', '/repositories/r1/conversations', { id: 'c1' })
  on('POST', '/conversations/c1/messages', { error: { code: 'ai', message: 'O provedor falhou.' } }, 502)
  on('DELETE', '/conversations/c1', null, 204)
  inRepository(<Chat />)
  const input = await screen.findByLabelText('Sua pergunta')
  await userEvent.type(input, 'Oi tudo{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('O provedor falhou.')
  expect(calls.some((c) => c.method === 'DELETE')).toBe(true)
  expect(input).toHaveValue('Oi tudo')
})

it('avisa que a chave será descartada quando o destino muda e só envia chave digitada', async () => {
  on('GET', '/settings', { ...settings, ai_provider: 'anthropic', has_api_key: true })
  on('GET', '/auth/me', { id: 'u', name: 'Ana', email: 'ana@example.com', created_at: '' })
  on('PUT', '/settings', { ...settings, ai_provider: 'anthropic', has_api_key: true })
  open(<SettingsPage />)
  const form = (await screen.findByLabelText(/^Provedor/)).closest('form')!
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar' }))
  await waitFor(() => expect(calls.some((c) => c.method === 'PUT')).toBe(true))
  expect(calls.find((c) => c.method === 'PUT')!.body).not.toHaveProperty('ai_api_key')
  await userEvent.selectOptions(screen.getByLabelText(/^Provedor/), 'openai_compatible')
  expect(await screen.findByLabelText(/Endereço da API/)).toBeInTheDocument()
  expect(screen.getByText(/a chave atual será descartada/)).toBeInTheDocument()
})

it('troca a senha e limpa os campos', async () => {
  on('GET', '/settings', settings)
  on('GET', '/auth/me', { id: 'u', name: 'Ana', email: 'ana@example.com', created_at: '' })
  on('POST', '/auth/password', { id: 'u', name: 'Ana', email: 'ana@example.com', created_at: '' })
  open(<SettingsPage />)
  await userEvent.type(await screen.findByLabelText(/^Senha atual/), 'senha-antiga-1')
  await userEvent.type(screen.getByLabelText(/^Nova senha/), 'senha-nova-22')
  await userEvent.click(screen.getByRole('button', { name: 'Trocar senha' }))
  expect(await screen.findByText('Senha trocada')).toBeInTheDocument()
  expect(calls.find((c) => c.method === 'POST')!.body).toEqual({
    current_password: 'senha-antiga-1',
    new_password: 'senha-nova-22',
  })
  expect(screen.getByLabelText(/^Senha atual/)).toHaveValue('')
})
