import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  BackgroundVariant,
  useNodesState,
  useEdgesState,
  type Node,
  type Edge as FlowEdge,
  type Connection as FlowConnection,
  MarkerType,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {
  ArrowLeft,
  MousePointer2,
  Link2,
  LayoutDashboard,
  Trash2,
  Plus,
  Database,
  Eye,
  EyeOff,
} from 'lucide-react'
import { twinService } from '@/services/twin.service'
import type { BusinessSnapshot, Edge, NodeKind } from '@/types/business'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { Button } from '@/components/ui/Button'
import { Field, Input, Select } from '@/components/ui/Input'
import { Badge } from '@/components/ui/Badge'
import { Alert, ConfirmDialog, EmptyState, ErrorState, Skeleton } from '@/components/ui/Feedback'
import { Modal } from '@/components/ui/Overlay'
import { useUIStore } from '@/hooks/use-ui-store'
import { formatInrFromPaise, inrToPaise } from '@/utils/money'
import { getErrorMessage } from '@/utils/errors'
import { TwinEntityNode, TwinFlowEdge, type TwinNodeData, type TwinEdgeData } from './TwinNodes'
import { cn } from '@/utils/cn'

const nodeTypes = { twinEntity: TwinEntityNode }
const edgeTypes = { twinFlow: TwinFlowEdge }

function buildGraphFromSnapshot(
  snapshot: BusinessSnapshot,
  localPositions: Record<string, { x: number; y: number }>,
  showInferred: boolean,
): { nodes: Node<TwinNodeData>[]; edges: FlowEdge<TwinEdgeData>[] } {
  const matMap = new Map(snapshot.materials.map((m) => [m.id, m]))
  const prodMap = new Map(snapshot.products.map((p) => [p.id, p]))

  const nodes: Node<TwinNodeData>[] = []
  const posFor = (nodeId: string, fallbackX: number, fallbackY: number) =>
    localPositions[nodeId] ?? { x: fallbackX, y: fallbackY }

  const colX = {
    supplier: 40,
    warehouse: 340,
    factory: 640,
    order: 940,
  }

  snapshot.suppliers.forEach((s, i) => {
    const mat = matMap.get(s.material_id)
    const nodeKey = `supplier:${s.id}`
    nodes.push({
      id: nodeKey,
      type: 'twinEntity',
      position: posFor(nodeKey, colX.supplier, 60 + i * 150),
      data: {
        kind: 'supplier',
        entityId: s.id,
        title: s.name,
        subtitle: mat ? `${mat.name} (${mat.unit})` : 'Material',
        meta: `${s.capacity_per_day}/day · ${formatInrFromPaise(s.unit_cost_minor)} · ${s.lead_time_days}d`,
        badge: s.is_available ? (s.is_active ? 'Primary' : 'Backup') : 'Offline',
        statusTone: s.is_available ? (s.is_active ? 'ok' : 'muted') : 'danger',
      },
    })
  })

  snapshot.warehouses.forEach((w, i) => {
    const rawTotal = snapshot.raw_inventory
      .filter((r) => r.warehouse_id === w.id)
      .reduce((acc, r) => acc + r.quantity, 0)
    const finTotal = snapshot.finished_inventory
      .filter((f) => f.warehouse_id === w.id)
      .reduce((acc, f) => acc + f.quantity, 0)
    const nodeKey = `warehouse:${w.id}`
    nodes.push({
      id: nodeKey,
      type: 'twinEntity',
      position: posFor(nodeKey, colX.warehouse, 120 + i * 160),
      data: {
        kind: 'warehouse',
        entityId: w.id,
        title: w.name,
        subtitle: w.storage_limit === null ? 'Unlimited storage' : `Limit: ${w.storage_limit} units`,
        meta: `Raw: ${rawTotal} · Finished: ${finTotal}`,
        badge: 'Depot',
        statusTone: 'muted',
      },
    })
  })

  snapshot.factories.forEach((f, i) => {
    const prod = prodMap.get(f.product_id)
    const nodeKey = `factory:${f.id}`
    nodes.push({
      id: nodeKey,
      type: 'twinEntity',
      position: posFor(nodeKey, colX.factory, 120 + i * 160),
      data: {
        kind: 'factory',
        entityId: f.id,
        title: f.name,
        subtitle: prod ? `Builds ${prod.name}` : 'Product',
        meta: `${f.capacity_per_day}/day · Op ${formatInrFromPaise(f.operating_cost_minor)}`,
        badge: 'Plant',
        statusTone: 'ok',
      },
    })
  })

  snapshot.orders.forEach((o, i) => {
    const prod = prodMap.get(o.product_id)
    const nodeKey = `order:${o.id}`
    nodes.push({
      id: nodeKey,
      type: 'twinEntity',
      position: posFor(nodeKey, colX.order, 120 + i * 155),
      data: {
        kind: 'order',
        entityId: o.id,
        title: o.name,
        subtitle: prod ? `${prod.name} · ${o.demand_type}` : o.demand_type,
        meta: `${o.quantity} units · P${o.priority}${o.due_day ? ` · Day ${o.due_day}` : ''}`,
        badge: `P${o.priority}`,
        statusTone: 'warn',
      },
    })
  })

  // Helper to resolve backend NodeKind to rendered React Flow node key
  // Both 'customer' and 'order' reference order.id per Backend schema.
  const resolveNodeKey = (kind: NodeKind, id: string) =>
    kind === 'customer' ? `order:${id}` : `${kind}:${id}`

  const persistedEdges: FlowEdge<TwinEdgeData>[] = snapshot.connections.map((c) => {
    const cargo = c.material_id
      ? matMap.get(c.material_id)?.name ?? 'Material'
      : c.product_id
        ? prodMap.get(c.product_id)?.name ?? 'Product'
        : 'Flow'
    return {
      id: `edge:${c.id}`,
      source: resolveNodeKey(c.source_type, c.source_id),
      target: resolveNodeKey(c.target_type, c.target_id),
      type: 'twinFlow',
      markerEnd: { type: MarkerType.ArrowClosed, color: '#334E63', width: 16, height: 16 },
      data: { label: cargo, inferred: false, persistedId: c.id },
    }
  })

  const edges: FlowEdge<TwinEdgeData>[] = [...persistedEdges]

  // Optional inferred dependency links (visually dashed, never stored in backend)
  if (showInferred && snapshot.connections.length === 0) {
    for (const s of snapshot.suppliers) {
      const matName = matMap.get(s.material_id)?.name ?? 'Material'
      const wh = snapshot.warehouses.find((w) =>
        snapshot.raw_inventory.some((r) => r.warehouse_id === w.id && r.material_id === s.material_id),
      )
      if (wh) {
        edges.push({
          id: `inferred:sup:${s.id}:${wh.id}`,
          source: `supplier:${s.id}`,
          target: `warehouse:${wh.id}`,
          type: 'twinFlow',
          data: { label: `${matName} (inferred)`, inferred: true },
        })
      }
    }
    for (const f of snapshot.factories) {
      const bomMats = snapshot.product_materials
        .filter((b) => b.product_id === f.product_id)
        .map((b) => b.material_id)
      const wh = snapshot.warehouses.find((w) =>
        snapshot.raw_inventory.some((r) => r.warehouse_id === w.id && bomMats.includes(r.material_id)),
      )
      if (wh) {
        edges.push({
          id: `inferred:wh:${wh.id}:fac:${f.id}`,
          source: `warehouse:${wh.id}`,
          target: `factory:${f.id}`,
          type: 'twinFlow',
          data: { label: 'BOM supply (inferred)', inferred: true },
        })
      }
      const matchingOrders = snapshot.orders.filter((o) => o.product_id === f.product_id)
      for (const o of matchingOrders) {
        const prodName = prodMap.get(f.product_id)?.name ?? 'Product'
        edges.push({
          id: `inferred:fac:${f.id}:ord:${o.id}`,
          source: `factory:${f.id}`,
          target: `order:${o.id}`,
          type: 'twinFlow',
          data: { label: `${prodName} (inferred)`, inferred: true },
        })
      }
    }
  }

  return { nodes, edges }
}

export function DigitalTwinPage() {
  const { id: businessId } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const pushToast = useUIStore((s) => s.pushToast)
  const storedPositions = useUIStore((s) => (businessId ? s.twinNodePositions[businessId] : undefined))
  const setNodePosition = useUIStore((s) => s.setNodePosition)
  const clearNodePositions = useUIStore((s) => s.clearNodePositions)

  const [mode, setMode] = useState<'select' | 'connect'>('select')
  const [showInferred, setShowInferred] = useState(true)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null)
  const [connectModalOpen, setConnectModalOpen] = useState(false)
  const [deleteEdgeTarget, setDeleteEdgeTarget] = useState<Edge | null>(null)

  // Connection form state
  const [sourceRef, setSourceRef] = useState('')
  const [targetRef, setTargetRef] = useState('')
  const [cargoType, setCargoType] = useState<'material' | 'product'>('material')
  const [cargoId, setCargoId] = useState('')
  const [edgeCap, setEdgeCap] = useState('')
  const [edgeLead, setEdgeLead] = useState('')
  const [edgeCostInr, setEdgeCostInr] = useState('')
  const [connectError, setConnectError] = useState<string | null>(null)

  const twinQuery = useQuery({
    queryKey: ['twin', businessId],
    queryFn: ({ signal }) => twinService.getSnapshot(businessId!, signal),
    enabled: Boolean(businessId),
  })

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<TwinNodeData>>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<FlowEdge<TwinEdgeData>>([])

  const snapshot = twinQuery.data

  useEffect(() => {
    if (!snapshot) return
    const graph = buildGraphFromSnapshot(snapshot, storedPositions ?? {}, showInferred)
    setNodes(graph.nodes)
    setEdges(graph.edges)
  }, [snapshot, showInferred, setNodes, setEdges]) // eslint-disable-line react-hooks/exhaustive-deps

  const createConnection = useMutation({
    mutationFn: () => {
      if (!snapshot) throw new Error('Snapshot not loaded')
      const [sType, sId] = sourceRef.split(':') as [NodeKind, string]
      const [tType, tId] = targetRef.split(':') as [NodeKind, string]
      if (!sId || !tId) throw new Error('Choose both source and target nodes.')
      if (sId === tId) throw new Error('Source and target endpoints must differ.')
      if (!cargoId) throw new Error(`Choose a ${cargoType}.`)

      return twinService.createConnection(snapshot.business.id, {
        source_type: sType,
        source_id: sId,
        target_type: tType,
        target_id: tId,
        material_id: cargoType === 'material' ? cargoId : null,
        product_id: cargoType === 'product' ? cargoId : null,
        capacity: edgeCap.trim() ? Number(edgeCap) : null,
        lead_time_days: edgeLead.trim() ? Number(edgeLead) : null,
        cost_minor: edgeCostInr.trim() ? inrToPaise(edgeCostInr) : null,
      })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['twin', businessId] })
      pushToast({ variant: 'success', title: 'Connection persisted' })
      setConnectModalOpen(false)
      setConnectError(null)
    },
    onError: (err) => setConnectError(getErrorMessage(err)),
  })

  const deleteConnection = useMutation({
    mutationFn: (edgeId: string) => twinService.deleteConnection(businessId!, edgeId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['twin', businessId] })
      pushToast({ variant: 'success', title: 'Connection removed' })
      setDeleteEdgeTarget(null)
      setSelectedEdgeId(null)
    },
    onError: (err) => pushToast({ variant: 'error', title: 'Delete failed', description: getErrorMessage(err) }),
  })

  const nodeOptions = useMemo(() => {
    if (!snapshot) return []
    return [
      ...snapshot.suppliers.map((s) => ({ value: `supplier:${s.id}`, label: `Supplier · ${s.name}` })),
      ...snapshot.warehouses.map((w) => ({ value: `warehouse:${w.id}`, label: `Warehouse · ${w.name}` })),
      ...snapshot.factories.map((f) => ({ value: `factory:${f.id}`, label: `Factory · ${f.name}` })),
      ...snapshot.orders.map((o) => ({ value: `order:${o.id}`, label: `Order · ${o.name}` })),
    ]
  }, [snapshot])

  const openConnectModal = useCallback(
    (prefillSource?: string, prefillTarget?: string) => {
      if (!snapshot) return
      setSourceRef(prefillSource ?? nodeOptions[0]?.value ?? '')
      setTargetRef(prefillTarget ?? nodeOptions[1]?.value ?? '')
      const defaultCargoType = snapshot.materials.length > 0 ? 'material' : 'product'
      setCargoType(defaultCargoType)
      setCargoId(
        defaultCargoType === 'material'
          ? snapshot.materials[0]?.id ?? ''
          : snapshot.products[0]?.id ?? '',
      )
      setEdgeCap('')
      setEdgeLead('')
      setEdgeCostInr('')
      setConnectError(null)
      setConnectModalOpen(true)
    },
    [snapshot, nodeOptions],
  )

  const handleConnect = useCallback(
    (conn: FlowConnection) => {
      if (conn.source && conn.target) {
        openConnectModal(conn.source, conn.target)
      }
    },
    [openConnectModal],
  )

  const handleNodeDragStop = useCallback(
    (_: unknown, node: Node) => {
      if (businessId) {
        setNodePosition(businessId, node.id, { x: node.position.x, y: node.position.y })
      }
    },
    [businessId, setNodePosition],
  )

  const handleAutoLayout = () => {
    if (!businessId || !snapshot) return
    clearNodePositions(businessId)
    const graph = buildGraphFromSnapshot(snapshot, {}, showInferred)
    setNodes(graph.nodes)
    setEdges(graph.edges)
    pushToast({ variant: 'info', title: 'Auto-layout applied (local view)' })
  }

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) ?? null,
    [nodes, selectedNodeId],
  )

  const selectedPersistedEdge = useMemo(() => {
    if (!snapshot || !selectedEdgeId?.startsWith('edge:')) return null
    const id = selectedEdgeId.replace('edge:', '')
    return snapshot.connections.find((c) => c.id === id) ?? null
  }, [snapshot, selectedEdgeId])

  if (twinQuery.isLoading) {
    return (
      <DashboardLayout>
        <Skeleton className="h-10 w-64 mb-4" />
        <Skeleton className="h-[620px] w-full" />
      </DashboardLayout>
    )
  }

  if (twinQuery.isError || !snapshot) {
    return (
      <DashboardLayout>
        <ErrorState
          title="Could not load Digital Twin"
          message={getErrorMessage(twinQuery.error)}
          onRetry={() => void twinQuery.refetch()}
        />
      </DashboardLayout>
    )
  }

  const isEmpty =
    snapshot.suppliers.length +
      snapshot.factories.length +
      snapshot.warehouses.length +
      snapshot.orders.length ===
    0

  return (
    <DashboardLayout>
      {/* Top toolbar */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to={`/businesses/${snapshot.business.id}`}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#172B3A]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {snapshot.business.name}
          </Link>
          <div className="mt-0.5 flex flex-wrap items-center gap-2">
            <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-[#172B3A]">
              Digital Twin Editor
            </h1>
            <Badge variant="neutral">Local canvas layout</Badge>
            <Badge variant={snapshot.connections.length > 0 ? 'teal' : 'neutral'}>
              {snapshot.connections.length} persisted links
            </Badge>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowInferred((v) => !v)}
          >
            {showInferred ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
            {showInferred ? 'Hide Inferred' : 'Show Inferred'}
          </Button>
          <Button variant="outline" size="sm" onClick={handleAutoLayout}>
            <LayoutDashboard className="h-3.5 w-3.5" />
            Auto Layout
          </Button>
          <Button variant="primary" size="sm" onClick={() => openConnectModal()} disabled={nodeOptions.length < 2}>
            <Plus className="h-3.5 w-3.5" />
            New Connection
          </Button>
        </div>
      </div>

      {isEmpty ? (
        <EmptyState
          icon={<Database className="h-5 w-5" />}
          title="Your digital twin canvas is empty"
          description="Add suppliers, factories, warehouses, and customer orders in Operations Manager to populate your interactive network graph."
          action={
            <Button variant="primary" onClick={() => navigate(`/businesses/${snapshot.business.id}/operations`)}>
              Go to Operations Manager
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-[200px_1fr_270px] h-[calc(100vh-195px)] min-h-[540px]">
          {/* Left Palette & Legend */}
          <div className="flex flex-col gap-3 rounded-lg border border-[#E1E6EB] bg-white p-3 overflow-y-auto">
            <div>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
                Interaction Mode
              </p>
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  onClick={() => setMode('select')}
                  className={cn(
                    'flex items-center justify-center gap-1 rounded-md border py-1.5 text-xs font-medium',
                    mode === 'select'
                      ? 'border-[#168775] bg-[#EBF6F4] text-[#168775]'
                      : 'border-[#E1E6EB] text-[#475569] hover:bg-[#F6F8FA]',
                  )}
                >
                  <MousePointer2 className="h-3.5 w-3.5" /> Select
                </button>
                <button
                  type="button"
                  onClick={() => setMode('connect')}
                  className={cn(
                    'flex items-center justify-center gap-1 rounded-md border py-1.5 text-xs font-medium',
                    mode === 'connect'
                      ? 'border-[#168775] bg-[#EBF6F4] text-[#168775]'
                      : 'border-[#E1E6EB] text-[#475569] hover:bg-[#F6F8FA]',
                  )}
                >
                  <Link2 className="h-3.5 w-3.5" /> Link
                </button>
              </div>
            </div>

            <div className="border-t border-[#EEF1F5] pt-3">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
                Entity Nodes
              </p>
              <div className="space-y-1.5 text-xs">
                <PaletteLink label="Suppliers" count={snapshot.suppliers.length} color="#168775" to={`/businesses/${snapshot.business.id}/operations?tab=suppliers`} />
                <PaletteLink label="Warehouses" count={snapshot.warehouses.length} color="#3978CB" to={`/businesses/${snapshot.business.id}/operations?tab=warehouses`} />
                <PaletteLink label="Factories" count={snapshot.factories.length} color="#172B3A" to={`/businesses/${snapshot.business.id}/operations?tab=factories`} />
                <PaletteLink label="Orders / Cust." count={snapshot.orders.length} color="#D97757" to={`/businesses/${snapshot.business.id}/operations?tab=orders`} />
              </div>
            </div>

            <div className="border-t border-[#EEF1F5] pt-3 space-y-2">
              <p className="text-[11px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
                Edge Legend
              </p>
              <div className="flex items-center gap-2 text-xs text-[#475569]">
                <span className="h-[2px] w-6 bg-[#334E63]" />
                <span>Persisted link</span>
              </div>
              <div className="flex items-center gap-2 text-xs text-[#64748B]">
                <span className="h-0 w-6 border-t-2 border-dashed border-[#94A3B8]" />
                <span>Inferred flow</span>
              </div>
            </div>

            <p className="mt-auto rounded-md bg-[#F6F8FA] p-2.5 text-[11px] leading-4 text-[#64748B]">
              Node coordinates are stored locally in this browser session and are not saved to the database.
            </p>
          </div>

          {/* Center React Flow Canvas */}
          <div className="overflow-hidden rounded-lg border border-[#E1E6EB] bg-white">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              edgeTypes={edgeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeDragStop={handleNodeDragStop}
              onConnect={handleConnect}
              onNodeClick={(_, node) => {
                setSelectedNodeId(node.id)
                setSelectedEdgeId(null)
              }}
              onEdgeClick={(_, edge) => {
                setSelectedEdgeId(edge.id)
                setSelectedNodeId(null)
              }}
              onPaneClick={() => {
                setSelectedNodeId(null)
                setSelectedEdgeId(null)
              }}
              nodesDraggable={mode === 'select'}
              fitView
              fitViewOptions={{ padding: 0.2 }}
              minZoom={0.3}
              maxZoom={1.8}
            >
              <Background variant={BackgroundVariant.Dots} gap={18} size={1} color="#CBD5E1" />
              <Controls showInteractive={false} />
              <MiniMap
                nodeStrokeWidth={2}
                nodeColor={(n) => {
                  const k = (n.data as TwinNodeData)?.kind
                  if (k === 'supplier') return '#168775'
                  if (k === 'factory') return '#172B3A'
                  if (k === 'warehouse') return '#3978CB'
                  return '#D97757'
                }}
                maskColor="rgba(246, 248, 250, 0.72)"
              />
            </ReactFlow>
          </div>

          {/* Right Property Inspector */}
          <div className="rounded-lg border border-[#E1E6EB] bg-white p-4 overflow-y-auto">
            <p className="text-[11px] font-semibold uppercase tracking-[0.05em] text-[#64748B]">
              Property Inspector
            </p>

            {selectedNode ? (
              <div className="mt-3 space-y-3">
                <div>
                  <Badge variant="neutral">{selectedNode.data.kind}</Badge>
                  <h3 className="mt-1.5 text-[15px] font-semibold text-[#172B3A]">
                    {selectedNode.data.title}
                  </h3>
                  <p className="text-[13px] text-[#64748B]">{selectedNode.data.subtitle}</p>
                </div>
                <div className="rounded-md border border-[#EEF1F5] bg-[#F9FAFB] p-3 text-xs text-[#475569] space-y-1.5">
                  <div className="flex justify-between gap-2">
                    <span className="text-[#64748B]">Summary</span>
                    <span className="font-medium text-right text-[#172B3A]">{selectedNode.data.meta}</span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#64748B]">Entity ID</span>
                    <span className="font-mono text-[11px]">{selectedNode.data.entityId.slice(0, 8)}…</span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#64748B]">Local pos</span>
                    <span className="tabular-nums">
                      {Math.round(selectedNode.position.x)}, {Math.round(selectedNode.position.y)}
                    </span>
                  </div>
                </div>
                <div className="flex flex-col gap-2 pt-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => openConnectModal(selectedNode.id)}
                  >
                    <Link2 className="h-3.5 w-3.5" />
                    Connect from node
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      const tabMap = {
                        supplier: 'suppliers',
                        factory: 'factories',
                        warehouse: 'warehouses',
                        customer: 'orders',
                        order: 'orders',
                      }
                      navigate(`/businesses/${snapshot.business.id}/operations?tab=${tabMap[selectedNode.data.kind]}`)
                    }}
                  >
                    Edit in Operations Manager
                  </Button>
                </div>
              </div>
            ) : selectedPersistedEdge ? (
              <div className="mt-3 space-y-3">
                <div>
                  <Badge variant="teal">Persisted Edge</Badge>
                  <h3 className="mt-1.5 text-[14px] font-semibold text-[#172B3A]">
                    {selectedPersistedEdge.source_type} → {selectedPersistedEdge.target_type}
                  </h3>
                </div>
                <dl className="divide-y divide-[#EEF1F5] text-xs">
                  <div className="flex justify-between py-2">
                    <dt className="text-[#64748B]">Cargo</dt>
                    <dd className="font-medium text-[#172B3A]">
                      {selectedPersistedEdge.material_id
                        ? snapshot.materials.find((m) => m.id === selectedPersistedEdge.material_id)?.name ?? 'Material'
                        : snapshot.products.find((p) => p.id === selectedPersistedEdge.product_id)?.name ?? 'Product'}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#64748B]">Capacity</dt>
                    <dd className="tabular-nums">{selectedPersistedEdge.capacity ?? '—'}</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#64748B]">Lead time</dt>
                    <dd className="tabular-nums">{selectedPersistedEdge.lead_time_days !== null ? `${selectedPersistedEdge.lead_time_days}d` : '—'}</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-[#64748B]">Cost</dt>
                    <dd className="tabular-nums">
                      {selectedPersistedEdge.cost_minor !== null ? formatInrFromPaise(selectedPersistedEdge.cost_minor) : '—'}
                    </dd>
                  </div>
                </dl>
                <Button
                  variant="danger"
                  size="sm"
                  className="w-full"
                  onClick={() => setDeleteEdgeTarget(selectedPersistedEdge)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete Connection
                </Button>
              </div>
            ) : (
              <div className="mt-4 rounded-md border border-dashed border-[#CBD5E1] px-3 py-6 text-center text-xs text-[#64748B]">
                Select a node or persisted edge on the canvas to inspect its properties, or drag between handles to link entities.
              </div>
            )}
          </div>
        </div>
      )}

      {/* New Connection Modal */}
      <Modal
        open={connectModalOpen}
        onClose={() => setConnectModalOpen(false)}
        title="Create persisted connection"
        description="Specify endpoints and exactly one cargo type (material or product)."
        maxWidthClass="max-w-lg"
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setConnectModalOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              size="sm"
              loading={createConnection.isPending}
              onClick={() => createConnection.mutate()}
            >
              Save connection
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {connectError && <Alert variant="danger">{connectError}</Alert>}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label="Source node" htmlFor="edge-src" required>
              <Select id="edge-src" value={sourceRef} onChange={(e) => setSourceRef(e.target.value)}>
                {nodeOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </Select>
            </Field>
            <Field label="Target node" htmlFor="edge-tgt" required>
              <Select id="edge-tgt" value={targetRef} onChange={(e) => setTargetRef(e.target.value)}>
                {nodeOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </Select>
            </Field>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label="Cargo type" htmlFor="edge-ctype" required>
              <Select
                id="edge-ctype"
                value={cargoType}
                onChange={(e) => {
                  const next = e.target.value as 'material' | 'product'
                  setCargoType(next)
                  setCargoId(
                    next === 'material'
                      ? snapshot.materials[0]?.id ?? ''
                      : snapshot.products[0]?.id ?? '',
                  )
                }}
              >
                <option value="material">Material</option>
                <option value="product">Product</option>
              </Select>
            </Field>
            <Field label={cargoType === 'material' ? 'Material' : 'Product'} htmlFor="edge-cid" required>
              <Select id="edge-cid" value={cargoId} onChange={(e) => setCargoId(e.target.value)}>
                {(cargoType === 'material' ? snapshot.materials : snapshot.products).map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </Select>
            </Field>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Capacity" htmlFor="edge-cap" hint="Optional">
              <Input id="edge-cap" type="number" min={0} value={edgeCap} onChange={(e) => setEdgeCap(e.target.value)} />
            </Field>
            <Field label="Lead days" htmlFor="edge-lead" hint="Optional">
              <Input id="edge-lead" type="number" min={0} value={edgeLead} onChange={(e) => setEdgeLead(e.target.value)} />
            </Field>
            <Field label="Cost (INR)" htmlFor="edge-cost" hint="Optional">
              <Input id="edge-cost" type="text" inputMode="decimal" value={edgeCostInr} onChange={(e) => setEdgeCostInr(e.target.value)} />
            </Field>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteEdgeTarget)}
        title="Delete persisted connection?"
        description="This removes the edge from the backend digital twin snapshot."
        confirmLabel="Delete"
        loading={deleteConnection.isPending}
        onConfirm={() => deleteEdgeTarget && deleteConnection.mutate(deleteEdgeTarget.id)}
        onClose={() => setDeleteEdgeTarget(null)}
      />
    </DashboardLayout>
  )
}

function PaletteLink({ label, count, color, to }: { label: string; count: number; color: string; to: string }) {
  return (
    <Link
      to={to}
      className="flex items-center justify-between rounded-md border border-[#EEF1F5] bg-[#F9FAFB] px-2.5 py-1.5 hover:border-[#CBD5E1] transition-colors"
    >
      <span className="flex items-center gap-2 font-medium text-[#172B3A]">
        <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: color }} />
        {label}
      </span>
      <span className="tabular-nums text-[#64748B]">{count}</span>
    </Link>
  )
}
