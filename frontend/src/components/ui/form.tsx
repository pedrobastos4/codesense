import type { ComponentProps, ReactNode } from 'react'
import { cn } from '@/lib/utils'

const control =
  'h-10 w-full rounded-lg border border-line-strong bg-bg px-3 text-sm text-ink placeholder:text-faint focus-visible:outline-offset-0 disabled:opacity-60'

export const Input = ({ className, ...props }: ComponentProps<'input'>) => (
  <input className={cn(control, className)} {...props} />
)
export const Select = ({ className, ...props }: ComponentProps<'select'>) => (
  <select className={cn(control, 'pr-8', className)} {...props} />
)

export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string
  hint?: ReactNode
  error?: string
  children: ReactNode
}) {
  return (
    <label className="block space-y-1.5">
      <span className="text-sm font-medium">{label}</span>
      {children}
      {hint && !error && <span className="block text-[13px] text-faint">{hint}</span>}
      {error && <span className="block text-[13px] text-critical">{error}</span>}
    </label>
  )
}

export const FormError = ({ children }: { children: ReactNode }) => (
  <p role="alert" className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-sm">
    {children}
  </p>
)
