import type * as T from './types'

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly fields: { field: string; message: string }[] = [],
  ) {
    super(message)
  }
}

export async function request<R>(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<R> {
  const isForm = options.body instanceof FormData
  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      method: options.method ?? 'GET',
      credentials: 'same-origin',
      headers: {
        'X-CodeSense-Client': 'web',
        ...(options.body !== undefined && !isForm ? { 'Content-Type': 'application/json' } : {}),
      },
      body: isForm
        ? (options.body as FormData)
        : options.body === undefined
          ? undefined
          : JSON.stringify(options.body),
    })
  } catch {
    throw new ApiError('Sem conexão com o servidor. Verifique a rede e tente de novo.', 0, 'network')
  }
  if (response.status === 204) return undefined as R
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const error = data?.error
    throw new ApiError(
      error?.message ?? `O servidor respondeu com erro ${response.status}.`,
      response.status,
      error?.code ?? 'unknown',
      error?.fields,
    )
  }
  return data as R
}

const post = <R>(path: string, body?: unknown) => request<R>(path, { method: 'POST', body })

export const api = {
  meta: () => request<T.Meta>('/meta'),
  me: () => request<T.User>('/auth/me'),
  login: (body: { email: string; password: string }) => post<T.User>('/auth/login', body),
  register: (body: { name: string; email: string; password: string }) => post<T.User>('/auth/register', body),
  logout: () => post<void>('/auth/logout'),
  dashboard: () => request<T.Dashboard>('/dashboard'),
  repositories: () => request<T.Repository[]>('/repositories'),
  repository: (id: string) => request<T.Repository>(`/repositories/${id}`),
  addRepository: (body: { source_type: 'github'; url: string } | { source_type: 'local'; path: string }) =>
    post<T.Repository>('/repositories', body),
  uploadRepository: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return post<T.Repository>('/repositories/upload', form)
  },
  deleteRepository: (id: string) => request<void>(`/repositories/${id}`, { method: 'DELETE' }),
  startAnalysis: (id: string) => post<T.AnalysisSummary>(`/repositories/${id}/analyses`),
  analyses: (id: string) => request<T.AnalysisSummary[]>(`/repositories/${id}/analyses`),
  analysis: (id: string) => request<T.AnalysisDetail>(`/analyses/${id}`),
  issues: (id: string, query: URLSearchParams) => request<T.IssuePage>(`/analyses/${id}/issues?${query}`),
  files: (id: string) => request<T.FileInfo[]>(`/analyses/${id}/files`),
  functions: (id: string) => request<T.FunctionInfo[]>(`/analyses/${id}/functions?limit=8&hide_tests=true`),
  architecture: (id: string) => request<T.Architecture>(`/analyses/${id}/architecture`),
  review: (id: string) => request<T.ReviewState>(`/analyses/${id}/review`),
  startReview: (id: string) => post<T.Review>(`/analyses/${id}/review`),
  reportUrl: (id: string, format: 'pdf' | 'json') => `/api/v1/analyses/${id}/report?format=${format}`,
  conversations: (id: string) => request<T.Conversation[]>(`/repositories/${id}/conversations`),
  createConversation: (id: string, title: string) =>
    post<T.Conversation>(`/repositories/${id}/conversations`, { title }),
  conversation: (id: string) => request<T.Conversation & { messages: T.Message[] }>(`/conversations/${id}`),
  deleteConversation: (id: string) => request<void>(`/conversations/${id}`, { method: 'DELETE' }),
  ask: (id: string, content: string) => post<T.Message[]>(`/conversations/${id}/messages`, { content }),
  changePassword: (body: { current_password: string; new_password: string }) =>
    post<T.User>('/auth/password', body),
  settings: () => request<T.Settings>('/settings'),
  saveSettings: (body: object) => request<T.Settings>('/settings', { method: 'PUT', body }),
  testAi: () => post<{ provider: string; model: string }>('/settings/test-ai'),
}
