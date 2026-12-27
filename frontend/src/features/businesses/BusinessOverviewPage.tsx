import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Circle,
  GitBranch,
  Database,
  Flame,
  Calendar,
  Wallet,
  Layers,
} from 'lucide-react'
import { businessService } from '@/services/business.service'
import { simulationService } from '@/services/simulation.service'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader, SectionHeader, Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { ErrorState, Skeleton } from '@/components/ui/Feedback'
import { deriveSetupChecklist, createSnapshotLookups } from '@/utils/snapshot'
import { formatInrFromPaise } from '@/utils/money'
import { formatRelativeTime } from '@/utils/format'
import { getErrorMessage } from '@/utils/errors'

export function BusinessOverviewPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()

  const twinQuery = useQuery({
    queryKey: ['twin', id],
    queryFn: ({ signal }) => businessService.getTwin(id!, signal),
    enabled: Boolean(id),
  })

  const simsQuery = useQuery({
    queryKey: ['simulations', id],
    queryFn: ({ signal }) => simulationService.list(id!, signal),
    enabled: Boolean(id),
  })

  if (twinQuery.isLoading) {
    return (
      <DashboardLayout>
        <div className="space-y-4">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-24 w-full" />
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Skeleton className="h-72 lg:col-span-2" />
            <Skeleton className="h-72" />
          </div>
        </div>
      </DashboardLayout>
    )
  }

  if (twinQuery.isError || !twinQuery.data) {
    return (
      <DashboardLayout>
        <ErrorState
          title="Could not load business"
          message={getErrorMessage(twinQuery.error, 'Business not found or inaccessible.')}
          onRetry={() => void twinQuery.refetch()}
        />
      </DashboardLayout>
    )
  }

  const snapshot = twinQuery.data
  const business = snapshot.business
  const checklist = deriveSetupChecklist(snapshot)
  const completedSteps = checklist.filter((c) => c.complete).length
  const lookups = createSnapshotLookups(snapshot)
  const recentSims = (simsQuery.data ?? []).slice(0, 5)

  return (
    <DashboardLayout>
      <PageHeader
        title={business.name}
        description="Configure your supply chain digital twin, manage operations data, and run disruption scenarios."
        badge={<Badge variant="neutral">v{business.version}</Badge>}
        breadcrumbs={
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Workspaces
          </Link>
        }
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => navigate(`/businesses/${business.id}/operations`)}>
              <Database className="h-3.5 w-3.5" />
              Operations Data
            </Button>
            <Button variant="outline" size="sm" onClick={() => navigate(`/businesses/${business.id}/twin`)}>
              <GitBranch className="h-3.5 w-3.5" />
              Open Twin Editor
            </Button>
            <Button variant="accent" size="sm" onClick={() => navigate(`/businesses/${business.id}/scenarios`)}>
              <Flame className="h-3.5 w-3.5" />
              New Scenario
            </Button>
          </>
        }
      />

      {/* Business metadata strip */}
      <Surface className="mb-6 grid grid-cols-2 gap-4 divide-y sm:grid-cols-4 sm:divide-x sm:divide-y-0 divide-[#EEF1F5] p-4">
        <div className="px-2">
          <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.04em] text-[#64748B]">
            <Calendar className="h-3.5 w-3.5" /> Horizon
          </p>
          <p className="mt-1 text-lg font-semibold tabular-nums text-[#172B3A]">
            {business.horizon_days} days
          </p>
        </div>
        <div className="px-2 sm:pl-5">
          <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.04em] text-[#64748B]">
            <Wallet className="h-3.5 w-3.5" /> Emergency Budget
          </p>
          <p className="mt-1 text-lg font-semibold tabular-nums text-[#172B3A]">
            {formatInrFromPaise(business.emergency_budget_minor)}
          </p>
        </div>
        <div className="px-2 pt-3 sm:pt-0 sm:pl-5">
          <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.04em] text-[#64748B]">
            <Layers className="h-3.5 w-3.5" /> Currency
          </p>
          <p className="mt-1 text-lg font-semibold text-[#172B3A]">{business.currency}</p>
        </div>
        <div className="px-2 pt-3 sm:pt-0 sm:pl-5">
          <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#64748B]">
            Checklist Derived
          </p>
          <p className="mt-1 text-lg font-semibold tabular-nums text-[#172B3A]">
            {completedSteps} / {checklist.length}
          </p>
        </div>
      </Surface>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left: Setup Checklist derived from actual snapshot */}
        <Surface className="lg:col-span-2 p-5">
          <SectionHeader
            title="Operational Setup Checklist"
            description="Derived live from your business snapshot entity counts."
            actions={
              <Badge variant={completedSteps === checklist.length ? 'success' : 'neutral'}>
                {completedSteps === checklist.length ? 'Ready to simulate' : `${checklist.length - completedSteps} remaining`}
              </Badge>
            }
          />
          <div className="mt-4 divide-y divide-[#EEF1F5]">
            {checklist.map((item) => {
              const targetPath =
                item.tab === 'twin'
                  ? `/businesses/${business.id}/twin`
                  : `/businesses/${business.id}/operations?tab=${item.tab}`
              return (
                <Link
                  key={item.key}
                  to={targetPath}
                  className="flex items-center justify-between gap-4 py-3 transition-colors hover:bg-[#F9FAFB] -mx-2 px-2 rounded-md"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    {item.complete ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#16794F]" />
                    ) : (
                      <Circle className="mt-0.5 h-4 w-4 shrink-0 text-[#CBD5E1]" />
                    )}
                    <div className="min-w-0">
                      <p className="text-[13.5px] font-medium text-[#172B3A]">{item.label}</p>
                      <p className="text-xs text-[#64748B]">{item.description}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2.5 shrink-0">
                    <span className="rounded-full bg-[#F1F5F9] px-2 py-0.5 text-[11px] font-medium tabular-nums text-[#475569]">
                      {item.count}
                    </span>
                    <ArrowRight className="h-3.5 w-3.5 text-[#94A3B8]" />
                  </div>
                </Link>
              )
            })}
          </div>
        </Surface>

        {/* Right column: Twin summary & Recent scenarios */}
        <div className="space-y-6">
          <Surface className="p-5">
            <SectionHeader
              title="Digital Twin Snapshot"
              description="Current topology entity counts"
            />
            <div className="mt-4 grid grid-cols-2 gap-2.5 text-[12.5px]">
              <TopologyStat label="Suppliers" value={snapshot.suppliers.length} />
              <TopologyStat label="Factories" value={snapshot.factories.length} />
              <TopologyStat label="Warehouses" value={snapshot.warehouses.length} />
              <TopologyStat label="Orders" value={snapshot.orders.length} />
              <TopologyStat label="Products" value={snapshot.products.length} />
              <TopologyStat label="Connections" value={snapshot.connections.length} />
            </div>
            <Button
              variant="outline"
              size="sm"
              className="mt-4 w-full"
              onClick={() => navigate(`/businesses/${business.id}/twin`)}
            >
              <GitBranch className="h-3.5 w-3.5" />
              Open Interactive Canvas
            </Button>
          </Surface>

          <Surface className="p-5">
            <SectionHeader
              title="Recent Scenarios"
              actions={
                <Link
                  to={`/businesses/${business.id}/scenarios`}
                  className="text-xs font-medium text-[#168775] hover:underline"
                >
                  View all
                </Link>
              }
            />
            {simsQuery.isLoading ? (
              <div className="mt-3 space-y-2">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : recentSims.length === 0 ? (
              <p className="mt-3 text-[13px] text-[#64748B]">
                No disruption scenarios created yet.
              </p>
            ) : (
              <div className="mt-3 divide-y divide-[#EEF1F5]">
                {recentSims.map((sim) => (
                  <Link
                    key={sim.id}
                    to={`/simulations/${sim.id}`}
                    className="block py-2.5 hover:bg-[#F9FAFB] -mx-2 px-2 rounded-md"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[13px] font-medium text-[#172B3A]">
                        {sim.name}
                      </span>
                      <StatusBadge status={sim.status} />
                    </div>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      {sim.disruption
                        ? `${sim.disruption.type.replaceAll('_', ' ')} · ${lookups.disruptionTargetName(sim.disruption)}`
                        : 'No disruption attached'}{' '}
                      · {formatRelativeTime(sim.updated_at)}
                    </p>
                  </Link>
                ))}
              </div>
            )}
          </Surface>
        </div>
      </div>
    </DashboardLayout>
  )
}

function TopologyStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-md border border-[#EEF1F5] bg-[#F9FAFB] px-3 py-2">
      <p className="text-[11px] text-[#64748B]">{label}</p>
      <p className="text-[16px] font-semibold tabular-nums text-[#172B3A]">{value}</p>
    </div>
  )
}
