import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts'
import { ArrowLeft, CheckCircle2, ShieldCheck, FlaskConical, AlertTriangle } from 'lucide-react'
import { simulationService } from '@/services/simulation.service'
import { recoveryService } from '@/services/recovery.service'
import type { Candidate, SimulationResult } from '@/types/recovery'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader, SectionHeader, Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { DataTable } from '@/components/ui/DataTable'
import { Tabs } from '@/components/ui/Tabs'
import { Drawer, Modal } from '@/components/ui/Overlay'
import { Alert, ErrorState, Skeleton } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { strategySnapshot } from '@/mocks/mock-adapter'
import { createSnapshotLookups } from '@/utils/snapshot'
import { formatInrFromPaise, formatCompactInrFromPaise, paiseToInrNumber } from '@/utils/money'
import { formatNumber, formatPercent } from '@/utils/format'
import { getErrorMessage, getIssueCodeLabel } from '@/utils/errors'

type ChartTab = 'fulfillment' | 'production' | 'inventory' | 'financials'

export function ResultsComparisonPage() {
  const { id: simulationId } = useParams<{ id: string }>()
  const qc = useQueryClient()
  const v1MockMode = useUIStore((s) => s.v1MockMode)
  const setV1MockMode = useUIStore((s) => s.setV1MockMode)
  const pushToast = useUIStore((s) => s.pushToast)

  const [chartTab, setChartTab] = useState<ChartTab>('fulfillment')
  const [drawerCandidate, setDrawerCandidate] = useState<Candidate | null>(null)
  const [approvalCandidate, setApprovalCandidate] = useState<Candidate | null>(null)
  const [confirmChecked, setConfirmChecked] = useState(false)
  const [approvalError, setApprovalError] = useState<string | null>(null)

  const simQuery = useQuery({
    queryKey: ['simulation', simulationId],
    queryFn: ({ signal }) => simulationService.get(simulationId!, signal),
    enabled: Boolean(simulationId),
  })

  const comparisonQuery = useQuery({
    queryKey: ['comparison', simulationId, v1MockMode],
    queryFn: ({ signal }) => recoveryService.getComparison(simulationId!, null, signal),
    enabled: Boolean(simulationId),
    retry: false,
  })

  const applyMutation = useMutation({
    mutationFn: (strategyId: string) =>
      recoveryService.applyStrategy(simulationId!, { strategy_id: strategyId, confirmed: true }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['comparison', simulationId] })
      void qc.invalidateQueries({ queryKey: ['simulation', simulationId] })
      pushToast({
        variant: 'success',
        title: 'Strategy applied to simulated scenario',
        description: 'No real-world orders or supplier changes were executed.',
      })
      setApprovalCandidate(null)
      setConfirmChecked(false)
      setApprovalError(null)
    },
    onError: (err) => setApprovalError(getErrorMessage(err)),
  })

  const comparison = comparisonQuery.data
  const snapshot = strategySnapshot(v1MockMode, simQuery.data)
  const lookups = useMemo(() => createSnapshotLookups(snapshot), [snapshot])

  const bestCandidate = useMemo(() => {
    const recovery = comparison?.recovery
    if (!recovery || !recovery.best_strategy_id) return null
    return recovery.candidates.find((c) => c.strategy.id === recovery.best_strategy_id) ?? null
  }, [comparison])

  const selectedStrategyId = comparison?.selected_strategy_id ?? simQuery.data?.selected_strategy_id ?? null

  const chartData = useMemo(() => {
    const baselineDays = comparison?.baseline?.daily_results ?? []
    const disruptedDays = comparison?.disrupted?.daily_results ?? []
    const recoveredDays = bestCandidate?.result.daily_results ?? []
    const maxDay = Math.max(
      baselineDays.length,
      disruptedDays.length,
      recoveredDays.length,
      snapshot?.business.horizon_days ?? 0,
    )

    const sumUnits = (obj: Record<string, number> | undefined) =>
      obj ? Object.values(obj).reduce((a, b) => a + b, 0) : 0

    return Array.from({ length: maxDay }, (_, idx) => {
      const day = idx + 1
      const b = baselineDays.find((d) => d.day === day)
      const dis = disruptedDays.find((d) => d.day === day)
      const rec = recoveredDays.find((d) => d.day === day)
      return {
        day: `Day ${day}`,
        baselineFulfilled: sumUnits(b?.fulfillment),
        disruptedFulfilled: sumUnits(dis?.fulfillment),
        recoveredFulfilled: rec ? sumUnits(rec.fulfillment) : undefined,
        baselineProd: sumUnits(b?.production),
        disruptedProd: sumUnits(dis?.production),
        recoveredProd: rec ? sumUnits(rec.production) : undefined,
        baselineRaw: sumUnits(b?.raw_inventory),
        disruptedRaw: sumUnits(dis?.raw_inventory),
        recoveredRaw: rec ? sumUnits(rec.raw_inventory) : undefined,
        recoveredBacklog: rec ? sumUnits(rec.backlog) : undefined,
        disruptedBacklog: sumUnits(dis?.backlog),
        baselineRevenue: b ? paiseToInrNumber(b.gross_revenue_minor) : 0,
        disruptedRevenue: dis ? paiseToInrNumber(dis.gross_revenue_minor) : 0,
        recoveredRevenue: rec ? paiseToInrNumber(rec.gross_revenue_minor) : undefined,
        recoveredEmergency: rec ? paiseToInrNumber(rec.emergency_procurement_cost_minor) : undefined,
      }
    })
  }, [comparison, bestCandidate, snapshot])

  if (simQuery.isLoading || comparisonQuery.isLoading) {
    return (
      <DashboardLayout>
        <Skeleton className="h-9 w-72 mb-4" />
        <Skeleton className="h-52 w-full mb-4" />
        <Skeleton className="h-72 w-full" />
      </DashboardLayout>
    )
  }

  if (comparisonQuery.isError) {
    return (
      <DashboardLayout>
        <PageHeader
          title="Results & Strategy Comparison"
          breadcrumbs={
            <Link to={`/simulations/${simulationId}`} className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]">
              <ArrowLeft className="h-3.5 w-3.5" /> Scenario Workspace
            </Link>
          }
        />
        <ErrorState
          title="Comparison endpoint unavailable"
          message={getErrorMessage(comparisonQuery.error)}
          onRetry={() => void comparisonQuery.refetch()}
        />
        {!v1MockMode && (
          <div className="mt-4 flex justify-center">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setV1MockMode(true)}
            >
              <FlaskConical className="h-3.5 w-3.5" />
              Preview with labeled synthetic furniture mock
            </Button>
          </div>
        )}
      </DashboardLayout>
    )
  }

  const baseline = comparison?.baseline ?? null
  const disrupted = comparison?.disrupted ?? null
  const recovery = comparison?.recovery ?? null
  const recovered = bestCandidate?.result ?? null
  const isPartialRecovery = Boolean(
    recovered?.metrics && recovered.metrics.fulfillment_percentage < 100 && recovery?.outcome === 'improved',
  )

  return (
    <DashboardLayout>
      <PageHeader
        title="Results & Recovery Comparison"
        description={`${simQuery.data?.name ?? 'Scenario'} · Snapshot v${comparison?.business_version ?? 1}`}
        badge={
          recovery ? (
            <StatusBadge status={isPartialRecovery ? 'partial' : recovery.outcome} />
          ) : (
            <Badge variant="neutral">No live recovery yet</Badge>
          )
        }
        breadcrumbs={
          <Link
            to={`/simulations/${simulationId}`}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Scenario Workspace
          </Link>
        }
      />

      {v1MockMode && (
        <Alert variant="warning" title="Synthetic V1 Mock Data" className="mb-5">
          Displaying the exact synthetic 7-day chair disruption fixture from <code>Frontend.md</code> (Baseline 700/700, Disrupted 200/700, B-only 600/700, B+C 700/700). Not computed by a live backend run.
        </Alert>
      )}

      {recovery?.outcome === 'infeasible' && (
        <Alert variant="danger" title="No feasible recovery found" className="mb-5">
          {recovery.unmet_objectives.join(' ') || 'No evaluated strategy satisfied all constraints.'}
        </Alert>
      )}

      {recovery?.outcome === 'no_improvement' && (
        <Alert variant="warning" title="No strict improvement over disrupted baseline" className="mb-5">
          Evaluated feasible plans did not strictly improve fulfillment or emergency spend vs. taking no action.
        </Alert>
      )}

      {selectedStrategyId && (
        <Alert variant="success" title="Simulated strategy approved" className="mb-5">
          Strategy <span className="font-mono text-xs">{selectedStrategyId}</span> is stored as the selected plan for this scenario. No real orders or supplier transactions were executed.
        </Alert>
      )}

      {/* Executive Summary Comparison Matrix */}
      <Surface className="mb-6 overflow-hidden">
        <div className="border-b border-[#E1E6EB] px-5 py-3.5">
          <SectionHeader
            title="Executive Summary"
            description="Deterministic metrics computed on the identical frozen business snapshot."
          />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-[13px]">
            <thead>
              <tr className="border-b border-[#E1E6EB] bg-[#F9FAFB] text-[11px] font-semibold uppercase tracking-[0.04em] text-[#64748B]">
                <th className="px-5 py-2.5 text-left">Metric</th>
                <th className="px-5 py-2.5 text-right">Baseline</th>
                <th className="px-5 py-2.5 text-right">Disrupted (No Action)</th>
                <th className="px-5 py-2.5 text-right">
                  {bestCandidate ? `Recovered (${bestCandidate.strategy.name})` : 'Recovered'}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EEF1F5]">
              <MetricRow label="Total Demand" b={baseline} d={disrupted} r={recovered} format={(m) => formatNumber(m.total_demand)} />
              <MetricRow label="Total Fulfilled" b={baseline} d={disrupted} r={recovered} format={(m) => formatNumber(m.total_fulfilled)} />
              <MetricRow label="Fulfillment Rate" b={baseline} d={disrupted} r={recovered} highlight format={(m) => formatPercent(m.fulfillment_percentage)} />
              <MetricRow label="Final Backlog" b={baseline} d={disrupted} r={recovered} format={(m) => formatNumber(m.final_backlog)} />
              <MetricRow label="Gross Revenue" b={baseline} d={disrupted} r={recovered} format={(m) => formatInrFromPaise(m.gross_revenue_minor)} />
              <MetricRow label="Normal Procurement Cost" b={baseline} d={disrupted} r={recovered} format={(m) => formatInrFromPaise(m.normal_procurement_cost_minor)} />
              <MetricRow label="Emergency Procurement Cost" b={baseline} d={disrupted} r={recovered} format={(m) => formatInrFromPaise(m.emergency_procurement_cost_minor)} />
              <MetricRow label="Operating Cost" b={baseline} d={disrupted} r={recovered} format={(m) => formatInrFromPaise(m.operating_cost_minor)} />
              <MetricRow label="Total Cost" b={baseline} d={disrupted} r={recovered} highlight format={(m) => formatInrFromPaise(m.total_cost_minor)} />
              <MetricRow label="Remaining Emergency Budget" b={baseline} d={disrupted} r={recovered} format={(m) => formatInrFromPaise(m.remaining_budget_minor)} />
            </tbody>
          </table>
        </div>
      </Surface>

      {/* Daily Performance Charts */}
      <Surface className="mb-6 p-5">
        <SectionHeader
          title="Daily Performance Analytics"
          description="Values mapped from UUID-keyed daily simulation records to snapshot entity names."
        />
        <Tabs
          items={[
            { id: 'fulfillment', label: 'Fulfillment' },
            { id: 'production', label: 'Production' },
            { id: 'inventory', label: 'Inventory & Backlog' },
            { id: 'financials', label: 'Financials (INR)' },
          ]}
          active={chartTab}
          onChange={setChartTab}
          className="mt-3 mb-4"
        />

        <div className="h-[300px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            {chartTab === 'fulfillment' ? (
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E1E6EB" />
                <XAxis dataKey="day" tick={{ fontSize: 12, fill: '#64748B' }} />
                <YAxis tick={{ fontSize: 12, fill: '#64748B' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="baselineFulfilled" name="Baseline" stroke="#3978CB" strokeWidth={2} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="disruptedFulfilled" name="Disrupted" stroke="#D97757" strokeWidth={2} dot={{ r: 3 }} />
                {recovered && <Line type="monotone" dataKey="recoveredFulfilled" name="Recovered" stroke="#168775" strokeWidth={2.5} dot={{ r: 3 }} />}
              </LineChart>
            ) : chartTab === 'production' ? (
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E1E6EB" />
                <XAxis dataKey="day" tick={{ fontSize: 12, fill: '#64748B' }} />
                <YAxis tick={{ fontSize: 12, fill: '#64748B' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="baselineProd" name="Baseline" fill="#3978CB" radius={[3, 3, 0, 0]} />
                <Bar dataKey="disruptedProd" name="Disrupted" fill="#D97757" radius={[3, 3, 0, 0]} />
                {recovered && <Bar dataKey="recoveredProd" name="Recovered" fill="#168775" radius={[3, 3, 0, 0]} />}
              </BarChart>
            ) : chartTab === 'inventory' ? (
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E1E6EB" />
                <XAxis dataKey="day" tick={{ fontSize: 12, fill: '#64748B' }} />
                <YAxis tick={{ fontSize: 12, fill: '#64748B' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="disruptedRaw" name="Disrupted Raw Stock" stroke="#64748B" strokeWidth={2} />
                <Line type="monotone" dataKey="disruptedBacklog" name="Disrupted Backlog" stroke="#B42318" strokeWidth={2} strokeDasharray="4 3" />
                {recovered && <Line type="monotone" dataKey="recoveredRaw" name="Recovered Raw Stock" stroke="#168775" strokeWidth={2} />}
                {recovered && <Line type="monotone" dataKey="recoveredBacklog" name="Recovered Backlog" stroke="#D97757" strokeWidth={2} />}
              </LineChart>
            ) : (
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E1E6EB" />
                <XAxis dataKey="day" tick={{ fontSize: 12, fill: '#64748B' }} />
                <YAxis tick={{ fontSize: 12, fill: '#64748B' }} tickFormatter={(v: number) => `₹${v >= 1000 ? `${v / 1000}k` : v}`} />
                <Tooltip formatter={(val) => [`₹${Number(val ?? 0).toLocaleString('en-IN')}`, '']} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="baselineRevenue" name="Baseline Revenue" fill="#3978CB" radius={[3, 3, 0, 0]} />
                <Bar dataKey="disruptedRevenue" name="Disrupted Revenue" fill="#D97757" radius={[3, 3, 0, 0]} />
                {recovered && <Bar dataKey="recoveredRevenue" name="Recovered Revenue" fill="#168775" radius={[3, 3, 0, 0]} />}
                {recovered && <Bar dataKey="recoveredEmergency" name="Emergency Spend" fill="#172B3A" radius={[3, 3, 0, 0]} />}
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
        <p className="mt-2 text-[11px] text-[#64748B]">
          Note: Gross revenue is delivered units × product selling price and is not profit. Operating cost is reported separately.
        </p>
      </Surface>

      {/* Candidate Strategy Ranking Table */}
      <div className="space-y-3">
        <SectionHeader
          title="Strategy Candidates (Backend Ranked)"
          description="Ranking order is determined strictly by the deterministic engine. Infeasible candidates follow feasible ones with null rank."
        />
        <DataTable
          data={recovery?.candidates ?? []}
          rowKey={(c) => c.strategy.id}
          empty={
            <Surface className="px-6 py-10 text-center text-[13px] text-[#64748B]">
              No evaluated strategy candidates are available for this scenario yet.
            </Surface>
          }
          columns={[
            {
              key: 'rank',
              header: 'Rank',
              render: (c) =>
                c.rank !== null ? (
                  <Badge variant={c.rank === 1 ? 'teal' : 'neutral'}>#{c.rank}</Badge>
                ) : (
                  <span className="text-xs text-[#94A3B8]">—</span>
                ),
            },
            {
              key: 'name',
              header: 'Strategy',
              render: (c) => (
                <div className="flex items-center gap-2">
                  <span className="font-medium text-[#172B3A]">{c.strategy.name}</span>
                  {selectedStrategyId === c.strategy.id && (
                    <Badge variant="success">
                      <CheckCircle2 className="h-3 w-3" /> Approved
                    </Badge>
                  )}
                </div>
              ),
            },
            {
              key: 'feasible',
              header: 'Feasibility',
              render: (c) => <StatusBadge status={c.result.is_feasible ? 'feasible' : 'infeasible'} />,
            },
            {
              key: 'fulfill',
              header: 'Fulfillment',
              align: 'right',
              render: (c) => (
                <span className="tabular-nums font-medium">
                  {c.result.metrics ? formatPercent(c.result.metrics.fulfillment_percentage) : '—'}
                </span>
              ),
            },
            {
              key: 'backlog',
              header: 'Backlog',
              align: 'right',
              render: (c) => (
                <span className="tabular-nums">{c.result.metrics ? c.result.metrics.final_backlog : '—'}</span>
              ),
            },
            {
              key: 'emergency',
              header: 'Emergency Spend',
              align: 'right',
              render: (c) => (
                <span className="tabular-nums">
                  {c.result.metrics ? formatCompactInrFromPaise(c.result.metrics.emergency_procurement_cost_minor) : '—'}
                </span>
              ),
            },
            {
              key: 'rem',
              header: 'Remaining Budget',
              align: 'right',
              render: (c) => (
                <span className="tabular-nums">
                  {c.result.metrics ? formatInrFromPaise(c.result.metrics.remaining_budget_minor) : '—'}
                </span>
              ),
            },
            {
              key: 'actions',
              header: '',
              align: 'right',
              render: (c) => {
                const eligible =
                  c.result.is_feasible &&
                  c.rank !== null &&
                  recovery !== null &&
                  selectedStrategyId !== c.strategy.id
                return (
                  <div className="inline-flex items-center gap-1.5">
                    <Button variant="outline" size="xs" onClick={() => setDrawerCandidate(c)}>
                      Details
                    </Button>
                    <Button
                      variant="accent"
                      size="xs"
                      disabled={!eligible}
                      onClick={() => {
                        setApprovalCandidate(c)
                        setConfirmChecked(false)
                        setApprovalError(null)
                      }}
                    >
                      Approve
                    </Button>
                  </div>
                )
              },
            },
          ]}
        />
      </div>

      {/* Candidate Detail Drawer */}
      <Drawer
        open={Boolean(drawerCandidate)}
        onClose={() => setDrawerCandidate(null)}
        title={drawerCandidate?.strategy.name ?? 'Candidate Details'}
        description={drawerCandidate?.strategy.rationale}
        widthClass="max-w-xl"
      >
        {drawerCandidate && (
          <div className="space-y-5 text-[13px]">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={drawerCandidate.result.is_feasible ? 'feasible' : 'infeasible'} />
              {drawerCandidate.rank !== null && <Badge variant="teal">Rank #{drawerCandidate.rank}</Badge>}
              <Badge variant="neutral">Agents: {drawerCandidate.strategy.source_agents.join(', ')}</Badge>
            </div>

            <div>
              <h3 className="mb-2 font-semibold text-[#172B3A]">Proposed Actions ({drawerCandidate.strategy.actions.length})</h3>
              <div className="space-y-2">
                {drawerCandidate.strategy.actions.map((action, idx) => (
                  <div key={idx} className="rounded-md border border-[#E1E6EB] bg-[#F9FAFB] p-3">
                    <Badge variant="neutral" className="mb-1.5">{action.type}</Badge>
                    <p className="text-[#172B3A]">{lookups.actionSummary(action)}</p>
                  </div>
                ))}
              </div>
            </div>

            {drawerCandidate.result.metrics && (
              <div>
                <h3 className="mb-2 font-semibold text-[#172B3A]">Financial & Fulfillment Impact</h3>
                <dl className="divide-y divide-[#EEF1F5] rounded-md border border-[#E1E6EB]">
                  <DetailPair label="Fulfillment" value={`${drawerCandidate.result.metrics.total_fulfilled} / ${drawerCandidate.result.metrics.total_demand} (${formatPercent(drawerCandidate.result.metrics.fulfillment_percentage)})`} />
                  <DetailPair label="Final backlog" value={`${drawerCandidate.result.metrics.final_backlog} units`} />
                  <DetailPair label="Gross revenue" value={formatInrFromPaise(drawerCandidate.result.metrics.gross_revenue_minor)} />
                  <DetailPair label="Emergency spend" value={formatInrFromPaise(drawerCandidate.result.metrics.emergency_procurement_cost_minor)} />
                  <DetailPair label="Remaining budget" value={formatInrFromPaise(drawerCandidate.result.metrics.remaining_budget_minor)} />
                </dl>
              </div>
            )}

            {drawerCandidate.result.validation_errors.length > 0 && (
              <div>
                <h3 className="mb-2 font-semibold text-[#B42318]">Validation Report</h3>
                <div className="space-y-2">
                  {drawerCandidate.result.validation_errors.map((issue, idx) => (
                    <Alert key={idx} variant="danger" title={getIssueCodeLabel(issue.code)}>
                      <p>{issue.message}</p>
                      <p className="mt-1 font-mono text-[11px] opacity-80">
                        Field: {issue.field}
                        {issue.day !== null ? ` · Day ${issue.day}` : ''}
                        {issue.action_index !== null ? ` · Action #${issue.action_index + 1}` : ''}
                      </p>
                    </Alert>
                  ))}
                </div>
              </div>
            )}

            {drawerCandidate.result.assumptions.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-semibold text-[#172B3A]">Engine Assumptions</h3>
                <ul className="list-disc pl-4 space-y-1 text-xs text-[#64748B]">
                  {drawerCandidate.result.assumptions.map((a, i) => <li key={i}>{a}</li>)}
                </ul>
              </div>
            )}
          </div>
        )}
      </Drawer>

      {/* Explicit Human Approval Modal */}
      <Modal
        open={Boolean(approvalCandidate)}
        onClose={() => setApprovalCandidate(null)}
        title="Approve recovery strategy"
        description="Explicit human confirmation is required before storing a selected strategy."
        preventBackdropClose={applyMutation.isPending}
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setApprovalCandidate(null)} disabled={applyMutation.isPending}>
              Cancel
            </Button>
            <Button
              variant="accent"
              size="sm"
              disabled={!confirmChecked}
              loading={applyMutation.isPending}
              onClick={() => approvalCandidate && applyMutation.mutate(approvalCandidate.strategy.id)}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Confirm & Apply to Scenario
            </Button>
          </>
        }
      >
        {approvalCandidate && (
          <div className="space-y-4 text-[13px]">
            {approvalError && <Alert variant="danger">{approvalError}</Alert>}
            <div className="rounded-md border border-[#E1E6EB] bg-[#F9FAFB] p-3.5 space-y-1">
              <p className="font-semibold text-[#172B3A]">
                {approvalCandidate.strategy.name} (Rank #{approvalCandidate.rank})
              </p>
              <p className="text-xs text-[#64748B]">{approvalCandidate.strategy.rationale}</p>
              {approvalCandidate.result.metrics && (
                <p className="pt-1 text-xs font-medium text-[#172B3A] tabular-nums">
                  Fulfillment: {formatPercent(approvalCandidate.result.metrics.fulfillment_percentage)} ·
                  Emergency Spend: {formatInrFromPaise(approvalCandidate.result.metrics.emergency_procurement_cost_minor)}
                </p>
              )}
            </div>

            <Alert variant="warning">
              <div className="flex items-start gap-1.5">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>
                  This saves your selection inside the <strong>simulated scenario only</strong>. It does not place real purchase orders, contact suppliers, or trigger payments.
                </span>
              </div>
            </Alert>

            <label className="flex items-start gap-2.5 text-[12.5px] text-[#172B3A]">
              <input
                type="checkbox"
                checked={confirmChecked}
                onChange={(e) => setConfirmChecked(e.target.checked)}
                className="mt-0.5 accent-[#168775]"
              />
              <span>
                I have reviewed the computed metrics and approve applying this strategy to the simulated scenario.
              </span>
            </label>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  )
}

function MetricRow({
  label,
  b,
  d,
  r,
  format,
  highlight,
}: {
  label: string
  b: SimulationResult | null
  d: SimulationResult | null
  r: SimulationResult | null
  format: (m: NonNullable<SimulationResult['metrics']>) => string
  highlight?: boolean
}) {
  return (
    <tr className={highlight ? 'bg-[#F9FAFB]/70 font-semibold' : ''}>
      <td className="px-5 py-2.5 text-[#172B3A]">{label}</td>
      <td className="px-5 py-2.5 text-right tabular-nums text-[#334E63]">{b?.metrics ? format(b.metrics) : '—'}</td>
      <td className="px-5 py-2.5 text-right tabular-nums text-[#B45309]">{d?.metrics ? format(d.metrics) : '—'}</td>
      <td className="px-5 py-2.5 text-right tabular-nums text-[#168775]">{r?.metrics ? format(r.metrics) : '—'}</td>
    </tr>
  )
}

function DetailPair({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 px-3.5 py-2">
      <dt className="text-[#64748B]">{label}</dt>
      <dd className="font-medium tabular-nums text-[#172B3A] text-right">{value}</dd>
    </div>
  )
}
