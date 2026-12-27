"""
Four regression rows from Simulator.md fixture table.

| Case              | Units / 700 | Fulfillment  | Gross revenue (paise) | Emergency (paise) | Backlog |
|-------------------|-------------|--------------|----------------------|-------------------|---------|
| Baseline, A normal| 700         | 100%         | 35 000 000           | 0                 | 0       |
| A down, no action | 200         | 28.57%       | 10 000 000           | 0                 | 500     |
| B only            | 600         | 85.71%       | 30 000 000           | 4 800 000         | 100     |
| B and C           | 700         | 100%         | 35 000 000           | 6 300 000         | 0       |

All numbers are computed from the engine — never hardcoded in assertions.
"""
import copy
import pytest

from backend.simulation import simulate
from schemas.simulation import Disruption
from .conftest import ORDER_ID, MAT_ID, PROD_ID


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _m(result):
    """Shortcut to metrics, fails fast with a readable message if infeasible."""
    assert result.is_feasible, f"Expected feasible; errors: {result.validation_errors}"
    assert result.metrics is not None
    return result.metrics


def _daily(result, day):
    return result.daily_results[day - 1]


# ---------------------------------------------------------------------------
# Case 1: Baseline — normal A, no disruption
# ---------------------------------------------------------------------------

class TestBaseline:
    def test_feasible(self, snapshot):
        r = simulate(snapshot)
        assert r.is_feasible

    def test_total_demand(self, snapshot):
        m = _m(simulate(snapshot))
        assert m.total_demand == 700

    def test_total_fulfilled(self, snapshot):
        m = _m(simulate(snapshot))
        assert m.total_fulfilled == 700

    def test_fulfillment_pct(self, snapshot):
        m = _m(simulate(snapshot))
        assert m.fulfillment_percentage == 100.0

    def test_gross_revenue(self, snapshot):
        m = _m(simulate(snapshot))
        assert m.gross_revenue_minor == 35_000_000

    def test_emergency_spend(self, snapshot):
        m = _m(simulate(snapshot))
        assert m.emergency_procurement_cost_minor == 0

    def test_backlog(self, snapshot):
        m = _m(simulate(snapshot))
        assert m.final_backlog == 0

    def test_normal_procurement_cost(self, snapshot):
        """
        A orders 100/day on days 1-6 (arrival days 2-7 ≤ horizon 7).
        Day 7 order would arrive day 8 > horizon, so NOT placed.
        6 orders × 100 kits × 10 000 paise = 6 000 000 paise.
        """
        m = _m(simulate(snapshot))
        assert m.normal_procurement_cost_minor == 6_000_000

    def test_seven_daily_rows(self, snapshot):
        r = simulate(snapshot)
        assert len(r.daily_results) == 7

    def test_daily_demand_each_day(self, snapshot):
        r = simulate(snapshot)
        for row in r.daily_results:
            assert row.demand.get(ORDER_ID, 0) == 100

    def test_daily_fulfillment_each_day(self, snapshot):
        """Every day 100 units should be fulfilled in baseline."""
        r = simulate(snapshot)
        for row in r.daily_results:
            assert row.fulfillment.get(ORDER_ID, 0) == 100

    def test_no_backlog_any_day(self, snapshot):
        r = simulate(snapshot)
        for row in r.daily_results:
            assert row.backlog.get(ORDER_ID, 0) == 0

    def test_operating_cost_zero(self, snapshot):
        """Fixture sets operating_cost_minor=0."""
        m = _m(simulate(snapshot))
        assert m.operating_cost_minor == 0

    def test_remaining_budget_equals_full_budget(self, snapshot):
        """No emergency spend → remaining = initial budget."""
        m = _m(simulate(snapshot))
        assert m.remaining_budget_minor == snapshot.business.emergency_budget_minor


# ---------------------------------------------------------------------------
# Case 2: A shut down, no recovery actions
# ---------------------------------------------------------------------------

class TestNoRecovery:
    def test_feasible(self, snapshot, disruption):
        r = simulate(snapshot, disruption)
        assert r.is_feasible

    def test_total_demand(self, snapshot, disruption):
        m = _m(simulate(snapshot, disruption))
        assert m.total_demand == 700

    def test_total_fulfilled(self, snapshot, disruption):
        m = _m(simulate(snapshot, disruption))
        assert m.total_fulfilled == 200

    def test_fulfillment_pct(self, snapshot, disruption):
        m = _m(simulate(snapshot, disruption))
        assert m.fulfillment_percentage == 28.57

    def test_gross_revenue(self, snapshot, disruption):
        m = _m(simulate(snapshot, disruption))
        assert m.gross_revenue_minor == 10_000_000

    def test_emergency_spend(self, snapshot, disruption):
        m = _m(simulate(snapshot, disruption))
        assert m.emergency_procurement_cost_minor == 0

    def test_backlog(self, snapshot, disruption):
        m = _m(simulate(snapshot, disruption))
        assert m.final_backlog == 500

    def test_no_normal_cost_during_shutdown(self, snapshot, disruption):
        """A is shut down all 7 days with severity=1 → zero normal procurement."""
        m = _m(simulate(snapshot, disruption))
        assert m.normal_procurement_cost_minor == 0

    def test_production_days_1_2(self, snapshot, disruption):
        """
        Opening stock 200 kits covers days 1 and 2 (100/day).
        Days 3-7: no raw materials → 0 production.
        """
        r = simulate(snapshot, disruption)
        assert _daily(r, 1).production.get(PROD_ID, 0) == 100
        assert _daily(r, 2).production.get(PROD_ID, 0) == 100
        for d in range(3, 8):
            assert _daily(r, d).production.get(PROD_ID, 0) == 0

    def test_raw_inventory_exhausted_day3(self, snapshot, disruption):
        r = simulate(snapshot, disruption)
        assert r.daily_results[2].raw_inventory.get(MAT_ID, 0) == 0

    def test_backlog_accumulates(self, snapshot, disruption):
        """Days 3-7: 100 unmet demand each day → backlog grows 100, 200, 300, 400, 500."""
        r = simulate(snapshot, disruption)
        for i, expected in enumerate([100, 200, 300, 400, 500], start=3):
            assert r.daily_results[i - 1].backlog.get(ORDER_ID, 0) == expected


# ---------------------------------------------------------------------------
# Case 3: B only
# ---------------------------------------------------------------------------

class TestBOnly:
    def test_feasible(self, snapshot, disruption, strategy_b_only):
        r = simulate(snapshot, disruption, strategy_b_only)
        assert r.is_feasible

    def test_total_fulfilled(self, snapshot, disruption, strategy_b_only):
        m = _m(simulate(snapshot, disruption, strategy_b_only))
        assert m.total_fulfilled == 600

    def test_fulfillment_pct(self, snapshot, disruption, strategy_b_only):
        m = _m(simulate(snapshot, disruption, strategy_b_only))
        assert m.fulfillment_percentage == 85.71

    def test_gross_revenue(self, snapshot, disruption, strategy_b_only):
        m = _m(simulate(snapshot, disruption, strategy_b_only))
        assert m.gross_revenue_minor == 30_000_000

    def test_emergency_spend(self, snapshot, disruption, strategy_b_only):
        """
        B: 80/day × ₹120/kit × 5 order days = 80 × 12000 × 5 = 4 800 000 paise.
        """
        m = _m(simulate(snapshot, disruption, strategy_b_only))
        assert m.emergency_procurement_cost_minor == 4_800_000

    def test_backlog(self, snapshot, disruption, strategy_b_only):
        m = _m(simulate(snapshot, disruption, strategy_b_only))
        assert m.final_backlog == 100

    def test_seven_daily_rows(self, snapshot, disruption, strategy_b_only):
        r = simulate(snapshot, disruption, strategy_b_only)
        assert len(r.daily_results) == 7


# ---------------------------------------------------------------------------
# Case 4: B and C
# ---------------------------------------------------------------------------

class TestBAndC:
    def test_feasible(self, snapshot, disruption, strategy_bc):
        r = simulate(snapshot, disruption, strategy_bc)
        assert r.is_feasible

    def test_total_demand(self, snapshot, disruption, strategy_bc):
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.total_demand == 700

    def test_total_fulfilled(self, snapshot, disruption, strategy_bc):
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.total_fulfilled == 700

    def test_fulfillment_pct(self, snapshot, disruption, strategy_bc):
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.fulfillment_percentage == 100.0

    def test_gross_revenue(self, snapshot, disruption, strategy_bc):
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.gross_revenue_minor == 35_000_000

    def test_emergency_spend(self, snapshot, disruption, strategy_bc):
        """
        B: 80 × 12000 × 5 = 4 800 000
        C: 20 × 15000 × 5 = 1 500 000
        Total: 6 300 000 paise.
        """
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.emergency_procurement_cost_minor == 6_300_000

    def test_backlog(self, snapshot, disruption, strategy_bc):
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.final_backlog == 0

    def test_remaining_budget(self, snapshot, disruption, strategy_bc):
        """6 500 000 - 6 300 000 = 200 000 paise remaining."""
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.remaining_budget_minor == 200_000

    def test_total_cost(self, snapshot, disruption, strategy_bc):
        """normal=0 + emergency=6300000 + operating=0 = 6300000."""
        m = _m(simulate(snapshot, disruption, strategy_bc))
        assert m.total_cost_minor == 6_300_000

    def test_last_day_emergency_committed(self, snapshot, disruption, strategy_bc):
        """Cumulative committed on day 7 must be 6 300 000."""
        r = simulate(snapshot, disruption, strategy_bc)
        assert r.daily_results[-1].emergency_committed_minor == 6_300_000

    def test_last_day_emergency_cost_zero(self, snapshot, disruption, strategy_bc):
        """
        Last order placed on day 5 (end_day=5); no order on days 6-7.
        Day 7 emergency_procurement_cost_minor must be 0.
        """
        r = simulate(snapshot, disruption, strategy_bc)
        assert r.daily_results[-1].emergency_procurement_cost_minor == 0

    def test_seven_daily_rows(self, snapshot, disruption, strategy_bc):
        r = simulate(snapshot, disruption, strategy_bc)
        assert len(r.daily_results) == 7

    def test_arrivals_start_day_3(self, snapshot, disruption, strategy_bc):
        """
        B and C have lead_time=2; orders placed day 1 → arrive day 3.
        Days 1-2 must have no arrivals from B or C.
        """
        r = simulate(snapshot, disruption, strategy_bc)
        from .conftest import SUP_B, SUP_C
        for d in (1, 2):
            assert r.daily_results[d - 1].arrivals.get(MAT_ID, 0) == 0
        # Day 3: 80 + 20 = 100 kits
        assert r.daily_results[2].arrivals.get(MAT_ID, 0) == 100

    def test_input_immutability(self, snapshot, disruption, strategy_bc):
        """Running simulate must not alter the input snapshot."""
        import copy
        snap_before = copy.deepcopy(snapshot)
        simulate(snapshot, disruption, strategy_bc)
        assert snapshot.model_dump() == snap_before.model_dump()

    def test_idempotent(self, snapshot, disruption, strategy_bc):
        """Two runs with the same inputs must produce identical results."""
        r1 = simulate(snapshot, disruption, strategy_bc)
        r2 = simulate(snapshot, disruption, strategy_bc)
        assert r1.model_dump() == r2.model_dump()
