"""
Deterministic candidate ranking.

Objective (v1 defaults for empty objective/constraints):
  1. Maximize total_fulfilled (descending)
  2. Minimize emergency_procurement_cost_minor (ascending)
  3. Ascending strategy UUID as tie-break

Feasible candidates get ranks 1..N.
Infeasible candidates get rank=None and are appended after feasible ones.
The function returns a NEW list of Candidate objects with updated ranks;
it never mutates the input list.
"""
from __future__ import annotations

import copy

from schemas.strategy import Candidate


def rank_candidates(candidates: list[Candidate]) -> list[Candidate]:
    if not candidates:
        return []

    result = copy.deepcopy(candidates)

    feasible = [c for c in result if c.result.is_feasible and c.result.metrics is not None]
    infeasible = [c for c in result if not (c.result.is_feasible and c.result.metrics is not None)]

    # Sort feasible by objective
    feasible.sort(key=lambda c: (
        -c.result.metrics.total_fulfilled,                # higher is better → negate
        c.result.metrics.emergency_procurement_cost_minor, # lower is better
        str(c.strategy.id),                               # ascending UUID tie-break
    ))

    for rank, cand in enumerate(feasible, start=1):
        cand.rank = rank

    for cand in infeasible:
        cand.rank = None

    return feasible + infeasible
