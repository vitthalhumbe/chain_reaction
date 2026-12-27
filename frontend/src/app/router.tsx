import { createBrowserRouter, Navigate, Outlet, useLocation } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { useAuth } from '@/features/auth/AuthContext'
import { LoginPage } from '@/features/auth/LoginPage'
import { RegisterPage } from '@/features/auth/RegisterPage'
import { VerifyEmailPage } from '@/features/auth/VerifyEmailPage'
import { ForgotPasswordPage } from '@/features/auth/ForgotPasswordPage'
import { AccountPage } from '@/features/auth/AccountPage'
import { LandingPage } from '@/features/landing/LandingPage'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { BusinessCreateWizard } from '@/features/businesses/BusinessCreateWizard'
import { BusinessOverviewPage } from '@/features/businesses/BusinessOverviewPage'
import { OperationsManagerPage } from '@/features/operations/OperationsManagerPage'
import { DigitalTwinPage } from '@/features/digital-twin/DigitalTwinPage'
import { ScenariosPage } from '@/features/simulations/ScenariosPage'
import { SimulationWorkspacePage } from '@/features/simulations/SimulationWorkspacePage'
import { AgentCommandCenterPage } from '@/features/agent-center/AgentCommandCenterPage'
import { ResultsComparisonPage } from '@/features/results/ResultsComparisonPage'

function ProtectedRoute() {
  const { account, isLoading } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F6F8FA]">
        <div className="flex items-center gap-2.5 text-sm text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin text-[#168775]" />
          Restoring session…
        </div>
      </div>
    )
  }

  if (!account) {
    return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />
  }

  return <Outlet />
}

export const router = createBrowserRouter([
  { path: '/', element: <LandingPage /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/verify-email', element: <VerifyEmailPage /> },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  {
    element: <ProtectedRoute />,
    children: [
      { path: '/dashboard', element: <DashboardPage /> },
      { path: '/businesses/new', element: <BusinessCreateWizard /> },
      { path: '/businesses/:id', element: <BusinessOverviewPage /> },
      { path: '/businesses/:id/twin', element: <DigitalTwinPage /> },
      { path: '/businesses/:id/operations', element: <OperationsManagerPage /> },
      { path: '/businesses/:id/scenarios', element: <ScenariosPage /> },
      { path: '/simulations/:id', element: <SimulationWorkspacePage /> },
      { path: '/simulations/:id/run/:runId', element: <AgentCommandCenterPage /> },
      { path: '/simulations/:id/results', element: <ResultsComparisonPage /> },
      { path: '/account', element: <AccountPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
])
