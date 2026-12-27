import { StrictMode, type ReactNode } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { DigitalTwinPage } from '@/features/digital-twin/DigitalTwinPage'
import { SYNTHETIC_FURNITURE_SIMULATION } from '@/mocks/fixtures/furniture'

vi.mock('@/layouts/DashboardLayout', () => ({
  DashboardLayout: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

afterEach(() => vi.unstubAllGlobals())

it('opens the twin without saved positions and stays mounted after auto layout', () => {
  vi.stubGlobal('ResizeObserver', class {
    observe() {}
    unobserve() {}
    disconnect() {}
  })
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } })
  const snapshot = SYNTHETIC_FURNITURE_SIMULATION.business_snapshot
  client.setQueryData(['twin', snapshot.business.id], snapshot)
  render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[`/businesses/${snapshot.business.id}/twin`]}>
          <Routes>
            <Route path="/businesses/:id/twin" element={<DigitalTwinPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </StrictMode>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Auto Layout' }))
  expect(screen.getByRole('heading', { name: 'Digital Twin Editor' })).toBeInTheDocument()
})
