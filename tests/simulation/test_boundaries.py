"""Regression cases for incomplete snapshots and day-level constraints."""
from uuid import UUID, uuid4

import pytest

from backend.simulation import simulate
from schemas.simulation import Disruption


@pytest.fixture
def twin(snapshot):
    return snapshot.model_copy(deep=True)


def surge(twin, multiplier):
    return Disruption(type="demand_surge", target_id=twin.orders[0].id,
                      start_day=1, duration_days=1, multiplier=multiplier)


def test_no_free_production(twin):
    twin.product_materials.clear()
    twin.raw_inventory.clear()
    twin.suppliers.clear()
    result = simulate(twin)
    assert not result.is_feasible and result.metrics is None
    assert any(issue.field == "product_materials" for issue in result.validation_errors)


def test_daily_cutoff(twin):
    twin.orders[0].due_day = 2
    result = simulate(twin)
    assert result.metrics.total_demand == 200
    assert result.daily_results[2].demand == {}


def test_daily_cutoff_outside_horizon(twin):
    twin.orders[0].due_day = 8
    assert simulate(twin).validation_errors[0].code == "INVALID_WINDOW"


def test_exact_surge(twin):
    result = simulate(twin, surge(twin, 1.1))
    assert result.daily_results[0].demand[str(twin.orders[0].id)] == 110


def test_one_time_surge(twin):
    order = twin.orders[0]
    order.demand_type, order.due_day = "once", 1
    result = simulate(twin, surge(twin, 2))
    assert result.metrics.total_demand == 200
    assert result.daily_results[0].backlog[str(order.id)] == 100
    assert result.metrics.final_backlog == 0


@pytest.mark.parametrize("kind", ["factory_breakdown", "supplier_shutdown"])
def test_exact_capacity(twin, kind):
    target = twin.factories[0] if kind == "factory_breakdown" else twin.suppliers[0]
    dis = Disruption(type=kind, target_id=target.id, start_day=1, duration_days=1, severity=.71)
    days = simulate(twin, dis).daily_results
    amounts = days[0].production if kind == "factory_breakdown" else days[1].arrivals
    assert sum(amounts.values()) == 29


@pytest.mark.parametrize("pct,allowed", [(0, False), (50, False), (96.92, False), (96.93, True), (100, True)])
def test_commitment_ceiling(twin, disruption, strategy_bc, pct, allowed):
    twin.business.constraints = {"max_emergency_budget_utilization_pct": pct}
    result = simulate(twin, disruption, strategy_bc)
    assert result.is_feasible == allowed
    if allowed:
        assert result.metrics.remaining_budget_minor == 200000
    else:
        assert result.validation_errors[0].code == "BUDGET_EXCEEDED"


@pytest.mark.parametrize("value", [True, -1, 101, "50", None])
def test_bad_limits(twin, value):
    twin.business.constraints = {"max_emergency_budget_utilization_pct": value}
    assert simulate(twin).validation_errors[0].code == "UNSUPPORTED_CONFIGURATION"


def test_invalid_bom_reference(twin):
    twin.product_materials[0].material_id = uuid4()
    assert simulate(twin).validation_errors[0].code == "INVALID_ID"


def test_fifo_across_equal_priority_daily_orders(twin):
    first = twin.orders[0]
    first.quantity = 75
    other = first.model_copy(update={"id": UUID(int=first.id.int + 1)})
    twin.orders.append(other)
    days = simulate(twin).daily_results
    # Day one left 50 units on the second order. They precede today's new demand.
    assert days[1].fulfillment == {str(first.id): 50, str(other.id): 50}
    assert days[2].fulfillment == {str(first.id): 25, str(other.id): 75}


def test_import_contract_and_json_round_trip(snapshot, disruption, strategy_bc):
    from schemas.results import Candidate as LegacyCandidate, Comparison, RecoveryResult as LegacyRecovery
    from schemas.strategy import Candidate, RecoveryResult

    assert LegacyCandidate is Candidate and LegacyRecovery is RecoveryResult
    candidate = Candidate(strategy=strategy_bc, result=simulate(snapshot, disruption, strategy_bc), rank=1)
    recovery = RecoveryResult(run_id=uuid4(), simulation_id=uuid4(), iteration_count=1,
                              outcome="improved", candidates=[candidate], best_strategy_id=strategy_bc.id)
    comparison = Comparison(simulation_id=recovery.simulation_id, business_version=1, recovery=recovery)
    assert Comparison.model_validate_json(comparison.model_dump_json()) == comparison


def test_original_action_index_for_duplicate_purchases(twin, disruption, strategy_bc):
    strategy = strategy_bc.model_copy(deep=True)
    strategy.actions[1] = strategy.actions[0].model_copy()
    issue = simulate(twin, disruption, strategy).validation_errors[0]
    assert issue.code == "CAPACITY_EXCEEDED" and issue.action_index == 1


def test_cap_beyond_horizon(twin, strategy_bc):
    from schemas.strategy import SetProductionCap

    action = SetProductionCap(type="set_production_cap", factory_id=twin.factories[0].id,
                              daily_cap=100, start_day=1, end_day=8)
    result = simulate(twin, strategy=strategy_bc.model_copy(update={"actions": [action]}))
    assert result.validation_errors[0].code == "INVALID_WINDOW"


def test_unsupported_constraint_fails_closed(twin):
    twin.business.constraints = {"unrecognized_limit": 1}
    assert simulate(twin).validation_errors[0].code == "UNSUPPORTED_CONFIGURATION"
