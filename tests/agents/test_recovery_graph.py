"""End-to-end LangGraph workflow tests covering regression, retry loop, and failures."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from uuid import uuid4

from backend.agents.graph import run_recovery
from backend.agents.models import (
    CrisisPlan,
    FinanceAssessment,
    LogisticsProposal,
    ProcurementProposal,
    ProductionProposal,
)
from backend.simulation import simulate
from schemas.recovery import RecoveryContext
from schemas.simulation import BusinessSnapshot, ScenarioDisruption, Simulation

FIXTURE = Path(__file__).parents[2] / "backend" / "datasets" / "furniture_v1.json"
SUP_A = "00000000-0000-4000-8000-000000000003"
SUP_B = "00000000-0000-4000-8000-000000000004"
SUP_C = "00000000-0000-4000-8000-000000000005"
MAT_WOOD = "00000000-0000-4000-8000-000000000002"
FAC_PLANT = "00000000-0000-4000-8000-000000000007"
ORDER_RETAIL = "00000000-0000-4000-8000-000000000009"


class ScriptedLLM:
    """Returns pre-scripted structured Pydantic outputs keyed by schema name."""

    def __init__(self, script: dict[str, list]):
        self.script = {k: list(v) for k, v in script.items()}
        self.calls: list[str] = []

    def with_structured_output(self, schema):
        parent = self

        class _Runnable:
            async def ainvoke(self, messages):
                name = schema.__name__
                parent.calls.append(name)
                return parent.script[name].pop(0)

        return _Runnable()


def make_context(data: dict, disruption: dict) -> RecoveryContext:
    snap = BusinessSnapshot.model_validate(data)
    dis = ScenarioDisruption.model_validate(disruption)
    baseline = simulate(snap, None)
    disrupted = simulate(snap, dis)
    sim = Simulation(
        id=uuid4(),
        business_id=snap.business.id,
        business_version=snap.business.version,
        name="Scenario",
        disruption=dis,
        status="disrupted",
        selected_strategy_id=None,
        created_at=snap.business.created_at,
        updated_at=snap.business.updated_at,
        business_snapshot=snap,
    )
    return RecoveryContext(run_id=uuid4(), simulation=sim, baseline=baseline, disrupted=disrupted)


def test_furniture_shutdown_bc_and_b_only_ranked():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    disruption = {"type": "supplier_shutdown", "target_id": SUP_A, "start_day": 1, "duration_days": 7, "severity": 1.0}
    context = make_context(data, disruption)
    events = []

    async def emit(**kw):
        events.append(kw)

    llm = ScriptedLLM({
        "CrisisPlan": [CrisisPlan(disruption_type="supplier_shutdown", severity="critical", strategy_focus="Activate B and C.")],
        "ProcurementProposal": [ProcurementProposal(
            purchases=[
                {"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 80, "start_day": 1, "end_day": 5},
                {"supplier_id": SUP_C, "material_id": MAT_WOOD, "quantity_per_day": 20, "start_day": 1, "end_day": 5},
            ],
            reasoning="Activate both B and C for 100% recovery.",
            risks=[],
        )],
        "ProductionProposal": [ProductionProposal(adjustments=[], reasoning="Run full feasible capacity.", risks=[])],
        "LogisticsProposal": [LogisticsProposal(allocations=[], delayed_orders=[], reasoning="Keep priority.", risks=[])],
        "FinanceAssessment": [FinanceAssessment(budget_feasible=True, financially_viable=True, reasoning="Within ₹65,000 budget.")],
    })

    result = asyncio.run(run_recovery(context, emit, llm=llm))
    assert result.outcome == "improved"
    assert result.iteration_count == 1
    assert len(result.candidates) == 3  # B+C, B only, C only
    best = result.candidates[0]
    assert best.rank == 1
    assert best.result.metrics.total_fulfilled == 700
    assert best.result.metrics.fulfillment_percentage == 100.0
    assert best.result.metrics.emergency_procurement_cost_minor == 6_300_000
    second = result.candidates[1]
    assert second.result.metrics.total_fulfilled == 600
    assert second.result.metrics.emergency_procurement_cost_minor == 4_800_000
    assert sum(1 for e in events if e["event_type"] == "iteration_started") == 1


def test_targeted_retry_improves_b_only_to_bc():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    disruption = {"type": "supplier_shutdown", "target_id": SUP_A, "start_day": 1, "duration_days": 7, "severity": 1.0}
    context = make_context(data, disruption)
    events = []

    async def emit(**kw):
        events.append(kw)

    llm = ScriptedLLM({
        "CrisisPlan": [CrisisPlan(disruption_type="supplier_shutdown", severity="high", strategy_focus="Start with B.")],
        "ProcurementProposal": [
            # Iteration 1: only B (85.71% < 100% target)
            ProcurementProposal(
                purchases=[{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 80, "start_day": 1, "end_day": 5}],
                reasoning="Start with cheapest alternative B.",
                risks=["100 units short"],
            ),
            # Iteration 2: add C -> 100%
            ProcurementProposal(
                purchases=[
                    {"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 80, "start_day": 1, "end_day": 5},
                    {"supplier_id": SUP_C, "material_id": MAT_WOOD, "quantity_per_day": 20, "start_day": 1, "end_day": 5},
                ],
                reasoning="Added supplier C to meet 100% target.",
                risks=[],
            ),
        ],
        "ProductionProposal": [ProductionProposal(adjustments=[], reasoning="Full capacity.", risks=[])],
        "LogisticsProposal": [LogisticsProposal(allocations=[], delayed_orders=[], reasoning="Default priority.", risks=[])],
        "FinanceAssessment": [
            FinanceAssessment(budget_feasible=True, financially_viable=True, reasoning="B fits budget."),
            FinanceAssessment(budget_feasible=True, financially_viable=True, reasoning="B+C fits budget."),
        ],
    })

    result = asyncio.run(run_recovery(context, emit, llm=llm))
    assert result.iteration_count == 2
    assert result.outcome == "improved"
    assert result.candidates[0].result.metrics.total_fulfilled == 700
    # Targeted retry did NOT re-call CrisisPlan, Production, or Logistics on iteration 2
    assert llm.calls.count("CrisisPlan") == 1
    assert llm.calls.count("ProductionProposal") == 1
    assert llm.calls.count("LogisticsProposal") == 1
    assert llm.calls.count("ProcurementProposal") == 2


def test_zero_budget_stops_early():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["business"]["emergency_budget_minor"] = 0
    disruption = {"type": "supplier_shutdown", "target_id": SUP_A, "start_day": 1, "duration_days": 7, "severity": 1.0}
    context = make_context(data, disruption)

    llm = ScriptedLLM({
        "CrisisPlan": [CrisisPlan(disruption_type="supplier_shutdown", severity="critical", strategy_focus="No budget.")],
        "ProcurementProposal": [ProcurementProposal(purchases=[], reasoning="Zero emergency budget.", risks=["Unrecoverable"])],
        "ProductionProposal": [ProductionProposal(adjustments=[], reasoning="Limited by opening stock.", risks=[])],
        "LogisticsProposal": [LogisticsProposal(allocations=[], delayed_orders=[ORDER_RETAIL], reasoning="Delay retail.", risks=[])],
        "FinanceAssessment": [],
    })

    result = asyncio.run(run_recovery(context, llm=llm))
    assert result.iteration_count == 1
    assert result.outcome == "infeasible"
    assert result.unmet_objectives


def test_no_alternative_suppliers_stops_early():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["suppliers"] = [data["suppliers"][0]]  # only supplier A
    disruption = {"type": "supplier_shutdown", "target_id": SUP_A, "start_day": 1, "duration_days": 7, "severity": 1.0}
    context = make_context(data, disruption)

    llm = ScriptedLLM({
        "CrisisPlan": [CrisisPlan(disruption_type="supplier_shutdown", severity="critical", strategy_focus="Check alternatives.")],
        "ProcurementProposal": [ProcurementProposal(purchases=[], reasoning="No alternative suppliers configured.", risks=[])],
        "ProductionProposal": [ProductionProposal(adjustments=[], reasoning="Run opening stock.", risks=[])],
        "LogisticsProposal": [LogisticsProposal(allocations=[], delayed_orders=[ORDER_RETAIL], reasoning="Shortfall.", risks=[])],
        "FinanceAssessment": [],
    })

    result = asyncio.run(run_recovery(context, llm=llm))
    assert result.iteration_count == 1
    assert result.outcome == "infeasible"
    assert any("No available alternative" in msg or "alternative" in msg.lower() for msg in result.unmet_objectives)


def test_demand_surge_and_factory_breakdown():
    # Demand surge
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    surge = {"type": "demand_surge", "target_id": ORDER_RETAIL, "start_day": 3, "duration_days": 2, "multiplier": 1.5}
    ctx_surge = make_context(data, surge)
    llm_surge = ScriptedLLM({
        "CrisisPlan": [CrisisPlan(disruption_type="demand_surge", severity="high", strategy_focus="Supplement supply.")],
        "ProcurementProposal": [
            ProcurementProposal(
                purchases=[{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 50, "start_day": 1, "end_day": 2}],
                reasoning="Add buffer stock from B.",
                risks=[],
            ),
            # Iteration 2 repeats same proposal -> evaluator stops early (no wasted iter 3!)
            ProcurementProposal(
                purchases=[{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 50, "start_day": 1, "end_day": 2}],
                reasoning="Plant capacity limits further surge recovery.",
                risks=["Capacity-constrained backlog remains"],
            ),
        ],
        "ProductionProposal": [ProductionProposal(adjustments=[], reasoning="Full plant output.", risks=[])],
        "LogisticsProposal": [LogisticsProposal(allocations=[], delayed_orders=[], reasoning="Default priority.", risks=[])],
        "FinanceAssessment": [FinanceAssessment(budget_feasible=True, financially_viable=True, reasoning="Within budget.")],
    })
    res_surge = asyncio.run(run_recovery(ctx_surge, llm=llm_surge))
    assert res_surge.candidates
    assert res_surge.iteration_count == 2

    # Factory breakdown
    breakdown = {"type": "factory_breakdown", "target_id": FAC_PLANT, "start_day": 2, "duration_days": 3, "severity": 0.6}
    ctx_fb = make_context(data, breakdown)
    llm_fb = ScriptedLLM({
        "CrisisPlan": [CrisisPlan(disruption_type="factory_breakdown", severity="high", strategy_focus="Mitigate capacity drop.")],
        "ProcurementProposal": [
            ProcurementProposal(purchases=[], reasoning="Material not the bottleneck.", risks=[]),
            ProcurementProposal(purchases=[], reasoning="Extra material cannot bypass plant breakdown.", risks=[]),
        ],
        "ProductionProposal": [ProductionProposal(
            adjustments=[{"factory_id": FAC_PLANT, "daily_cap": 40, "start_day": 2, "end_day": 4}],
            reasoning="Cap reflects 60% breakdown.",
            risks=["Backlog rises during outage"],
        )],
        "LogisticsProposal": [LogisticsProposal(allocations=[], delayed_orders=[ORDER_RETAIL], reasoning="Expect backlog.", risks=[])],
        "FinanceAssessment": [FinanceAssessment(budget_feasible=True, financially_viable=True, reasoning="Zero emergency spend.")],
    })
    res_fb = asyncio.run(run_recovery(ctx_fb, llm=llm_fb))
    assert res_fb.candidates and res_fb.candidates[0].result.is_feasible
    assert res_fb.iteration_count == 2
