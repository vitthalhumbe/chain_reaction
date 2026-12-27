import { cn } from '@/utils/cn'

export interface TabItem<T extends string = string> {
  id: T
  label: string
  count?: number
}

export function Tabs<T extends string>({
  items,
  active,
  onChange,
  className,
}: {
  items: TabItem<T>[]
  active: T
  onChange: (id: T) => void
  className?: string
}) {
  return (
    <div
      role="tablist"
      className={cn(
        'flex items-center gap-1 overflow-x-auto border-b border-[#E1E6EB]',
        className,
      )}
    >
      {items.map((item) => {
        const isActive = item.id === active
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={isActive}
            onClick={() => onChange(item.id)}
            className={cn(
              'relative flex items-center gap-1.5 whitespace-nowrap px-3 py-2.5 text-[13px] font-medium transition-colors',
              isActive ? 'text-[#172B3A]' : 'text-[#64748B] hover:text-[#172B3A]',
            )}
          >
            <span>{item.label}</span>
            {item.count !== undefined && (
              <span
                className={cn(
                  'rounded-full px-1.5 py-0.5 text-[11px] leading-none tabular-nums',
                  isActive
                    ? 'bg-[#EBF6F4] text-[#168775]'
                    : 'bg-[#F1F5F9] text-[#64748B]',
                )}
              >
                {item.count}
              </span>
            )}
            {isActive && (
              <span className="absolute inset-x-0 bottom-0 h-[2px] bg-[#168775]" />
            )}
          </button>
        )
      })}
    </div>
  )
}
