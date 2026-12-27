export type ID = string
/** Integer paise (e.g. ₹500 = 50000). */
export type Money = number
export type Units = Record<ID, number>

export interface EntityBase {
  id: ID
  business_id: ID
  name: string
}

export interface Business {
  id: ID
  name: string
  template_id: string | null
  currency: 'INR'
  horizon_days: number
  emergency_budget_minor: Money
  objective: Record<string, unknown>
  constraints: Record<string, unknown>
  version: number
  created_at: string
  updated_at: string
}

export interface BusinessCreateInput {
  name: string
  horizon_days: number
  emergency_budget_minor: Money
  currency?: 'INR'
  objective?: Record<string, unknown>
  constraints?: Record<string, unknown>
}

export interface BusinessPatchInput {
  name?: string
  horizon_days?: number
  emergency_budget_minor?: Money
  objective?: Record<string, unknown>
  constraints?: Record<string, unknown>
}

export interface Material extends EntityBase {
  unit: string
}

export interface MaterialInput {
  name: string
  unit: string
}

export interface Supplier extends EntityBase {
  material_id: ID
  capacity_per_day: number
  unit_cost_minor: Money
  lead_time_days: number
  is_available: boolean
  is_active: boolean
}

export interface SupplierInput {
  name: string
  material_id: ID
  capacity_per_day: number
  unit_cost_minor: Money
  lead_time_days: number
  is_available: boolean
  is_active: boolean
}

export interface Product extends EntityBase {
  selling_price_minor: Money
}

export interface ProductInput {
  name: string
  selling_price_minor: Money
}

export interface BOMItem {
  business_id: ID
  product_id: ID
  material_id: ID
  units_required: number
}

export interface BOMCreateInput {
  material_id: ID
  units_required: number
}

export interface BOMUpdateInput {
  units_required: number
}

export interface Factory extends EntityBase {
  product_id: ID
  capacity_per_day: number
  operating_cost_minor: Money
}

export interface FactoryInput {
  name: string
  product_id: ID
  capacity_per_day: number
  operating_cost_minor: Money
}

export interface Warehouse extends EntityBase {
  storage_limit: number | null
}

export interface WarehouseInput {
  name: string
  storage_limit?: number | null
}

export interface StockBase {
  business_id: ID
  warehouse_id: ID
  quantity: number
}

export interface RawInventory extends StockBase {
  material_id: ID
}

export interface FinishedInventory extends StockBase {
  product_id: ID
}

export type DemandType = 'daily' | 'once'

export interface Order extends EntityBase {
  product_id: ID
  quantity: number
  demand_type: DemandType
  due_day: number | null
  priority: number
}

export interface OrderInput {
  name: string
  product_id: ID
  quantity: number
  demand_type: DemandType
  due_day: number | null
  priority: number
}

export type NodeKind = 'supplier' | 'factory' | 'warehouse' | 'customer' | 'order'

export interface Edge {
  id: ID
  business_id: ID
  source_type: NodeKind
  source_id: ID
  target_type: NodeKind
  target_id: ID
  material_id: ID | null
  product_id: ID | null
  capacity: number | null
  lead_time_days: number | null
  cost_minor: Money | null
}

export interface EdgeCreateInput {
  source_type: NodeKind
  source_id: ID
  target_type: NodeKind
  target_id: ID
  material_id?: ID | null
  product_id?: ID | null
  capacity?: number | null
  lead_time_days?: number | null
  cost_minor?: Money | null
}

export interface EdgePatchInput {
  source_type?: NodeKind
  source_id?: ID
  target_type?: NodeKind
  target_id?: ID
  material_id?: ID | null
  product_id?: ID | null
  capacity?: number | null
  lead_time_days?: number | null
  cost_minor?: Money | null
}

export interface BusinessSnapshot {
  business: Business
  materials: Material[]
  suppliers: Supplier[]
  products: Product[]
  product_materials: BOMItem[]
  factories: Factory[]
  warehouses: Warehouse[]
  raw_inventory: RawInventory[]
  finished_inventory: FinishedInventory[]
  orders: Order[]
  connections: Edge[]
}

export interface TemplateSummary {
  template_id: string
  name: string
  description: string
  synthetic: boolean
}

export interface TemplateDetail extends TemplateSummary {
  business_snapshot: BusinessSnapshot
}
