"""
Validation tests: every required rejection from Simulator.md.

Each test verifies:
 - is_feasible == False
 - at least one Issue with the expected error code
 - metrics is None
 - daily_results is empty
"""
import copy
import pytest

from backend.simulation import simulate
from schemas.simulation import BusinessSnapshot, Disruption
from schemas.strategy import Strategy
from .conftest import (
    BIZ_ID, MAT_ID, SUP_A, SUP_B, SUP_C,
    PROD_ID, FACT_ID, WH_ID, ORDER_ID,
)

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _infeasible(result, code):
    assert not result.is_feasible, "Expected infeasible result"
    assert result.metrics is None
    assert result.daily_results == []
    codes = [e.code for e in result.validation_errors]
    assert code in codes, f"Expected code {code!r}, got {codes}"


def _make_strategy(snapshot, actions, sid="00000000-0000-4000-8000-000000000099"):
    return Strategy.model_validate({
        "id": sid,
        "name": "test",
        "rationale": "test",
        "source_agents": ["procurement"],
        "actions": actions,
    })


def _disruption(snapshot):
    """Canonical supplier-A shutdown for all 7 days."""
    return Disruption.model_validate({
        "type": "supplier_shutdown",
        "target_id": SUP_A,
        "start_day": 1,
        "duration_days": 7,
        "severity": 1,
        "multiplier": None,
    })


# ---------------------------------------------------------------------------
# Budget boundary
# ---------------------------------------------------------------------------

class TestBudgetBoundary:
    """6 299 999 paise fails; 6 300 000 paise passes."""

    def _bc_actions(self):
        return [
            {"type": "purchase_material", "supplier_id": SUP_B, "material_id": MAT_ID,
             "quantity_per_day": 80, "start_day": 1, "end_day": 5},
            {"type": "purchase_material", "supplier_id": SUP_C, "material_id": MAT_ID,
             "quantity_per_day": 20, "start_day": 1, "end_day": 5},
        ]

    def _snap_with_budget(self, snapshot, budget):
        d = snapshot.model_dump(mode="json")
        d["business"]["emergency_budget_minor"] = budget
        return BusinessSnapshot.model_validate(d)

    def test_budget_too_small_fails(self, snapshot):
        snap = self._snap_with_budget(snapshot, 6_299_999)
        dis = _disruption(snapshot)
        strat = _make_strategy(snapshot, self._bc_actions())
        r = simulate(snap, dis, strat)
        _infeasible(r, "BUDGET_EXCEEDED")

    def test_budget_exact_passes(self, snapshot):
        snap = self._snap_with_budget(snapshot, 6_300_000)
        dis = _disruption(snapshot)
        strat = _make_strategy(snapshot, self._bc_actions())
        r = simulate(snap, dis, strat)
        assert r.is_feasible


# ---------------------------------------------------------------------------
# Unavailable supplier
# ---------------------------------------------------------------------------

class TestUnavailableSupplier:
    def test_unavailable_supplier_rejected(self, snapshot, disruption):
        d = snapshot.model_dump(mode="json")
        # Mark supplier B as unavailable
        for s in d["suppliers"]:
            if s["id"] == SUP_B:
                s["is_available"] = False
        snap = BusinessSnapshot.model_validate(d)
        actions = [{"type": "purchase_material", "supplier_id": SUP_B,
                    "material_id": MAT_ID, "quantity_per_day": 80,
                    "start_day": 1, "end_day": 5}]
        strat = _make_strategy(snap, actions)
        r = simulate(snap, disruption, strat)
        _infeasible(r, "UNAVAILABLE_SUPPLIER")


# ---------------------------------------------------------------------------
# Unknown / wrong IDs
# ---------------------------------------------------------------------------

class TestInvalidIDs:
    FAKE = "00000000-dead-4000-8000-000000000000"

    def test_unknown_supplier_id(self, snapshot, disruption):
        actions = [{"type": "purchase_material", "supplier_id": self.FAKE,
                    "material_id": MAT_ID, "quantity_per_day": 10,
                    "start_day": 1, "end_day": 3}]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "INVALID_ID")

    def test_unknown_material_id(self, snapshot, disruption):
        actions = [{"type": "purchase_material", "supplier_id": SUP_B,
                    "material_id": self.FAKE, "quantity_per_day": 10,
                    "start_day": 1, "end_day": 3}]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "INVALID_ID")

    def test_wrong_material_for_supplier(self, snapshot, disruption):
        """Supplier B supplies MAT_ID; using a different material should be rejected."""
        # Create a second material so it passes the material_ids check
        d = snapshot.model_dump(mode="json")
        d["materials"].append({
            "id": self.FAKE,
            "business_id": BIZ_ID,
            "name": "Steel",
            "unit": "bar",
        })
        snap = BusinessSnapshot.model_validate(d)
        actions = [{"type": "purchase_material", "supplier_id": SUP_B,
                    "material_id": self.FAKE, "quantity_per_day": 10,
                    "start_day": 1, "end_day": 3}]
        strat = _make_strategy(snap, actions)
        r = simulate(snap, disruption, strat)
        _infeasible(r, "INVALID_ID")

    def test_unknown_factory_id(self, snapshot, disruption):
        actions = [{"type": "set_production_cap", "factory_id": self.FAKE,
                    "daily_cap": 50, "start_day": 1, "end_day": 3}]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "INVALID_ID")

    def test_unknown_order_id(self, snapshot, disruption):
        actions = [{"type": "allocate_inventory", "order_id": self.FAKE,
                    "priority": 2, "start_day": 1, "end_day": 3}]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "INVALID_ID")


# ---------------------------------------------------------------------------
# Late arrival (INVALID_WINDOW)
# ---------------------------------------------------------------------------

class TestInvalidWindow:
    def test_order_arrives_beyond_horizon(self, snapshot, disruption):
        """
        horizon=7, B lead_time=2.
        end_day=6 → last arrival = day 8 > 7 → INVALID_WINDOW.
        """
        actions = [{"type": "purchase_material", "supplier_id": SUP_B,
                    "material_id": MAT_ID, "quantity_per_day": 80,
                    "start_day": 1, "end_day": 6}]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "INVALID_WINDOW")

    def test_zero_lead_time_arrives_on_order_day(self, snapshot):
        """
        A has lead_time=1. Set a supplier with lead_time=0 so it arrives same day.
        end_day=7 → last arrival=7 ≤ 7 → should be valid (not INVALID_WINDOW).
        """
        d = snapshot.model_dump(mode="json")
        d["suppliers"][0]["lead_time_days"] = 0  # Modify A
        snap = BusinessSnapshot.model_validate(d)
        # With A active and lead=0, day-7 order arrives day 7 ≤ 7 → valid
        r = simulate(snap)
        assert r.is_feasible


# ---------------------------------------------------------------------------
# Excess combined daily orders (CAPACITY_EXCEEDED)
# ---------------------------------------------------------------------------

class TestCapacityExceeded:
    def test_emergency_exceeds_supplier_capacity(self, snapshot, disruption):
        """
        B capacity=80/day. Requesting 81/day should be rejected.
        """
        actions = [{"type": "purchase_material", "supplier_id": SUP_B,
                    "material_id": MAT_ID, "quantity_per_day": 81,
                    "start_day": 1, "end_day": 5}]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "CAPACITY_EXCEEDED")


# ---------------------------------------------------------------------------
# Overlapping production caps (CONFLICTING_ACTIONS)
# ---------------------------------------------------------------------------

class TestConflictingActions:
    def test_overlapping_production_caps(self, snapshot, disruption):
        actions = [
            {"type": "set_production_cap", "factory_id": FACT_ID,
             "daily_cap": 80, "start_day": 1, "end_day": 4},
            {"type": "set_production_cap", "factory_id": FACT_ID,
             "daily_cap": 50, "start_day": 3, "end_day": 7},
        ]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "CONFLICTING_ACTIONS")

    def test_overlapping_allocate_inventory(self, snapshot, disruption):
        actions = [
            {"type": "allocate_inventory", "order_id": ORDER_ID,
             "priority": 2, "start_day": 1, "end_day": 4},
            {"type": "allocate_inventory", "order_id": ORDER_ID,
             "priority": 1, "start_day": 4, "end_day": 7},
        ]
        strat = _make_strategy(snapshot, actions)
        r = simulate(snapshot, disruption, strat)
        _infeasible(r, "CONFLICTING_ACTIONS")


# ---------------------------------------------------------------------------
# Storage overflow (STORAGE_EXCEEDED)
# ---------------------------------------------------------------------------

class TestStorageExceeded:
    def test_storage_overflow_rejected(self, snapshot, disruption):
        """
        Set storage_limit=100.  Opening raw stock=200 — already over limit?
        No: opening stock is 200 but limit enforced after arrivals each day.
        Instead: set limit=150 and add emergency arrivals that push total above it.
        On day 3: 100 kits arrive from B+C, raw=100 + finished=0 = 100 ≤ 150 OK.
        But if raw=200 on day 1 with limit=150 → overflow on first check after arrivals day 1.
        """
        d = snapshot.model_dump(mode="json")
        d["warehouses"][0]["storage_limit"] = 150
        # Opening raw stock is 200 which won't trigger the arrival check on day 1
        # (the check runs AFTER arrivals, raw stock starts at 200 before day 1 arrivals).
        # To guarantee overflow, reduce limit to 100.
        d["warehouses"][0]["storage_limit"] = 100
        snap = BusinessSnapshot.model_validate(d)
        # On day 1 arrivals are added → raw stock could exceed 100.
        # Disrupt A and add B emergency so arrivals push raw over 100.
        dis = _disruption(snap)
        actions = [{"type": "purchase_material", "supplier_id": SUP_B,
                    "material_id": MAT_ID, "quantity_per_day": 80,
                    "start_day": 1, "end_day": 5}]
        strat = _make_strategy(snap, actions)
        # Day 1: no arrivals (B lead=2). Raw stock=100 (after day1 production consumes 100).
        # Actually raw=200 start. After arrival day1=0, raw=200 → check: 200 > 100 → STORAGE_EXCEEDED.
        # Wait: check happens AFTER arrivals but raw already starts at 200.
        # With limit=100 and opening stock=200, day 1 arrival check: 200 > 100 → overflow.
        r = simulate(snap, dis, strat)
        _infeasible(r, "STORAGE_EXCEEDED")


# ---------------------------------------------------------------------------
# One-time order: backlog counted once
# ---------------------------------------------------------------------------

class TestOneTimeOrder:
    def test_once_demand_counted_once(self, snapshot):
        """A one-time order on due_day=3 contributes to demand exactly once."""
        d = snapshot.model_dump(mode="json")
        # Replace daily order with a one-time order on day 3
        d["orders"] = [{
            "id": ORDER_ID,
            "business_id": BIZ_ID,
            "name": "One-time",
            "product_id": PROD_ID,
            "quantity": 100,
            "demand_type": "once",
            "due_day": 3,
            "priority": 1,
        }]
        snap = BusinessSnapshot.model_validate(d)
        r = simulate(snap)
        assert r.is_feasible
        m = r.metrics
        assert m.total_demand == 100
        # Day 1 and 2: no demand; day 3: 100 units demanded
        assert r.daily_results[0].demand == {}
        assert r.daily_results[1].demand == {}
        assert r.daily_results[2].demand.get(ORDER_ID, 0) == 100

    def test_once_due_day_outside_horizon_rejected(self, snapshot):
        d = snapshot.model_dump(mode="json")
        d["orders"] = [{
            "id": ORDER_ID,
            "business_id": BIZ_ID,
            "name": "Late",
            "product_id": PROD_ID,
            "quantity": 100,
            "demand_type": "once",
            "due_day": 10,   # horizon = 7
            "priority": 1,
        }]
        snap = BusinessSnapshot.model_validate(d)
        r = simulate(snap)
        _infeasible(r, "INVALID_WINDOW")


# ---------------------------------------------------------------------------
# Unsupported configuration
# ---------------------------------------------------------------------------

class TestFactoryConfiguration:
    def test_two_factories_share_production(self, snapshot):
        d = snapshot.model_dump(mode="json")
        d["factories"].append({
            "id": "00000000-0000-4000-8000-000000000099",
            "business_id": BIZ_ID,
            "name": "Plant 2",
            "product_id": PROD_ID,
            "capacity_per_day": 50,
            "operating_cost_minor": 0,
        })
        snap = BusinessSnapshot.model_validate(d)
        r = simulate(snap)
        assert r.is_feasible
        assert r.daily_results[0].production[PROD_ID] == 150
        assert r.daily_results[0].finished_inventory[PROD_ID] == 50
        assert r.metrics.total_fulfilled == 700

    def test_edge_with_lead_time_override_rejected(self, snapshot):
        d = snapshot.model_dump(mode="json")
        d["connections"].append({
            "id": "00000000-0000-4000-8000-000000000098",
            "business_id": BIZ_ID,
            "source_type": "supplier",
            "source_id": SUP_A,
            "target_type": "warehouse",
            "target_id": WH_ID,
            "material_id": MAT_ID,
            "product_id": None,
            "capacity": None,
            "lead_time_days": 3,   # override → unsupported
            "cost_minor": None,
        })
        snap = BusinessSnapshot.model_validate(d)
        r = simulate(snap)
        _infeasible(r, "UNSUPPORTED_CONFIGURATION")
