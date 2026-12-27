import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Pencil, Trash2, Search } from 'lucide-react'
import type { BusinessSnapshot, Material, Supplier, Product, BOMItem } from '@/types/business'
import { businessService } from '@/services/business.service'
import { Button } from '@/components/ui/Button'
import { DataTable } from '@/components/ui/DataTable'
import { Input, Field, Select } from '@/components/ui/Input'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Drawer } from '@/components/ui/Overlay'
import { Alert, ConfirmDialog, EmptyState } from '@/components/ui/Feedback'
import { useUIStore } from '@/hooks/use-ui-store'
import { formatInrFromPaise, formatPaiseInputValue, inrToPaise } from '@/utils/money'
import { getErrorMessage } from '@/utils/errors'

// ================ MATERIALS ================
export function MaterialsTab({ snapshot }: { snapshot: BusinessSnapshot }) {
  const businessId = snapshot.business.id
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const [search, setSearch] = useState('')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Material | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Material | null>(null)
  const [name, setName] = useState('')
  const [unit, setUnit] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  const invalidate = () => void qc.invalidateQueries({ queryKey: ['twin', businessId] })

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = { name: name.trim(), unit: unit.trim() }
      if (!editing) return businessService.createMaterial(businessId, payload)
      const patch: Partial<typeof payload> = {}
      if (payload.name !== editing.name) patch.name = payload.name
      if (payload.unit !== editing.unit) patch.unit = payload.unit
      return businessService.updateMaterial(businessId, editing.id, patch)
    },
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: editing ? 'Material updated' : 'Material created' })
      setDrawerOpen(false)
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => businessService.deleteMaterial(businessId, id),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Material deleted' })
      setDeleteTarget(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const openCreate = () => {
    setEditing(null)
    setName('')
    setUnit('')
    setFormError(null)
    setDrawerOpen(true)
  }

  const openEdit = (m: Material) => {
    setEditing(m)
    setName(m.name)
    setUnit(m.unit)
    setFormError(null)
    setDrawerOpen(true)
  }

  const submit = () => {
    if (!name.trim() || !unit.trim()) {
      setFormError('Both name and unit are required (1–120 characters).')
      return
    }
    if (editing && name.trim() === editing.name && unit.trim() === editing.unit) {
      setDrawerOpen(false)
      return
    }
    setFormError(null)
    saveMutation.mutate()
  }

  const rows = snapshot.materials.filter((m) =>
    m.name.toLowerCase().includes(search.trim().toLowerCase()) ||
    m.unit.toLowerCase().includes(search.trim().toLowerCase()),
  )

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#94A3B8]" />
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search materials…" className="pl-8" />
        </div>
        <Button variant="primary" size="sm" onClick={openCreate}>
          <Plus className="h-3.5 w-3.5" /> Add Material
        </Button>
      </div>

      <DataTable
        data={rows}
        rowKey={(r) => r.id}
        empty={
          <EmptyState
            title="No materials configured"
            description="Define raw materials (such as wood kits, steel sheets, or fasteners) before adding suppliers or BOM items."
            action={<Button variant="primary" size="sm" onClick={openCreate}><Plus className="h-3.5 w-3.5" />Add Material</Button>}
          />
        }
        columns={[
          { key: 'name', header: 'Name', render: (m) => <span className="font-medium">{m.name}</span> },
          { key: 'unit', header: 'Unit', render: (m) => <Badge variant="neutral">{m.unit}</Badge> },
          { key: 'id', header: 'Entity ID', render: (m) => <span className="font-mono text-xs text-[#64748B]">{m.id.slice(0, 8)}…</span> },
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (m) => (
              <div className="inline-flex items-center gap-1">
                <Button variant="ghost" size="xs" onClick={() => openEdit(m)} aria-label={`Edit ${m.name}`}><Pencil className="h-3.5 w-3.5" /></Button>
                <Button variant="ghost" size="xs" onClick={() => setDeleteTarget(m)} aria-label={`Delete ${m.name}`} className="hover:text-[#B42318]"><Trash2 className="h-3.5 w-3.5" /></Button>
              </div>
            ),
          },
        ]}
      />

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={editing ? 'Edit material' : 'Add material'}
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setDrawerOpen(false)}>Cancel</Button>
            <Button variant="primary" size="sm" loading={saveMutation.isPending} onClick={submit}>
              {editing ? 'Save changes' : 'Create material'}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {formError && <Alert variant="danger">{formError}</Alert>}
          <Field label="Material name" htmlFor="mat-name" required>
            <Input id="mat-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Wood" />
          </Field>
          <Field label="Unit of measure" htmlFor="mat-unit" hint="e.g., kit, kg, pcs" required>
            <Input id="mat-unit" value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="e.g., kit" />
          </Field>
        </div>
      </Drawer>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete material "${deleteTarget?.name ?? ''}"?`}
        description="Deleting may fail if suppliers, BOM entries, inventory, or edges reference this material."
        confirmLabel="Delete"
        loading={deleteMutation.isPending}
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}

// ================ SUPPLIERS ================
export function SuppliersTab({ snapshot }: { snapshot: BusinessSnapshot }) {
  const businessId = snapshot.business.id
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const [search, setSearch] = useState('')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Supplier | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Supplier | null>(null)

  const [name, setName] = useState('')
  const [materialId, setMaterialId] = useState('')
  const [capacity, setCapacity] = useState('100')
  const [unitCostInr, setUnitCostInr] = useState('100')
  const [leadTime, setLeadTime] = useState('1')
  const [isAvailable, setIsAvailable] = useState(true)
  const [isActive, setIsActive] = useState(true)
  const [formError, setFormError] = useState<string | null>(null)

  const matMap = new Map(snapshot.materials.map((m) => [m.id, m.name]))
  const invalidate = () => void qc.invalidateQueries({ queryKey: ['twin', businessId] })

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = {
        name: name.trim(),
        material_id: materialId,
        capacity_per_day: Number(capacity),
        unit_cost_minor: inrToPaise(unitCostInr),
        lead_time_days: Number(leadTime),
        is_available: isAvailable,
        is_active: isActive,
      }
      if (!editing) return businessService.createSupplier(businessId, payload)
      const patch: Partial<typeof payload> = {}
      if (payload.name !== editing.name) patch.name = payload.name
      if (payload.material_id !== editing.material_id) patch.material_id = payload.material_id
      if (payload.capacity_per_day !== editing.capacity_per_day) patch.capacity_per_day = payload.capacity_per_day
      if (payload.unit_cost_minor !== editing.unit_cost_minor) patch.unit_cost_minor = payload.unit_cost_minor
      if (payload.lead_time_days !== editing.lead_time_days) patch.lead_time_days = payload.lead_time_days
      if (payload.is_available !== editing.is_available) patch.is_available = payload.is_available
      if (payload.is_active !== editing.is_active) patch.is_active = payload.is_active
      return businessService.updateSupplier(businessId, editing.id, patch)
    },
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: editing ? 'Supplier updated' : 'Supplier created' })
      setDrawerOpen(false)
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => businessService.deleteSupplier(businessId, id),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Supplier deleted' })
      setDeleteTarget(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const openCreate = () => {
    setEditing(null)
    setName('')
    setMaterialId(snapshot.materials[0]?.id ?? '')
    setCapacity('100')
    setUnitCostInr('100')
    setLeadTime('1')
    setIsAvailable(true)
    setIsActive(true)
    setFormError(null)
    setDrawerOpen(true)
  }

  const openEdit = (s: Supplier) => {
    setEditing(s)
    setName(s.name)
    setMaterialId(s.material_id)
    setCapacity(String(s.capacity_per_day))
    setUnitCostInr(formatPaiseInputValue(s.unit_cost_minor))
    setLeadTime(String(s.lead_time_days))
    setIsAvailable(s.is_available)
    setIsActive(s.is_active)
    setFormError(null)
    setDrawerOpen(true)
  }

  const submit = () => {
    if (!name.trim() || !materialId) {
      setFormError('Supplier name and material are required.')
      return
    }
    if (!Number.isInteger(Number(capacity)) || Number(capacity) < 0) {
      setFormError('Daily capacity must be a non-negative integer.')
      return
    }
    if (!Number.isInteger(Number(leadTime)) || Number(leadTime) < 0) {
      setFormError('Lead time must be a non-negative integer (days).')
      return
    }
    try {
      inrToPaise(unitCostInr)
    } catch (e) {
      setFormError(e instanceof Error ? e.message : 'Invalid unit cost.')
      return
    }
    setFormError(null)
    saveMutation.mutate()
  }

  const rows = snapshot.suppliers.filter((s) =>
    s.name.toLowerCase().includes(search.trim().toLowerCase()),
  )

  return (
    <div className="space-y-4">
      {snapshot.materials.length === 0 && (
        <Alert variant="warning">Create at least one material before adding suppliers.</Alert>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#94A3B8]" />
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search suppliers…" className="pl-8" />
        </div>
        <Button variant="primary" size="sm" onClick={openCreate} disabled={snapshot.materials.length === 0}>
          <Plus className="h-3.5 w-3.5" /> Add Supplier
        </Button>
      </div>

      <DataTable
        data={rows}
        rowKey={(r) => r.id}
        empty={
          <EmptyState
            title="No suppliers configured"
            description="Add primary active suppliers and inactive backup suppliers to enable recovery modeling."
            action={
              snapshot.materials.length > 0 && (
                <Button variant="primary" size="sm" onClick={openCreate}><Plus className="h-3.5 w-3.5" />Add Supplier</Button>
              )
            }
          />
        }
        columns={[
          { key: 'name', header: 'Supplier', render: (s) => <span className="font-medium">{s.name}</span> },
          { key: 'material', header: 'Material', render: (s) => matMap.get(s.material_id) ?? s.material_id.slice(0, 8) },
          { key: 'cap', header: 'Capacity / day', align: 'right', render: (s) => <span className="tabular-nums">{s.capacity_per_day}</span> },
          { key: 'cost', header: 'Unit cost', align: 'right', render: (s) => <span className="tabular-nums">{formatInrFromPaise(s.unit_cost_minor)}</span> },
          { key: 'lead', header: 'Lead time', align: 'right', render: (s) => <span className="tabular-nums">{s.lead_time_days}d</span> },
          {
            key: 'status',
            header: 'Status',
            render: (s) => (
              <div className="flex flex-wrap gap-1.5">
                <StatusBadge status={s.is_available ? 'available' : 'unavailable'} />
                <Badge variant={s.is_active ? 'teal' : 'neutral'}>{s.is_active ? 'Primary' : 'Backup'}</Badge>
              </div>
            ),
          },
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (s) => (
              <div className="inline-flex items-center gap-1">
                <Button variant="ghost" size="xs" onClick={() => openEdit(s)} aria-label={`Edit ${s.name}`}><Pencil className="h-3.5 w-3.5" /></Button>
                <Button variant="ghost" size="xs" onClick={() => setDeleteTarget(s)} aria-label={`Delete ${s.name}`} className="hover:text-[#B42318]"><Trash2 className="h-3.5 w-3.5" /></Button>
              </div>
            ),
          },
        ]}
      />

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={editing ? 'Edit supplier' : 'Add supplier'}
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setDrawerOpen(false)}>Cancel</Button>
            <Button variant="primary" size="sm" loading={saveMutation.isPending} onClick={submit}>
              {editing ? 'Save changes' : 'Create supplier'}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {formError && <Alert variant="danger">{formError}</Alert>}
          <Field label="Supplier name" htmlFor="sup-name" required>
            <Input id="sup-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Supplier A" />
          </Field>
          <Field label="Material supplied" htmlFor="sup-mat" required>
            <Select id="sup-mat" value={materialId} onChange={(e) => setMaterialId(e.target.value)}>
              {snapshot.materials.map((m) => (
                <option key={m.id} value={m.id}>{m.name} ({m.unit})</option>
              ))}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Daily capacity" htmlFor="sup-cap" required>
              <Input id="sup-cap" type="number" min={0} step={1} value={capacity} onChange={(e) => setCapacity(e.target.value)} />
            </Field>
            <Field label="Lead time (days)" htmlFor="sup-lead" required>
              <Input id="sup-lead" type="number" min={0} step={1} value={leadTime} onChange={(e) => setLeadTime(e.target.value)} />
            </Field>
          </div>
          <Field label="Unit cost (INR)" htmlFor="sup-cost" hint="Stored as integer paise." required>
            <Input id="sup-cost" type="text" inputMode="decimal" value={unitCostInr} onChange={(e) => setUnitCostInr(e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-3 pt-1">
            <label className="flex items-center gap-2 rounded-md border border-[#E1E6EB] px-3 py-2 text-[13px] text-[#172B3A]">
              <input type="checkbox" checked={isAvailable} onChange={(e) => setIsAvailable(e.target.checked)} className="accent-[#168775]" />
              Available
            </label>
            <label className="flex items-center gap-2 rounded-md border border-[#E1E6EB] px-3 py-2 text-[13px] text-[#172B3A]">
              <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} className="accent-[#168775]" />
              Active (Primary)
            </label>
          </div>
        </div>
      </Drawer>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete supplier "${deleteTarget?.name ?? ''}"?`}
        description="This removes the supplier from your active business configuration."
        confirmLabel="Delete"
        loading={deleteMutation.isPending}
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}

// ================ PRODUCTS & BOM ================
export function ProductsTab({ snapshot }: { snapshot: BusinessSnapshot }) {
  const businessId = snapshot.business.id
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Product | null>(null)
  const [name, setName] = useState('')
  const [priceInr, setPriceInr] = useState('500')
  const [formError, setFormError] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Product | null>(null)

  const [bomProductId, setBomProductId] = useState<string | null>(null)
  const [bomMaterialId, setBomMaterialId] = useState('')
  const [bomUnits, setBomUnits] = useState('1')
  const [bomError, setBomError] = useState<string | null>(null)

  const matMap = new Map(snapshot.materials.map((m) => [m.id, m]))
  const invalidate = () => void qc.invalidateQueries({ queryKey: ['twin', businessId] })

  const saveProduct = useMutation({
    mutationFn: () => {
      const payload = { name: name.trim(), selling_price_minor: inrToPaise(priceInr) }
      if (!editing) return businessService.createProduct(businessId, payload)
      const patch: Partial<typeof payload> = {}
      if (payload.name !== editing.name) patch.name = payload.name
      if (payload.selling_price_minor !== editing.selling_price_minor) patch.selling_price_minor = payload.selling_price_minor
      return businessService.updateProduct(businessId, editing.id, patch)
    },
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: editing ? 'Product updated' : 'Product created' })
      setDrawerOpen(false)
    },
    onError: (err) => setFormError(getErrorMessage(err)),
  })

  const deleteProduct = useMutation({
    mutationFn: (id: string) => businessService.deleteProduct(businessId, id),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'Product deleted' })
      setDeleteTarget(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const addBom = useMutation({
    mutationFn: () =>
      businessService.createBomItem(businessId, bomProductId!, {
        material_id: bomMaterialId,
        units_required: Number(bomUnits),
      }),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'BOM material linked' })
      setBomUnits('1')
      setBomError(null)
    },
    onError: (err) => setBomError(getErrorMessage(err)),
  })

  const updateBom = useMutation({
    mutationFn: ({ item, units }: { item: BOMItem; units: number }) =>
      businessService.updateBomItem(businessId, item.product_id, item.material_id, { units_required: units }),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'BOM updated' })
    },
    onError: (err) => setBomError(getErrorMessage(err)),
  })

  const deleteBom = useMutation({
    mutationFn: (item: BOMItem) =>
      businessService.deleteBomItem(businessId, item.product_id, item.material_id),
    onSuccess: () => {
      invalidate()
      pushToast({ variant: 'success', title: 'BOM item removed' })
    },
    onError: (err) => setBomError(getErrorMessage(err)),
  })

  const activeBomProduct = snapshot.products.find((p) => p.id === bomProductId) ?? null
  const activeBomItems = snapshot.product_materials.filter((b) => b.product_id === bomProductId)

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[13px] text-[#64748B]">
          Products and bill of materials (BOM) entries are managed via separate endpoints.
        </p>
        <Button
          variant="primary"
          size="sm"
          onClick={() => {
            setEditing(null)
            setName('')
            setPriceInr('500')
            setFormError(null)
            setDrawerOpen(true)
          }}
        >
          <Plus className="h-3.5 w-3.5" /> Add Product
        </Button>
      </div>

      <DataTable
        data={snapshot.products}
        rowKey={(p) => p.id}
        empty={
          <EmptyState
            title="No products configured"
            description="Create finished goods and define the materials required per unit in the BOM drawer."
          />
        }
        columns={[
          { key: 'name', header: 'Product', render: (p) => <span className="font-medium">{p.name}</span> },
          { key: 'price', header: 'Selling price', align: 'right', render: (p) => <span className="tabular-nums">{formatInrFromPaise(p.selling_price_minor)}</span> },
          {
            key: 'bom',
            header: 'Bill of Materials',
            render: (p) => {
              const items = snapshot.product_materials.filter((b) => b.product_id === p.id)
              return items.length === 0 ? (
                <Badge variant="warning">No BOM</Badge>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {items.map((item) => {
                    const mat = matMap.get(item.material_id)
                    return (
                      <Badge key={item.material_id} variant="neutral">
                        {item.units_required} {mat?.unit ?? 'u'} {mat?.name ?? item.material_id.slice(0, 6)}
                      </Badge>
                    )
                  })}
                </div>
              )
            },
          },
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (p) => (
              <div className="inline-flex items-center gap-1">
                <Button
                  variant="outline"
                  size="xs"
                  onClick={() => {
                    setBomProductId(p.id)
                    setBomMaterialId(snapshot.materials[0]?.id ?? '')
                    setBomUnits('1')
                    setBomError(null)
                  }}
                >
                  Manage BOM
                </Button>
                <Button
                  variant="ghost"
                  size="xs"
                  onClick={() => {
                    setEditing(p)
                    setName(p.name)
                    setPriceInr(formatPaiseInputValue(p.selling_price_minor))
                    setFormError(null)
                    setDrawerOpen(true)
                  }}
                  aria-label={`Edit ${p.name}`}
                >
                  <Pencil className="h-3.5 w-3.5" />
                </Button>
                <Button variant="ghost" size="xs" onClick={() => setDeleteTarget(p)} aria-label={`Delete ${p.name}`} className="hover:text-[#B42318]">
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            ),
          },
        ]}
      />

      {/* Product create/edit drawer */}
      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title={editing ? 'Edit product' : 'Add product'}
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setDrawerOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              size="sm"
              loading={saveProduct.isPending}
              onClick={() => {
                if (!name.trim()) return setFormError('Product name is required.')
                try { inrToPaise(priceInr) } catch (e) { return setFormError(e instanceof Error ? e.message : 'Invalid price.') }
                setFormError(null)
                saveProduct.mutate()
              }}
            >
              {editing ? 'Save changes' : 'Create product'}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {formError && <Alert variant="danger">{formError}</Alert>}
          <Field label="Product name" htmlFor="prod-name" required>
            <Input id="prod-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Chair" />
          </Field>
          <Field label="Selling price (INR)" htmlFor="prod-price" required>
            <Input id="prod-price" type="text" inputMode="decimal" value={priceInr} onChange={(e) => setPriceInr(e.target.value)} />
          </Field>
        </div>
      </Drawer>

      {/* BOM Drawer */}
      <Drawer
        open={Boolean(activeBomProduct)}
        onClose={() => setBomProductId(null)}
        title={`BOM · ${activeBomProduct?.name ?? ''}`}
        description="Configure required raw material units per finished product."
      >
        <div className="space-y-5">
          {bomError && <Alert variant="danger">{bomError}</Alert>}
          {activeBomItems.length === 0 ? (
            <p className="rounded-md border border-dashed border-[#CBD5E1] px-4 py-6 text-center text-[13px] text-[#64748B]">
              No materials linked to this product yet.
            </p>
          ) : (
            <div className="divide-y divide-[#EEF1F5] rounded-lg border border-[#E1E6EB]">
              {activeBomItems.map((item) => {
                const mat = matMap.get(item.material_id)
                return (
                  <div key={item.material_id} className="flex items-center justify-between gap-3 px-3.5 py-2.5">
                    <div className="min-w-0">
                      <p className="text-[13px] font-medium text-[#172B3A]">{mat?.name ?? item.material_id}</p>
                      <p className="text-xs text-[#64748B]">{mat?.unit ?? 'units'} per product</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Input
                        type="number"
                        min={1}
                        step={1}
                        defaultValue={item.units_required}
                        className="w-20 h-8 text-right tabular-nums"
                        onBlur={(e) => {
                          const val = Number(e.target.value)
                          if (Number.isInteger(val) && val >= 1 && val !== item.units_required) {
                            updateBom.mutate({ item, units: val })
                          }
                        }}
                      />
                      <Button variant="ghost" size="xs" onClick={() => deleteBom.mutate(item)} className="hover:text-[#B42318]">
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          <div className="border-t border-[#E1E6EB] pt-4 space-y-3">
            <h3 className="text-[13px] font-semibold text-[#172B3A]">Link a material</h3>
            {snapshot.materials.length === 0 ? (
              <Alert variant="warning">Create materials first to link a BOM.</Alert>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_100px]">
                <Field label="Material" htmlFor="bom-mat">
                  <Select id="bom-mat" value={bomMaterialId} onChange={(e) => setBomMaterialId(e.target.value)}>
                    {snapshot.materials.map((m) => (
                      <option key={m.id} value={m.id}>{m.name} ({m.unit})</option>
                    ))}
                  </Select>
                </Field>
                <Field label="Units" htmlFor="bom-units">
                  <Input id="bom-units" type="number" min={1} step={1} value={bomUnits} onChange={(e) => setBomUnits(e.target.value)} />
                </Field>
              </div>
            )}
            <Button
              variant="primary"
              size="sm"
              disabled={!bomMaterialId || snapshot.materials.length === 0}
              loading={addBom.isPending}
              onClick={() => {
                if (!Number.isInteger(Number(bomUnits)) || Number(bomUnits) < 1) {
                  setBomError('Units required must be a positive integer.')
                  return
                }
                addBom.mutate()
              }}
            >
              <Plus className="h-3.5 w-3.5" /> Add BOM Item
            </Button>
          </div>
        </div>
      </Drawer>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete product "${deleteTarget?.name ?? ''}"?`}
        description="Removing a product may fail if factories, orders, inventory, or edges reference it."
        confirmLabel="Delete"
        loading={deleteProduct.isPending}
        onConfirm={() => deleteTarget && deleteProduct.mutate(deleteTarget.id)}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}
