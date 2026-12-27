import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Play, Cpu, BarChart3, CheckCircle2, AlertTriangle, FlaskConical } from 'lucide-react'
import { simulationService } from '@/services/simulation.service'
import { recoveryService } from '@/services/recovery.service'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader, SectionHeader, Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Alert, ErrorState, Skeleton } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { createSnapshotLookups } from '@/utils/snapshot'
import { formatInrFromPaise } from '@/utils/money'
import { formatPercent } from '@/utils/format'
import { getErrorMessage } from '@/utils/errors'
import type { SimulationResult } from '@/types/recovery'

export function SimulationWorkspacePage() {
  const { id: simulationId } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const v1MockMode = useUIStore((s) => s.v1MockMode)
  const pushToast = useUIStore((s) => s.pushToast)
  const [actionError, setActionError] = useState<string | null>(null)

  const simQuery = useQuery({
    queryKey: ['simulation', simulationId],
    queryFn: ({ signal }) => simulationService.get(simulationId!, signal),
    enabled: Boolean(simulationId),
  })

  const resultsQuery = useQuery({
    queryKey: ['simulation-results', simulationId, v1MockMode],
    queryFn: ({ signal }) => recoveryService.getSimulationResults(simulationId!, signal),
    enabled: Boolean(simulationId),
    retry: false,
  })

  const baselineMutation = useMutation({
    mutationFn: () => recoveryService.runBaseline(simulationId!),
    onSuccess: () => {
      setActionError(null)
      void qc.invalidateQueries({ queryKey: ['simulation-results', simulationId] })
      pushToast({ variant: 'success', title: 'Baseline simulation complete' })
    },
    onError: (err) => setActionError(getErrorMessage(err, 'Baseline endpoint unavailable.')),
  })

  const disruptionMutation = useMutation({
    mutationFn: () => recoveryService.runDisruption(simulationId!),
    onSuccess: () => {
      setActionError(null)
      void qc.invalidateQueries({ queryKey: ['simulation-results', simulationId] })
      pushToast({ variant: 'success', title: 'Disrupted simulation complete' })
    },
    onError: (err) => setActionError(getErrorMessage(err, 'Disruption endpoint unavailable.')),
  })

  const launchRecovery = useMutation({
    mutationFn: (mode: 'live' | 'check') => recoveryService.startRun(simulationId!, mode),
    onSuccess: (run) => {
      setActionError(null)
      sessionStorage.setItem(`run:${run.run_id}`, JSON.stringify(run))
      navigate(`/simulations/${simulationId}/run/${run.run_id}`)
    },
    onError: (err) => setActionError(getErrorMessage(err, 'Could not start recovery run.')),
  })

  if (simQuery.isLoading) {
    return (
      <DashboardLayout>
        <Skeleton className="h-9 w-72 mb-4" />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Skeleton className="h-56 w-full" />
          <Skeleton className="h-56 w-full" />
        </div>
      </DashboardLayout>
    )
  }

  if (simQuery.isError || !simQuery.data) {
    return (
      <DashboardLayout>
        <ErrorState
          title="Could not load scenario"
          message={getErrorMessage(simQuery.error)}
          onRetry={() => void simQuery.refetch()}
        />
      </DashboardLayout>
    )
  }

  const sim = simQuery.data
  const lookups = createSnapshotLookups(sim.business_snapshot)
  const baseline: SimulationResult | null = resultsQuery.data?.baseline ?? null
  const disrupted: SimulationResult | null = resultsQuery.data?.disrupted ?? null

  const canRunDisruption = Boolean(baseline && sim.disruption)
  const canLaunchLiveRecovery = Boolean(baseline && disrupted)

  return (
    <DashboardLayout>
      <PageHeader
        title={sim.name}
        description={`Frozen business snapshot v${sim.business_version} · Horizon ${sim.business_snapshot.business.horizon_days} days · Budget ${formatInrFromPaise(sim.business_snapshot.business.emergency_budget_minor)}`}
        badge={<StatusBadge status={sim.status} />}
        breadcrumbs={
          <Link
            to={`/businesses/${sim.business_id}/scenarios`}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Scenarios
          </Link>
        }
        actions={
          <Link to={`/simulations/${sim.id}/results`}>
            <Button variant="outline" size="sm">
              <BarChart3 className="h-3.5 w-3.5" />
              Results & Comparison
            </Button>
          </Link>
        }
      />

      {!v1MockMode && resultsQuery.isError && (
        <Alert variant="warning" title="V1 engine endpoints not connected yet" className="mb-5">
          The deterministic baseline/disruption endpoints returned an error ({getErrorMessage(resultsQuery.error)}).
          You can toggle <strong>V1 Engine Mock</strong> in the sidebar to preview the labeled synthetic furniture regression data without modifying live backend state.
        </Alert>
      )}

      {v1MockMode && (
        <Alert variant="warning" title="Synthetic V1 Mock Mode active" className="mb-5">
          <span className="inline-flex items-center gap-1.5">
            <FlaskConical className="h-3.5 w-3.5 shrink-0" />
            Baseline, disruption, and comparison results are served from the labeled synthetic furniture fixture. Recovery job submission and SSE streams still target the real backend.
          </span>
        </Alert>
      )}

      {actionError && <Alert variant="danger" className="mb-5">{actionError}</Alert>}

      {/* Disruption Summary */}
      <Surface className="mb-6 p-5">
        <SectionHeader
          title="Attached Disruption"
          description="Target entity resolved from this scenario's saved business snapshot."
        />
        {sim.disruption ? (
          <div className="mt-4 grid grid-cols-2 gap-4 text-[13px] sm:grid-cols-4">
            <div>
              <p className="text-xs text-[#64748B]">Type</p>
              <Badge variant="warning" className="mt-1">{sim.disruption.type.replaceAll('_', ' ')}</Badge>
            </div>
            <div>
              <p className="text-xs text-[#64748B]">Target entity</p>
              <p className="mt-1 font-semibold text-[#172B3A]">{lookups.disruptionTargetName(sim.disruption)}</p>
            </div>
            <div>
              <p className="text-xs text-[#64748B]">Active window</p>
              <p className="mt-1 font-medium tabular-nums text-[#172B3A]">
                Days {sim.disruption.start_day}–{sim.disruption.start_day + sim.disruption.duration_days - 1} ({sim.disruption.duration_days}d)
              </p>
            </div>
            <div>
              <p className="text-xs text-[#64748B]">
                {sim.disruption.type === 'demand_surge' ? 'Demand multiplier' : 'Severity'}
              </p>
              <p className="mt-1 font-medium tabular-nums text-[#172B3A]">
                {sim.disruption.type === 'demand_surge'
                  ? `${sim.disruption.multiplier}×`
                  : `${Math.round((sim.disruption.severity ?? 1) * 100)}%`}
              </p>
            </div>
          </div>
        ) : (
          <p className="mt-3 text-[13px] text-[#64748B]">No disruption configured for this scenario.</p>
        )}
      </Surface>

      {/* Workflow panels: 1. Baseline -> 2. Disruption -> 3. AI Recovery */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <ResultStageCard
          step="Step 1"
          title="Baseline Simulation"
          subtitle="Run the frozen business snapshot under normal operations without disruption."
          result={baseline}
          actionLabel={baseline ? 'Re-run Baseline' : 'Run Baseline'}
          loading={baselineMutation.isPending}
          onRun={() => baselineMutation.mutate()}
        />

        <ResultStageCard
          step="Step 2"
          title="Disrupted Scenario"
          subtitle="Apply the saved disruption with no recovery actions to measure impact."
          result={disrupted}
          disabled={!canRunDisruption}
          disabledHint={!baseline ? 'Complete Baseline first.' : 'Attach a disruption to run.'}
          actionLabel={disrupted ? 'Re-run Disruption' : 'Run Disruption'}
          loading={disruptionMutation.isPending}
          onRun={() => disruptionMutation.mutate()}
          tone="warn"
        />
      </div>

      {/* Step 3: Launch AI Recovery */}
      <Surface className="mt-6 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Badge variant="teal">Step 3</Badge>
              <h2 className="text-[16px] font-semibold text-[#172B3A]">Multi-Agent AI Recovery</h2>
            </div>
            <p className="text-[13px] text-[#64748B]">
              Deploy Orchestrator, Procurement, Production, Finance, and Logistics agents to propose and deterministically validate recovery plans.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {import.meta.env.DEV && (
              <Button
                variant="outline"
                size="sm"
                loading={launchRecovery.isPending && launchRecovery.variables === 'check'}
                onClick={() => launchRecovery.mutate('check')}
                title="Development snapshot check run — verifies SSE without AI inference"
              >
                Snapshot Check (Dev)
              </Button>
            )}
            <Button
              variant="accent"
              size="md"
              disabled={!canLaunchLiveRecovery}
              loading={launchRecovery.isPending && launchRecovery.variables === 'live'}
              onClick={() => launchRecovery.mutate('live')}
            >
              <Cpu className="h-4 w-4" />
              Launch Live AI Recovery
            </Button>
          </div>
        </div>
        {!canLaunchLiveRecovery && (
          <p className="mt-2 text-xs text-[#64748B]">
            Run both Baseline and Disrupted evaluations before launching live AI recovery.
          </p>
        )}
      </Surface>
    </DashboardLayout>
  )
}

function ResultStageCard({
  step,
  title,
  subtitle,
  result,
  actionLabel,
  loading,
  disabled,
  disabledHint,
  onRun,
  tone = 'default',
}: {
  step: string
  title: string
  subtitle: string
  result: SimulationResult | null
  actionLabel: string
  loading: boolean
  disabled?: boolean
  disabledHint?: string
  onRun: () => void
  tone?: 'default' | 'warn'
}) {
  const m = result?.metrics
  return (
    <Surface className="flex flex-col p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <Badge variant={tone === 'warn' ? 'warning' : 'neutral'}>{step}</Badge>
          <h3 className="mt-1.5 text-[16px] font-semibold text-[#172B3A]">{title}</h3>
          <p className="mt-0.5 text-[12.5px] text-[#64748B]">{subtitle}</p>
        </div>
        {result && (
          <span className="text-[#16794F]">
            {result.is_feasible ? <CheckCircle2 className="h-5 w-5" /> : <AlertTriangle className="h-5 w-5 text-[#B42318]" />}
          </span>
        )}
      </div>

      {m ? (
        <div className="mt-4 grid grid-cols-2 gap-3 rounded-md border border-[#EEF1F5] bg-[#F9FAFB] p-3.5 text-[12.5px]">
          <div>
            <p className="text-[#64748B]">Fulfillment</p>
            <p className="text-[17px] font-semibold tabular-nums text-[#172B3A]">
              {formatPercent(m.fulfillment_percentage)}
            </p>
            <p className="text-[11px] tabular-nums text-[#64748B]">
              {m.total_fulfilled} / {m.total_demand} units
            </p>
          </div>
          <div>
            <p className="text-[#64748B]">Final Backlog</p>
            <p className="text-[17px] font-semibold tabular-nums text-[#172B3A]">{m.final_backlog}</p>
            <p className="text-[11px] text-[#64748B]">unserved units</p>
          </div>
          <div>
            <p className="text-[#64748B]">Gross Revenue</p>
            <p className="font-semibold tabular-nums text-[#172B3A]">{formatInrFromPaise(m.gross_revenue_minor)}</p>
          </div>
          <div>
            <p className="text-[#64748B]">Total Cost</p>
            <p className="font-semibold tabular-nums text-[#172B3A]">{formatInrFromPaise(m.total_cost_minor)}</p>
          </div>
        </div>
      ) : (
        <div className="mt-4 flex flex-1 items-center justify-center rounded-md border border-dashed border-[#CBD5E1] py-8 text-xs text-[#64748B]">
          Not evaluated yet
        </div>
      )}

      <div className="mt-4 flex items-center justify-between gap-2">
        {disabled && disabledHint ? (
          <span className="text-xs text-[#64748B]">{disabledHint}</span>
        ) : (
          <span />
        )}
        <Button variant={tone === 'warn' ? 'outline' : 'primary'} size="sm" disabled={disabled} loading={loading} onClick={onRun}>
          <Play className="h-3.5 w-3.5" />
          {actionLabel}
        </Button>
      </div>
    </Surface>
  )
}
