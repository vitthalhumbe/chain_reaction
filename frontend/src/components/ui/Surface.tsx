import type { HTMLAttributes, ReactNode } from 'react'
import { cn } from '@/utils/cn'

export function Surface({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        'rounded-lg border border-[#E1E6EB] bg-white shadow-[0_1px_2px_rgba(23,43,58,0.03)]',
        className,
      )}
      {...props}
    />
  )
}

export function SectionHeader({
  title,
  description,
  actions,
  className,
}: {
  title: string
  description?: string
  actions?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex flex-wrap items-start justify-between gap-3', className)}>
      <div className="min-w-0">
        <h2 className="text-[17px] font-semibold tracking-[-0.01em] text-[#172B3A]">{title}</h2>
        {description && <p className="mt-0.5 text-[13px] text-[#64748B]">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
    </div>
  )
}

export function PageHeader({
  title,
  description,
  badge,
  actions,
  breadcrumbs,
}: {
  title: string
  description?: string
  badge?: ReactNode
  actions?: ReactNode
  breadcrumbs?: ReactNode
}) {
  return (
    <div className="mb-6">
      {breadcrumbs && <div className="mb-2">{breadcrumbs}</div>}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-[#172B3A]">
              {title}
            </h1>
            {badge}
          </div>
          {description && <p className="mt-1 text-sm text-[#64748B]">{description}</p>}
        </div>
        {actions && <div className="flex max-w-full flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </div>
  )
}
