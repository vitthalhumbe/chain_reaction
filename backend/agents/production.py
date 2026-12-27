"""Agent 03 — Production Agent node."""
from __future__ import annotations

from typing import Any

from backend.agents.llm import invoke_structured, load_prompt
from backend.agents.models import ProductionProposal
from backend.agents.state import SimulationState
from backend.agents.tools import generate_production_schedule


def make_production_node(llm: Any, emit_fn: Any, *, timeout_seconds: float, max_retries: int):
    system_prompt = load_prompt("production")

    async def production_node(state: SimulationState) -> dict[str, Any]:
        iteration = state.get("iteration", 1)
        if "production" not in state.get("selected_agents", ["production"]):
            return {}

        await emit_fn(
            event_type="agent_started",
            agent_name="production",
            message=f"Production agent reviewing plant capacity and material arrivals (iteration {iteration}).",
            payload={"iteration": iteration},
        )

        business_data = state["business_data"]
        disruption = state.get("disruption")
        purchases = (state.get("procurement_proposal") or {}).get("purchases", [])
        schedule_ctx = generate_production_schedule(business_data, disruption, purchases)

        await emit_fn(
            event_type="tool_completed",
            agent_name="production",
            message=f"Projected material arrivals and capacity across {len(schedule_ctx['capacities'])} plant(s).",
            payload={
                "iteration": iteration,
                "factory_count": len(schedule_ctx["capacities"]),
                "cumulative_material_available": schedule_ctx["supply_projection"]["cumulative_material_available"],
            },
        )

        payload = {
            "iteration": iteration,
            "horizon_days": business_data["business"]["horizon_days"],
            "disruption_events": state.get("dependency_analysis", {}).get("events", []),
            "capacities": schedule_ctx["capacities"],
            "bom": schedule_ctx["bom"],
            "projected_arrivals_by_day": schedule_ctx["supply_projection"]["projected_arrivals_by_day"],
            "cumulative_material_available": schedule_ctx["supply_projection"]["cumulative_material_available"],
            "procurement_summary": (state.get("procurement_proposal") or {}).get("reasoning", ""),
            "revision_feedback": state.get("feedback", []),
        }

        proposal = await invoke_structured(
            llm,
            ProductionProposal,
            system_prompt,
            payload,
            max_retries=max_retries,
            timeout_seconds=timeout_seconds,
        )
        data = proposal.model_dump()
        count = len(data["adjustments"])

        await emit_fn(
            event_type="agent_completed",
            agent_name="production",
            message=(
                f"Production proposed {count} schedule adjustment(s). {data['reasoning'][:180]}"
                if count
                else f"Production recommended full material-constrained capacity. {data['reasoning'][:180]}"
            ),
            payload={"iteration": iteration, "adjustment_count": count, "risks": data["risks"][:5]},
        )

        log = {
            "agent": "production",
            "iteration": iteration,
            "summary": f"Proposed {count} production adjustment(s)",
        }
        return {
            "production_proposal": data,
            "agent_logs": state.get("agent_logs", []) + [log],
        }

    return production_node
