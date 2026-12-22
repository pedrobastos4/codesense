import { useQuery } from '@tanstack/react-query'
import { api, ApiError } from './api'
import type { AnalysisSummary, Repository } from './types'

export const isActive = (analysis: AnalysisSummary | null | undefined) =>
  analysis?.status === 'queued' || analysis?.status === 'running'

const anyActive = (repositories: Repository[] | undefined) => repositories?.some((r) => isActive(r.current))

export const useMe = () =>
  useQuery({
    queryKey: ['me'],
    queryFn: () =>
      api.me().catch((error) => {
        if (error instanceof ApiError && error.status === 401) return null
        throw error
      }),
    staleTime: 5 * 60_000,
  })
export const useMeta = () => useQuery({ queryKey: ['meta'], queryFn: api.meta, staleTime: Infinity })
export const useDashboard = () =>
  useQuery({
    queryKey: ['dashboard'],
    queryFn: api.dashboard,
    refetchInterval: (query) => (anyActive(query.state.data?.repositories) ? 2000 : false),
  })
export const useRepositories = () =>
  useQuery({
    queryKey: ['repositories'],
    queryFn: api.repositories,
    refetchInterval: (query) => (anyActive(query.state.data) ? 2500 : false),
  })
export const useRepository = (id: string) =>
  useQuery({
    queryKey: ['repository', id],
    queryFn: () => api.repository(id),
    refetchInterval: (query) => (isActive(query.state.data?.current) ? 1200 : false),
  })
// Resultados de uma análise concluída não mudam, então podem ficar em cache.
export const useAnalysis = (id: string) =>
  useQuery({ queryKey: ['analysis', id], queryFn: () => api.analysis(id), staleTime: Infinity })
export const useFiles = (id: string) =>
  useQuery({ queryKey: ['files', id], queryFn: () => api.files(id), staleTime: Infinity })
export const useSettings = () => useQuery({ queryKey: ['settings'], queryFn: api.settings })
