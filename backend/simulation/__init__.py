"""
backend.simulation — deterministic simulation engine.

Public API:
    simulate(business, disruption=None, strategy=None) -> SimulationResult
    rank_candidates(candidates) -> list[Candidate]
"""
from backend.simulation.engine import simulate
from backend.simulation.ranking import rank_candidates

__all__ = ["simulate", "rank_candidates"]
