import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Plus, Flame, Trash2, ArrowRight, Check } from 'lucide-react'
import { businessService } from '@/services/business.service'
import { simulationService } from '@/services/simulation.service'
import type { DisruptionType, DisruptionWriteInput } from '@/types/simulation'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader, Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { DataTable } from '@/components/ui/DataTable'
import { Field, Input, Select } from '@/components/ui/Input'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Drawer } from '@/components/ui/Overlay'
import { Alert, ConfirmDialog, EmptyState, ErrorState, Skeleton } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { createSnapshotLookups } from '@/utils/snapshot'
import { formatRelativeTime } from '@/utils/format'
import { getErrorMessage } from '@/utils/errors'
import { cn } from '@/utils/cn'

export function ScenariosPage() {
  const { id: businessId } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)

  const [wizardOpen, setWizardOpen] = useState(false)
  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [deleteId, setDeleteId] = useState<string | null>(null)

  const [name, setName] = useState('')
  const [disruptionType, setDisruptionType] = useState<DisruptionType>('supplier_shutdown')
  const [targetId, setTargetId] = useState('')
  const [startDay, setStartDay] = useState('1')
  const [durationDays, setDurationDays] = useState('7')
  const [severity, setSeverity] = useState('1')
  const [multiplier, setMultiplier] = useState('1.5')
  const [formError, setFormError] = useState<string | null>(null)

  const twinQuery = useQuery({
    queryKey: ['twin', businessId],
    queryFn: ({ signal }) => businessService.getTwin(businessId!, signal),
    enabled: Boolean(businessId),
  })

  const simsQuery = useQuery({
    queryKey: ['simulations', businessId],
    queryFn: ({ signal }) => simulationService.list(businessId!, signal),
    enabled: Boolean(businessId),
  })

  const snapshot = twinQuery.data
  const lookups = createSnapshotLookups(snapshot)

  const targetOptions = (type: DisruptionType) => {
    if (!snapshot) return []
    if (type === 'supplier_shutdown') return snapshot.suppliers.map((s) => ({ id: s.id, label: s.name }))
    if (type === 'factory_breakdown') return snapshot.factories.map((f) => ({ id: f.id, label: f.name }))
    return snapshot.orders.map((o) => ({ id: o.id, label: o.name }))
  }

  const createMutation = useMutation({
    mutationFn: () => {
      const start = Number(startDay)
      const dur = Number(durationDays)
      let disruption: DisruptionWriteInput
      if (disruptionType === 'demand_surge') {
        disruption = {
          type: 'demand_surge',
          target_id: targetId,
          start_day: start,
          duration_days: dur,
          multiplier: Number(multiplier),
        }
      } else {
        disruption = {
          type: disruptionType,
          target_id: targetId,
          start_day: start,
          duration_days: dur,
          severity: Number(severity),
        }
      }
      return simulationService.create(businessId!, { name: name.trim(), disruption })
    },
    onSuccess: (created) => {
      void qc.invalidateQueries({ queryKey: ['simulations', businessId] })
      pushToast({ variant: 'success', title: `Scenario "${created.name}" saved` })
      setWizardOpen(false)
      navigate(`/simulations/${created.id}`)
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  })

  const deleteMutation = useMutation({
    mutationFn: (simId: string) => simulationService.remove(simId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['simulations', businessId] })
      pushToast({ variant: 'success', title: 'Scenario deleted' })
      setDeleteId(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const openWizard = () => {
    const initialTargets = targetOptions('supplier_shutdown')
    setStep(1)
    setName('')
    setDisruptionType('supplier_shutdown')
    setTargetId(initialTargets[0]?.id ?? '')
    setStartDay('1')
    setDurationDays(String(Math.min(7, snapshot?.business.horizon_days ?? 7)))
    setSeverity('1')
    setMultiplier('1.5')
    setFormError(null)
    setWizardOpen(true)
  }

  const validateAndAdvance = () => {
    if (!snapshot) return
    if (step === 1) {
      if (!name.trim()) return setFormError('Enter a scenario name.')
      setFormError(null)
      const opts = targetOptions(disruptionType)
      if (!opts.some((o) => o.id === targetId)) setTargetId(opts[0]?.id ?? '')
      setStep(2)
      return
    }
    if (step === 2) {
      const start = Number(startDay)
      const dur = Number(durationDays)
      if (!targetId) return setFormError('Select an affected entity from your business snapshot.')
      if (!Number.isInteger(start) || start < 1 || !Number.isInteger(dur) || dur < 1) {
        return setFormError('Start day and duration must be positive integers.')
      }
      if (start + dur - 1 > snapshot.business.horizon_days) {
        return setFormError(
          `Disruption ends on day ${start + dur - 1}, exceeding the ${snapshot.business.horizon_days}-day horizon.`,
        )
      }
      if (disruptionType === 'demand_surge') {
        const mult = Number(multiplier)
        if (!Number.isFinite(mult) || mult <= 1) {
          return setFormError('Demand multiplier must be strictly greater than 1.')
        }
      } else {
        const sev = Number(severity)
        if (!Number.isFinite(sev) || sev <= 0 || sev > 1) {
          return setFormError('Severity must be greater than 0 and at most 1.')
        }
      }
      setFormError(null)
      setStep(3)
    }
  }

  if (twinQuery.isLoading || simsQuery.isLoading) {
    return (
      <DashboardLayout>
        <Skeleton className="h-9 w-64 mb-4" />
        <Skeleton className="h-64 w-full" />
      </DashboardLayout>
    )
  }

  if (twinQuery.isError || simsQuery.isError || !snapshot) {
    return (
      <DashboardLayout>
        <ErrorState
          title="Could not load scenarios"
          message={getErrorMessage(twinQuery.error ?? simsQuery.error)}
          onRetry={() => {
            void twinQuery.refetch()
            void simsQuery.refetch()
          }}
        />
      </DashboardLayout>
    )
  }

  const sims = simsQuery.data ?? []

  return (
    <DashboardLayout>
      <PageHeader
        title="Disruption Scenarios"
        description={`Save hypothetical crisis scenarios against ${snapshot.business.name} (horizon: ${snapshot.business.horizon_days} days).`}
        breadcrumbs={
          <Link
            to={`/businesses/${snapshot.business.id}`}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {snapshot.business.name}
          </Link>
        }
        actions={
          <Button variant="accent" size="sm" onClick={openWizard}>
            <Plus className="h-3.5 w-3.5" />
            New Scenario
          </Button>
        }
      />

      <DataTable
        data={sims}
        rowKey={(s) => s.id}
        onRowClick={(s) => navigate(`/simulations/${s.id}`)}
        empty={
          <EmptyState
            icon={<Flame className="h-5 w-5" />}
            title="No disruption scenarios saved"
            description="Create a supplier shutdown, factory breakdown, or demand surge to capture a snapshot and evaluate impact."
            action={
              <Button variant="accent" size="sm" onClick={openWizard}>
                <Plus className="h-3.5 w-3.5" />
                Create Scenario
              </Button>
            }
          />
        }
        columns={[
          {
            key: 'name',
            header: 'Scenario',
            render: (s) => (
              <div>
                <p className="font-medium text-[#172B3A]">{s.name}</p>
                <p className="text-xs text-[#64748B]">Snapshot v{s.business_version}</p>
              </div>
            ),
          },
          {
            key: 'type',
            header: 'Disruption',
            render: (s) =>
              s.disruption ? (
                <div className="space-y-0.5">
                  <Badge variant="warning">{s.disruption.type.replaceAll('_', ' ')}</Badge>
                  <p className="text-xs text-[#64748B]">
                    Target: {lookups.disruptionTargetName(s.disruption)} · Days {s.disruption.start_day}–
                    {s.disruption.start_day + s.disruption.duration_days - 1}
                  </p>
                </div>
              ) : (
                <Badge variant="neutral">None</Badge>
              ),
          },
          { key: 'status', header: 'Status', render: (s) => <StatusBadge status={s.status} /> },
          {
            key: 'selected',
            header: 'Approved Plan',
            render: (s) =>
              s.selected_strategy_id ? (
                <Badge variant="success">Selected</Badge>
              ) : (
                <span className="text-xs text-[#94A3B8]">—</span>
              ),
          },
          { key: 'updated', header: 'Updated', render: (s) => <span className="text-xs text-[#64748B]">{formatRelativeTime(s.updated_at)}</span> },
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (s) => (
              <div className="inline-flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                <Button variant="ghost" size="xs" onClick={() => setDeleteId(s.id)} className="hover:text-[#B42318]">
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
                <Button variant="outline" size="xs" onClick={() => navigate(`/simulations/${s.id}`)}>
                  Open <ArrowRight className="h-3 w-3" />
                </Button>
              </div>
            ),
          },
        ]}
      />

      {/* 3-Step Scenario Creation Wizard Drawer */}
      <Drawer
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        title="New disruption scenario"
        description="Saving a scenario freezes a snapshot of the business. Execution happens separately."
        widthClass="max-w-xl"
        footer={
          <div className="flex w-full items-center justify-between">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setFormError(null)
                if (step === 1) setWizardOpen(false)
                else setStep((step - 1) as 1 | 2 | 3)
              }}
            >
              {step === 1 ? 'Cancel' : 'Back'}
            </Button>
            {step < 3 ? (
              <Button variant="primary" size="sm" onClick={validateAndAdvance}>
                Continue
              </Button>
            ) : (
              <Button
                variant="accent"
                size="sm"
                loading={createMutation.isPending}
                onClick={() => createMutation.mutate()}
              >
                Save Scenario
              </Button>
            )}
          </div>
        }
      >
        <div className="mb-5 flex items-center gap-2 text-xs">
          {[1, 2, 3].map((n) => (
            <div key={n} className="flex items-center gap-1.5 flex-1">
              <span
                className={cn(
                  'flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-semibold',
                  step > n && 'bg-[#168775] text-white',
                  step === n && 'bg-[#172B3A] text-white',
                  step < n && 'bg-[#E2E8F0] text-[#64748B]',
                )}
              >
                {step > n ? <Check className="h-3 w-3" /> : n}
              </span>
              <span className={step === n ? 'font-medium text-[#172B3A]' : 'text-[#64748B]'}>
                {n === 1 ? 'Type' : n === 2 ? 'Parameters' : 'Review'}
              </span>
              {n < 3 && <div className="h-px flex-1 bg-[#E1E6EB]" />}
            </div>
          ))}
        </div>

        {formError && <Alert variant="danger" className="mb-4">{formError}</Alert>}

        {step === 1 && (
          <div className="space-y-4">
            <Field label="Scenario name" htmlFor="sc-name" required>
              <Input
                id="sc-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Supplier A 7-day outage"
              />
            </Field>
            <div className="space-y-2">
              <p className="text-[13px] font-medium text-[#172B3A]">Disruption type</p>
              {(
                [
                  { id: 'supplier_shutdown', title: 'Supplier Shutdown', desc: 'Take a configured supplier offline or partially reduce supply capacity.' },
                  { id: 'factory_breakdown', title: 'Factory Breakdown', desc: 'Reduce or halt daily manufacturing output at a plant.' },
                  { id: 'demand_surge', title: 'Demand Surge', desc: 'Multiply customer order volume over a specified day window.' },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    setDisruptionType(opt.id)
                    setTargetId(targetOptions(opt.id)[0]?.id ?? '')
                  }}
                  className={cn(
                    'w-full rounded-lg border px-3.5 py-3 text-left transition-colors',
                    disruptionType === opt.id
                      ? 'border-[#168775] bg-[#EBF6F4]/60'
                      : 'border-[#E1E6EB] hover:bg-[#F9FAFB]',
                  )}
                >
                  <p className="text-[13.5px] font-semibold text-[#172B3A]">{opt.title}</p>
                  <p className="mt-0.5 text-xs text-[#64748B]">{opt.desc}</p>
                </button>
              ))}
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            {targetOptions(disruptionType).length === 0 && (
              <Alert variant="warning">
                No matching targets exist in this business snapshot. Add one in Operations Manager first.
              </Alert>
            )}
            <Field label="Affected target" htmlFor="sc-target" required>
              <Select id="sc-target" value={targetId} onChange={(e) => setTargetId(e.target.value)}>
                {targetOptions(disruptionType).map((t) => (
                  <option key={t.id} value={t.id}>{t.label}</option>
                ))}
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Start day" htmlFor="sc-start" hint="1-indexed" required>
                <Input id="sc-start" type="number" min={1} max={snapshot.business.horizon_days} value={startDay} onChange={(e) => setStartDay(e.target.value)} />
              </Field>
              <Field label="Duration (days)" htmlFor="sc-dur" hint={`Max end day: ${snapshot.business.horizon_days}`} required>
                <Input id="sc-dur" type="number" min={1} max={snapshot.business.horizon_days} value={durationDays} onChange={(e) => setDurationDays(e.target.value)} />
              </Field>
            </div>
            {disruptionType === 'demand_surge' ? (
              <Field label="Demand multiplier" htmlFor="sc-mult" hint="Must be strictly greater than 1 (e.g., 1.5 = +50%)." required>
                <Input id="sc-mult" type="number" min={1.01} step={0.1} value={multiplier} onChange={(e) => setMultiplier(e.target.value)} />
              </Field>
            ) : (
              <Field label="Severity" htmlFor="sc-sev" hint="Range (0, 1]. 1 = complete shutdown / outage." required>
                <Input id="sc-sev" type="number" min={0.05} max={1} step={0.05} value={severity} onChange={(e) => setSeverity(e.target.value)} />
              </Field>
            )}
          </div>
        )}

        {step === 3 && (
          <Surface className="divide-y divide-[#EEF1F5] text-[13px]">
            <div className="flex justify-between px-4 py-3">
              <span className="text-[#64748B]">Scenario name</span>
              <span className="font-medium text-[#172B3A]">{name.trim()}</span>
            </div>
            <div className="flex justify-between px-4 py-3">
              <span className="text-[#64748B]">Disruption type</span>
              <Badge variant="warning">{disruptionType.replaceAll('_', ' ')}</Badge>
            </div>
            <div className="flex justify-between px-4 py-3">
              <span className="text-[#64748B]">Target</span>
              <span className="font-medium text-[#172B3A]">
                {targetOptions(disruptionType).find((t) => t.id === targetId)?.label ?? targetId}
              </span>
            </div>
            <div className="flex justify-between px-4 py-3">
              <span className="text-[#64748B]">Window</span>
              <span className="tabular-nums text-[#172B3A]">
                Days {startDay}–{Number(startDay) + Number(durationDays) - 1} ({durationDays}d)
              </span>
            </div>
            <div className="flex justify-between px-4 py-3">
              <span className="text-[#64748B]">
                {disruptionType === 'demand_surge' ? 'Multiplier' : 'Severity'}
              </span>
              <span className="tabular-nums font-medium text-[#172B3A]">
                {disruptionType === 'demand_surge' ? `${multiplier}×` : `${Number(severity) * 100}% (${severity})`}
              </span>
            </div>
          </Surface>
        )}
      </Drawer>

      <ConfirmDialog
        open={Boolean(deleteId)}
        title="Delete scenario?"
        description="This removes the saved scenario and any linked recovery run history."
        confirmLabel="Delete scenario"
        loading={deleteMutation.isPending}
        onConfirm={() => deleteId && deleteMutation.mutate(deleteId)}
        onClose={() => setDeleteId(null)}
      />
    </DashboardLayout>
  )
}
