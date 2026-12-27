import { memo } from 'react'
import { Handle, Position, type NodeProps, type EdgeProps, BaseEdge, EdgeLabelRenderer, getSmoothStepPath } from '@xyflow/react'
import { Truck, Factory, Warehouse, ShoppingBag, Package } from 'lucide-react'
import { cn } from '@/utils/cn'

export interface TwinNodeData extends Record<string, unknown> {
  kind: 'supplier' | 'factory' | 'warehouse' | 'customer' | 'order'
  entityId: string
  title: string
  subtitle: string
  meta: string
  statusTone?: 'ok' | 'muted' | 'warn' | 'danger'
  badge?: string
}

const kindConfig = {
  supplier: {
    label: 'Supplier',
    accent: 'border-t-[#168775]',
    iconBg: 'bg-[#EBF6F4] text-[#168775]',
    Icon: Truck,
  },
  factory: {
    label: 'Factory',
    accent: 'border-t-[#172B3A]',
    iconBg: 'bg-[#EEF2F6] text-[#172B3A]',
    Icon: Factory,
  },
  warehouse: {
    label: 'Warehouse',
    accent: 'border-t-[#3978CB]',
    iconBg: 'bg-[#EDF4FC] text-[#3978CB]',
    Icon: Warehouse,
  },
  customer: {
    label: 'Customer',
    accent: 'border-t-[#D97757]',
    iconBg: 'bg-[#FDF2EE] text-[#D97757]',
    Icon: ShoppingBag,
  },
  order: {
    label: 'Order',
    accent: 'border-t-[#D97757]',
    iconBg: 'bg-[#FDF2EE] text-[#D97757]',
    Icon: Package,
  },
} as const

export const TwinEntityNode = memo(({ data, selected }: NodeProps) => {
  const d = data as TwinNodeData
  const cfg = kindConfig[d.kind]
  const Icon = cfg.Icon

  return (
    <div
      className={cn(
        'w-[216px] rounded-lg border border-t-[3px] bg-white px-3.5 py-2.5 shadow-[0_1px_3px_rgba(23,43,58,0.06)] transition-shadow',
        cfg.accent,
        selected
          ? 'border-[#168775] ring-2 ring-[#168775]/20 shadow-[0_4px_12px_rgba(23,43,58,0.1)]'
          : 'border-[#E1E6EB] hover:border-[#CBD5E1]',
      )}
    >
      {d.kind !== 'supplier' && (
        <Handle
          type="target"
          position={Position.Left}
          className="!h-2.5 !w-2.5 !border-2 !border-white !bg-[#94A3B8]"
        />
      )}

      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className={cn('flex h-6 w-6 shrink-0 items-center justify-center rounded-md', cfg.iconBg)}>
            <Icon className="h-3.5 w-3.5" />
          </span>
          <span className="truncate text-[10px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
            {cfg.label}
          </span>
        </div>
        {d.badge && (
          <span
            className={cn(
              'rounded px-1.5 py-0.5 text-[10px] font-medium leading-none whitespace-nowrap',
              d.statusTone === 'ok' && 'bg-[#ECF7F2] text-[#16794F]',
              d.statusTone === 'danger' && 'bg-[#FDF0EF] text-[#B42318]',
              d.statusTone === 'warn' && 'bg-[#FEF5E7] text-[#B45309]',
              (!d.statusTone || d.statusTone === 'muted') && 'bg-[#F1F5F9] text-[#475569]',
            )}
          >
            {d.badge}
          </span>
        )}
      </div>

      <p className="mt-2 truncate text-[13.5px] font-semibold text-[#172B3A]">{d.title}</p>
      <p className="mt-0.5 truncate text-[12px] text-[#475569]">{d.subtitle}</p>
      <p className="mt-1.5 truncate border-t border-[#F1F5F9] pt-1.5 text-[11px] tabular-nums text-[#64748B]">
        {d.meta}
      </p>

      {d.kind !== 'customer' && d.kind !== 'order' && (
        <Handle
          type="source"
          position={Position.Right}
          className="!h-2.5 !w-2.5 !border-2 !border-white !bg-[#168775]"
        />
      )}
    </div>
  )
})
TwinEntityNode.displayName = 'TwinEntityNode'

export interface TwinEdgeData extends Record<string, unknown> {
  label: string
  inferred: boolean
  persistedId?: string
}

export const TwinFlowEdge = memo((props: EdgeProps) => {
  const { id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data, selected } = props
  const d = (data ?? { label: '', inferred: false }) as TwinEdgeData

  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    borderRadius: 12,
  })

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        style={{
          stroke: d.inferred ? '#94A3B8' : selected ? '#168775' : '#334E63',
          strokeWidth: selected ? 2.4 : d.inferred ? 1.4 : 1.8,
          strokeDasharray: d.inferred ? '5 4' : undefined,
        }}
      />
      {d.label && (
        <EdgeLabelRenderer>
          <div
            style={{
              position: 'absolute',
              transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)`,
              pointerEvents: 'all',
            }}
            className={cn(
              'rounded border px-1.5 py-0.5 text-[10px] font-medium whitespace-nowrap shadow-[0_1px_2px_rgba(0,0,0,0.04)]',
              d.inferred
                ? 'border-[#CBD5E1] bg-[#F8FAFC] text-[#64748B]'
                : selected
                  ? 'border-[#168775] bg-[#EBF6F4] text-[#168775]'
                  : 'border-[#E1E6EB] bg-white text-[#172B3A]',
            )}
          >
            {d.label}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  )
})
TwinFlowEdge.displayName = 'TwinFlowEdge'
