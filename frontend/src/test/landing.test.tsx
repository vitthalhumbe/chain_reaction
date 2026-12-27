import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { LandingPage } from '@/features/landing/LandingPage'

const session = vi.hoisted(() => ({ account: null as object | null }))
vi.mock('@/features/auth/AuthContext', () => ({ useAuth: () => session }))

it('lets visitors compare example plans before signing up', () => {
  session.account = null
  render(<MemoryRouter><LandingPage /></MemoryRouter>)
  expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login')
  expect(screen.getByRole('link', { name: 'Get started' })).toHaveAttribute('href', '/register')
  expect(screen.getByText('200 / 700 fulfilled')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Supplier B' }))
  expect(screen.getByText('600 / 700 fulfilled')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Suppliers B + C' }))
  expect(screen.getByText('700 / 700 fulfilled')).toBeInTheDocument()
})

it('links returning users directly to the dashboard', () => {
  session.account = {}
  render(<MemoryRouter><LandingPage /></MemoryRouter>)
  expect(screen.getByRole('link', { name: 'Open dashboard' })).toHaveAttribute('href', '/dashboard')
  expect(screen.queryByRole('link', { name: 'Sign in' })).toBeNull()
})
