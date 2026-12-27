import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, GitBranch } from 'lucide-react'
import { businessService } from '@/services/business.service'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader } from '@/components/ui/Surface'
import { Tabs, type TabItem } from '@/components/ui/Tabs'
import { Button } from '@/components/ui/Button'
import { ErrorState, Skeleton } from '@/components/ui/Feedback'
import { MaterialsTab, SuppliersTab, ProductsTab } from './OperationsTabsPart1'
import { FactoriesTab, WarehousesTab, OrdersTab } from './OperationsTabsPart2'
import { getErrorMessage } from '@/utils/errors'

type OpsTab = 'materials' | 'suppliers' | 'products' | 'factories' | 'warehouses' | 'orders'

const VALID_TABS: OpsTab[] = ['materials', 'suppliers', 'products', 'factories', 'warehouses', 'orders']

export function OperationsManagerPage() {
  const { id } = useParams<{ id: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const rawTab = searchParams.get('tab') as OpsTab | null
  const activeTab: OpsTab = rawTab && VALID_TABS.includes(rawTab) ? rawTab : 'materials'

  const twinQuery = useQuery({
    queryKey: ['twin', id],
    queryFn: ({ signal }) => businessService.getTwin(id!, signal),
    enabled: Boolean(id),
  })

  if (twinQuery.isLoading) {
    return (
      <DashboardLayout>
        <Skeleton className="h-8 w-56 mb-4" />
        <Skeleton className="h-10 w-full mb-4" />
        <Skeleton className="h-64 w-full" />
      </DashboardLayout>
    )
  }

  if (twinQuery.isError || !twinQuery.data) {
    return (
      <DashboardLayout>
        <ErrorState
          title="Could not load operations data"
          message={getErrorMessage(twinQuery.error)}
          onRetry={() => void twinQuery.refetch()}
        />
      </DashboardLayout>
    )
  }

  const snapshot = twinQuery.data
  const items: TabItem<OpsTab>[] = [
    { id: 'materials', label: 'Materials', count: snapshot.materials.length },
    { id: 'suppliers', label: 'Suppliers', count: snapshot.suppliers.length },
    { id: 'products', label: 'Products & BOM', count: snapshot.products.length },
    { id: 'factories', label: 'Factories', count: snapshot.factories.length },
    { id: 'warehouses', label: 'Warehouses & Inventory', count: snapshot.warehouses.length },
    { id: 'orders', label: 'Customer Orders', count: snapshot.orders.length },
  ]

  return (
    <DashboardLayout>
      <PageHeader
        title="Operations Manager"
        description={`Configure manufacturing entities for ${snapshot.business.name}. Every edit refreshes the digital twin snapshot.`}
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
          <Link to={`/businesses/${snapshot.business.id}/twin`}>
            <Button variant="outline" size="sm">
              <GitBranch className="h-3.5 w-3.5" />
              View Digital Twin
            </Button>
          </Link>
        }
      />

      <Tabs
        items={items}
        active={activeTab}
        onChange={(tab) => setSearchParams({ tab })}
        className="mb-5"
      />

      {activeTab === 'materials' && <MaterialsTab snapshot={snapshot} />}
      {activeTab === 'suppliers' && <SuppliersTab snapshot={snapshot} />}
      {activeTab === 'products' && <ProductsTab snapshot={snapshot} />}
      {activeTab === 'factories' && <FactoriesTab snapshot={snapshot} />}
      {activeTab === 'warehouses' && <WarehousesTab snapshot={snapshot} />}
      {activeTab === 'orders' && <OrdersTab snapshot={snapshot} />}
    </DashboardLayout>
  )
}
