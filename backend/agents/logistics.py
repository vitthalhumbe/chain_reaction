"""Agent 05 — Logistics Agent node."""
from __future__ import annotations

from typing import Any

from backend.agents.llm import invoke_structured, load_prompt
from backend.agents.models import LogisticsProposal
from backend.agents.state import SimulationState
from backend.agents.tools import allocate_inventory, estimate_delivery_delays


def make_logistics_node(llm: Any, emit_fn: Any, *, timeout_seconds: float, max_retries: int):
    system_prompt = load_prompt("logistics")

    async def logistics_node(state: SimulationState) -> dict[str, Any]:
        iteration = state.get("iteration", 1)
        if "logistics" not in state.get("selected_agents", ["logistics"]):
            return {}

        await emit_fn(
            event_type="agent_started",
            agent_name="logistics",
            message=f"Logistics agent reviewing inventory and order fulfillment priorities (iteration {iteration}).",
            payload={"iteration": iteration},
        )

        business_data = state["business_data"]
        disruption = state.get("disruption")
        alloc_ctx = allocate_inventory(business_data, disruption)
        delay_ctx = estimate_delivery_delays(state.get("disrupted_result"))

        await emit_fn(
            event_type="tool_completed",
            agent_name="logistics",
            message=f"Reviewed {len(alloc_ctx['orders'])} order stream(s); disrupted backlog is {delay_ctx['final_backlog']} unit(s).",
            payload={
                "iteration": iteration,
                "order_count": len(alloc_ctx["orders"]),
                "disrupted_backlog": delay_ctx["final_backlog"],
            },
        )

        payload = {
            "iteration": iteration,
            "horizon_days": business_data["business"]["horizon_days"],
            "inventory": alloc_ctx["inventory"],
            "orders": alloc_ctx["orders"],
            "disrupted_delays": delay_ctx,
            "production_summary": (state.get("production_proposal") or {}).get("reasoning", ""),
            "revision_feedback": state.get("feedback", []),
        }

        proposal = await invoke_structured(
            llm,
            LogisticsProposal,
            system_prompt,
            payload,
            max_retries=max_retries,
            timeout_seconds=timeout_seconds,
        )
        data = proposal.model_dump()
        count = len(data["allocations"])

        await emit_fn(
            event_type="agent_completed",
            agent_name="logistics",
            message=(
                f"Logistics proposed {count} order priority allocation(s). {data['reasoning'][:180]}"
                if count
                else f"Logistics retained baseline priority order. {data['reasoning'][:180]}"
            ),
            payload={"iteration": iteration, "allocation_count": count, "delayed_orders": data["delayed_orders"][:5]},
        )

        log = {
            "agent": "logistics",
            "iteration": iteration,
            "summary": f"Proposed {count} order allocation override(s)",
        }
        return {
            "logistics_proposal": data,
            "agent_logs": state.get("agent_logs", []) + [log],
        }

    return logistics_node
