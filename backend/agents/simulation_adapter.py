"""Thin adapter between the LangGraph agents and Member 2's deterministic engine."""
from __future__ import annotations

from typing import Any

from backend.simulation import rank_candidates, simulate
from schemas.engine_result import SimulationResult
from schemas.simulation import BusinessSnapshot, ScenarioDisruption
from schemas.strategy import Candidate, Strategy


def simulate_recovery_plan(
    business_data: dict[str, Any],
    disruption: dict[str, Any] | None,
    strategy: dict[str, Any] | Strategy,
    horizon_days: int | None = None,
) -> SimulationResult:
    """Evaluate a candidate strategy deterministically without mutating inputs."""
    snap = BusinessSnapshot.model_validate(business_data)
    dis = ScenarioDisruption.model_validate(disruption) if disruption else None
    strat = strategy if isinstance(strategy, Strategy) else Strategy.model_validate(strategy)
    return simulate(snap, dis, strat)


def evaluate_and_rank(candidates: list[dict[str, Any] | Candidate]) -> list[Candidate]:
    """Deterministically rank candidate strategies via Member 2's ranking function."""
    parsed = [c if isinstance(c, Candidate) else Candidate.model_validate(c) for c in candidates]
    return rank_candidates(parsed)
