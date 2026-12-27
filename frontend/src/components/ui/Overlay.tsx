import { useEffect, type ReactNode } from 'react'
import { X } from 'lucide-react'
import { cn } from '@/utils/cn'

interface DrawerProps {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  children: ReactNode
  footer?: ReactNode
  widthClass?: string
}

export function Drawer({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  widthClass = 'max-w-lg',
}: DrawerProps) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={title}>
      <div className="fixed inset-0 bg-[#172B3A]/25 transition-opacity" onClick={onClose} />
      <div
        className={cn(
          'relative z-10 flex h-full w-full flex-col border-l border-[#E1E6EB] bg-white shadow-xl',
          widthClass,
        )}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[#E1E6EB] px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-[#172B3A]">{title}</h2>
            {description && <p className="mt-0.5 text-[13px] text-[#64748B]">{description}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close panel"
            className="rounded-md p-1 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#172B3A]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && (
          <div className="flex items-center justify-end gap-2 border-t border-[#E1E6EB] bg-[#F9FAFB] px-5 py-3">
            {footer}
          </div>
        )}
      </div>
    </div>
  )
}

interface ModalProps {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  children: ReactNode
  footer?: ReactNode
  maxWidthClass?: string
  preventBackdropClose?: boolean
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  maxWidthClass = 'max-w-md',
  preventBackdropClose = false,
}: ModalProps) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !preventBackdropClose) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose, preventBackdropClose])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div
        className="fixed inset-0 bg-[#172B3A]/30"
        onClick={preventBackdropClose ? undefined : onClose}
      />
      <div
        className={cn(
          'relative z-10 w-full rounded-lg border border-[#E1E6EB] bg-white shadow-xl',
          maxWidthClass,
        )}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[#E1E6EB] px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-[#172B3A]">{title}</h2>
            {description && <p className="mt-0.5 text-[13px] text-[#64748B]">{description}</p>}
          </div>
          {!preventBackdropClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close dialog"
              className="rounded-md p-1 text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#172B3A]"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        <div className="px-5 py-4">{children}</div>
        {footer && (
          <div className="flex items-center justify-end gap-2 rounded-b-lg border-t border-[#E1E6EB] bg-[#F9FAFB] px-5 py-3">
            {footer}
          </div>
        )}
      </div>
    </div>
  )
}
