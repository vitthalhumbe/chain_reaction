import type { Simulation } from '@/types/simulation'
import type {
  BOMCreateInput,
  BOMItem,
  BOMUpdateInput,
  Business,
  BusinessCreateInput,
  BusinessPatchInput,
  BusinessSnapshot,
  Edge,
  EdgeCreateInput,
  EdgePatchInput,
  Factory,
  FactoryInput,
  FinishedInventory,
  ID,
  Material,
  MaterialInput,
  Order,
  OrderInput,
  Product,
  ProductInput,
  RawInventory,
  Supplier,
  SupplierInput,
  Warehouse,
  WarehouseInput,
} from '@/types/business'
import { apiRequest } from './api-client'

const b = (businessId: ID) => `/businesses/${businessId}`

export const businessService = {
  list(signal?: AbortSignal): Promise<Business[]> {
    return apiRequest<Business[]>('/businesses', { signal })
  },

  get(businessId: ID, signal?: AbortSignal): Promise<Business> {
    return apiRequest<Business>(b(businessId), { signal })
  },

  createFurnitureDemo(): Promise<Simulation> {
    return apiRequest<Simulation>('/businesses/demo/furniture', { method: 'POST' })
  },

  create(input: BusinessCreateInput): Promise<Business> {
    return apiRequest<Business>('/businesses', { method: 'POST', body: input })
  },

  update(businessId: ID, input: BusinessPatchInput): Promise<Business> {
    return apiRequest<Business>(b(businessId), { method: 'PATCH', body: input })
  },

  remove(businessId: ID): Promise<void> {
    return apiRequest<void>(b(businessId), { method: 'DELETE' })
  },

  getTwin(businessId: ID, signal?: AbortSignal): Promise<BusinessSnapshot> {
    return apiRequest<BusinessSnapshot>(`${b(businessId)}/twin`, { signal })
  },

  // Materials
  createMaterial(businessId: ID, input: MaterialInput): Promise<Material> {
    return apiRequest<Material>(`${b(businessId)}/materials`, { method: 'POST', body: input })
  },
  updateMaterial(businessId: ID, id: ID, input: Partial<MaterialInput>): Promise<Material> {
    return apiRequest<Material>(`${b(businessId)}/materials/${id}`, { method: 'PATCH', body: input })
  },
  deleteMaterial(businessId: ID, id: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/materials/${id}`, { method: 'DELETE' })
  },

  // Suppliers
  createSupplier(businessId: ID, input: SupplierInput): Promise<Supplier> {
    return apiRequest<Supplier>(`${b(businessId)}/suppliers`, { method: 'POST', body: input })
  },
  updateSupplier(businessId: ID, id: ID, input: Partial<SupplierInput>): Promise<Supplier> {
    return apiRequest<Supplier>(`${b(businessId)}/suppliers/${id}`, { method: 'PATCH', body: input })
  },
  deleteSupplier(businessId: ID, id: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/suppliers/${id}`, { method: 'DELETE' })
  },

  // Products
  createProduct(businessId: ID, input: ProductInput): Promise<Product> {
    return apiRequest<Product>(`${b(businessId)}/products`, { method: 'POST', body: input })
  },
  updateProduct(businessId: ID, id: ID, input: Partial<ProductInput>): Promise<Product> {
    return apiRequest<Product>(`${b(businessId)}/products/${id}`, { method: 'PATCH', body: input })
  },
  deleteProduct(businessId: ID, id: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/products/${id}`, { method: 'DELETE' })
  },

  // BOM (keyed by material_id)
  createBomItem(businessId: ID, productId: ID, input: BOMCreateInput): Promise<BOMItem> {
    return apiRequest<BOMItem>(`${b(businessId)}/products/${productId}/materials`, {
      method: 'POST',
      body: input,
    })
  },
  updateBomItem(
    businessId: ID,
    productId: ID,
    materialId: ID,
    input: BOMUpdateInput,
  ): Promise<BOMItem> {
    return apiRequest<BOMItem>(`${b(businessId)}/products/${productId}/materials/${materialId}`, {
      method: 'PATCH',
      body: input,
    })
  },
  deleteBomItem(businessId: ID, productId: ID, materialId: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/products/${productId}/materials/${materialId}`, {
      method: 'DELETE',
    })
  },

  // Factories
  createFactory(businessId: ID, input: FactoryInput): Promise<Factory> {
    return apiRequest<Factory>(`${b(businessId)}/factories`, { method: 'POST', body: input })
  },
  updateFactory(businessId: ID, id: ID, input: Partial<FactoryInput>): Promise<Factory> {
    return apiRequest<Factory>(`${b(businessId)}/factories/${id}`, { method: 'PATCH', body: input })
  },
  deleteFactory(businessId: ID, id: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/factories/${id}`, { method: 'DELETE' })
  },

  // Warehouses
  createWarehouse(businessId: ID, input: WarehouseInput): Promise<Warehouse> {
    return apiRequest<Warehouse>(`${b(businessId)}/warehouses`, { method: 'POST', body: input })
  },
  updateWarehouse(businessId: ID, id: ID, input: Partial<WarehouseInput>): Promise<Warehouse> {
    return apiRequest<Warehouse>(`${b(businessId)}/warehouses/${id}`, { method: 'PATCH', body: input })
  },
  deleteWarehouse(businessId: ID, id: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/warehouses/${id}`, { method: 'DELETE' })
  },

  // Raw Inventory (keyed by material_id)
  createRawInventory(
    businessId: ID,
    warehouseId: ID,
    input: { material_id: ID; quantity: number },
  ): Promise<RawInventory> {
    return apiRequest<RawInventory>(`${b(businessId)}/warehouses/${warehouseId}/raw-inventory`, {
      method: 'POST',
      body: input,
    })
  },
  updateRawInventory(
    businessId: ID,
    warehouseId: ID,
    materialId: ID,
    input: { quantity: number },
  ): Promise<RawInventory> {
    return apiRequest<RawInventory>(
      `${b(businessId)}/warehouses/${warehouseId}/raw-inventory/${materialId}`,
      { method: 'PATCH', body: input },
    )
  },
  deleteRawInventory(businessId: ID, warehouseId: ID, materialId: ID): Promise<void> {
    return apiRequest<void>(
      `${b(businessId)}/warehouses/${warehouseId}/raw-inventory/${materialId}`,
      { method: 'DELETE' },
    )
  },

  // Finished Inventory (keyed by product_id)
  createFinishedInventory(
    businessId: ID,
    warehouseId: ID,
    input: { product_id: ID; quantity: number },
  ): Promise<FinishedInventory> {
    return apiRequest<FinishedInventory>(
      `${b(businessId)}/warehouses/${warehouseId}/finished-inventory`,
      { method: 'POST', body: input },
    )
  },
  updateFinishedInventory(
    businessId: ID,
    warehouseId: ID,
    productId: ID,
    input: { quantity: number },
  ): Promise<FinishedInventory> {
    return apiRequest<FinishedInventory>(
      `${b(businessId)}/warehouses/${warehouseId}/finished-inventory/${productId}`,
      { method: 'PATCH', body: input },
    )
  },
  deleteFinishedInventory(businessId: ID, warehouseId: ID, productId: ID): Promise<void> {
    return apiRequest<void>(
      `${b(businessId)}/warehouses/${warehouseId}/finished-inventory/${productId}`,
      { method: 'DELETE' },
    )
  },

  // Orders
  createOrder(businessId: ID, input: OrderInput): Promise<Order> {
    return apiRequest<Order>(`${b(businessId)}/orders`, { method: 'POST', body: input })
  },
  updateOrder(businessId: ID, id: ID, input: Partial<OrderInput>): Promise<Order> {
    return apiRequest<Order>(`${b(businessId)}/orders/${id}`, { method: 'PATCH', body: input })
  },
  deleteOrder(businessId: ID, id: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/orders/${id}`, { method: 'DELETE' })
  },

  // Connections
  createConnection(businessId: ID, input: EdgeCreateInput): Promise<Edge> {
    return apiRequest<Edge>(`${b(businessId)}/connections`, { method: 'POST', body: input })
  },
  updateConnection(businessId: ID, id: ID, input: EdgePatchInput): Promise<Edge> {
    return apiRequest<Edge>(`${b(businessId)}/connections/${id}`, { method: 'PATCH', body: input })
  },
  deleteConnection(businessId: ID, id: ID): Promise<void> {
    return apiRequest<void>(`${b(businessId)}/connections/${id}`, { method: 'DELETE' })
  },
}
