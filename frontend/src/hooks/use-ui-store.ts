import { create } from 'zustand'
import type { ID } from '@/types/business'
import { isV1MockEnabled, setV1MockEnabled } from '@/mocks/mock-adapter'

export interface NodePosition {
  x: number
  y: number
}

interface ToastMessage {
  id: string
  variant: 'success' | 'error' | 'info' | 'warning'
  title: string
  description?: string
}

interface UIState {
  sidebarCollapsed: boolean
  mobileMenuOpen: boolean
  v1MockMode: boolean
  toasts: ToastMessage[]
  // Frontend-local canvas coordinates (not persisted in backend)
  twinNodePositions: Record<ID, Record<ID, NodePosition>>

  toggleSidebar: () => void
  setMobileMenuOpen: (open: boolean) => void
  setV1MockMode: (enabled: boolean) => void
  pushToast: (toast: Omit<ToastMessage, 'id'>) => void
  dismissToast: (id: string) => void
  setNodePosition: (businessId: ID, nodeId: ID, pos: NodePosition) => void
  clearNodePositions: (businessId: ID) => void
}

export const useUIStore = create<UIState>((set) => ({
  sidebarCollapsed: false,
  mobileMenuOpen: false,
  v1MockMode: isV1MockEnabled(),
  toasts: [],
  twinNodePositions: {},

  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  setMobileMenuOpen: (open) => set({ mobileMenuOpen: open }),
  setV1MockMode: (enabled) => {
    setV1MockEnabled(enabled)
    set({ v1MockMode: enabled })
  },
  pushToast: (toast) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    set((s) => ({ toasts: [...s.toasts.slice(-3), { ...toast, id }] }))
    setTimeout(() => {
      set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }))
    }, 4500)
  },
  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  setNodePosition: (businessId, nodeId, pos) =>
    set((s) => ({
      twinNodePositions: {
        ...s.twinNodePositions,
        [businessId]: {
          ...(s.twinNodePositions[businessId] ?? {}),
          [nodeId]: pos,
        },
      },
    })),
  clearNodePositions: (businessId) =>
    set((s) => {
      const next = { ...s.twinNodePositions }
      delete next[businessId]
      return { twinNodePositions: next }
    }),
}))
