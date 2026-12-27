import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Pencil, Trash2 } from 'lucide-react'
import type { BusinessSnapshot, Factory, Warehouse, Order, DemandType } from '@/types/business'
import { businessService } from '@/services/business.service'
import { Button } from '@/components/ui/Button'
import { DataTable } from '@/components/ui/DataTable'
import { Input, Field, Select } from '@/components/ui/Input'
import { Badge } from '@/components/ui/Badge'
import { Drawer } from '@/components/ui/Overlay'
import { Alert, ConfirmDialog, EmptyState } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { formatInrFromPaise, formatPaiseInputValue, inrToPaise } from '@/utils/money'
import { getErrorMessage } from '@/utils/errors'

// ================ FACTORIES ================
export function FactoriesTab({ snapshot }: { snapshot: BusinessSnapshot }) {
  const businessId = snapshot.business.id
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Factory | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Factory | null>(null)
  const [name, setName] = useState('')
  const [productId, setProductId] = useState('')
  const [capacity, setCapacity] = useState('100')
  const [opCostInr, setOpCostInr] = useState('0')
  const [formError, setFormError] = useState<string | null>(null)

  const prodMap = new Map(snapshot.products.map((p) => [p.id, p.name]))
  const invalidate = () => void qc.invalidateQueries({ queryKey: ['twin', businessId] })

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = {
        name: name.trim(),
        product_id: productId,
        capacity_per_day: Number(capacity),
        operating_cost_minor: inrToPaise(opCostInr),
      }
      if (!editing) return businessService.createFactory(businessId, payload)
      const patch: Partial<typeof payload> = {}
      if (payload.name !== editing.name) patch.name = payload.name
      if (payload.product_id !== editing.product_id) patch.product_id = payload.product_id
      if (payload.capacity_per_day !== editing.capacity_per_day) patch.capacity_per_day = payload.capacity_per_day
      if (payload.operating_cost_minor !== editing.operating_cost_minor) patch.operating_cost_minor = payload.operating_cost_minor
      return businessService.updateFactory(businessId, editing.id, patch)
    },
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: editing ? 'Factory updated' : 'Factory created' })
      setDrawerOpen(false)
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => businessService.deleteFactory(businessId, id),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Factory deleted' })
      setDeleteTarget(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const openCreate = () => {
    setEditing(null)
    setName('')
    setProductId(snapshot.products[0]?.id ?? '')
    setCapacity('100')
    setOpCostInr('0')
    setFormError(null)
    setDrawerOpen(true)
  }

  return (
    <div className="space-y-4">
      {snapshot.products.length === 0 && (
        <Alert variant="warning">Create at least one product before adding factories.</Alert>
      )}
      <div className="flex justify-end">
        <Button variant="primary" size="sm" onClick={openCreate} disabled={snapshot.products.length === 0}>
          <Plus className="h-3.5 w-3.5" /> Add Factory
        </Button>
      </div>
      <DataTable
        data={snapshot.factories}
        rowKey={(f) => f.id}
        empty={<EmptyState title="No factories configured" description="Add production plants with daily capacity and unit operating cost." />}
        columns={[
          { key: 'name', header: 'Factory', render: (f) => <span className="font-medium">{f.name}</span> },
          { key: 'product', header: 'Product', render: (f) => prodMap.get(f.product_id) ?? f.product_id.slice(0, 8) },
          { key: 'cap', header: 'Capacity / day', align: 'right', render: (f) => <span className="tabular-nums">{f.capacity_per_day}</span> },
          { key: 'cost', header: 'Operating cost / unit', align: 'right', render: (f) => <span className="tabular-nums">{formatInrFromPaise(f.operating_cost_minor)}</span> },
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (f) => (
              <div className="inline-flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="xs"
                  onClick={() => {
                    setEditing(f)
                    setName(f.name)
                    setProductId(f.product_id)
                    setCapacity(String(f.capacity_per_day))
                    setOpCostInr(formatPaiseInputValue(f.operating_cost_minor))
                    setFormError(null)
                    setDrawerOpen(true)
                  }}
                >
                  <Pencil className="h-3.5 w-3.5" />
                </Button>
                <Button variant="ghost" size="xs" onClick={() => setDeleteTarget(f)} className="hover:text-[#B42318]">
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            ),
          },
        ]}
      />

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={editing ? 'Edit factory' : 'Add factory'}
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setDrawerOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              size="sm"
              loading={saveMutation.isPending}
              onClick={() => {
                if (!name.trim() || !productId) return setFormError('Name and product are required.')
                if (!Number.isInteger(Number(capacity)) || Number(capacity) < 0) return setFormError('Capacity must be a non-negative integer.')
                try { inrToPaise(opCostInr) } catch (e) { return setFormError(e instanceof Error ? e.message : 'Invalid cost.') }
                setFormError(null)
                saveMutation.mutate()
              }}
            >
              {editing ? 'Save changes' : 'Create factory'}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {formError && <Alert variant="danger">{formError}</Alert>}
          <Field label="Factory name" htmlFor="fac-name" required>
            <Input id="fac-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Plant" />
          </Field>
          <Field label="Product manufactured" htmlFor="fac-prod" required>
            <Select id="fac-prod" value={productId} onChange={(e) => setProductId(e.target.value)}>
              {snapshot.products.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </Select>
          </Field>
          <Field label="Daily production capacity" htmlFor="fac-cap" required>
            <Input id="fac-cap" type="number" min={0} step={1} value={capacity} onChange={(e) => setCapacity(e.target.value)} />
          </Field>
          <Field label="Operating cost per unit (INR)" htmlFor="fac-cost" hint="Zero is valid for baseline fixtures." required>
            <Input id="fac-cost" type="text" inputMode="decimal" value={opCostInr} onChange={(e) => setOpCostInr(e.target.value)} />
          </Field>
        </div>
      </Drawer>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete factory "${deleteTarget?.name ?? ''}"?`}
        description="This removes the factory from your business configuration."
        confirmLabel="Delete"
        loading={deleteMutation.isPending}
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}

// ================ WAREHOUSES & INVENTORY ================
export function WarehousesTab({ snapshot }: { snapshot: BusinessSnapshot }) {
  const businessId = snapshot.business.id
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Warehouse | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Warehouse | null>(null)
  const [name, setName] = useState('')
  const [storageLimit, setStorageLimit] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  const [invWarehouseId, setInvWarehouseId] = useState<string | null>(null)
  const [rawMatId, setRawMatId] = useState('')
  const [rawQty, setRawQty] = useState('0')
  const [finProdId, setFinProdId] = useState('')
  const [finQty, setFinQty] = useState('0')
  const [invError, setInvError] = useState<string | null>(null)

  const matMap = new Map(snapshot.materials.map((m) => [m.id, m]))
  const prodMap = new Map(snapshot.products.map((p) => [p.id, p]))
  const invalidate = () => void qc.invalidateQueries({ queryKey: ['twin', businessId] })

  const saveWarehouse = useMutation({
    mutationFn: () => {
      const limitVal = storageLimit.trim() === '' ? null : Number(storageLimit)
      if (!editing) return businessService.createWarehouse(businessId, { name: name.trim(), storage_limit: limitVal })
      const patch: { name?: string; storage_limit?: number | null } = {}
      if (name.trim() !== editing.name) patch.name = name.trim()
      if (limitVal !== editing.storage_limit) patch.storage_limit = limitVal
      return businessService.updateWarehouse(businessId, editing.id, patch)
    },
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: editing ? 'Warehouse updated' : 'Warehouse created' })
      setDrawerOpen(false)
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  })

  const deleteWarehouse = useMutation({
    mutationFn: (id: string) => businessService.deleteWarehouse(businessId, id),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Warehouse deleted' })
      setDeleteTarget(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const addRaw = useMutation({
    mutationFn: () =>
      businessService.createRawInventory(businessId, invWarehouseId!, {
        material_id: rawMatId,
        quantity: Number(rawQty),
      }),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Raw inventory added' })
      setInvError(null)
    },
    onError: (err) => setInvError(getErrorMessage(err)),
  })

  const updateRaw = useMutation({
    mutationFn: ({ matId, quantity }: { matId: string; quantity: number }) =>
      businessService.updateRawInventory(businessId, invWarehouseId!, matId, { quantity }),
    onSuccess: () => { invalidate(); setInvError(null) },
    onError: (err) => setInvError(getErrorMessage(err)),
  })

  const deleteRaw = useMutation({
    mutationFn: (matId: string) => businessService.deleteRawInventory(businessId, invWarehouseId!, matId),
    onSuccess: () => invalidate(),
    onError: (err) => setInvError(getErrorMessage(err)),
  })

  const addFin = useMutation({
    mutationFn: () =>
      businessService.createFinishedInventory(businessId, invWarehouseId!, {
        product_id: finProdId,
        quantity: Number(finQty),
      }),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Finished inventory added' })
      setInvError(null)
    },
    onError: (err) => setInvError(getErrorMessage(err)),
  })

  const updateFin = useMutation({
    mutationFn: ({ prodId, quantity }: { prodId: string; quantity: number }) =>
      businessService.updateFinishedInventory(businessId, invWarehouseId!, prodId, { quantity }),
    onSuccess: () => { invalidate(); setInvError(null) },
    onError: (err) => setInvError(getErrorMessage(err)),
  })

  const deleteFin = useMutation({
    mutationFn: (prodId: string) => businessService.deleteFinishedInventory(businessId, invWarehouseId!, prodId),
    onSuccess: () => invalidate(),
    onError: (err) => setInvError(getErrorMessage(err)),
  })

  const activeWh = snapshot.warehouses.find((w) => w.id === invWarehouseId) ?? null
  const whRaw = snapshot.raw_inventory.filter((r) => r.warehouse_id === invWarehouseId)
  const whFin = snapshot.finished_inventory.filter((f) => f.warehouse_id === invWarehouseId)

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[13px] text-[#64748B]">
          Leave storage limit empty for unlimited capacity. Raw and finished units share combined storage limit.
        </p>
        <Button
          variant="primary"
          size="sm"
          onClick={() => {
            setEditing(null)
            setName('')
            setStorageLimit('')
            setFormError(null)
            setDrawerOpen(true)
          }}
        >
          <Plus className="h-3.5 w-3.5" /> Add Warehouse
        </Button>
      </div>

      <DataTable
        data={snapshot.warehouses}
        rowKey={(w) => w.id}
        empty={<EmptyState title="No warehouses configured" description="Create depots to track opening raw material and finished goods inventory." />}
        columns={[
          { key: 'name', header: 'Warehouse', render: (w) => <span className="font-medium">{w.name}</span> },
          {
            key: 'limit',
            header: 'Storage limit',
            align: 'right',
            render: (w) => (w.storage_limit === null ? <Badge variant="neutral">Unlimited</Badge> : <span className="tabular-nums">{w.storage_limit}</span>),
          },
          {
            key: 'raw',
            header: 'Raw Stock',
            align: 'right',
            render: (w) => {
              const total = snapshot.raw_inventory.filter((r) => r.warehouse_id === w.id).reduce((s, r) => s + r.quantity, 0)
              return <span className="tabular-nums">{total}</span>
            },
          },
          {
            key: 'fin',
            header: 'Finished Stock',
            align: 'right',
            render: (w) => {
              const total = snapshot.finished_inventory.filter((f) => f.warehouse_id === w.id).reduce((s, f) => s + f.quantity, 0)
              return <span className="tabular-nums">{total}</span>
            },
          },
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (w) => (
              <div className="inline-flex items-center gap-1">
                <Button
                  variant="outline"
                  size="xs"
                  onClick={() => {
                    setInvWarehouseId(w.id)
                    setRawMatId(snapshot.materials[0]?.id ?? '')
                    setFinProdId(snapshot.products[0]?.id ?? '')
                    setInvError(null)
                  }}
                >
                  Manage Stock
                </Button>
                <Button
                  variant="ghost"
                  size="xs"
                  onClick={() => {
                    setEditing(w)
                    setName(w.name)
                    setStorageLimit(w.storage_limit === null ? '' : String(w.storage_limit))
                    setFormError(null)
                    setDrawerOpen(true)
                  }}
                >
                  <Pencil className="h-3.5 w-3.5" />
                </Button>
                <Button variant="ghost" size="xs" onClick={() => setDeleteTarget(w)} className="hover:text-[#B42318]">
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            ),
          },
        ]}
      />

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={editing ? 'Edit warehouse' : 'Add warehouse'}
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setDrawerOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              size="sm"
              loading={saveWarehouse.isPending}
              onClick={() => {
                if (!name.trim()) return setFormError('Warehouse name is required.')
                if (storageLimit.trim() !== '' && (!Number.isInteger(Number(storageLimit)) || Number(storageLimit) < 0)) {
                  return setFormError('Storage limit must be a non-negative integer or blank for unlimited.')
                }
                setFormError(null)
                saveWarehouse.mutate()
              }}
            >
              {editing ? 'Save changes' : 'Create warehouse'}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {formError && <Alert variant="danger">{formError}</Alert>}
          <Field label="Warehouse name" htmlFor="wh-name" required>
            <Input id="wh-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Depot" />
          </Field>
          <Field label="Combined storage limit" htmlFor="wh-limit" hint="Leave blank to allow unlimited storage (null).">
            <Input id="wh-limit" type="number" min={0} step={1} value={storageLimit} onChange={(e) => setStorageLimit(e.target.value)} placeholder="Unlimited" />
          </Field>
        </div>
      </Drawer>

      <Drawer
        open={Boolean(activeWh)}
        onClose={() => setInvWarehouseId(null)}
        title={`Inventory · ${activeWh?.name ?? ''}`}
        description="Raw material and finished product balances are tracked separately."
        widthClass="max-w-xl"
      >
        <div className="space-y-6">
          {invError && <Alert variant="danger">{invError}</Alert>}

          {/* Raw material inventory */}
          <div className="space-y-3">
            <h3 className="text-[13.5px] font-semibold text-[#172B3A]">Raw Material Inventory</h3>
            {whRaw.length > 0 && (
              <div className="divide-y divide-[#EEF1F5] rounded-lg border border-[#E1E6EB]">
                {whRaw.map((r) => (
                  <div key={r.material_id} className="flex items-center justify-between gap-2 px-3 py-2">
                    <span className="text-[13px] font-medium">{matMap.get(r.material_id)?.name ?? r.material_id}</span>
                    <div className="flex items-center gap-2">
                      <Input
                        type="number"
                        min={0}
                        step={1}
                        defaultValue={r.quantity}
                        className="w-24 h-8 text-right tabular-nums"
                        onBlur={(e) => {
                          const v = Number(e.target.value)
                          if (Number.isInteger(v) && v >= 0 && v !== r.quantity) updateRaw.mutate({ matId: r.material_id, quantity: v })
                        }}
                      />
                      <Button variant="ghost" size="xs" onClick={() => deleteRaw.mutate(r.material_id)} className="hover:text-[#B42318]"><Trash2 className="h-3.5 w-3.5" /></Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-end gap-2">
              <div className="flex-1 min-w-[160px]">
                <Field label="Material" htmlFor="raw-mat">
                  <Select id="raw-mat" value={rawMatId} onChange={(e) => setRawMatId(e.target.value)}>
                    {snapshot.materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
                  </Select>
                </Field>
              </div>
              <div className="w-28">
                <Field label="Quantity" htmlFor="raw-qty">
                  <Input id="raw-qty" type="number" min={0} step={1} value={rawQty} onChange={(e) => setRawQty(e.target.value)} />
                </Field>
              </div>
              <Button variant="outline" size="md" disabled={!rawMatId} loading={addRaw.isPending} onClick={() => addRaw.mutate()}>Add Raw</Button>
            </div>
          </div>

          {/* Finished product inventory */}
          <div className="border-t border-[#E1E6EB] pt-5 space-y-3">
            <h3 className="text-[13.5px] font-semibold text-[#172B3A]">Finished Product Inventory</h3>
            {whFin.length > 0 && (
              <div className="divide-y divide-[#EEF1F5] rounded-lg border border-[#E1E6EB]">
                {whFin.map((f) => (
                  <div key={f.product_id} className="flex items-center justify-between gap-2 px-3 py-2">
                    <span className="text-[13px] font-medium">{prodMap.get(f.product_id)?.name ?? f.product_id}</span>
                    <div className="flex items-center gap-2">
                      <Input
                        type="number"
                        min={0}
                        step={1}
                        defaultValue={f.quantity}
                        className="w-24 h-8 text-right tabular-nums"
                        onBlur={(e) => {
                          const v = Number(e.target.value)
                          if (Number.isInteger(v) && v >= 0 && v !== f.quantity) updateFin.mutate({ prodId: f.product_id, quantity: v })
                        }}
                      />
                      <Button variant="ghost" size="xs" onClick={() => deleteFin.mutate(f.product_id)} className="hover:text-[#B42318]"><Trash2 className="h-3.5 w-3.5" /></Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-end gap-2">
              <div className="flex-1 min-w-[160px]">
                <Field label="Product" htmlFor="fin-prod">
                  <Select id="fin-prod" value={finProdId} onChange={(e) => setFinProdId(e.target.value)}>
                    {snapshot.products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </Select>
                </Field>
              </div>
              <div className="w-28">
                <Field label="Quantity" htmlFor="fin-qty">
                  <Input id="fin-qty" type="number" min={0} step={1} value={finQty} onChange={(e) => setFinQty(e.target.value)} />
                </Field>
              </div>
              <Button variant="outline" size="md" disabled={!finProdId} loading={addFin.isPending} onClick={() => addFin.mutate()}>Add Finished</Button>
            </div>
          </div>
        </div>
      </Drawer>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete warehouse "${deleteTarget?.name ?? ''}"?`}
        description="Inventory entries linked to this warehouse will also be removed."
        confirmLabel="Delete"
        loading={deleteWarehouse.isPending}
        onConfirm={() => deleteTarget && deleteWarehouse.mutate(deleteTarget.id)}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}

// ================ CUSTOMER ORDERS ================
export function OrdersTab({ snapshot }: { snapshot: BusinessSnapshot }) {
  const businessId = snapshot.business.id
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Order | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Order | null>(null)
  const [name, setName] = useState('')
  const [productId, setProductId] = useState('')
  const [quantity, setQuantity] = useState('100')
  const [demandType, setDemandType] = useState<DemandType>('daily')
  const [dueDay, setDueDay] = useState('')
  const [priority, setPriority] = useState('1')
  const [formError, setFormError] = useState<string | null>(null)

  const prodMap = new Map(snapshot.products.map((p) => [p.id, p.name]))
  const invalidate = () => void qc.invalidateQueries({ queryKey: ['twin', businessId] })

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = {
        name: name.trim(),
        product_id: productId,
        quantity: Number(quantity),
        demand_type: demandType,
        due_day: demandType === 'once' ? Number(dueDay) : null,
        priority: Number(priority),
      }
      if (!editing) return businessService.createOrder(businessId, payload)
      const patch: Partial<typeof payload> = {}
      if (payload.name !== editing.name) patch.name = payload.name
      if (payload.product_id !== editing.product_id) patch.product_id = payload.product_id
      if (payload.quantity !== editing.quantity) patch.quantity = payload.quantity
      if (payload.demand_type !== editing.demand_type) patch.demand_type = payload.demand_type
      if (payload.due_day !== editing.due_day) patch.due_day = payload.due_day
      if (payload.priority !== editing.priority) patch.priority = payload.priority
      return businessService.updateOrder(businessId, editing.id, patch)
    },
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: editing ? 'Order updated' : 'Order created' })
      setDrawerOpen(false)
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => businessService.deleteOrder(businessId, id),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Order deleted' })
      setDeleteTarget(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const openCreate = () => {
    setEditing(null)
    setName('')
    setProductId(snapshot.products[0]?.id ?? '')
    setQuantity('100')
    setDemandType('daily')
    setDueDay('')
    setPriority('1')
    setFormError(null)
    setDrawerOpen(true)
  }

  return (
    <div className="space-y-4">
      {snapshot.products.length === 0 && (
        <Alert variant="warning">Create at least one product before adding customer orders.</Alert>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] text-[#64748B]">
          Lower numerical priority is served first (e.g. priority 1 before priority 2).
        </p>
        <Button variant="primary" size="sm" onClick={openCreate} disabled={snapshot.products.length === 0}>
          <Plus className="h-3.5 w-3.5" /> Add Order
        </Button>
      </div>

      <DataTable
        data={snapshot.orders}
        rowKey={(o) => o.id}
        empty={<EmptyState title="No customer orders configured" description="Add daily or one-time customer demand orders." />}
        columns={[
          { key: 'name', header: 'Order / Customer', render: (o) => <span className="font-medium">{o.name}</span> },
          { key: 'product', header: 'Product', render: (o) => prodMap.get(o.product_id) ?? o.product_id.slice(0, 8) },
          { key: 'qty', header: 'Quantity', align: 'right', render: (o) => <span className="tabular-nums">{o.quantity}</span> },
          {
            key: 'type',
            header: 'Schedule',
            render: (o) => (
              <Badge variant={o.demand_type === 'daily' ? 'running' : 'neutral'}>
                {o.demand_type === 'daily' ? 'Daily' : `Once · Day ${o.due_day ?? '—'}`}
              </Badge>
            ),
          },
          { key: 'prio', header: 'Priority', align: 'right', render: (o) => <span className="tabular-nums font-medium">P{o.priority}</span> },
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (o) => (
              <div className="inline-flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="xs"
                  onClick={() => {
                    setEditing(o)
                    setName(o.name)
                    setProductId(o.product_id)
                    setQuantity(String(o.quantity))
                    setDemandType(o.demand_type)
                    setDueDay(o.due_day === null ? '' : String(o.due_day))
                    setPriority(String(o.priority))
                    setFormError(null)
                    setDrawerOpen(true)
                  }}
                >
                  <Pencil className="h-3.5 w-3.5" />
                </Button>
                <Button variant="ghost" size="xs" onClick={() => setDeleteTarget(o)} className="hover:text-[#B42318]">
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            ),
          },
        ]}
      />

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={editing ? 'Edit customer order' : 'Add customer order'}
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setDrawerOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              size="sm"
              loading={saveMutation.isPending}
              onClick={() => {
                if (!name.trim() || !productId) return setFormError('Name and product are required.')
                if (!Number.isInteger(Number(quantity)) || Number(quantity) < 1) return setFormError('Quantity must be a positive integer.')
                if (demandType === 'once' && (!Number.isInteger(Number(dueDay)) || Number(dueDay) < 1)) {
                  return setFormError('One-time orders require a positive due day.')
                }
                if (!Number.isInteger(Number(priority)) || Number(priority) < 0) return setFormError('Priority must be a non-negative integer.')
                setFormError(null)
                saveMutation.mutate()
              }}
            >
              {editing ? 'Save changes' : 'Create order'}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {formError && <Alert variant="danger">{formError}</Alert>}
          <Field label="Order / customer name" htmlFor="ord-name" required>
            <Input id="ord-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Retail" />
          </Field>
          <Field label="Product" htmlFor="ord-prod" required>
            <Select id="ord-prod" value={productId} onChange={(e) => setProductId(e.target.value)}>
              {snapshot.products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Quantity" htmlFor="ord-qty" required>
              <Input id="ord-qty" type="number" min={1} step={1} value={quantity} onChange={(e) => setQuantity(e.target.value)} />
            </Field>
            <Field label="Priority" htmlFor="ord-prio" hint="Lower = higher priority" required>
              <Input id="ord-prio" type="number" min={0} step={1} value={priority} onChange={(e) => setPriority(e.target.value)} />
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Demand type" htmlFor="ord-type" required>
              <Select id="ord-type" value={demandType} onChange={(e) => setDemandType(e.target.value as DemandType)}>
                <option value="daily">Daily recurring</option>
                <option value="once">One-time order</option>
              </Select>
            </Field>
            <Field label="Due day" htmlFor="ord-due" required={demandType === 'once'} hint={demandType === 'daily' ? 'Ignored for daily' : 'Day >= 1'}>
              <Input
                id="ord-due"
                type="number"
                min={1}
                step={1}
                disabled={demandType === 'daily'}
                value={demandType === 'daily' ? '' : dueDay}
                onChange={(e) => setDueDay(e.target.value)}
                placeholder={demandType === 'daily' ? 'N/A' : '1'}
              />
            </Field>
          </div>
        </div>
      </Drawer>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete order "${deleteTarget?.name ?? ''}"?`}
        description="This removes the customer order from your active business configuration."
        confirmLabel="Delete"
        loading={deleteMutation.isPending}
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}
