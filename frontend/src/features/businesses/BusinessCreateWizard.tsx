import { CreateDemoButton } from './CreateDemoButton'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Check } from 'lucide-react'
import { businessService } from '@/services/business.service'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader, Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { Field, Input, Select, Textarea } from '@/components/ui/Input'
import { Alert } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { formatInrFromPaise, inrToPaise } from '@/utils/money'
import { getErrorMessage } from '@/utils/errors'
import { cn } from '@/utils/cn'

type Step = 1 | 2 | 3

export function BusinessCreateWizard() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)

  const [step, setStep] = useState<Step>(1)
  const [name, setName] = useState('')
  const [notes, setNotes] = useState('')
  const [horizonDays, setHorizonDays] = useState('7')
  const [budgetInr, setBudgetInr] = useState('65000')
  const [objectiveMode, setObjectiveMode] = useState<'default' | 'custom'>('default')
  const [minFulfillmentPct, setMinFulfillmentPct] = useState('')
  const [maxSpendRatio, setMaxSpendRatio] = useState('')
  const [stepError, setStepError] = useState<string | null>(null)

  const createMutation = useMutation({
    mutationFn: () => {
      const budgetMinor = inrToPaise(budgetInr)
      const objective: Record<string, unknown> =
        objectiveMode === 'default'
          ? {}
          : {
              primary: 'maximize_fulfillment',
              secondary: 'minimize_emergency_spend',
              ...(minFulfillmentPct.trim() ? { target_fulfillment_pct: Number(minFulfillmentPct) } : {}),
            }
      const constraints: Record<string, unknown> = maxSpendRatio.trim()
        ? { max_emergency_budget_utilization_pct: Number(maxSpendRatio) }
        : {}

      // Explicitly never sends unsupported template_id or frontend-only notes field.
      return businessService.create({
        name: name.trim(),
        horizon_days: Number(horizonDays),
        emergency_budget_minor: budgetMinor,
        currency: 'INR',
        objective,
        constraints,
      })
    },
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ['businesses'] })
      pushToast({ variant: 'success', title: `Created "${created.name}"` })
      navigate(`/businesses/${created.id}`, { replace: true })
    },
    onError: (err) => {
      setStepError(getErrorMessage(err, 'Failed to create business.'))
    },
  })

  const validateStep1 = () => {
    const trimmed = name.trim()
    if (!trimmed) {
      setStepError('Enter a business name.')
      return false
    }
    if (trimmed.length > 120) {
      setStepError('Business name must be 120 characters or fewer.')
      return false
    }
    setStepError(null)
    return true
  }

  const validateStep2 = () => {
    const h = Number(horizonDays)
    if (!Number.isInteger(h) || h < 1 || h > 365) {
      setStepError('Simulation horizon must be a whole number from 1 to 365 days.')
      return false
    }
    try {
      inrToPaise(budgetInr)
    } catch (e) {
      setStepError(e instanceof Error ? e.message : 'Invalid emergency budget amount.')
      return false
    }
    setStepError(null)
    return true
  }

  const goNext = () => {
    if (step === 1 && validateStep1()) setStep(2)
    else if (step === 2 && validateStep2()) setStep(3)
  }

  let parsedBudgetPaise = 0
  try {
    parsedBudgetPaise = inrToPaise(budgetInr)
  } catch {
    parsedBudgetPaise = 0
  }

  const steps = [
    { num: 1, title: 'Business Details' },
    { num: 2, title: 'Simulation Settings' },
    { num: 3, title: 'Review & Create' },
  ] as const

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-2xl">
        <PageHeader
          title="Create Business"
          description="Set up a virtual manufacturing business before configuring its digital twin."
          breadcrumbs={
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to workspaces
            </button>
          }
        />

        {/* Stepper */}
        <div className="mb-6 flex items-center gap-2">
          {steps.map((s, idx) => (
            <div key={s.num} className="flex flex-1 items-center gap-2">
              <div className="flex items-center gap-2">
                <span
                  className={cn(
                    'flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold tabular-nums',
                    step > s.num && 'bg-[#168775] text-white',
                    step === s.num && 'bg-[#172B3A] text-white',
                    step < s.num && 'border border-[#CBD5E1] bg-white text-[#64748B]',
                  )}
                >
                  {step > s.num ? <Check className="h-3.5 w-3.5" /> : s.num}
                </span>
                <span
                  className={cn(
                    'text-[12.5px] font-medium whitespace-nowrap',
                    step === s.num ? 'text-[#172B3A]' : 'text-[#64748B]',
                  )}
                >
                  {s.title}
                </span>
              </div>
              {idx < steps.length - 1 && <div className="h-px flex-1 bg-[#E1E6EB]" />}
            </div>
          ))}
        </div>

        <Surface className="p-6">
          {stepError && (
            <Alert variant="danger" className="mb-5">
              {stepError}
            </Alert>
          )}

          {step === 1 && (
            <div className="space-y-5">
              <Field
                label="Business name"
                htmlFor="biz-name"
                hint="1–120 characters. Example: Apex Chair Works"
                required
              >
                <Input
                  id="biz-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Enter manufacturing business name"
                  maxLength={120}
                />
              </Field>

              <Field
                label="Local planning notes (optional)"
                htmlFor="biz-notes"
                hint="Draft notes are not sent to the backend business creation endpoint."
              >
                <Textarea
                  id="biz-notes"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="e.g., Synthetic 7-day chair production setup with primary supplier A and alternatives B, C."
                />
              </Field>

              <div className="rounded-lg border border-teal-200 bg-teal-50 p-4">
                <h3 className="text-sm font-semibold">Prefer a ready-made example?</h3>
                <p className="mb-3 mt-1 text-sm leading-5 text-slate-600">
                  Create a separate synthetic chair factory with three suppliers, 200 wood kits
                  and a seven-day supplier shutdown. This skips the form above.
                </p>
                <CreateDemoButton />
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Field
                  label="Simulation horizon (days)"
                  htmlFor="biz-horizon"
                  hint="Whole number between 1 and 365."
                  required
                >
                  <Input
                    id="biz-horizon"
                    type="number"
                    min={1}
                    max={365}
                    step={1}
                    value={horizonDays}
                    onChange={(e) => setHorizonDays(e.target.value)}
                  />
                </Field>

                <Field label="Currency" htmlFor="biz-currency" hint="V1 standard currency">
                  <Input id="biz-currency" value="INR (stored as integer paise)" disabled />
                </Field>
              </div>

              <Field
                label="Emergency procurement budget (INR)"
                htmlFor="biz-budget"
                hint={`Converted to ${parsedBudgetPaise.toLocaleString('en-IN')} paise on submit. Zero is valid.`}
                required
              >
                <Input
                  id="biz-budget"
                  type="text"
                  inputMode="decimal"
                  value={budgetInr}
                  onChange={(e) => setBudgetInr(e.target.value)}
                  placeholder="65000"
                />
              </Field>

              <div className="border-t border-[#EEF1F5] pt-4 space-y-3">
                <Field label="Optimization objective" htmlFor="biz-obj">
                  <Select
                    id="biz-obj"
                    value={objectiveMode}
                    onChange={(e) => setObjectiveMode(e.target.value as 'default' | 'custom')}
                  >
                    <option value="default">
                      Backend default (Maximize fulfillment, then minimize emergency spend)
                    </option>
                    <option value="custom">Specify optional objective metadata</option>
                  </Select>
                </Field>

                {objectiveMode === 'custom' && (
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <Field label="Target fulfillment (%)" htmlFor="biz-target-pct" hint="Optional metadata">
                      <Input
                        id="biz-target-pct"
                        type="number"
                        min={0}
                        max={100}
                        value={minFulfillmentPct}
                        onChange={(e) => setMinFulfillmentPct(e.target.value)}
                        placeholder="95"
                      />
                    </Field>
                    <Field label="Max budget utilization (%)" htmlFor="biz-max-util" hint="Optional constraint">
                      <Input
                        id="biz-max-util"
                        type="number"
                        min={0}
                        max={100}
                        value={maxSpendRatio}
                        onChange={(e) => setMaxSpendRatio(e.target.value)}
                        placeholder="100"
                      />
                    </Field>
                  </div>
                )}
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <p className="text-[13px] text-[#64748B]">
                Review the exact configuration that will be submitted to <code className="rounded bg-[#F1F5F9] px-1 py-0.5 text-xs">POST /api/v1/businesses</code>.
              </p>

              <dl className="divide-y divide-[#EEF1F5] rounded-lg border border-[#E1E6EB] text-[13px]">
                <div className="flex justify-between px-4 py-3">
                  <dt className="text-[#64748B]">Business name</dt>
                  <dd className="font-medium text-[#172B3A]">{name.trim()}</dd>
                </div>
                <div className="flex justify-between px-4 py-3">
                  <dt className="text-[#64748B]">Simulation horizon</dt>
                  <dd className="font-medium tabular-nums text-[#172B3A]">{horizonDays} days</dd>
                </div>
                <div className="flex justify-between px-4 py-3">
                  <dt className="text-[#64748B]">Emergency budget</dt>
                  <dd className="font-medium tabular-nums text-[#172B3A]">
                    {formatInrFromPaise(parsedBudgetPaise)}{' '}
                    <span className="text-xs font-normal text-[#64748B]">
                      ({parsedBudgetPaise.toLocaleString('en-IN')} paise)
                    </span>
                  </dd>
                </div>
                <div className="flex justify-between px-4 py-3">
                  <dt className="text-[#64748B]">Currency</dt>
                  <dd className="font-medium text-[#172B3A]">INR</dd>
                </div>
                <div className="flex justify-between px-4 py-3">
                  <dt className="text-[#64748B]">Objective</dt>
                  <dd className="text-[#172B3A]">
                    {objectiveMode === 'default'
                      ? 'Default (maximize fulfillment → minimize spend)'
                      : 'Custom metadata included'}
                  </dd>
                </div>
              </dl>
            </div>
          )}

          <div className="mt-6 flex items-center justify-between border-t border-[#E1E6EB] pt-4">
            <Button
              variant="outline"
              onClick={() => {
                setStepError(null)
                if (step === 1) navigate('/dashboard')
                else setStep((step - 1) as Step)
              }}
            >
              <ArrowLeft className="h-4 w-4" />
              {step === 1 ? 'Cancel' : 'Back'}
            </Button>

            {step < 3 ? (
              <Button variant="primary" onClick={goNext}>
                Continue
                <ArrowRight className="h-4 w-4" />
              </Button>
            ) : (
              <Button
                variant="accent"
                loading={createMutation.isPending}
                onClick={() => createMutation.mutate()}
              >
                Create Business
              </Button>
            )}
          </div>
        </Surface>
      </div>
    </DashboardLayout>
  )
}
