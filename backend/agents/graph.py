"""LangGraph StateGraph wiring and public runner entry points for ChainReaction.

Primary FastAPI integration entry point:
    async def run_recovery(context: RecoveryContext, emit: Emitter) -> RecoveryResult

Direct blueprint-compatible entry point:
    async def run_recovery_workflow(business_data, disruption, objectives, event_callback=None) -> dict
"""
from __future__ import annotations

import inspect
from typing import Any
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from backend.agents.finance import make_finance_node
from backend.agents.llm import build_llm, get_agent_config
from backend.agents.logistics import make_logistics_node
from backend.agents.orchestrator import make_crisis_planner_node, make_recovery_evaluator_node
from backend.agents.procurement import make_procurement_node
from backend.agents.production import make_production_node
from backend.agents.simulation_adapter import simulate_recovery_plan
from backend.agents.state import SimulationState
from backend.agents.strategy import build_candidates
from backend.agents.tools import get_budget_ceiling_minor
from backend.agents.validation import validate_strategy_actions
from schemas.recovery import RecoveryContext
from schemas.simulation import BusinessSnapshot, ScenarioDisruption
from schemas.strategy import Candidate, RecoveryResult


def _make_safe_emitter(emit: Any):
    async def _emit(
        *,
        event_type: str,
        message: str,
        agent_name: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        if emit is None:
            return
        safe_msg = (str(message).strip() or event_type)[:512]
        safe_payload = payload if isinstance(payload, dict) else {}
        result = emit(
            event_type=event_type,
            message=safe_msg,
            agent_name=agent_name,
            payload=safe_payload,
        )
        if inspect.isawaitable(result):
            await result

    return _emit


def build_recovery_graph(
    *,
    llm: Any,
    emit: Any = None,
    timeout_seconds: float = 30.0,
    max_retries: int = 2,
):
    """Compile the bounded 5-agent LangGraph StateGraph."""
    safe_emit = _make_safe_emitter(emit)

    async def build_strategy_node(state: SimulationState) -> dict[str, Any]:
        iteration = state.get("iteration", 1)
        snap = BusinessSnapshot.model_validate(state["business_data"])
        strategies, val_errors, seen = build_candidates(
            snap,
            state.get("disruption"),
            state.get("procurement_proposal"),
            state.get("production_proposal"),
            state.get("logistics_proposal"),
            iteration=iteration,
            max_candidates=state.get("max_candidates_per_iter", 5),
            seen_signatures=set(state.get("seen_action_signatures", [])),
        )
        if val_errors:
            await safe_emit(
                event_type="validation_failed",
                agent_name="orchestrator",
                message=f"Rejected {len(val_errors)} invalid proposal element(s): {val_errors[0][:220]}",
                payload={"iteration": iteration, "error_count": len(val_errors)},
            )
        if strategies:
            await safe_emit(
                event_type="strategy_proposed",
                agent_name="orchestrator",
                message=f"Assembled {len(strategies)} candidate strategy option(s) for simulation.",
                payload={"iteration": iteration, "names": [s.name for s in strategies]},
            )
        return {
            "current_candidates": [{"strategy": s.model_dump(mode="json")} for s in strategies],
            "validation_errors": val_errors,
            "seen_action_signatures": sorted(seen),
        }

    async def validate_node(state: SimulationState) -> dict[str, Any]:
        snap = BusinessSnapshot.model_validate(state["business_data"])
        disruption = state.get("disruption")
        errors = list(state.get("validation_errors", []))
        valid_entries: list[dict[str, Any]] = []
        for entry in state.get("current_candidates", []):
            from schemas.strategy import Strategy

            strat = Strategy.model_validate(entry["strategy"])
            strat_errors = validate_strategy_actions(snap, disruption, strat)
            if strat_errors:
                errors.extend(strat_errors)
            else:
                valid_entries.append(entry)
        return {
            "current_candidates": valid_entries,
            "validation_errors": errors,
        }

    async def simulate_node(state: SimulationState) -> dict[str, Any]:
        iteration = state.get("iteration", 1)
        business_data = state["business_data"]
        disruption = state.get("disruption")
        evaluated_entries: list[dict[str, Any]] = []
        sim_results = list(state.get("simulation_results", []))

        for entry in state.get("current_candidates", []):
            result = simulate_recovery_plan(business_data, disruption, entry["strategy"])
            res_dump = result.model_dump(mode="json")
            candidate_dump = {
                "strategy": entry["strategy"],
                "result": res_dump,
                "rank": None,
            }
            evaluated_entries.append(candidate_dump)
            sim_results.append(res_dump)
            m = result.metrics
            msg = (
                f"Simulated '{entry['strategy']['name']}': {m.fulfillment_percentage}% fulfillment, "
                f"emergency spend ₹{m.emergency_procurement_cost_minor / 100:,.0f}."
                if result.is_feasible and m
                else f"Simulated '{entry['strategy']['name']}': infeasible ({len(result.validation_errors)} issue(s))."
            )
            await safe_emit(
                event_type="simulation_completed",
                agent_name="orchestrator",
                message=msg,
                payload={
                    "iteration": iteration,
                    "strategy_name": entry["strategy"]["name"],
                    "is_feasible": result.is_feasible,
                    "fulfillment_percentage": m.fulfillment_percentage if m else None,
                    "emergency_cost_minor": m.emergency_procurement_cost_minor if m else None,
                },
            )

        return {
            "current_candidates": evaluated_entries,
            "all_candidates": state.get("all_candidates", []) + evaluated_entries,
            "simulation_results": sim_results,
        }

    def route_after_validate(state: SimulationState) -> str:
        return "simulate" if state.get("current_candidates") else "evaluate"

    def route_after_review(state: SimulationState) -> str:
        return "retry" if state.get("final_status") == "retry" else "finish"

    builder = StateGraph(SimulationState)
    builder.add_node(
        "crisis_planner",
        make_crisis_planner_node(llm, safe_emit, timeout_seconds=timeout_seconds, max_retries=max_retries),
    )
    builder.add_node(
        "procurement",
        make_procurement_node(llm, safe_emit, timeout_seconds=timeout_seconds, max_retries=max_retries),
    )
    builder.add_node(
        "production",
        make_production_node(llm, safe_emit, timeout_seconds=timeout_seconds, max_retries=max_retries),
    )
    builder.add_node(
        "logistics",
        make_logistics_node(llm, safe_emit, timeout_seconds=timeout_seconds, max_retries=max_retries),
    )
    builder.add_node("build_strategy", build_strategy_node)
    builder.add_node("validate", validate_node)
    builder.add_node("simulate", simulate_node)
    builder.add_node(
        "finance",
        make_finance_node(llm, safe_emit, timeout_seconds=timeout_seconds, max_retries=max_retries),
    )
    builder.add_node("recovery_evaluator", make_recovery_evaluator_node(safe_emit))

    builder.add_edge(START, "crisis_planner")
    builder.add_edge("crisis_planner", "procurement")
    builder.add_edge("procurement", "production")
    builder.add_edge("production", "logistics")
    builder.add_edge("logistics", "build_strategy")
    builder.add_edge("build_strategy", "validate")
    builder.add_conditional_edges(
        "validate",
        route_after_validate,
        {"simulate": "simulate", "evaluate": "recovery_evaluator"},
    )
    builder.add_edge("simulate", "finance")
    builder.add_edge("finance", "recovery_evaluator")
    builder.add_conditional_edges(
        "recovery_evaluator",
        route_after_review,
        {"retry": "crisis_planner", "finish": END},
    )

    return builder.compile()


def _initial_state(
    *,
    run_id: str,
    simulation_id: str,
    business_data: dict[str, Any],
    disruption: dict[str, Any] | None,
    baseline_result: dict[str, Any] | None,
    disrupted_result: dict[str, Any] | None,
    objectives: dict[str, Any],
    max_iterations: int = 3,
    max_candidates_per_iter: int = 5,
) -> SimulationState:
    return {
        "run_id": run_id,
        "simulation_id": simulation_id,
        "business_id": business_data["business"]["id"],
        "business_data": business_data,
        "disruption": disruption,
        "business_objective": objectives,
        "baseline_result": baseline_result,
        "disrupted_result": disrupted_result,
        "selected_agents": ["procurement", "production", "logistics", "finance"],
        "current_candidates": [],
        "all_candidates": [],
        "simulation_results": [],
        "validation_errors": [],
        "seen_action_signatures": [],
        "feedback": [],
        "revision_targets": [],
        "iteration": 0,
        "max_iterations": max(1, min(3, max_iterations)),
        "max_candidates_per_iter": max(1, min(5, max_candidates_per_iter)),
        "recommended_strategy": None,
        "best_strategy_id": None,
        "unmet_objectives": [],
        "outcome": "infeasible",
        "final_status": "running",
        "agent_logs": [],
    }


async def run_recovery(
    context: RecoveryContext,
    emit: Any = None,
    *,
    llm: Any = None,
) -> RecoveryResult:
    """FastAPI background worker adapter: RecoveryContext -> RecoveryResult."""
    cfg = get_agent_config()
    active_llm = llm if llm is not None else build_llm(cfg)
    twin = context.simulation.business_snapshot
    disruption = (
        context.simulation.disruption.model_dump(mode="json")
        if context.simulation.disruption
        else None
    )
    business_data = twin.model_dump(mode="json")
    objectives = {
        "horizon_days": twin.business.horizon_days,
        "target_fulfillment_pct": float(twin.business.objective.get("target_fulfillment_pct", 100)),
        "max_emergency_budget_minor": get_budget_ceiling_minor(twin),
        "primary": twin.business.objective.get("primary", "maximize_fulfillment"),
        "secondary": twin.business.objective.get("secondary", "minimize_emergency_spend"),
    }

    graph = build_recovery_graph(
        llm=active_llm,
        emit=emit,
        timeout_seconds=float(cfg["timeout_seconds"]),
        max_retries=int(cfg["max_retries"]),
    )
    initial = _initial_state(
        run_id=str(context.run_id),
        simulation_id=str(context.simulation.id),
        business_data=business_data,
        disruption=disruption,
        baseline_result=context.baseline.model_dump(mode="json") if context.baseline else None,
        disrupted_result=context.disrupted.model_dump(mode="json") if context.disrupted else None,
        objectives=objectives,
        max_iterations=int(cfg["max_iterations"]),
        max_candidates_per_iter=int(cfg["max_candidates_per_iter"]),
    )

    final_state = await graph.ainvoke(initial)
    candidates = [Candidate.model_validate(c) for c in final_state.get("all_candidates", [])]
    outcome = final_state.get("outcome", "infeasible")
    if outcome not in ("improved", "no_improvement", "infeasible"):
        outcome = "infeasible"
    unmet = list(final_state.get("unmet_objectives", []))
    if not candidates and (outcome != "infeasible" or not unmet):
        outcome = "infeasible"
        unmet.append("No feasible recovery candidates satisfied the business constraints.")

    best_id = final_state.get("best_strategy_id")
    return RecoveryResult(
        run_id=context.run_id,
        simulation_id=context.simulation.id,
        iteration_count=int(final_state.get("iteration", 1)),
        outcome=outcome,
        best_strategy_id=best_id if outcome == "improved" else None,
        candidates=candidates,
        unmet_objectives=unmet,
    )


async def run_recovery_workflow(
    business_data: dict[str, Any],
    disruption: dict[str, Any] | None,
    objectives: dict[str, Any] | None = None,
    event_callback: Any = None,
    *,
    llm: Any = None,
) -> dict[str, Any]:
    """Blueprint-compatible standalone helper returning a plain summary dict."""
    from backend.simulation import simulate

    cfg = get_agent_config()
    active_llm = llm if llm is not None else build_llm(cfg)
    snap = BusinessSnapshot.model_validate(business_data)
    dis = ScenarioDisruption.model_validate(disruption) if disruption else None
    baseline = simulate(snap, None)
    disrupted = simulate(snap, dis)
    merged_objectives = {
        "horizon_days": snap.business.horizon_days,
        "target_fulfillment_pct": float(snap.business.objective.get("target_fulfillment_pct", 100)),
        "max_emergency_budget_minor": get_budget_ceiling_minor(snap),
        **(objectives or {}),
    }

    graph = build_recovery_graph(
        llm=active_llm,
        emit=event_callback,
        timeout_seconds=float(cfg["timeout_seconds"]),
        max_retries=int(cfg["max_retries"]),
    )
    run_id = str(uuid4())
    initial = _initial_state(
        run_id=run_id,
        simulation_id=run_id,
        business_data=business_data,
        disruption=disruption,
        baseline_result=baseline.model_dump(mode="json"),
        disrupted_result=disrupted.model_dump(mode="json"),
        objectives=merged_objectives,
        max_iterations=int(cfg["max_iterations"]),
        max_candidates_per_iter=int(cfg["max_candidates_per_iter"]),
    )
    result = await graph.ainvoke(initial)
    return {
        "simulation_id": result["simulation_id"],
        "status": result.get("final_status"),
        "outcome": result.get("outcome"),
        "iteration_count": result.get("iteration", 0),
        "recommended_strategy": result.get("recommended_strategy"),
        "candidates": result.get("all_candidates", []),
        "simulation_results": result.get("simulation_results", []),
        "agent_logs": result.get("agent_logs", []),
        "validation_errors": result.get("validation_errors", []),
        "unmet_objectives": result.get("unmet_objectives", []),
    }
