import type { ReactNode } from 'react'
import { AlertCircle, CheckCircle2, Info, AlertTriangle, X } from 'lucide-react'
import { cn } from '@/utils/cn'
import { useUIStore } from '@/hooks/use-ui-store'
import { Button } from './Button'
import { Modal } from './Overlay'

export function Alert({
  variant = 'info',
  title,
  children,
  action,
  className,
}: {
  variant?: 'info' | 'success' | 'warning' | 'danger'
  title?: string
  children: ReactNode
  action?: ReactNode
  className?: string
}) {
  const styles = {
    info: 'border-[#BFD7F2] bg-[#EDF4FC] text-[#1E3A5F]',
    success: 'border-[#BEE3D2] bg-[#ECF7F2] text-[#115E3C]',
    warning: 'border-[#F6D8A8] bg-[#FEF5E7] text-[#8A3F06]',
    danger: 'border-[#F2C4C0] bg-[#FDF0EF] text-[#8A1C13]',
  }[variant]

  const Icon = {
    info: Info,
    success: CheckCircle2,
    warning: AlertTriangle,
    danger: AlertCircle,
  }[variant]

  return (
    <div className={cn('flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-[13px]', styles, className)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold leading-5">{title}</p>}
        <div className={cn(title && 'mt-0.5', 'leading-5')}>{children}</div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-md bg-[#E8EDF2]', className)} />
}

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode
  title: string
  description: string
  action?: ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-lg border border-dashed border-[#CBD5E1] bg-white px-6 py-12 text-center',
        className,
      )}
    >
      {icon && (
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-[#E1E6EB] bg-[#F6F8FA] text-[#64748B]">
          {icon}
        </div>
      )}
      <h3 className="text-[15px] font-semibold text-[#172B3A]">{title}</h3>
      <p className="mt-1 max-w-md text-[13px] text-[#64748B]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({
  title = 'Unable to load data',
  message,
  onRetry,
}: {
  title?: string
  message: string
  onRetry?: () => void
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-[#F2C4C0] bg-[#FDF0EF]/60 px-6 py-10 text-center">
      <AlertCircle className="mb-2.5 h-6 w-6 text-[#B42318]" />
      <h3 className="text-[15px] font-semibold text-[#172B3A]">{title}</h3>
      <p className="mt-1 max-w-md text-[13px] text-[#64748B]">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'danger',
  loading = false,
  onConfirm,
  onClose,
}: {
  open: boolean
  title: string
  description: string
  confirmLabel?: string
  cancelLabel?: string
  variant?: 'danger' | 'primary' | 'accent'
  loading?: boolean
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      description={description}
      preventBackdropClose={loading}
      footer={
        <>
          <Button variant="outline" size="sm" onClick={onClose} disabled={loading}>
            {cancelLabel}
          </Button>
          <Button
            variant={variant}
            size="sm"
            loading={loading}
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-[13px] text-[#64748B]">
        This action will update your simulated workspace immediately.
      </div>
    </Modal>
  )
}

export function ToastContainer() {
  const toasts = useUIStore((s) => s.toasts)
  const dismiss = useUIStore((s) => s.dismissToast)

  if (toasts.length === 0) return null

  return (
    <div className="fixed bottom-4 right-4 z-[60] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0">
      {toasts.map((t) => {
        const border = {
          success: 'border-[#BEE3D2] bg-white',
          error: 'border-[#F2C4C0] bg-white',
          warning: 'border-[#F6D8A8] bg-white',
          info: 'border-[#BFD7F2] bg-white',
        }[t.variant]
        const dotColor = {
          success: 'bg-[#16794F]',
          error: 'bg-[#B42318]',
          warning: 'bg-[#B45309]',
          info: 'bg-[#3978CB]',
        }[t.variant]
        return (
          <div
            key={t.id}
            role="status"
            className={cn(
              'flex items-start gap-2.5 rounded-lg border p-3 shadow-lg',
              border,
            )}
          >
            <span className={cn('mt-1.5 h-2 w-2 shrink-0 rounded-full', dotColor)} />
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-medium text-[#172B3A]">{t.title}</p>
              {t.description && (
                <p className="mt-0.5 text-xs text-[#64748B]">{t.description}</p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismiss(t.id)}
              className="rounded p-0.5 text-[#94A3B8] hover:text-[#172B3A]"
              aria-label="Dismiss notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )
      })}
    </div>
  )
}
