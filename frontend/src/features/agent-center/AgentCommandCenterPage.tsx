import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  StopCircle,
  Radio,
  BarChart3,
  Layers,
} from 'lucide-react'
import { recoveryService } from '@/services/recovery.service'
import { simulationService } from '@/services/simulation.service'
import { subscribeToRunEvents } from '@/services/events.service'
import type { ExecutionEvent } from '@/types/events'
import type { Candidate, Run } from '@/types/recovery'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { Button } from '@/components/ui/Button'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Drawer } from '@/components/ui/Overlay'
import { Alert, ConfirmDialog, ErrorState, Skeleton } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { strategySnapshot } from '@/mocks/mock-adapter'
import { createSnapshotLookups } from '@/utils/snapshot'
import { AgentWorkflow } from './AgentWorkflow'
import { getErrorMessage, getIssueCodeLabel } from '@/utils/errors'
import { cn } from '@/utils/cn'

const TERMINAL_STATUSES = new Set(['completed', 'failed', 'cancelled'])

export function AgentCommandCenterPage() {
  const { id: simulationId, runId } = useParams<{ id: string; runId: string }>()
  return <CommandCenter key={runId} simulationId={simulationId} runId={runId} />
}

function CommandCenter({ simulationId, runId }: { simulationId?: string; runId?: string }) {
  const [showPlans, setShowPlans] = useState(false)
  const qc = useQueryClient()
  const v1MockMode = useUIStore((s) => s.v1MockMode)
  const pushToast = useUIStore((s) => s.pushToast)

  const [events, setEvents] = useState<ExecutionEvent[]>([])
  const [sseState, setSseState] = useState<'connecting' | 'live' | 'polling' | 'closed'>('connecting')
  const [cancelOpen, setCancelOpen] = useState(false)
  const [selectedCandidate, setSelectedCandidate] = useState<Candidate | null>(null)
  const lastSeqRef = useRef(0)

  const simQuery = useQuery({
    queryKey: ['simulation', simulationId],
    queryFn: ({ signal }) => simulationService.get(simulationId!, signal),
    enabled: Boolean(simulationId),
  })

  const runQuery = useQuery({
    queryKey: ['recovery-run', runId],
    queryFn: ({ signal }) => recoveryService.getRun(runId!, signal),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      if (status && TERMINAL_STATUSES.has(status)) return false
      return sseState === 'polling' ? 3000 : 10000
    },
  })

  const run: Run | undefined = runQuery.data

  const strategiesQuery = useQuery({
    queryKey: ['run-strategies', runId, v1MockMode],
    queryFn: ({ signal }) => recoveryService.getRunStrategies(runId!, signal),
    enabled: Boolean(runId && (run?.execution_mode === 'live' || v1MockMode)),
    retry: false,
  })

  // Subscribe to SSE stream using named addEventListener + sequence deduping
  useEffect(() => {
    if (!run) return
    if (TERMINAL_STATUSES.has(run.status) && lastSeqRef.current >= run.last_sequence) {
      setSseState('closed')
      return
    }

    setSseState('connecting')
    const unsubscribe = subscribeToRunEvents(run, lastSeqRef.current, {
      onOpen: () => setSseState('live'),
      onError: () => {
        if (!TERMINAL_STATUSES.has(run.status)) {
          setSseState('polling')
        }
      },
      onEvent: (evt) => {
        lastSeqRef.current = Math.max(lastSeqRef.current, evt.sequence_number)
        setEvents((prev) => {
          if (prev.some((e) => e.run_id === evt.run_id && e.sequence_number === evt.sequence_number)) {
            return prev
          }
          return [...prev, evt].sort((a, b) => a.sequence_number - b.sequence_number)
        })
        if (evt.event_type === 'strategy_proposed' || evt.event_type === 'strategy_ranked') {
          void qc.invalidateQueries({ queryKey: ['run-strategies', runId] })
        }
      },
      onComplete: () => {
        setSseState('closed')
        void qc.invalidateQueries({ queryKey: ['recovery-run', runId] })
        void qc.invalidateQueries({ queryKey: ['run-strategies', runId] })
        void qc.invalidateQueries({ queryKey: ['comparison', simulationId] })
      },
    })

    return () => {
      unsubscribe()
    }
  }, [run?.run_id, run?.events_url, run?.status, runId, simulationId, qc]) // eslint-disable-line react-hooks/exhaustive-deps

  const cancelMutation = useMutation({
    mutationFn: () => recoveryService.cancelRun(runId!),
    onSuccess: (updated) => {
      qc.setQueryData(['recovery-run', runId], updated)
      pushToast({ variant: 'warning', title: 'Cancellation requested' })
      setCancelOpen(false)
    },
    onError: (err) => {
      pushToast({ variant: 'error', title: 'Cancel failed', description: getErrorMessage(err) })
      setCancelOpen(false)
    },
  })

  const currentIteration = useMemo(() => {
    let max = run?.iteration_count ?? 0
    for (const evt of events) {
      const it = evt.payload?.iteration
      if (typeof it === 'number' && it > max) max = it
    }
    return max
  }, [events, run?.iteration_count])

  const lookups = createSnapshotLookups(strategySnapshot(v1MockMode, simQuery.data))

  if (runQuery.isLoading) {
    return (
      <DashboardLayout>
        <Skeleton className="h-12 w-full mb-4" />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Skeleton className="h-96 w-full" />
          <Skeleton className="h-96 w-full" />
          <Skeleton className="h-96 w-full" />
        </div>
      </DashboardLayout>
    )
  }

  if (runQuery.isError || !run) {
    return (
      <DashboardLayout>
        <ErrorState
          title="Could not load recovery run"
          message={getErrorMessage(runQuery.error)}
          onRetry={() => void runQuery.refetch()}
        />
      </DashboardLayout>
    )
  }

  const isActive = !TERMINAL_STATUSES.has(run.status)
  const candidates = strategiesQuery.data ?? []

  return (
    <DashboardLayout>
      {/* Top command header */}
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to={`/simulations/${simulationId}`}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {simQuery.data?.name ?? 'Scenario Workspace'}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2.5">
            <h1 className="text-[24px] font-semibold tracking-[-0.02em] text-[#172B3A]">
              Agent Command Center
            </h1>
            <StatusBadge status={run.status} />
            <Badge variant={run.execution_mode === 'live' ? 'teal' : 'warning'}>
              {run.execution_mode === 'live' ? 'Live AI Run' : 'Snapshot Check (Dev)'}
            </Badge>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-[#64748B]">
            <span className="tabular-nums">Iteration {currentIteration} / 3</span>
            <span className="inline-flex items-center gap-1">
              <Radio
                className={cn(
                  'h-3 w-3',
                  sseState === 'live' && 'text-[#16794F] animate-pulse',
                  sseState === 'polling' && 'text-[#B45309]',
                  (sseState === 'closed' || sseState === 'connecting') && 'text-[#94A3B8]',
                )}
              />
              {sseState === 'live'
                ? 'Connected'
                : sseState === 'polling'
                  ? 'Reconnecting'
                  : sseState === 'connecting'
                    ? 'Connecting stream…'
                    : 'Stream closed'}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {run.execution_mode === 'live' && (
            <Button variant="outline" size="sm" onClick={() => setShowPlans(true)}>
              <Layers size={14}/> Strategies ({candidates.length})
            </Button>
          )}
          {isActive && (
            <Button variant="danger" size="sm" onClick={() => setCancelOpen(true)}>
              <StopCircle className="h-3.5 w-3.5" />
              Cancel Run
            </Button>
          )}
          <Link to={`/simulations/${simulationId}/results`}>
            <Button variant={run.execution_mode === 'live' && run.status === 'completed' ? 'accent' : 'outline'} size="sm">
              <BarChart3 className="h-3.5 w-3.5" />
              Compare Results
            </Button>
          </Link>
        </div>
      </div>

      {run.execution_mode === 'check' && (
        <Alert variant="warning" title="Development snapshot check run" className="mb-4">
          This run verifies snapshot decoding and SSE event streaming without calling AI agents or generating recovery strategies. It cannot be used for strategy approval.
        </Alert>
      )}

      {run.status === 'failed' && (
        <Alert variant="danger" title={run.error_code ? `Execution failed (${run.error_code})` : 'Execution failed'} className="mb-4">
          {run.error_message || 'The recovery run encountered a provider or runtime error. This is distinct from business infeasibility.'}
        </Alert>
      )}

      <AgentWorkflow events={events} run={run} />
      <Drawer open={showPlans} onClose={() => setShowPlans(false)} title="Candidate strategies">
        {candidates.length === 0 ? (
          <p className="text-xs text-[#64748B] py-4 text-center border border-dashed border-[#CBD5E1] rounded-md">
            {strategiesQuery.isError ? 'Could not load strategies.' : 'No strategies available yet.'}
          </p>
        ) : (
          <div className="space-y-2">
            {candidates.map((c) => (
              <button
                key={c.strategy.id}
                type="button"
                onClick={() => { setShowPlans(false); setSelectedCandidate(c) }}
                className="w-full rounded-md border border-[#E1E6EB] bg-white p-3 text-left transition-colors hover:border-[#168775]"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[13px] font-semibold text-[#172B3A]">
                    {c.strategy.name}
                  </span>
                  {c.rank !== null ? (
                    <Badge variant="teal">Rank #{c.rank}</Badge>
                  ) : (
                    <Badge variant="danger">Infeasible</Badge>
                  )}
                </div>
                <p className="mt-1 line-clamp-2 text-xs text-[#64748B]">{c.strategy.rationale}</p>
                <div className="mt-2 flex items-center justify-between text-[11px] text-[#475569]">
                  <span>{c.strategy.actions.length} actions</span>
                  <span className="capitalize">{c.strategy.source_agents.join(', ')}</span>
                </div>
              </button>
            ))}
          </div>
        )}
      </Drawer>

      {/* Candidate Detail Drawer */}
      <Drawer
        open={Boolean(selectedCandidate)}
        onClose={() => setSelectedCandidate(null)}
        title={selectedCandidate?.strategy.name ?? 'Strategy details'}
        description={selectedCandidate?.strategy.rationale}
      >
        {selectedCandidate && (
          <div className="space-y-5 text-[13px]">
            <div className="flex flex-wrap gap-2">
              {selectedCandidate.rank !== null ? (
                <Badge variant="teal">Rank #{selectedCandidate.rank}</Badge>
              ) : (
                <Badge variant="danger">Infeasible</Badge>
              )}
              <Badge variant="neutral">Agents: {selectedCandidate.strategy.source_agents.join(', ')}</Badge>
            </div>

            <div>
              <h3 className="mb-2 font-semibold text-[#172B3A]">Proposed Actions</h3>
              <div className="space-y-2">
                {selectedCandidate.strategy.actions.map((action, idx) => (
                  <div key={idx} className="rounded-md border border-[#E1E6EB] bg-[#F9FAFB] p-3">
                    <Badge variant="neutral" className="mb-1.5">{action.type}</Badge>
                    <p className="text-[#172B3A]">{lookups.actionSummary(action)}</p>
                  </div>
                ))}
              </div>
            </div>

            {selectedCandidate.result.validation_errors.length > 0 && (
              <div>
                <h3 className="mb-2 font-semibold text-[#B42318]">Validation Errors</h3>
                <div className="space-y-2">
                  {selectedCandidate.result.validation_errors.map((issue, idx) => (
                    <Alert key={idx} variant="danger" title={getIssueCodeLabel(issue.code)}>
                      <p>{issue.message}</p>
                      <p className="mt-1 font-mono text-[11px] opacity-80">
                        {issue.field}{issue.day ? ` · Day ${issue.day}` : ''}
                      </p>
                    </Alert>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Drawer>

      <ConfirmDialog
        open={cancelOpen}
        title="Cancel active recovery run?"
        description="The backend will stop further iterations once the active step yields."
        confirmLabel="Cancel Run"
        loading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
        onClose={() => setCancelOpen(false)}
      />
    </DashboardLayout>
  )
}
