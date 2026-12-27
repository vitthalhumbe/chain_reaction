"""Agent 02 — Procurement Agent node."""
from __future__ import annotations

from typing import Any

from backend.agents.llm import invoke_structured, load_prompt
from backend.agents.models import ProcurementProposal
from backend.agents.state import SimulationState
from backend.agents.tools import (
    check_supplier_capacity,
    find_suppliers,
    get_business_state,
)


def make_procurement_node(llm: Any, emit_fn: Any, *, timeout_seconds: float, max_retries: int):
    system_prompt = load_prompt("procurement")

    async def procurement_node(state: SimulationState) -> dict[str, Any]:
        iteration = state.get("iteration", 1)
        if "procurement" not in state.get("selected_agents", ["procurement"]):
            return {}

        await emit_fn(
            event_type="agent_started",
            agent_name="procurement",
            message=f"Procurement agent scanning alternative suppliers (iteration {iteration}).",
            payload={"iteration": iteration},
        )

        business_data = state["business_data"]
        disruption = state.get("disruption")
        analysis = state.get("dependency_analysis", {})
        biz_state = get_business_state(business_data)

        affected_mat_ids = [m["id"] for m in analysis.get("affected_materials", [])] or None
        suppliers = find_suppliers(business_data, disruption, affected_mat_ids)
        eligible = [s for s in suppliers if s["can_order_emergency"]]

        # Compute capacity check summary for eligible suppliers
        capacity_checks = {}
        for s in eligible:
            days = s["spare_capacity_days"]
            if days:
                capacity_checks[s["name"]] = check_supplier_capacity(
                    business_data, disruption, s["supplier_id"], min(days), max(days)
                )

        await emit_fn(
            event_type="tool_completed",
            agent_name="procurement",
            message=f"Evaluated {len(suppliers)} suppliers; {len(eligible)} eligible for emergency orders.",
            payload={
                "iteration": iteration,
                "total_suppliers": len(suppliers),
                "eligible_count": len(eligible),
                "material_shortages": analysis.get("material_shortages", {}),
            },
        )

        disrupted_metrics = (state.get("disrupted_result") or {}).get("metrics") or {}
        payload = {
            "iteration": iteration,
            "horizon_days": biz_state["horizon_days"],
            "emergency_budget_ceiling_minor": biz_state["emergency_budget_ceiling_minor"],
            "emergency_budget_ceiling_inr": biz_state["emergency_budget_ceiling_inr"],
            "target_fulfillment_pct": biz_state["target_fulfillment_pct"],
            "disrupted_metrics": {
                "total_demand": disrupted_metrics.get("total_demand"),
                "total_fulfilled": disrupted_metrics.get("total_fulfilled"),
                "fulfillment_percentage": disrupted_metrics.get("fulfillment_percentage"),
                "final_backlog": disrupted_metrics.get("final_backlog"),
            },
            "material_shortages": analysis.get("material_shortages", {}),
            "suppliers": suppliers,
            "capacity_checks": capacity_checks,
            "prior_proposal": state.get("procurement_proposal"),
            "revision_feedback": state.get("feedback", []),
        }

        proposal = await invoke_structured(
            llm,
            ProcurementProposal,
            system_prompt,
            payload,
            max_retries=max_retries,
            timeout_seconds=timeout_seconds,
        )
        data = proposal.model_dump()
        count = len(data["purchases"])

        await emit_fn(
            event_type="agent_completed",
            agent_name="procurement",
            message=f"Procurement proposed {count} emergency purchase order(s). {data['reasoning'][:180]}",
            payload={"iteration": iteration, "purchase_count": count, "risks": data["risks"][:5]},
        )

        log = {
            "agent": "procurement",
            "iteration": iteration,
            "summary": f"Proposed {count} purchase order(s)",
        }
        return {
            "procurement_proposal": data,
            "agent_logs": state.get("agent_logs", []) + [log],
        }

    return procurement_node
