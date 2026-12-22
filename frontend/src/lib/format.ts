import type { Category, Confidence, Severity } from './types'

export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low', 'info']
export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: 'Crítica',
  high: 'Alta',
  medium: 'Média',
  low: 'Baixa',
  info: 'Informativa',
}
export const CATEGORY_LABEL: Record<Category, string> = {
  security: 'Segurança',
  architecture: 'Arquitetura',
  complexity: 'Complexidade',
  duplication: 'Duplicação',
  bad_practice: 'Má prática',
  lint: 'Lint',
  size: 'Tamanho',
  unused: 'Código sem uso',
  naming: 'Nomenclatura',
  organization: 'Organização',
}
export const CONFIDENCE_LABEL: Record<Confidence, string> = { high: 'alta', medium: 'média', low: 'baixa' }

const decimal = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 })
export const number = (value: number | null | undefined) => (value == null ? '–' : decimal.format(value))
export const percent = (value: number | null | undefined) =>
  value == null ? '–' : `${decimal.format(value * 100)}%`

export function bytes(value: number) {
  const units = ['B', 'KB', 'MB', 'GB']
  const power = Math.min(units.length - 1, Math.floor(Math.log(Math.max(value, 1)) / Math.log(1024)))
  return `${decimal.format(value / 1024 ** power)} ${units[power]}`
}

const relative = new Intl.RelativeTimeFormat('pt-BR', { numeric: 'auto' })
export function ago(date: string, now = Date.now()) {
  const seconds = (new Date(date).getTime() - now) / 1000
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ['day', 86400],
    ['hour', 3600],
    ['minute', 60],
  ]
  for (const [unit, size] of steps) {
    if (Math.abs(seconds) >= size) return relative.format(Math.round(seconds / size), unit)
  }
  return 'agora há pouco'
}
export const dateTime = (date: string) =>
  new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(date))

export const location = (item: { path: string; start_line: number | null; end_line: number | null }) =>
  item.start_line == null
    ? item.path
    : `${item.path}:${item.start_line}${item.end_line && item.end_line !== item.start_line ? `-${item.end_line}` : ''}`

export const plural = (count: number, one: string, many: string) =>
  `${number(count)} ${count === 1 ? one : many}`

/** A nota só esquenta quando há problema: A e B ficam em tons frios. */
export const scoreColor = (score: number | null | undefined) =>
  score == null
    ? 'var(--faint)'
    : score >= 80
      ? 'var(--violet)'
      : score >= 65
        ? 'var(--medium)'
        : score >= 50
          ? 'var(--high)'
          : 'var(--critical)'
