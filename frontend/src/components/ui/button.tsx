import { cva, type VariantProps } from 'class-variance-authority'
import { Slot } from 'radix-ui'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

const styles = cva(
  'inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        primary: 'bg-violet-fill text-white hover:bg-[#7a60fb]',
        outline: 'border border-line-strong bg-surface text-ink hover:bg-raised',
        ghost: 'text-soft hover:bg-raised hover:text-ink',
        danger: 'border border-critical/50 text-critical hover:bg-critical/10',
      },
      size: {
        md: 'h-10 px-4 text-sm',
        sm: 'h-8 px-3 text-[13px]',
        lg: 'h-12 px-6 text-base',
        icon: 'size-9',
      },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
)

type Props = ComponentProps<'button'> & VariantProps<typeof styles> & { asChild?: boolean }

export function Button({ className, variant, size, asChild, ...props }: Props) {
  const Component = asChild ? Slot.Root : 'button'
  return (
    <Component
      type={asChild ? undefined : 'button'}
      className={cn(styles({ variant, size }), className)}
      {...props}
    />
  )
}
