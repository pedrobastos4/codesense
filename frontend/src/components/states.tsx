import { AlertTriangle, RotateCw } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { Button } from './ui/button'

export const Skeleton = ({ className }: { className?: string }) => (
  <div className={cn('animate-pulse rounded-xl bg-raised', className)} />
)

export function PageSkeleton() {
  return (
    <div role="status" aria-label="Carregando" className="space-y-4">
      <Skeleton className="h-28" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
      </div>
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-2xl border border-critical/40 bg-surface p-6"
    >
      <p className="flex items-center gap-2 font-medium">
        <AlertTriangle className="size-5 text-critical" />
        Não foi possível carregar
      </p>
      <p className="text-sm text-soft">{error instanceof Error ? error.message : 'Erro inesperado.'}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RotateCw /> Tentar de novo
        </Button>
      )}
    </div>
  )
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-2xl border border-dashed border-line-strong px-6 py-10 sm:px-10">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children && <div className="max-w-xl text-sm leading-relaxed text-soft">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function Panel({
  title,
  aside,
  className,
  children,
}: {
  title?: string
  aside?: ReactNode
  className?: string
  children: ReactNode
}) {
  return (
    <section className={cn('min-w-0 rounded-2xl border bg-surface p-5', className)}>
      {title && (
        <header className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-[15px] font-semibold">{title}</h2>
          {aside && <div className="text-[13px] text-faint">{aside}</div>}
        </header>
      )}
      {children}
    </section>
  )
}
