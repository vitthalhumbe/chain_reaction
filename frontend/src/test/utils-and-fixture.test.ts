import { strategySnapshot } from '@/mocks/mock-adapter'
import { describe, expect, it } from 'vitest'
import { formatInrFromPaise, formatPaiseInputValue, inrToPaise } from '@/utils/money'
import { deriveSetupChecklist, createSnapshotLookups } from '@/utils/snapshot'
import { SYNTHETIC_BASELINE_RESULT, SYNTHETIC_DISRUPTED_RESULT, SYNTHETIC_B_ONLY_RESULT, SYNTHETIC_B_AND_C_RESULT, SYNTHETIC_FURNITURE_SIMULATION, SYNTHETIC_CANDIDATES } from '@/mocks/fixtures/furniture'

describe('money utilities (integer paise <-> INR)', () => {
  it('converts integer and decimal INR strings to exact integer paise', () => {
    expect(inrToPaise('500')).toBe(50000)
    expect(inrToPaise('65000')).toBe(6500000)
    expect(inrToPaise('120.50')).toBe(12050)
    expect(inrToPaise('0')).toBe(0)
    expect(inrToPaise('1,250.05')).toBe(125005)
  })

  it('rejects invalid currency strings', () => {
    expect(() => inrToPaise('-10')).toThrow()
    expect(() => inrToPaise('12.345')).toThrow()
    expect(() => inrToPaise('abc')).toThrow()
    expect(() => inrToPaise('')).toThrow()
  })

  it('formats paise into INR display and input strings', () => {
    expect(formatInrFromPaise(50000)).toContain('500')
    expect(formatPaiseInputValue(6500000)).toBe('65000')
    expect(formatPaiseInputValue(12050)).toBe('120.50')
  })
})

describe('snapshot utilities', () => {
  it('derives setup checklist counts from actual snapshot', () => {
    const checklist = deriveSetupChecklist(SYNTHETIC_FURNITURE_SIMULATION.business_snapshot)
    expect(checklist.find((c) => c.key === 'suppliers')?.count).toBe(3)
    expect(checklist.find((c) => c.key === 'suppliers')?.complete).toBe(true)
    expect(checklist.find((c) => c.key === 'connections')?.count).toBe(0)
    expect(checklist.find((c) => c.key === 'connections')?.complete).toBe(false)
  })

  it('resolves entity names and action summaries from snapshot IDs', () => {
    const lookups = createSnapshotLookups(SYNTHETIC_FURNITURE_SIMULATION.business_snapshot)
    expect(lookups.disruptionTargetName(SYNTHETIC_FURNITURE_SIMULATION.disruption)).toBe('A')
    const action = SYNTHETIC_CANDIDATES[0]!.strategy.actions[0]!
    expect(lookups.actionSummary(action)).toBe('Purchase 80 Wood kits per day from Supplier B (Days 1–5)')
  })

  it('uses the preview catalog for mock actions and the saved catalog for live actions', () => {
    const saved = structuredClone(SYNTHETIC_FURNITURE_SIMULATION)
    saved.business_snapshot.materials[0]!.id = 'live-material'
    saved.business_snapshot.materials[0]!.name = 'Steel'
    saved.business_snapshot.materials[0]!.unit = 'kg'
    saved.business_snapshot.suppliers[1]!.id = 'live-supplier'
    saved.business_snapshot.suppliers[1]!.name = 'Pune Metals'
    const actions = SYNTHETIC_CANDIDATES[0]!.strategy.actions
    const preview = createSnapshotLookups(strategySnapshot(true, saved))
    expect(actions.map(preview.actionSummary)).toEqual([
      'Purchase 80 Wood kits per day from Supplier B (Days 1–5)',
      'Purchase 20 Wood kits per day from Supplier C (Days 1–5)',
    ])
    const live = createSnapshotLookups(strategySnapshot(false, saved))
    const action = actions[0]!
    if (action.type !== 'purchase_material') throw new Error('Expected purchase action')
    expect(live.actionSummary({ ...action, material_id: 'live-material', supplier_id: 'live-supplier' }))
      .toBe('Purchase 80 kg of Steel per day from Pune Metals (Days 1–5)')
    expect(live.actionSummary(action)).not.toContain('00000000')
  })
})

describe('synthetic furniture regression fixture (Frontend.md)', () => {
  it('matches exact documented 7-day regression metrics', () => {
    expect(SYNTHETIC_BASELINE_RESULT.metrics?.total_fulfilled).toBe(700)
    expect(SYNTHETIC_BASELINE_RESULT.metrics?.fulfillment_percentage).toBe(100)
    expect(SYNTHETIC_BASELINE_RESULT.metrics?.gross_revenue_minor).toBe(35000000)

    expect(SYNTHETIC_DISRUPTED_RESULT.metrics?.total_fulfilled).toBe(200)
    expect(SYNTHETIC_DISRUPTED_RESULT.metrics?.fulfillment_percentage).toBe(28.57)
    expect(SYNTHETIC_DISRUPTED_RESULT.metrics?.gross_revenue_minor).toBe(10000000)
    expect(SYNTHETIC_DISRUPTED_RESULT.metrics?.final_backlog).toBe(500)

    expect(SYNTHETIC_B_ONLY_RESULT.metrics?.total_fulfilled).toBe(600)
    expect(SYNTHETIC_B_ONLY_RESULT.metrics?.fulfillment_percentage).toBe(85.71)
    expect(SYNTHETIC_B_ONLY_RESULT.metrics?.emergency_procurement_cost_minor).toBe(4800000)

    expect(SYNTHETIC_B_AND_C_RESULT.metrics?.total_fulfilled).toBe(700)
    expect(SYNTHETIC_B_AND_C_RESULT.metrics?.fulfillment_percentage).toBe(100)
    expect(SYNTHETIC_B_AND_C_RESULT.metrics?.emergency_procurement_cost_minor).toBe(6300000)
    expect(SYNTHETIC_B_AND_C_RESULT.metrics?.remaining_budget_minor).toBe(200000)
  })
})
