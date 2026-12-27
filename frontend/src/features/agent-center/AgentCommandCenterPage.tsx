import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  StopCircle,
  Cpu,
  ShoppingCart,
  Factory,
  Wallet,
  Truck,
  CheckCircle2,
  XCircle,
  Clock,
  Loader2,
  Radio,
  BarChart3,
  AlertTriangle,
} from 'lucide-react'
import { recoveryService } from '@/services/recovery.service'
import { simulationService } from '@/services/simulation.service'
import { subscribeToRunEvents } from '@/services/events.service'
import { TERMINAL_EVENT_TYPES, type ExecutionEvent } from '@/types/events'
import type { Agent, Candidate, Run } from '@/types/recovery'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Drawer } from '@/components/ui/Overlay'
import { Alert, ConfirmDialog, ErrorState, Skeleton } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { strategySnapshot } from '@/mocks/mock-adapter'
import { createSnapshotLookups } from '@/utils/snapshot'
import { formatTimeOnly } from '@/utils/format'
import { getErrorMessage, getIssueCodeLabel } from '@/utils/errors'
import { cn } from '@/utils/cn'

const AGENTS: Array<{ id: Agent; name: string; role: string; Icon: typeof Cpu }> = [
  { id: 'orchestrator', name: 'Orchestrator', role: 'COO Coordination & Ranking', Icon: Cpu },
  { id: 'procurement', name: 'Procurement', role: 'Supplier Sourcing & Lead Time', Icon: ShoppingCart },
  { id: 'production', name: 'Production', role: 'Plant Capacity & Scheduling', Icon: Factory },
  { id: 'finance', name: 'Finance', role: 'Budget & Cost Verification', Icon: Wallet },
  { id: 'logistics', name: 'Logistics', role: 'Inventory & Order Allocation', Icon: Truck },
]

const TERMINAL_STATUSES = new Set(['completed', 'failed', 'cancelled'])

export function AgentCommandCenterPage() {
  const { id: simulationId, runId } = useParams<{ id: string; runId: string }>()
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

  // Derive per-agent status purely from public SSE events
  const agentStatuses = useMemo(() => {
    const map: Record<Agent, { status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'; lastMsg: string }> = {
      orchestrator: { status: 'pending', lastMsg: 'Awaiting dispatch' },
      procurement: { status: 'pending', lastMsg: 'Awaiting dispatch' },
      production: { status: 'pending', lastMsg: 'Awaiting dispatch' },
      finance: { status: 'pending', lastMsg: 'Awaiting dispatch' },
      logistics: { status: 'pending', lastMsg: 'Awaiting dispatch' },
    }
    for (const evt of events) {
      const a = evt.agent_name as Agent | null
      if (!a || !(a in map)) continue
      if (evt.event_type === 'agent_started' || evt.event_type === 'tool_started') {
        map[a] = { status: 'running', lastMsg: evt.message }
      } else if (evt.event_type === 'agent_completed' || evt.event_type === 'tool_completed') {
        map[a] = { status: 'completed', lastMsg: evt.message }
      } else if (evt.event_type === 'validation_failed') {
        map[a] = { status: 'completed', lastMsg: evt.message }
      }
    }
    if (run?.status === 'failed') {
      for (const id of Object.keys(map) as Agent[]) {
        if (map[id].status === 'running') map[id].status = 'failed'
      }
    }
    if (run?.status === 'cancelled') {
      for (const id of Object.keys(map) as Agent[]) {
        if (map[id].status === 'running') map[id].status = 'cancelled'
      }
    }
    return map
  }, [events, run?.status])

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
            <span className="font-mono">Run {run.run_id.slice(0, 8)}…</span>
            <span className="tabular-nums">Iteration {currentIteration} / 3</span>
            <span className="tabular-nums">{events.length} events · seq #{lastSeqRef.current}</span>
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
                ? 'SSE connected'
                : sseState === 'polling'
                  ? 'Fallback polling'
                  : sseState === 'connecting'
                    ? 'Connecting stream…'
                    : 'Stream closed'}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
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

      {/* 3-Column Command Center Grid */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[270px_1fr_320px]">
        {/* Left: Five Agent Status Cards */}
        <div className="space-y-2.5">
          <p className="text-[11px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
            Specialist Agents (5)
          </p>
          {AGENTS.map(({ id, name, role, Icon }) => {
            const st = agentStatuses[id]
            return (
              <Surface
                key={id}
                className={cn(
                  'p-3.5 transition-colors',
                  st.status === 'running' && 'border-[#BFD7F2] bg-[#EBF3FC]/40',
                  st.status === 'completed' && 'border-[#BEE3D2]',
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className={cn(
                        'flex h-7 w-7 shrink-0 items-center justify-center rounded-md',
                        st.status === 'running' && 'bg-[#2B6CB0] text-white',
                        st.status === 'completed' && 'bg-[#ECF7F2] text-[#16794F]',
                        st.status === 'failed' && 'bg-[#FDF0EF] text-[#B42318]',
                        (st.status === 'pending' || st.status === 'cancelled') && 'bg-[#F1F5F9] text-[#475569]',
                      )}
                    >
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-[13px] font-semibold text-[#172B3A]">{name}</p>
                      <p className="truncate text-[11px] text-[#64748B]">{role}</p>
                    </div>
                  </div>
                  <StatusIcon status={st.status} />
                </div>
                <p className="mt-2 line-clamp-2 text-[11.5px] text-[#475569]">{st.lastMsg}</p>
              </Surface>
            )
          })}
        </div>

        {/* Center: Live Execution Event Timeline */}
        <Surface className="flex flex-col min-h-[480px] max-h-[calc(100vh-230px)]">
          <div className="flex items-center justify-between border-b border-[#E1E6EB] px-4 py-3">
            <h2 className="text-[14px] font-semibold text-[#172B3A]">Execution Timeline</h2>
            <span className="text-xs text-[#64748B] tabular-nums">
              Public event summaries only
            </span>
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-[#F1F5F9]">
            {events.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-16 px-4 text-center text-xs text-[#64748B]">
                {isActive ? (
                  <>
                    <Loader2 className="mb-2 h-5 w-5 animate-spin text-[#168775]" />
                    Waiting for execution events on SSE stream…
                  </>
                ) : (
                  'No replayable events buffered in this view. Persisted run status is shown above.'
                )}
              </div>
            ) : (
              events.map((evt) => {
                const isTerminal = (TERMINAL_EVENT_TYPES as readonly string[]).includes(evt.event_type)
                const isErr = evt.event_type === 'validation_failed' || evt.event_type === 'run_failed'
                return (
                  <div
                    key={`${evt.run_id}-${evt.sequence_number}`}
                    className={cn(
                      'flex items-start gap-3 px-4 py-3 text-[12.5px]',
                      isErr && 'bg-[#FDF0EF]/40',
                      isTerminal && !isErr && 'bg-[#ECF7F2]/40',
                    )}
                  >
                    <span className="mt-0.5 w-8 shrink-0 font-mono text-[11px] tabular-nums text-[#94A3B8]">
                      #{evt.sequence_number}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={isErr ? 'danger' : isTerminal ? 'success' : evt.agent_name ? 'teal' : 'neutral'}>
                          {evt.event_type}
                        </Badge>
                        {evt.agent_name && (
                          <span className="text-[11px] font-medium capitalize text-[#475569]">
                            {evt.agent_name}
                          </span>
                        )}
                        <span className="ml-auto text-[11px] tabular-nums text-[#94A3B8]">
                          {formatTimeOnly(evt.timestamp)}
                        </span>
                      </div>
                      <p className="mt-1 text-[#172B3A] leading-5">{evt.message}</p>
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </Surface>

        {/* Right: Iteration Tracker & Candidate Discovery */}
        <div className="space-y-4">
          <Surface className="p-4">
            <p className="text-[11px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
              Iteration Progress
            </p>
            <div className="mt-3 flex items-center gap-2">
              {[1, 2, 3].map((it) => (
                <div key={it} className="flex-1 space-y-1">
                  <div
                    className={cn(
                      'h-2 rounded-full',
                      currentIteration >= it ? 'bg-[#168775]' : 'bg-[#E2E8F0]',
                    )}
                  />
                  <p className="text-center text-[11px] tabular-nums text-[#64748B]">Iter {it}</p>
                </div>
              ))}
            </div>
            <p className="mt-2.5 text-xs text-[#64748B]">
              Bounded to at most 3 iterations and 5 candidates per iteration.
            </p>
          </Surface>

          <Surface className="p-4 space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-[11px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
                Candidate Strategies
              </p>
              <Badge variant="neutral">{candidates.length}</Badge>
            </div>

            {candidates.length === 0 ? (
              <p className="text-xs text-[#64748B] py-4 text-center border border-dashed border-[#CBD5E1] rounded-md">
                {run.execution_mode === 'check'
                  ? 'Check runs do not generate candidate strategies.'
                  : strategiesQuery.isError
                    ? 'Candidate listing endpoint not yet connected (enable V1 Engine Mock to preview).'
                    : 'No candidates discovered yet.'}
              </p>
            ) : (
              <div className="space-y-2">
                {candidates.map((c) => (
                  <button
                    key={c.strategy.id}
                    type="button"
                    onClick={() => setSelectedCandidate(c)}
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
          </Surface>
        </div>
      </div>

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

function StatusIcon({ status }: { status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled' }) {
  if (status === 'running') return <Loader2 className="h-4 w-4 shrink-0 animate-spin text-[#2B6CB0]" />
  if (status === 'completed') return <CheckCircle2 className="h-4 w-4 shrink-0 text-[#16794F]" />
  if (status === 'failed') return <XCircle className="h-4 w-4 shrink-0 text-[#B42318]" />
  if (status === 'cancelled') return <AlertTriangle className="h-4 w-4 shrink-0 text-[#B45309]" />
  return <Clock className="h-4 w-4 shrink-0 text-[#94A3B8]" />
}
