"""
Ranking tests: deterministic ordering, partial recovery, no-improvement, impossible cases.
"""
import uuid
import pytest

from backend.simulation import simulate, rank_candidates
from schemas.results import Candidate, SimulationResult, Metrics, Issue
from schemas.strategy import Strategy
from schemas.simulation import BusinessSnapshot, Disruption
from .conftest import (
    MAT_ID, SUP_B, SUP_C, ORDER_ID,
    STRAT_B, STRAT_BC,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _feasible_result(total_fulfilled=700, emergency_cost=0, strategy_id=None):
    """Minimal synthetic feasible SimulationResult for ranking tests."""
    sid = strategy_id or str(uuid.uuid4())
    return SimulationResult(
        is_feasible=True,
        metrics=Metrics(
            total_demand=700,
            total_fulfilled=total_fulfilled,
            fulfillment_percentage=round(100 * total_fulfilled / 700, 2),
            final_backlog=700 - total_fulfilled,
            gross_revenue_minor=total_fulfilled * 50_000,
            normal_procurement_cost_minor=0,
            emergency_procurement_cost_minor=emergency_cost,
            operating_cost_minor=0,
            total_cost_minor=emergency_cost,
            remaining_budget_minor=6_500_000 - emergency_cost,
        ),
        daily_results=[],
        validation_errors=[],
        assumptions=[],
    )


def _infeasible_result():
    return SimulationResult(
        is_feasible=False,
        metrics=None,
        daily_results=[],
        validation_errors=[Issue(code="BUDGET_EXCEEDED", field="x", message="over budget")],
        assumptions=[],
    )


def _candidate(total_fulfilled, emergency_cost, cid=None):
    cid = cid or str(uuid.uuid4())
    strat = Strategy(
        id=uuid.UUID(cid) if len(cid) == 36 else uuid.uuid4(),
        name="test",
        rationale="test",
        source_agents=["procurement"],
        actions=[],
    )
    return Candidate(
        strategy=strat,
        result=_feasible_result(total_fulfilled, emergency_cost, cid),
        rank=None,
    )


def _infeasible_candidate(cid=None):
    cid = cid or str(uuid.uuid4())
    strat = Strategy(
        id=uuid.UUID(cid) if len(cid) == 36 else uuid.uuid4(),
        name="infeasible test",
        rationale="test",
        source_agents=["procurement"],
        actions=[],
    )
    return Candidate(strategy=strat, result=_infeasible_result(), rank=None)


# ---------------------------------------------------------------------------
# Basic ranking rules
# ---------------------------------------------------------------------------

class TestRankingOrder:
    def test_higher_fulfilled_ranks_first(self):
        a = _candidate(600, 0)
        b = _candidate(700, 0)
        ranked = rank_candidates([a, b])
        assert ranked[0].result.metrics.total_fulfilled == 700
        assert ranked[0].rank == 1
        assert ranked[1].rank == 2

    def test_same_fulfilled_lower_emergency_cost_wins(self):
        a = _candidate(700, 6_300_000)
        b = _candidate(700, 4_800_000)
        ranked = rank_candidates([a, b])
        assert ranked[0].result.metrics.emergency_procurement_cost_minor == 4_800_000
        assert ranked[0].rank == 1

    def test_uuid_tiebreak_ascending(self):
        """With identical metrics, lower UUID string wins."""
        # Use fixed UUIDs where we know the ordering
        lower_id = "00000000-0000-4000-8000-000000000001"
        higher_id = "00000000-0000-4000-8000-000000000002"
        a = _candidate(700, 0, higher_id)
        b = _candidate(700, 0, lower_id)
        ranked = rank_candidates([a, b])
        assert str(ranked[0].strategy.id) == lower_id
        assert ranked[0].rank == 1

    def test_infeasible_after_feasible(self):
        good = _candidate(700, 0)
        bad = _infeasible_candidate()
        ranked = rank_candidates([bad, good])
        assert ranked[0].rank == 1
        assert ranked[0].result.is_feasible
        assert ranked[1].rank is None
        assert not ranked[1].result.is_feasible

    def test_all_infeasible_all_null_rank(self):
        ranked = rank_candidates([_infeasible_candidate(), _infeasible_candidate()])
        assert all(c.rank is None for c in ranked)

    def test_empty_list(self):
        assert rank_candidates([]) == []

    def test_does_not_mutate_input(self):
        """rank_candidates must return a new list and not modify the originals."""
        a = _candidate(600, 0)
        b = _candidate(700, 0)
        originals = [a, b]
        rank_candidates(originals)
        assert originals[0].rank is None
        assert originals[1].rank is None

    def test_rank_numbers_start_at_1_and_are_consecutive(self):
        candidates = [_candidate(700 - i * 100, 0) for i in range(4)]
        ranked = rank_candidates(candidates)
        feasible_ranks = [c.rank for c in ranked if c.rank is not None]
        assert feasible_ranks == list(range(1, len(feasible_ranks) + 1))


# ---------------------------------------------------------------------------
# Fixture-based ranking: B-only vs B+C
# ---------------------------------------------------------------------------

class TestFixtureRanking:
    def test_bc_ranks_above_b_only(self, snapshot, disruption, strategy_bc, strategy_b_only):
        result_bc = simulate(snapshot, disruption, strategy_bc)
        result_b = simulate(snapshot, disruption, strategy_b_only)

        c_bc = Candidate(strategy=strategy_bc, result=result_bc, rank=None)
        c_b = Candidate(strategy=strategy_b_only, result=result_b, rank=None)

        ranked = rank_candidates([c_b, c_bc])
        # B+C fulfills 700, B-only fulfills 600 → B+C must be rank 1
        assert ranked[0].strategy.id == strategy_bc.id
        assert ranked[0].rank == 1
        assert ranked[1].strategy.id == strategy_b_only.id
        assert ranked[1].rank == 2

    def test_no_improvement_outcome(self, snapshot, disruption, strategy_bc, strategy_b_only):
        """
        If both recovery strategies perform worse than or equal to disrupted baseline
        on fulfillment, the best feasible candidate still gets a rank — the
        no_improvement label is determined by the orchestrator comparing against
        the disrupted result, not by rank_candidates itself.
        rank_candidates always ranks feasible candidates from 1.
        """
        result_bc = simulate(snapshot, disruption, strategy_bc)
        c = Candidate(strategy=strategy_bc, result=result_bc, rank=None)
        ranked = rank_candidates([c])
        assert ranked[0].rank == 1

    def test_partial_recovery_still_feasible(self, snapshot, disruption, strategy_b_only):
        """B-only: 600/700 fulfilled — partial but feasible, must receive a rank."""
        result = simulate(snapshot, disruption, strategy_b_only)
        assert result.is_feasible
        assert result.metrics.total_fulfilled == 600
        c = Candidate(strategy=strategy_b_only, result=result, rank=None)
        ranked = rank_candidates([c])
        assert ranked[0].rank == 1

    def test_impossible_budget_candidate_is_infeasible(self, snapshot, disruption):
        """A strategy that exceeds budget is infeasible and gets null rank."""
        from schemas.simulation import BusinessSnapshot as BS
        d = snapshot.model_dump(mode="json")
        d["business"]["emergency_budget_minor"] = 1  # impossibly small
        snap = BS.model_validate(d)
        actions = [{"type": "purchase_material", "supplier_id": SUP_B,
                    "material_id": MAT_ID, "quantity_per_day": 80,
                    "start_day": 1, "end_day": 5}]
        strat = Strategy.model_validate({
            "id": "00000000-0000-4000-8000-000000000050",
            "name": "impossible",
            "rationale": "test",
            "source_agents": ["procurement"],
            "actions": actions,
        })
        result = simulate(snap, disruption, strat)
        c = Candidate(strategy=strat, result=result, rank=None)
        ranked = rank_candidates([c])
        assert ranked[0].rank is None
