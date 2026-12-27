import { useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useParams } from 'react-router-dom'
import {
  LayoutGrid,
  Plus,
  GitBranch,
  Database,
  Flame,
  UserCheck,
  LogOut,
  Menu,
  X,
  ChevronRight,
  AlertTriangle,
  FlaskConical,
} from 'lucide-react'
import { useAuth } from '@/features/auth/AuthContext'
import { useUIStore } from '@/hooks/use-ui-store'
import { BrandMark } from '@/components/navigation/BrandMark'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { cn } from '@/utils/cn'

export function DashboardLayout({ children }: { children: ReactNode }) {
  const { account, logout } = useAuth()
  const { id: routeBusinessId } = useParams()
  const location = useLocation()
  const mobileMenuOpen = useUIStore((s) => s.mobileMenuOpen)
  const setMobileMenuOpen = useUIStore((s) => s.setMobileMenuOpen)
  const v1MockMode = useUIStore((s) => s.v1MockMode)
  const setV1MockMode = useUIStore((s) => s.setV1MockMode)
  const pushToast = useUIStore((s) => s.pushToast)
  const [loggingOut, setLoggingOut] = useState(false)

  // Detect active business ID when under /businesses/:id/*
  const isBusinessRoute = location.pathname.startsWith('/businesses/') && !location.pathname.startsWith('/businesses/new')
  const businessId = isBusinessRoute ? routeBusinessId : undefined

  const handleLogout = async () => {
    setLoggingOut(true)
    try {
      await logout()
    } finally {
      setLoggingOut(false)
    }
  }

  const toggleMockMode = () => {
    const next = !v1MockMode
    setV1MockMode(next)
    pushToast({
      variant: next ? 'warning' : 'info',
      title: next ? 'Synthetic V1 Mock Mode enabled' : 'Live API Mode enabled',
      description: next
        ? 'V1-target engine & comparison endpoints now serve labeled synthetic fixture data.'
        : 'All endpoints will call the configured backend directly.',
    })
  }

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white border-r border-[#E1E6EB]">
      {/* Brand header */}
      <div className="flex h-16 items-center justify-between border-b border-[#E1E6EB] px-4">
        <Link
          to="/" aria-label="ChainReaction home"
          className="flex items-center gap-2.5"
          onClick={() => setMobileMenuOpen(false)}
        >
          <BrandMark size={26} />
          <div className="leading-none">
            <span className="block text-[14.5px] font-semibold tracking-[-0.02em] text-[#172B3A]">
              ChainReaction
            </span>
            <span className="mt-0.5 block text-[10px] font-medium uppercase tracking-[0.06em] text-[#64748B]">
              Disruption Lab
            </span>
          </div>
        </Link>
        <button
          type="button"
          className="rounded-md p-1 text-[#64748B] hover:bg-[#F1F5F9] lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation links */}
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5" aria-label="Main navigation">
        <div className="space-y-1">
          <p className="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-[0.05em] text-[#94A3B8]">
            Workspace
          </p>
          <SidebarLink
            to="/dashboard"
            icon={<LayoutGrid className="h-4 w-4" />}
            label="Dashboard"
            end
            onClick={() => setMobileMenuOpen(false)}
          />
          <SidebarLink
            to="/businesses/new"
            icon={<Plus className="h-4 w-4" />}
            label="New Business"
            onClick={() => setMobileMenuOpen(false)}
          />
        </div>

        {businessId && (
          <div className="space-y-1">
            <p className="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-[0.05em] text-[#94A3B8]">
              Active Business
            </p>
            <SidebarLink
              to={`/businesses/${businessId}`}
              icon={<ChevronRight className="h-4 w-4" />}
              label="Overview & Setup"
              end
              onClick={() => setMobileMenuOpen(false)}
            />
            <SidebarLink
              to={`/businesses/${businessId}/twin`}
              icon={<GitBranch className="h-4 w-4" />}
              label="Digital Twin"
              onClick={() => setMobileMenuOpen(false)}
            />
            <SidebarLink
              to={`/businesses/${businessId}/operations`}
              icon={<Database className="h-4 w-4" />}
              label="Operations Data"
              onClick={() => setMobileMenuOpen(false)}
            />
            <SidebarLink
              to={`/businesses/${businessId}/scenarios`}
              icon={<Flame className="h-4 w-4" />}
              label="Scenarios"
              onClick={() => setMobileMenuOpen(false)}
            />
          </div>
        )}

        <div className="space-y-1">
          <p className="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-[0.05em] text-[#94A3B8]">
            Settings
          </p>
          <SidebarLink
            to="/account"
            icon={<UserCheck className="h-4 w-4" />}
            label="Account & Security"
            onClick={() => setMobileMenuOpen(false)}
          />
        </div>
      </nav>

      {/* V1 Mock adapter toggle */}
      <div className="border-t border-[#E1E6EB] px-3 py-3 space-y-2.5">
        <button
          type="button"
          onClick={toggleMockMode}
          className={cn(
            'flex w-full items-center justify-between rounded-md border px-2.5 py-2 text-left text-xs transition-colors',
            v1MockMode
              ? 'border-[#F6D8A8] bg-[#FEF5E7] text-[#8A3F06]'
              : 'border-[#E1E6EB] bg-[#F9FAFB] text-[#475569] hover:bg-[#F1F5F9]',
          )}
        >
          <span className="flex items-center gap-1.5 font-medium">
            <FlaskConical className="h-3.5 w-3.5 shrink-0" />
            V1 Engine Mock
          </span>
          <span className={cn('rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase', v1MockMode ? 'bg-[#B45309] text-white' : 'bg-[#E2E8F0] text-[#475569]')}>
            {v1MockMode ? 'On' : 'Off'}
          </span>
        </button>

        {/* User info & logout */}
        <div className="flex items-center justify-between gap-2 px-1">
          <div className="min-w-0">
            <p className="truncate text-[12.5px] font-medium text-[#172B3A]">
              {account?.email ?? '—'}
            </p>
            <p className="text-[11px] text-[#64748B]">
              {account?.email_verified ? 'Verified account' : 'Unverified email'}
            </p>
          </div>
          <Button
            variant="ghost"
            size="xs"
            loading={loggingOut}
            onClick={handleLogout}
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="flex min-h-screen bg-[#F6F8FA]">
      {/* Desktop persistent sidebar */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:flex lg:w-[240px] lg:flex-col">
        {sidebarContent}
      </aside>

      {/* Mobile drawer sidebar */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-[#172B3A]/30" onClick={() => setMobileMenuOpen(false)} />
          <aside className="relative z-10 w-[260px] max-w-[85vw]">{sidebarContent}</aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex flex-1 flex-col min-w-0 lg:pl-[240px]">
        {/* Topbar */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#E1E6EB] bg-white/95 px-4 backdrop-blur-sm sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation"
              className="rounded-md p-1.5 text-[#334E63] hover:bg-[#F1F5F9] lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="truncate text-[13px] font-medium text-[#64748B] hidden sm:inline">
              Simulate the crisis before it becomes reality.
            </span>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {v1MockMode && (
              <Badge variant="warning" dot>
                Synthetic V1 Mock Active
              </Badge>
            )}
            <Badge variant="neutral">Synthetic Simulation Only</Badge>
          </div>
        </header>

        {/* Verification reminder banner */}
        {account && !account.email_verified && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#F6D8A8] bg-[#FEF5E7] px-4 py-2 text-[12.5px] text-[#8A3F06] sm:px-6">
            <span className="flex items-center gap-2">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              Your email address is not yet verified. Production workspaces require verification.
            </span>
            <Link
              to="/verify-email"
              className="font-semibold underline underline-offset-2 hover:text-[#6B3105]"
            >
              Verify email
            </Link>
          </div>
        )}

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8 max-w-[1440px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  )
}

function SidebarLink({
  to,
  icon,
  label,
  end,
  onClick,
}: {
  to: string
  icon: ReactNode
  label: string
  end?: boolean
  onClick?: () => void
}) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onClick}
      className={({ isActive }) =>
        cn(
          'flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors',
          isActive
            ? 'bg-[#EBF6F4] text-[#168775]'
            : 'text-[#475569] hover:bg-[#F6F8FA] hover:text-[#172B3A]',
        )
      }
    >
      <span className="shrink-0">{icon}</span>
      <span className="truncate">{label}</span>
    </NavLink>
  )
}
