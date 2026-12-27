"""Agent 04 — Finance Agent node.

Deterministic budget validation (tools.validate_budget) is strictly authoritative.
The Finance LLM interprets simulator metrics and flags risks/recommendations.
"""
from __future__ import annotations

from typing import Any

from backend.agents.llm import invoke_structured, load_prompt
from backend.agents.models import FinanceAssessment
from backend.agents.state import SimulationState
from backend.agents.tools import (
    calculate_revenue,
    calculate_total_cost,
    estimate_profit,
    validate_budget,
)
from schemas.engine_result import SimulationResult


def make_finance_node(llm: Any, emit_fn: Any, *, timeout_seconds: float, max_retries: int):
    system_prompt = load_prompt("finance")

    async def finance_node(state: SimulationState) -> dict[str, Any]:
        iteration = state.get("iteration", 1)
        current = state.get("current_candidates", [])
        if not current:
            return {}

        await emit_fn(
            event_type="agent_started",
            agent_name="finance",
            message=f"Finance agent evaluating simulated cost and budget compliance (iteration {iteration}).",
            payload={"iteration": iteration, "candidate_count": len(current)},
        )

        business_data = state["business_data"]
        target_pct = float(state.get("business_objective", {}).get("target_fulfillment_pct", 100))

        summaries = []
        primary_budget_ok = True
        for entry in current:
            res = SimulationResult.model_validate(entry["result"])
            budget_check = validate_budget(business_data, res)
            cost_info = calculate_total_cost(res)
            rev_info = calculate_revenue(res)
            profit_info = estimate_profit(res)
            if not budget_check["budget_feasible"]:
                primary_budget_ok = False
            m = res.metrics
            summaries.append({
                "name": entry["strategy"]["name"],
                "is_feasible": res.is_feasible,
                "fulfillment_percentage": m.fulfillment_percentage if m else None,
                "total_fulfilled": m.total_fulfilled if m else None,
                "gross_revenue_inr": rev_info["gross_revenue_inr"],
                "normal_procurement_cost_inr": round(cost_info.get("normal_procurement_cost_minor", 0) / 100, 2),
                "emergency_procurement_cost_inr": round(cost_info.get("emergency_procurement_cost_minor", 0) / 100, 2),
                "operating_cost_inr": round(cost_info.get("operating_cost_minor", 0) / 100, 2),
                "total_cost_inr": cost_info["total_cost_inr"],
                "gross_minus_total_cost_inr": profit_info["gross_minus_total_cost_inr"],
                "emergency_budget_ceiling_inr": budget_check["emergency_budget_ceiling_inr"],
                "remaining_budget_inr": budget_check.get("remaining_budget_inr"),
                "budget_utilization_pct": budget_check.get("utilization_pct"),
                "budget_feasible": budget_check["budget_feasible"],
                "budget_errors": budget_check["errors"],
            })

        await emit_fn(
            event_type="tool_completed",
            agent_name="finance",
            message=f"Budget validation complete for {len(summaries)} candidate(s).",
            payload={"iteration": iteration, "all_budget_feasible": primary_budget_ok},
        )

        disrupted_metrics = (state.get("disrupted_result") or {}).get("metrics") or {}
        payload = {
            "currency": "INR",
            "iteration": iteration,
            "target_fulfillment_pct": target_pct,
            "disrupted_baseline": {
                "fulfillment_percentage": disrupted_metrics.get("fulfillment_percentage"),
                "gross_revenue_inr": round((disrupted_metrics.get("gross_revenue_minor") or 0) / 100, 2),
                "total_fulfilled": disrupted_metrics.get("total_fulfilled"),
            },
            "candidates": summaries,
        }

        assessment = await invoke_structured(
            llm,
            FinanceAssessment,
            system_prompt,
            payload,
            max_retries=max_retries,
            timeout_seconds=timeout_seconds,
        )
        data = assessment.model_dump()
        # Deterministic Python validator is strictly authoritative for budget feasibility.
        if not any(s["budget_feasible"] for s in summaries):
            data["budget_feasible"] = False

        await emit_fn(
            event_type="agent_completed",
            agent_name="finance",
            message=f"Finance review complete (budget_feasible={data['budget_feasible']}). {data['reasoning'][:180]}",
            payload={
                "iteration": iteration,
                "budget_feasible": data["budget_feasible"],
                "financially_viable": data["financially_viable"],
                "concerns": data["concerns"][:4],
            },
        )

        log = {
            "agent": "finance",
            "iteration": iteration,
            "summary": f"Budget feasible={data['budget_feasible']}, viable={data['financially_viable']}",
        }
        return {
            "finance_assessment": data,
            "agent_logs": state.get("agent_logs", []) + [log],
        }

    return finance_node
