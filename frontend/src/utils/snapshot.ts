import type { BusinessSnapshot, ID, NodeKind } from '@/types/business'
import type { Action } from '@/types/recovery'
import type { Disruption } from '@/types/simulation'

export interface SnapshotLookups {
  materials: Map<ID, string>
  materialUnits: Map<ID, string>
  suppliers: Map<ID, string>
  products: Map<ID, string>
  factories: Map<ID, string>
  warehouses: Map<ID, string>
  orders: Map<ID, string>
  nodeLabel: (kind: NodeKind, id: ID) => string
  disruptionTargetName: (disruption: Disruption | null) => string
  actionSummary: (action: Action) => string
}

export function createSnapshotLookups(snapshot: BusinessSnapshot | null | undefined): SnapshotLookups {
  const materials = new Map<ID, string>()
  const materialUnits = new Map<ID, string>()
  const suppliers = new Map<ID, string>()
  const products = new Map<ID, string>()
  const factories = new Map<ID, string>()
  const warehouses = new Map<ID, string>()
  const orders = new Map<ID, string>()

  if (snapshot) {
    for (const m of snapshot.materials) {
      materials.set(m.id, m.name)
      materialUnits.set(m.id, m.unit)
    }
    for (const s of snapshot.suppliers) suppliers.set(s.id, s.name)
    for (const p of snapshot.products) products.set(p.id, p.name)
    for (const f of snapshot.factories) factories.set(f.id, f.name)
    for (const w of snapshot.warehouses) warehouses.set(w.id, w.name)
    for (const o of snapshot.orders) orders.set(o.id, o.name)
  }

  const nodeLabel = (kind: NodeKind, id: ID): string => {
    switch (kind) {
      case 'supplier':
        return suppliers.get(id) ?? id.slice(0, 8)
      case 'factory':
        return factories.get(id) ?? id.slice(0, 8)
      case 'warehouse':
        return warehouses.get(id) ?? id.slice(0, 8)
      case 'customer':
      case 'order':
        return orders.get(id) ?? id.slice(0, 8)
    }
  }

  const disruptionTargetName = (disruption: Disruption | null): string => {
    if (!disruption) return 'None'
    if (disruption.type === 'supplier_shutdown') return suppliers.get(disruption.target_id) ?? disruption.target_id.slice(0, 8)
    if (disruption.type === 'factory_breakdown') return factories.get(disruption.target_id) ?? disruption.target_id.slice(0, 8)
    return orders.get(disruption.target_id) ?? disruption.target_id.slice(0, 8)
  }

  const actionSummary = (action: Action): string => {
    if (action.type === 'purchase_material') {
      const sup = suppliers.get(action.supplier_id) ?? 'Unknown supplier'
      const mat = materials.get(action.material_id) ?? 'Unknown material'
      const unit = materialUnits.get(action.material_id) ?? 'units'
      const item = unit === 'kit' ? `${mat} ${action.quantity_per_day === 1 ? 'kit' : 'kits'}` : `${unit} of ${mat}`
      return `Purchase ${action.quantity_per_day} ${item} per day from ${sup} (Days ${action.start_day}–${action.end_day})`
    }
    if (action.type === 'set_production_cap') {
      const fac = factories.get(action.factory_id) ?? action.factory_id.slice(0, 8)
      return `Cap ${fac} output at ${action.daily_cap}/day (Days ${action.start_day}–${action.end_day})`
    }
    const ord = orders.get(action.order_id) ?? action.order_id.slice(0, 8)
    return `Set priority ${action.priority} for ${ord} (Days ${action.start_day}–${action.end_day})`
  }

  return {
    materials,
    materialUnits,
    suppliers,
    products,
    factories,
    warehouses,
    orders,
    nodeLabel,
    disruptionTargetName,
    actionSummary,
  }
}

export interface SetupStepStatus {
  key: string
  label: string
  description: string
  count: number
  complete: boolean
  tab: string
}

export function deriveSetupChecklist(snapshot: BusinessSnapshot): SetupStepStatus[] {
  const inventoryCount = snapshot.raw_inventory.length + snapshot.finished_inventory.length
  return [
    {
      key: 'materials',
      label: 'Materials',
      description: 'Raw inputs consumed during manufacturing',
      count: snapshot.materials.length,
      complete: snapshot.materials.length > 0,
      tab: 'materials',
    },
    {
      key: 'suppliers',
      label: 'Suppliers',
      description: 'Primary and alternative material sources',
      count: snapshot.suppliers.length,
      complete: snapshot.suppliers.length > 0,
      tab: 'suppliers',
    },
    {
      key: 'products',
      label: 'Products & BOM',
      description: 'Finished goods and material requirements per unit',
      count: snapshot.products.length,
      complete: snapshot.products.length > 0 && snapshot.product_materials.length > 0,
      tab: 'products',
    },
    {
      key: 'factories',
      label: 'Factories',
      description: 'Production plants, daily output cap, and operating cost',
      count: snapshot.factories.length,
      complete: snapshot.factories.length > 0,
      tab: 'factories',
    },
    {
      key: 'warehouses',
      label: 'Warehouses & Inventory',
      description: 'Storage depots with opening raw and finished stock',
      count: snapshot.warehouses.length,
      complete: snapshot.warehouses.length > 0 && inventoryCount > 0,
      tab: 'warehouses',
    },
    {
      key: 'orders',
      label: 'Customer Orders',
      description: 'Daily or one-time demand commitments and priorities',
      count: snapshot.orders.length,
      complete: snapshot.orders.length > 0,
      tab: 'orders',
    },
    {
      key: 'connections',
      label: 'Digital Twin Connections',
      description: 'Persisted material and product flow edges',
      count: snapshot.connections.length,
      complete: snapshot.connections.length > 0,
      tab: 'twin',
    },
  ]
}
