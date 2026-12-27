import type { Simulation } from '@/types/simulation'
import type { Candidate, Comparison, DailyResult, RecoveryResult, SimulationResult } from '@/types/recovery'

export const FURNITURE_IDS = {
  business: '00000000-0000-4000-8000-000000000001',
  wood: '00000000-0000-4000-8000-000000000002',
  supplierA: '00000000-0000-4000-8000-000000000003',
  supplierB: '00000000-0000-4000-8000-000000000004',
  supplierC: '00000000-0000-4000-8000-000000000005',
  chair: '00000000-0000-4000-8000-000000000006',
  plant: '00000000-0000-4000-8000-000000000007',
  depot: '00000000-0000-4000-8000-000000000008',
  retail: '00000000-0000-4000-8000-000000000009',
  simulation: '00000000-0000-4000-8000-000000000011',
  strategyBC: '00000000-0000-4000-8000-000000000012',
  run: '00000000-0000-4000-8000-000000000013',
  strategyBOnly: '00000000-0000-4000-8000-000000000014',
  strategyInfeasible: '00000000-0000-4000-8000-000000000015',
} as const

export const SYNTHETIC_FURNITURE_SIMULATION: Simulation = {
  id: FURNITURE_IDS.simulation,
  name: 'Synthetic furniture shutdown',
  business_id: FURNITURE_IDS.business,
  business_version: 1,
  status: 'draft',
  selected_strategy_id: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  disruption: {
    type: 'supplier_shutdown',
    target_id: FURNITURE_IDS.supplierA,
    start_day: 1,
    duration_days: 7,
    severity: 1,
    multiplier: null,
  },
  business_snapshot: {
    business: {
      id: FURNITURE_IDS.business,
      name: 'Synthetic furniture',
      template_id: null,
      horizon_days: 7,
      currency: 'INR',
      emergency_budget_minor: 6500000,
      objective: {},
      constraints: {},
      version: 1,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    },
    materials: [
      {
        id: FURNITURE_IDS.wood,
        business_id: FURNITURE_IDS.business,
        name: 'Wood',
        unit: 'kit',
      },
    ],
    suppliers: [
      {
        id: FURNITURE_IDS.supplierA,
        business_id: FURNITURE_IDS.business,
        name: 'A',
        material_id: FURNITURE_IDS.wood,
        capacity_per_day: 100,
        unit_cost_minor: 10000,
        lead_time_days: 1,
        is_available: true,
        is_active: true,
      },
      {
        id: FURNITURE_IDS.supplierB,
        business_id: FURNITURE_IDS.business,
        name: 'Supplier B',
        material_id: FURNITURE_IDS.wood,
        capacity_per_day: 80,
        unit_cost_minor: 12000,
        lead_time_days: 2,
        is_available: true,
        is_active: false,
      },
      {
        id: FURNITURE_IDS.supplierC,
        business_id: FURNITURE_IDS.business,
        name: 'Supplier C',
        material_id: FURNITURE_IDS.wood,
        capacity_per_day: 20,
        unit_cost_minor: 15000,
        lead_time_days: 2,
        is_available: true,
        is_active: false,
      },
    ],
    products: [
      {
        id: FURNITURE_IDS.chair,
        business_id: FURNITURE_IDS.business,
        name: 'Chair',
        selling_price_minor: 50000,
      },
    ],
    product_materials: [
      {
        business_id: FURNITURE_IDS.business,
        product_id: FURNITURE_IDS.chair,
        material_id: FURNITURE_IDS.wood,
        units_required: 1,
      },
    ],
    factories: [
      {
        id: FURNITURE_IDS.plant,
        business_id: FURNITURE_IDS.business,
        name: 'Plant',
        product_id: FURNITURE_IDS.chair,
        capacity_per_day: 100,
        operating_cost_minor: 0,
      },
    ],
    warehouses: [
      {
        id: FURNITURE_IDS.depot,
        business_id: FURNITURE_IDS.business,
        name: 'Depot',
        storage_limit: null,
      },
    ],
    raw_inventory: [
      {
        business_id: FURNITURE_IDS.business,
        warehouse_id: FURNITURE_IDS.depot,
        material_id: FURNITURE_IDS.wood,
        quantity: 200,
      },
    ],
    finished_inventory: [
      {
        business_id: FURNITURE_IDS.business,
        warehouse_id: FURNITURE_IDS.depot,
        product_id: FURNITURE_IDS.chair,
        quantity: 0,
      },
    ],
    orders: [
      {
        id: FURNITURE_IDS.retail,
        business_id: FURNITURE_IDS.business,
        name: 'Retail',
        product_id: FURNITURE_IDS.chair,
        quantity: 100,
        demand_type: 'daily',
        due_day: null,
        priority: 1,
      },
    ],
    connections: [],
  },
}

const makeDaily = (rows: Array<{
  day: number
  arrival: number
  raw: number
  prod: number
  fulfilled: number
  backlog: number
  normalCost: number
  emergencyCost: number
  emergencyCommitted: number
}>): DailyResult[] =>
  rows.map((r) => {
    const arrivals: Record<string, number> = r.arrival > 0 ? { [FURNITURE_IDS.wood]: r.arrival } : {}
    return {
      day: r.day,
      arrivals,
      raw_inventory: { [FURNITURE_IDS.wood]: r.raw },
      finished_inventory: { [FURNITURE_IDS.chair]: 0 },
      production: { [FURNITURE_IDS.chair]: r.prod },
      demand: { [FURNITURE_IDS.retail]: 100 },
      fulfillment: { [FURNITURE_IDS.retail]: r.fulfilled },
      backlog: { [FURNITURE_IDS.retail]: r.backlog },
      gross_revenue_minor: r.fulfilled * 50000,
      normal_procurement_cost_minor: r.normalCost,
      emergency_procurement_cost_minor: r.emergencyCost,
      operating_cost_minor: 0,
      emergency_committed_minor: r.emergencyCommitted,
    }
  })

export const SYNTHETIC_BASELINE_RESULT: SimulationResult = {
  is_feasible: true,
  metrics: {
    total_demand: 700,
    total_fulfilled: 700,
    fulfillment_percentage: 100,
    final_backlog: 0,
    gross_revenue_minor: 35000000,
    normal_procurement_cost_minor: 6000000,
    emergency_procurement_cost_minor: 0,
    operating_cost_minor: 0,
    total_cost_minor: 6000000,
    remaining_budget_minor: 6500000,
  },
  daily_results: makeDaily([
    { day: 1, arrival: 0, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 1000000, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 2, arrival: 100, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 1000000, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 3, arrival: 100, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 1000000, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 4, arrival: 100, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 1000000, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 5, arrival: 100, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 1000000, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 6, arrival: 100, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 1000000, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 7, arrival: 100, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
  ]),
  validation_errors: [],
  assumptions: [
    'Synthetic preview data matching Frontend.md furniture fixture.',
    'Opening inventory covers days 1 and 2 with no outstanding baseline shipments.',
    'Supplier A orders are placed on days 1–6 (1-day lead) for arrivals within the 7-day horizon.',
    'Operating cost is ₹0 for this synthetic fixture; gross revenue is not profit.',
  ],
}

export const SYNTHETIC_DISRUPTED_RESULT: SimulationResult = {
  is_feasible: true,
  metrics: {
    total_demand: 700,
    total_fulfilled: 200,
    fulfillment_percentage: 28.57,
    final_backlog: 500,
    gross_revenue_minor: 10000000,
    normal_procurement_cost_minor: 0,
    emergency_procurement_cost_minor: 0,
    operating_cost_minor: 0,
    total_cost_minor: 0,
    remaining_budget_minor: 6500000,
  },
  daily_results: makeDaily([
    { day: 1, arrival: 0, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 2, arrival: 0, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 3, arrival: 0, raw: 0, prod: 0, fulfilled: 0, backlog: 100, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 4, arrival: 0, raw: 0, prod: 0, fulfilled: 0, backlog: 200, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 5, arrival: 0, raw: 0, prod: 0, fulfilled: 0, backlog: 300, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 6, arrival: 0, raw: 0, prod: 0, fulfilled: 0, backlog: 400, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
    { day: 7, arrival: 0, raw: 0, prod: 0, fulfilled: 0, backlog: 500, normalCost: 0, emergencyCost: 0, emergencyCommitted: 0 },
  ]),
  validation_errors: [],
  assumptions: [
    'Synthetic preview data matching Frontend.md furniture fixture.',
    'Supplier A is unavailable on days 1–7 (severity 1.0).',
    'Alternative suppliers B and C remain inactive without explicit purchase actions.',
  ],
}

export const SYNTHETIC_B_AND_C_RESULT: SimulationResult = {
  is_feasible: true,
  metrics: {
    total_demand: 700,
    total_fulfilled: 700,
    fulfillment_percentage: 100,
    final_backlog: 0,
    gross_revenue_minor: 35000000,
    normal_procurement_cost_minor: 0,
    emergency_procurement_cost_minor: 6300000,
    operating_cost_minor: 0,
    total_cost_minor: 6300000,
    remaining_budget_minor: 200000,
  },
  daily_results: makeDaily([
    { day: 1, arrival: 0, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 1260000, emergencyCommitted: 1260000 },
    { day: 2, arrival: 0, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 1260000, emergencyCommitted: 2520000 },
    { day: 3, arrival: 100, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 1260000, emergencyCommitted: 3780000 },
    { day: 4, arrival: 100, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 1260000, emergencyCommitted: 5040000 },
    { day: 5, arrival: 100, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 1260000, emergencyCommitted: 6300000 },
    { day: 6, arrival: 100, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 0, emergencyCommitted: 6300000 },
    { day: 7, arrival: 100, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 0, emergencyCommitted: 6300000 },
  ]),
  validation_errors: [],
  assumptions: [
    'Synthetic preview data matching Frontend.md furniture fixture.',
    'Orders placed on days 1–5 arrive on days 3–7 (2-day lead time).',
    'Costs are booked on order commitment date; day 6 and day 7 emergency spend is ₹0.',
  ],
}

export const SYNTHETIC_B_ONLY_RESULT: SimulationResult = {
  is_feasible: true,
  metrics: {
    total_demand: 700,
    total_fulfilled: 600,
    fulfillment_percentage: 85.71,
    final_backlog: 100,
    gross_revenue_minor: 30000000,
    normal_procurement_cost_minor: 0,
    emergency_procurement_cost_minor: 4800000,
    operating_cost_minor: 0,
    total_cost_minor: 4800000,
    remaining_budget_minor: 1700000,
  },
  daily_results: makeDaily([
    { day: 1, arrival: 0, raw: 100, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 960000, emergencyCommitted: 960000 },
    { day: 2, arrival: 0, raw: 0, prod: 100, fulfilled: 100, backlog: 0, normalCost: 0, emergencyCost: 960000, emergencyCommitted: 1920000 },
    { day: 3, arrival: 80, raw: 0, prod: 80, fulfilled: 80, backlog: 20, normalCost: 0, emergencyCost: 960000, emergencyCommitted: 2880000 },
    { day: 4, arrival: 80, raw: 0, prod: 80, fulfilled: 80, backlog: 40, normalCost: 0, emergencyCost: 960000, emergencyCommitted: 3840000 },
    { day: 5, arrival: 80, raw: 0, prod: 80, fulfilled: 80, backlog: 60, normalCost: 0, emergencyCost: 960000, emergencyCommitted: 4800000 },
    { day: 6, arrival: 80, raw: 0, prod: 80, fulfilled: 80, backlog: 80, normalCost: 0, emergencyCost: 0, emergencyCommitted: 4800000 },
    { day: 7, arrival: 80, raw: 0, prod: 80, fulfilled: 80, backlog: 100, normalCost: 0, emergencyCost: 0, emergencyCommitted: 4800000 },
  ]),
  validation_errors: [],
  assumptions: [
    'Synthetic preview data matching Frontend.md furniture fixture.',
    'Partial recovery: Supplier B supplies 80 kits/day on days 3–7, leaving 100 units backlogged.',
  ],
}

export const SYNTHETIC_CANDIDATES: Candidate[] = [
  {
    rank: 1,
    strategy: {
      id: FURNITURE_IDS.strategyBC,
      name: 'B and C',
      source_agents: ['procurement', 'production', 'finance'],
      rationale: 'Cover the missing 100 daily kits from day 3 using Supplier B (80/day) and Supplier C (20/day).',
      actions: [
        {
          type: 'purchase_material',
          supplier_id: FURNITURE_IDS.supplierB,
          material_id: FURNITURE_IDS.wood,
          quantity_per_day: 80,
          start_day: 1,
          end_day: 5,
        },
        {
          type: 'purchase_material',
          supplier_id: FURNITURE_IDS.supplierC,
          material_id: FURNITURE_IDS.wood,
          quantity_per_day: 20,
          start_day: 1,
          end_day: 5,
        },
      ],
    },
    result: SYNTHETIC_B_AND_C_RESULT,
  },
  {
    rank: 2,
    strategy: {
      id: FURNITURE_IDS.strategyBOnly,
      name: 'B only (partial)',
      source_agents: ['procurement', 'finance'],
      rationale: 'Lower emergency procurement spend (₹48,000) by sourcing exclusively from Supplier B, leaving 100 units backlogged.',
      actions: [
        {
          type: 'purchase_material',
          supplier_id: FURNITURE_IDS.supplierB,
          material_id: FURNITURE_IDS.wood,
          quantity_per_day: 80,
          start_day: 1,
          end_day: 5,
        },
      ],
    },
    result: SYNTHETIC_B_ONLY_RESULT,
  },
  {
    rank: null,
    strategy: {
      id: FURNITURE_IDS.strategyInfeasible,
      name: 'Over-order B (rejected)',
      source_agents: ['procurement'],
      rationale: 'Attempted 100 kits/day solely from Supplier B to reduce unit cost vs. Supplier C.',
      actions: [
        {
          type: 'purchase_material',
          supplier_id: FURNITURE_IDS.supplierB,
          material_id: FURNITURE_IDS.wood,
          quantity_per_day: 100,
          start_day: 1,
          end_day: 5,
        },
      ],
    },
    result: {
      is_feasible: false,
      metrics: null,
      daily_results: [],
      validation_errors: [
        {
          code: 'CAPACITY_EXCEEDED',
          field: 'actions.0.quantity_per_day',
          message: 'Supplier B daily capacity is 80 kits/day; requested 100 kits/day.',
          day: 1,
          action_index: 0,
        },
      ],
      assumptions: ['Synthetic rejection sample demonstrating deterministic constraint checking.'],
    },
  },
]

export function makeSyntheticRecoveryResult(simulationId: string, runId: string): RecoveryResult {
  return {
    run_id: runId,
    simulation_id: simulationId,
    iteration_count: 2,
    outcome: 'improved',
    best_strategy_id: FURNITURE_IDS.strategyBC,
    candidates: SYNTHETIC_CANDIDATES,
    unmet_objectives: [],
  }
}

export function makeSyntheticComparison(simulationId: string): Comparison {
  return {
    simulation_id: simulationId,
    business_version: 1,
    baseline: SYNTHETIC_BASELINE_RESULT,
    disrupted: SYNTHETIC_DISRUPTED_RESULT,
    recovery: makeSyntheticRecoveryResult(simulationId, FURNITURE_IDS.run),
    selected_strategy_id: null,
  }
}
