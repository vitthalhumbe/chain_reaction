"""Agent 01 — Main Orchestrator (COO): Crisis Planner & Recovery Evaluator."""
from __future__ import annotations

from typing import Any

from backend.agents.llm import invoke_structured, load_prompt
from backend.agents.models import CrisisPlan
from backend.agents.simulation_adapter import evaluate_and_rank
from backend.agents.state import SimulationState
from backend.agents.tools import (
    analyze_dependencies,
    compare_strategies,
    get_business_state,
)
from schemas.strategy import Candidate


def make_crisis_planner_node(llm: Any, emit_fn: Any, *, timeout_seconds: float, max_retries: int):
    system_prompt = load_prompt("orchestrator")

    async def crisis_planner_node(state: SimulationState) -> dict[str, Any]:
        next_iteration = state.get("iteration", 0) + 1
        business_data = state["business_data"]
        disruption = state.get("disruption")

        await emit_fn(
            event_type="iteration_started",
            agent_name="orchestrator",
            message=f"Recovery iteration {next_iteration} started.",
            payload={"iteration": next_iteration},
        )
        await emit_fn(
            event_type="agent_started",
            agent_name="orchestrator",
            message=f"Orchestrator analyzing disruption impact (iteration {next_iteration}).",
            payload={"iteration": next_iteration},
        )

        if next_iteration == 1:
            biz_state = get_business_state(business_data)
            analysis = analyze_dependencies(business_data, disruption)
            disrupted_metrics = (state.get("disrupted_result") or {}).get("metrics") or {}
            baseline_metrics = (state.get("baseline_result") or {}).get("metrics") or {}

            await emit_fn(
                event_type="tool_completed",
                agent_name="orchestrator",
                message=(
                    f"Dependency scan identified {len(analysis['affected_materials'])} material(s), "
                    f"{len(analysis['affected_factories'])} plant(s), and "
                    f"{len(analysis['affected_orders'])} order stream(s) affected."
                ),
                payload={
                    "iteration": next_iteration,
                    "material_shortages": analysis["material_shortages"],
                    "has_spare_supply": analysis["has_spare_supply"],
                },
            )

            plan = await invoke_structured(
                llm,
                CrisisPlan,
                system_prompt,
                {
                    "business": biz_state,
                    "disruption_events": analysis["events"],
                    "material_shortages": analysis["material_shortages"],
                    "has_spare_supply": analysis["has_spare_supply"],
                    "baseline_fulfillment_pct": baseline_metrics.get("fulfillment_percentage"),
                    "disrupted_fulfillment_pct": disrupted_metrics.get("fulfillment_percentage"),
                    "disrupted_backlog": disrupted_metrics.get("final_backlog"),
                },
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
            plan_data = plan.model_dump()
            # Ensure core specialists run on iteration 1 for complete multi-agent coverage
            selected = list(dict.fromkeys([*plan_data["required_agents"], "procurement", "production", "logistics", "finance"]))
            # Keep deterministic order for non-LLM routing sanity
            selected = [a for a in ("procurement", "production", "logistics", "finance") if a in selected]
            msg = f"Crisis plan ready: {plan_data['strategy_focus'][:180]}"
        else:
            analysis = state.get("dependency_analysis") or analyze_dependencies(business_data, disruption)
            selected = state.get("revision_targets") or ["procurement"]
            plan_data = state.get("crisis_plan") or {}
            msg = f"Dispatching targeted revision to: {', '.join(selected)}."

        await emit_fn(
            event_type="agent_completed",
            agent_name="orchestrator",
            message=msg,
            payload={"iteration": next_iteration, "selected_agents": selected},
        )

        log = {
            "agent": "orchestrator",
            "iteration": next_iteration,
            "summary": msg,
        }
        return {
            "iteration": next_iteration,
            "dependency_analysis": analysis,
            "crisis_plan": plan_data,
            "selected_agents": selected,
            "current_task": "specialist_planning",
            "current_candidates": [],
            "validation_errors": [],
            "agent_logs": state.get("agent_logs", []) + [log],
        }

    return crisis_planner_node


def make_recovery_evaluator_node(emit_fn: Any):
    async def recovery_evaluator_node(state: SimulationState) -> dict[str, Any]:
        iteration = state.get("iteration", 1)
        max_iterations = state.get("max_iterations", 3)
        objective = state.get("business_objective", {})
        target_pct = float(objective.get("target_fulfillment_pct", 100))

        raw_all = state.get("all_candidates", [])
        ranked: list[Candidate] = evaluate_and_rank(raw_all)
        comparison = compare_strategies(ranked)

        disrupted_metrics = (state.get("disrupted_result") or {}).get("metrics") or {}
        disrupted_fulfilled = disrupted_metrics.get("total_fulfilled", 0)
        disrupted_cost = disrupted_metrics.get("emergency_procurement_cost_minor", 0)

        val_errors = state.get("validation_errors", [])
        analysis = state.get("dependency_analysis", {})
        has_spare_supply = bool(analysis.get("has_spare_supply", False))
        budget_ceiling = int(objective.get("max_emergency_budget_minor", 0))

        best = ranked[0] if ranked and ranked[0].rank == 1 else None
        best_metrics = best.result.metrics if best and best.result.metrics else None

        target_met = bool(
            best_metrics is not None
            and best_metrics.fulfillment_percentage >= target_pct
            and (best_metrics.total_fulfilled, -best_metrics.emergency_procurement_cost_minor)
            > (disrupted_fulfilled, -disrupted_cost)
        )

        # Determine outcome and whether a retry can genuinely help
        revision_targets: list[str] = []
        feedback: list[str] = []
        unmet: list[str] = []

        if target_met and best is not None:
            status = "accepted"
            outcome = "improved"
            msg = (
                f"Accepted '{best.strategy.name}': {best_metrics.fulfillment_percentage}% fulfillment "
                f"(target {target_pct}%)."
            )
        elif iteration >= max_iterations:
            status = "finished"
            if best_metrics is not None and (
                best_metrics.total_fulfilled,
                -best_metrics.emergency_procurement_cost_minor,
            ) > (disrupted_fulfilled, -disrupted_cost):
                outcome = "improved"
                unmet.append(
                    f"Best feasible plan reached {best_metrics.fulfillment_percentage}% fulfillment "
                    f"against {target_pct}% target after {iteration} iteration(s)."
                )
            elif best_metrics is not None:
                outcome = "no_improvement"
                unmet.append("No candidate strategy improved on the disrupted baseline within constraints.")
            else:
                outcome = "infeasible"
                unmet.append(
                    "; ".join(val_errors[:3])
                    if val_errors
                    else "No feasible recovery strategy could be generated within the configured constraints."
                )
            msg = f"Reached iteration limit ({iteration}/{max_iterations}); outcome={outcome}."
        elif not has_spare_supply and not val_errors:
            # No alternative supply exists and no validation error to fix — stop early!
            status = "finished"
            if best_metrics is not None and (
                best_metrics.total_fulfilled,
                -best_metrics.emergency_procurement_cost_minor,
            ) > (disrupted_fulfilled, -disrupted_cost):
                outcome = "improved"
                unmet.append(
                    f"No additional supplier capacity available; reached {best_metrics.fulfillment_percentage}% "
                    f"against {target_pct}% target."
                )
            elif best_metrics is not None:
                outcome = "no_improvement"
                unmet.append("No available alternative supplier capacity exists to recover lost supply.")
            else:
                outcome = "infeasible"
                unmet.append("No available alternative suppliers exist within the horizon.")
            msg = f"Stopping early: no spare supply capacity remains (outcome={outcome})."
        elif iteration >= 2 and not state.get("current_candidates") and not val_errors:
            # Retry produced no new distinct candidates — stop early instead of burning quota.
            status = "finished"
            if best_metrics is not None and (
                best_metrics.total_fulfilled,
                -best_metrics.emergency_procurement_cost_minor,
            ) > (disrupted_fulfilled, -disrupted_cost):
                outcome = "improved"
                unmet.append(
                    f"Best feasible plan reached {best_metrics.fulfillment_percentage}% fulfillment "
                    f"against {target_pct}% target; no further distinct alternatives proposed."
                )
            elif best_metrics is not None:
                outcome = "no_improvement"
                unmet.append("No additional distinct recovery candidates improved on the disrupted baseline.")
            else:
                outcome = "infeasible"
                unmet.append("No feasible recovery candidates could be generated within the configured constraints.")
            msg = f"Stopping early: no new candidates proposed on iteration {iteration} (outcome={outcome})."
        elif budget_ceiling <= 0 and not val_errors and (analysis.get("material_shortages") or {}):
            status = "finished"
            outcome = "no_improvement" if best_metrics is not None else "infeasible"
            unmet.append("Emergency procurement budget is zero, preventing paid alternative sourcing.")
            msg = f"Stopping early: zero emergency budget available (outcome={outcome})."
        else:
            status = "retry"
            outcome = "pending"
            if val_errors:
                feedback.append("Fix validation errors: " + "; ".join(val_errors[:5]))
                if any("Procurement" in e for e in val_errors):
                    revision_targets.append("procurement")
                if any("Production" in e for e in val_errors):
                    revision_targets.append("production")
                if any("Logistics" in e for e in val_errors):
                    revision_targets.append("logistics")
            if best_metrics is None:
                feedback.append(
                    "No feasible candidate was simulated. Propose strictly valid emergency orders within "
                    "supplier daily capacity, arrival horizon (end_day + lead_time <= horizon), and budget."
                )
                if "procurement" not in revision_targets:
                    revision_targets.append("procurement")
            elif best_metrics.fulfillment_percentage < target_pct:
                feedback.append(
                    f"Best candidate achieved {best_metrics.fulfillment_percentage}% fulfillment "
                    f"({best_metrics.total_fulfilled}/{best_metrics.total_demand} units) vs target {target_pct}%, "
                    f"using {best_metrics.emergency_procurement_cost_minor} paise "
                    f"({best_metrics.remaining_budget_minor} paise remaining budget). "
                    "Add remaining eligible supplier capacity within budget and horizon to close the backlog."
                )
                if "procurement" not in revision_targets:
                    revision_targets.append("procurement")
            if not revision_targets:
                revision_targets = ["procurement"]
            msg = f"Requesting revision iteration {iteration + 1} for: {', '.join(revision_targets)}."

        if ranked:
            await emit_fn(
                event_type="strategy_ranked",
                agent_name="orchestrator",
                message=f"Ranked {len(ranked)} candidate strategy option(s).",
                payload={"iteration": iteration, "ranking": comparison[:5]},
            )
        await emit_fn(
            event_type="iteration_completed",
            agent_name="orchestrator",
            message=msg,
            payload={"iteration": iteration, "status": status, "outcome": outcome},
        )

        best_id = str(best.strategy.id) if best is not None and outcome == "improved" else None
        recommended = best.model_dump(mode="json") if best is not None and outcome == "improved" else None
        log = {"agent": "orchestrator", "iteration": iteration, "summary": msg}

        return {
            "all_candidates": [c.model_dump(mode="json") for c in ranked],
            "recommended_strategy": recommended,
            "best_strategy_id": best_id,
            "unmet_objectives": unmet,
            "outcome": outcome,
            "final_status": status,
            "feedback": feedback,
            "revision_targets": revision_targets,
            "agent_logs": state.get("agent_logs", []) + [log],
        }

    return recovery_evaluator_node
