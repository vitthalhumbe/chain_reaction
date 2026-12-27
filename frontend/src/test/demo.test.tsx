import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { CreateDemoButton } from '@/features/businesses/CreateDemoButton'
import { businessService } from '@/services/business.service'
import { useUIStore } from '@/hooks/use-ui-store'
import { SYNTHETIC_FURNITURE_SIMULATION } from '@/mocks/fixtures/furniture'

afterEach(() => {
  vi.restoreAllMocks()
  useUIStore.getState().setV1MockMode(false)
  useUIStore.setState({ toasts: [] })
})

function showButton() {
  const client = new QueryClient()
  client.setQueryData(['businesses'], [])
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Routes>
          <Route path="/" element={<CreateDemoButton />} />
          <Route path="/simulations/new-draft" element={<p>Ready to run</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return client
}

it('opens the saved draft and disables preview data after a successful click', async () => {
  useUIStore.getState().setV1MockMode(true)
  const create = vi.spyOn(businessService, 'createFurnitureDemo').mockResolvedValue({
    ...SYNTHETIC_FURNITURE_SIMULATION, id: 'new-draft',
  })
  const client = showButton()
  fireEvent.click(screen.getByRole('button', { name: /turn mock off/i }))
  expect(await screen.findByText('Ready to run')).toBeInTheDocument()
  expect(create).toHaveBeenCalledTimes(1)
  expect(client.getQueryState(['businesses'])?.isInvalidated).toBe(true)
  expect(useUIStore.getState().v1MockMode).toBe(false)
})

it('keeps the form available and reports a failed creation without retrying', async () => {
  const create = vi.spyOn(businessService, 'createFurnitureDemo').mockRejectedValue(new Error('offline'))
  showButton()
  fireEvent.click(screen.getByRole('button', { name: 'Create furniture demo' }))
  await waitFor(() => expect(useUIStore.getState().toasts[0]?.variant).toBe('error'))
  expect(create).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('button')).toBeEnabled()
})
