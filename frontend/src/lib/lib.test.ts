import { afterEach, expect, it, vi } from 'vitest'
import { api, ApiError } from './api'
import { ago, bytes, location, number, percent, plural } from './format'

afterEach(() => vi.unstubAllGlobals())
const respond = (status: number, body?: unknown) => {
  const mock = vi.fn<typeof fetch>(
    async () => new Response(body === undefined ? null : JSON.stringify(body), { status }),
  )
  vi.stubGlobal('fetch', mock)
  return mock
}

it('formata em português e distingue ausência de zero', () => {
  expect(number(null)).toBe('–')
  expect(number(0)).toBe('0')
  expect(percent(0.0225)).toBe('2,3%')
  expect(bytes(1536)).toBe('1,5 KB')
  expect(plural(1, 'achado', 'achados')).toBe('1 achado')
  expect(ago('2026-01-01T00:00:00Z', Date.parse('2026-01-01T02:00:00Z'))).toBe('há 2 horas')
  expect(location({ path: 'a.py', start_line: 3, end_line: 9 })).toBe('a.py:3-9')
  expect(location({ path: 'a.py', start_line: null, end_line: null })).toBe('a.py')
})

it('envia o cabeçalho exigido contra CSRF', async () => {
  const mock = respond(200, {})
  await api.login({ email: 'a@example.com', password: 'x' })
  expect(mock.mock.calls[0]![1]!.headers).toMatchObject({
    'X-CodeSense-Client': 'web',
    'Content-Type': 'application/json',
  })
})

it('converte erros da API em ApiError', async () => {
  respond(409, { error: { code: 'conflict', message: 'Já existe.' } })
  await expect(api.dashboard()).rejects.toMatchObject({
    message: 'Já existe.',
    status: 409,
    code: 'conflict',
  })
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
  await expect(api.dashboard()).rejects.toBeInstanceOf(ApiError)
})

it('aceita resposta sem corpo', async () => {
  respond(204)
  await expect(api.logout()).resolves.toBeUndefined()
})
