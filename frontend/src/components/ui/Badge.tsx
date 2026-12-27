import type { HTMLAttributes, ReactNode } from 'react'
import { cn } from '@/utils/cn'

export type BadgeVariant = 'neutral' | 'success' | 'running' | 'warning' | 'danger' | 'teal' | 'navy'

const badgeStyles: Record<BadgeVariant, string> = {
  neutral: 'bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]',
  success: 'bg-[#ECF7F2] text-[#16794F] border-[#BEE3D2]',
  running: 'bg-[#EBF3FC] text-[#2B6CB0] border-[#BFD7F2]',
  warning: 'bg-[#FEF5E7] text-[#B45309] border-[#F6D8A8]',
  danger: 'bg-[#FDF0EF] text-[#B42318] border-[#F2C4C0]',
  teal: 'bg-[#EBF6F4] text-[#168775] border-[#B6DFD8]',
  navy: 'bg-[#172B3A] text-white border-[#172B3A]',
}

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant
  dot?: boolean
  children: ReactNode
}

export function Badge({ variant = 'neutral', dot = false, className, children, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-4 whitespace-nowrap',
        badgeStyles[variant],
        className,
      )}
      {...props}
    >
      {dot && (
        <span
          className={cn(
            'h-1.5 w-1.5 rounded-full shrink-0',
            variant === 'success' && 'bg-[#16794F]',
            variant === 'running' && 'bg-[#2B6CB0] animate-pulse',
            variant === 'warning' && 'bg-[#B45309]',
            variant === 'danger' && 'bg-[#B42318]',
            variant === 'teal' && 'bg-[#168775]',
            variant === 'neutral' && 'bg-[#64748B]',
            variant === 'navy' && 'bg-white',
          )}
        />
      )}
      {children}
    </span>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase()
  if (s === 'completed' || s === 'feasible' || s === 'improved' || s === 'active' || s === 'available') {
    return <Badge variant="success" dot>{formatStatusLabel(status)}</Badge>
  }
  if (s === 'running' || s === 'queued') {
    return <Badge variant="running" dot>{formatStatusLabel(status)}</Badge>
  }
  if (s === 'partial' || s === 'no_improvement' || s === 'warning' || s === 'inactive') {
    return <Badge variant="warning" dot>{formatStatusLabel(status)}</Badge>
  }
  if (s === 'failed' || s === 'infeasible' || s === 'unavailable' || s === 'cancelled') {
    return <Badge variant="danger" dot>{formatStatusLabel(status)}</Badge>
  }
  return <Badge variant="neutral" dot>{formatStatusLabel(status)}</Badge>
}

function formatStatusLabel(status: string): string {
  return status
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}
