"""Shared LangGraph state definition for ChainReaction recovery orchestration."""
from __future__ import annotations

from typing import Any, TypedDict


class SimulationState(TypedDict, total=False):
    # Identity
    simulation_id: str
    business_id: str
    run_id: str

    # Input context (serialized dicts derived from frozen BusinessSnapshot)
    business_data: dict[str, Any]
    disruption: dict[str, Any] | None
    business_objective: dict[str, Any]

    # Baseline and disrupted reference results (serialized SimulationResult)
    baseline_result: dict[str, Any] | None
    disrupted_result: dict[str, Any] | None

    # Deterministic dependency & shortage summary
    dependency_analysis: dict[str, Any]

    # Planning and task routing
    current_task: str
    selected_agents: list[str]
    crisis_plan: dict[str, Any]

    # Specialist proposals (serialized Pydantic models)
    procurement_proposal: dict[str, Any] | None
    production_proposal: dict[str, Any] | None
    logistics_proposal: dict[str, Any] | None
    finance_assessment: dict[str, Any] | None

    # Candidate plans and evaluations accumulated across iterations
    current_candidates: list[dict[str, Any]]
    all_candidates: list[dict[str, Any]]
    simulation_results: list[dict[str, Any]]
    validation_errors: list[str]
    seen_action_signatures: list[str]

    # Iteration and feedback
    feedback: list[str]
    revision_targets: list[str]
    iteration: int
    max_iterations: int
    max_candidates_per_iter: int

    # Final response and observable activity log
    recommended_strategy: dict[str, Any] | None
    best_strategy_id: str | None
    unmet_objectives: list[str]
    outcome: str
    final_status: str
    agent_logs: list[dict[str, Any]]
