import { CreateDemoButton } from '@/features/businesses/CreateDemoButton'
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Plus,
  Search,
  Building2,
  ArrowRight,
  Trash2,
  Pencil,
  Calendar,
  Wallet,
  Layers,
  FlaskConical,
} from 'lucide-react'
import { businessService } from '@/services/business.service'
import type { Business } from '@/types/business'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader, Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { Input, Field } from '@/components/ui/Input'
import { Badge } from '@/components/ui/Badge'
import { ConfirmDialog, EmptyState, ErrorState, Skeleton } from '@/components/ui/Feedback'
import { Modal } from '@/components/ui/Overlay'
import { useUIStore } from '@/hooks/use-ui-store'
import { formatInrFromPaise, formatPaiseInputValue, inrToPaise } from '@/utils/money'
import { formatDateTime, formatRelativeTime } from '@/utils/format'
import { getErrorMessage } from '@/utils/errors'

export function DashboardPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const [search, setSearch] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<Business | null>(null)
  const [editTarget, setEditTarget] = useState<Business | null>(null)
  const [editName, setEditName] = useState('')
  const [editHorizon, setEditHorizon] = useState('')
  const [editBudgetInr, setEditBudgetInr] = useState('')
  const [editError, setEditError] = useState<string | null>(null)

  const businessesQuery = useQuery({
    queryKey: ['businesses'],
    queryFn: ({ signal }) => businessService.list(signal),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => businessService.remove(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['businesses'] })
      pushToast({ variant: 'success', title: 'Business deleted' })
      setDeleteTarget(null)
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Unable to delete business',
        description: getErrorMessage(err),
      })
    },
  })

  const updateMutation = useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: Parameters<typeof businessService.update>[1] }) =>
      businessService.update(id, patch),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['businesses'] })
      pushToast({ variant: 'success', title: 'Business updated' })
      setEditTarget(null)
    },
    onError: (err) => {
      setEditError(getErrorMessage(err, 'Failed to update business.'))
    },
  })

  const filtered = useMemo(() => {
    const items = businessesQuery.data ?? []
    const q = search.trim().toLowerCase()
    if (!q) return items
    return items.filter(
      (b) => b.name.toLowerCase().includes(q) || b.id.toLowerCase().includes(q),
    )
  }, [businessesQuery.data, search])

  const openEdit = (b: Business) => {
    setEditTarget(b)
    setEditName(b.name)
    setEditHorizon(String(b.horizon_days))
    setEditBudgetInr(formatPaiseInputValue(b.emergency_budget_minor))
    setEditError(null)
  }

  const submitEdit = () => {
    if (!editTarget) return
    setEditError(null)
    const name = editName.trim()
    const horizon = Number(editHorizon)
    if (!name || name.length > 120) {
      setEditError('Business name must be 1–120 characters.')
      return
    }
    if (!Number.isInteger(horizon) || horizon < 1 || horizon > 365) {
      setEditError('Horizon must be a whole number from 1 to 365 days.')
      return
    }
    let budgetPaise: number
    try {
      budgetPaise = inrToPaise(editBudgetInr)
    } catch (e) {
      setEditError(e instanceof Error ? e.message : 'Invalid budget amount.')
      return
    }

    const patch: Parameters<typeof businessService.update>[1] = {}
    if (name !== editTarget.name) patch.name = name
    if (horizon !== editTarget.horizon_days) patch.horizon_days = horizon
    if (budgetPaise !== editTarget.emergency_budget_minor) patch.emergency_budget_minor = budgetPaise

    if (Object.keys(patch).length === 0) {
      setEditTarget(null)
      return
    }
    updateMutation.mutate({ id: editTarget.id, patch })
  }

  const totalCount = businessesQuery.data?.length ?? 0
  const mostRecent = businessesQuery.data?.[0]

  return (
    <DashboardLayout>
      <PageHeader
        title="Workspaces"
        description="Manage your virtual manufacturing businesses and open disruption labs."
        actions={
          <>
            <CreateDemoButton />
            <Button variant="primary" onClick={() => navigate('/businesses/new')}>
              <Plus className="h-4 w-4" />
              New Business
            </Button>
          </>
        }
      />

      {/* Compact factual summary strip */}
      <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Surface className="px-4 py-3.5">
          <p className="text-[11.5px] font-medium uppercase tracking-[0.04em] text-[#64748B]">
            Total Businesses
          </p>
          <p className="mt-1 text-[22px] font-semibold tabular-nums text-[#172B3A]">
            {businessesQuery.isLoading ? '—' : totalCount}
          </p>
        </Surface>
        <Surface className="px-4 py-3.5">
          <p className="text-[11.5px] font-medium uppercase tracking-[0.04em] text-[#64748B]">
            Most Recently Updated
          </p>
          <p className="mt-1 truncate text-[15px] font-semibold text-[#172B3A]">
            {mostRecent ? mostRecent.name : 'None yet'}
          </p>
          <p className="text-xs text-[#64748B]">
            {mostRecent ? formatRelativeTime(mostRecent.updated_at) : 'Create a workspace to begin'}
          </p>
        </Surface>
        <Surface className="px-4 py-3.5">
          <p className="text-[11.5px] font-medium uppercase tracking-[0.04em] text-[#64748B]">
            Simulation Standard
          </p>
          <div className="mt-1 flex items-center gap-2">
            <span className="text-[15px] font-semibold text-[#172B3A]">INR (paise)</span>
            <Badge variant="teal">Deterministic</Badge>
          </div>
          <p className="text-xs text-[#64748B]">Discrete day-based modeling</p>
        </Surface>
      </div>

      {/* Toolbar */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94A3B8]" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search businesses by name…"
            className="pl-9"
            aria-label="Search businesses"
          />
        </div>
        {search && (
          <p className="text-xs text-[#64748B]">
            Showing {filtered.length} of {totalCount}
          </p>
        )}
      </div>

      {/* Content states */}
      {businessesQuery.isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <Surface key={i} className="p-5 space-y-4">
              <Skeleton className="h-5 w-2/3" />
              <Skeleton className="h-4 w-1/3" />
              <div className="grid grid-cols-2 gap-3 pt-2">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
              <Skeleton className="h-8 w-full" />
            </Surface>
          ))}
        </div>
      ) : businessesQuery.isError ? (
        <ErrorState
          title="Could not load businesses"
          message={getErrorMessage(businessesQuery.error)}
          onRetry={() => void businessesQuery.refetch()}
        />
      ) : totalCount === 0 ? (
        <div className="space-y-4">
          <EmptyState
            icon={<Building2 className="h-5 w-5" />}
            title="No manufacturing businesses yet"
            description="Create your first virtual business to configure suppliers, products, factories, warehouses, and customer demand."
            action={
              <Button variant="primary" onClick={() => navigate('/businesses/new')}>
                <Plus className="h-4 w-4" />
                Create your first business
              </Button>
            }
          />
          <Surface className="p-5">
            <div className="flex items-start gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[#EBF6F4] text-[#168775]">
                <FlaskConical className="h-4 w-4" />
              </div>
              <div>
                <h3 className="text-[14px] font-semibold text-[#172B3A]">Getting started workflow</h3>
                <ol className="mt-2 grid grid-cols-1 gap-2 text-[13px] text-[#64748B] sm:grid-cols-3">
                  <li>
                    <strong className="text-[#172B3A]">1. Configure twin:</strong> Add materials, suppliers, BOM, factories, warehouses & orders.
                  </li>
                  <li>
                    <strong className="text-[#172B3A]">2. Inject disruption:</strong> Create a supplier shutdown, factory breakdown, or demand surge.
                  </li>
                  <li>
                    <strong className="text-[#172B3A]">3. Validate recovery:</strong> Run five-agent orchestration and compare ranked deterministic plans.
                  </li>
                </ol>
              </div>
            </div>
          </Surface>
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<Search className="h-5 w-5" />}
          title="No matching businesses"
          description={`No workspace matched "${search}". Try a different search term.`}
          action={
            <Button variant="outline" size="sm" onClick={() => setSearch('')}>
              Clear search
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((business) => (
            <Surface
              key={business.id}
              className="flex flex-col p-5 transition-colors hover:border-[#CBD5E1]"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <Link
                    to={`/businesses/${business.id}`}
                    className="block truncate text-[15.5px] font-semibold text-[#172B3A] hover:text-[#168775]"
                  >
                    {business.name}
                  </Link>
                  <p className="mt-0.5 text-xs text-[#64748B]" title={formatDateTime(business.updated_at)}>
                    Updated {formatRelativeTime(business.updated_at)}
                  </p>
                </div>
                <Badge variant="neutral">v{business.version}</Badge>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-2.5 border-y border-[#EEF1F5] py-3 text-[12.5px]">
                <div className="flex items-center gap-2 text-[#475569]">
                  <Calendar className="h-3.5 w-3.5 text-[#94A3B8]" />
                  <span className="tabular-nums">{business.horizon_days} days</span>
                </div>
                <div className="flex items-center gap-2 text-[#475569]">
                  <Layers className="h-3.5 w-3.5 text-[#94A3B8]" />
                  <span>{business.currency}</span>
                </div>
                <div className="col-span-2 flex items-center gap-2 text-[#172B3A]">
                  <Wallet className="h-3.5 w-3.5 text-[#168775]" />
                  <span className="text-[#64748B]">Emergency budget:</span>
                  <span className="font-semibold tabular-nums">
                    {formatInrFromPaise(business.emergency_budget_minor)}
                  </span>
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1">
                  <Button
                    variant="ghost"
                    size="xs"
                    onClick={() => openEdit(business)}
                    aria-label={`Edit ${business.name}`}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="xs"
                    onClick={() => setDeleteTarget(business)}
                    aria-label={`Delete ${business.name}`}
                    className="hover:text-[#B42318]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>

                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => navigate(`/businesses/${business.id}`)}
                >
                  Open
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </Surface>
          ))}
        </div>
      )}

      {/* Edit business modal */}
      <Modal
        open={Boolean(editTarget)}
        onClose={() => setEditTarget(null)}
        title="Edit business settings"
        description="Updates increment the business version. Existing simulation snapshots remain unchanged."
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setEditTarget(null)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" loading={updateMutation.isPending} onClick={submitEdit}>
              Save changes
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {editError && <p className="rounded-md bg-[#FDF0EF] px-3 py-2 text-xs text-[#B42318]">{editError}</p>}
          <Field label="Business name" htmlFor="edit-biz-name" required>
            <Input id="edit-biz-name" value={editName} onChange={(e) => setEditName(e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Horizon (days)" htmlFor="edit-biz-horizon" hint="1–365" required>
              <Input
                id="edit-biz-horizon"
                type="number"
                min={1}
                max={365}
                value={editHorizon}
                onChange={(e) => setEditHorizon(e.target.value)}
              />
            </Field>
            <Field label="Emergency budget (INR)" htmlFor="edit-biz-budget" required>
              <Input
                id="edit-biz-budget"
                type="text"
                inputMode="decimal"
                value={editBudgetInr}
                onChange={(e) => setEditBudgetInr(e.target.value)}
              />
            </Field>
          </div>
        </div>
      </Modal>

      {/* Delete confirmation */}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete "${deleteTarget?.name ?? ''}"?`}
        description="All materials, suppliers, products, factories, warehouses, orders, connections, and saved simulations in this business will be permanently removed."
        confirmLabel="Delete business"
        loading={deleteMutation.isPending}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id)
        }}
        onClose={() => setDeleteTarget(null)}
      />
    </DashboardLayout>
  )
}
