"""Unit tests for deterministic agent tools and proposal validation."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest

from backend.agents.tools import (
    analyze_dependencies,
    check_supplier_capacity,
    estimate_delivery_time,
    find_suppliers,
    get_budget_ceiling_minor,
    get_pending_orders,
    validate_budget,
)
from backend.agents.validation import (
    validate_logistics_proposal,
    validate_procurement_proposal,
    validate_production_proposal,
)
from backend.simulation import simulate
from schemas.simulation import BusinessSnapshot, ScenarioDisruption

FIXTURE = Path(__file__).parents[2] / "backend" / "datasets" / "furniture_v1.json"
SUP_A = "00000000-0000-4000-8000-000000000003"
SUP_B = "00000000-0000-4000-8000-000000000004"
SUP_C = "00000000-0000-4000-8000-000000000005"
MAT_WOOD = "00000000-0000-4000-8000-000000000002"
FAC_PLANT = "00000000-0000-4000-8000-000000000007"
ORDER_RETAIL = "00000000-0000-4000-8000-000000000009"


def load_furniture():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    disruption = {
        "type": "supplier_shutdown",
        "target_id": SUP_A,
        "start_day": 1,
        "duration_days": 7,
        "severity": 1.0,
    }
    return data, disruption


def test_dependency_analysis_and_suppliers():
    data, disruption = load_furniture()
    analysis = analyze_dependencies(data, disruption)
    assert analysis["material_shortages"][MAT_WOOD] == 500
    assert analysis["has_spare_supply"] is True
    assert SUP_A in analysis["affected_suppliers"]

    suppliers = find_suppliers(data, disruption, [MAT_WOOD])
    eligible = [s for s in suppliers if s["can_order_emergency"]]
    assert [s["name"] for s in eligible] == ["B", "C"]
    assert eligible[0]["max_order_day"] == 5
    assert eligible[0]["max_cost_at_full_spare_minor"] == 4_800_000

    cap_b = check_supplier_capacity(data, disruption, SUP_B, 1, 5)
    assert all(v == 80 for v in cap_b["available_by_day"].values())
    assert estimate_delivery_time(5, 2, 7)["within_horizon"] is True
    assert estimate_delivery_time(6, 2, 7)["within_horizon"] is False


def test_validate_procurement_rejects_bad_proposals():
    data, disruption = load_furniture()
    snap = BusinessSnapshot.model_validate(data)

    # Unknown supplier ID
    actions, errors = validate_procurement_proposal(snap, disruption, {
        "purchases": [{"supplier_id": str(uuid4()), "material_id": MAT_WOOD, "quantity_per_day": 10, "start_day": 1, "end_day": 5}]
    })
    assert not actions and any("unknown supplier_id" in e for e in errors)

    # Arrival past horizon (day 6 + 2 = day 8 > 7)
    actions, errors = validate_procurement_proposal(snap, disruption, {
        "purchases": [{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 80, "start_day": 1, "end_day": 6}]
    })
    assert not actions and any("past horizon" in e for e in errors)

    # Capacity exceeded (81 > 80)
    actions, errors = validate_procurement_proposal(snap, disruption, {
        "purchases": [{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 81, "start_day": 1, "end_day": 5}]
    })
    assert not actions and any("exceeds capacity" in e for e in errors)

    # Unavailable supplier
    data["suppliers"][1]["is_available"] = False
    snap_unavail = BusinessSnapshot.model_validate(data)
    actions, errors = validate_procurement_proposal(snap_unavail, disruption, {
        "purchases": [{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 50, "start_day": 1, "end_day": 5}]
    })
    assert not actions and any("unavailable" in e for e in errors)


def test_validate_budget_enforcement():
    data, disruption = load_furniture()
    data["business"]["emergency_budget_minor"] = 4_000_000  # ₹40,000 < ₹48,000
    snap = BusinessSnapshot.model_validate(data)
    assert get_budget_ceiling_minor(snap) == 4_000_000

    actions, errors = validate_procurement_proposal(snap, disruption, {
        "purchases": [{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 80, "start_day": 1, "end_day": 5}]
    })
    assert not actions and any("exceeds budget ceiling" in e for e in errors)

    dis_result = simulate(snap, ScenarioDisruption.model_validate(disruption))
    assert validate_budget(data, dis_result)["budget_feasible"] is True


def test_validate_production_and_logistics_overlaps():
    data, disruption = load_furniture()
    snap = BusinessSnapshot.model_validate(data)

    # Exceeds factory cap & overlapping windows
    actions, errors = validate_production_proposal(snap, disruption, {
        "adjustments": [
            {"factory_id": FAC_PLANT, "daily_cap": 150, "start_day": 1, "end_day": 3},
            {"factory_id": FAC_PLANT, "daily_cap": 80, "start_day": 1, "end_day": 4},
            {"factory_id": FAC_PLANT, "daily_cap": 80, "start_day": 3, "end_day": 5},
        ]
    })
    assert len(actions) == 1
    assert any("exceeds effective capacity" in e for e in errors)
    assert any("overlapping" in e for e in errors)

    # Logistics overlapping window & valid priority
    l_actions, l_errors = validate_logistics_proposal(snap, {
        "allocations": [
            {"order_id": ORDER_RETAIL, "priority": 0, "start_day": 1, "end_day": 4},
            {"order_id": ORDER_RETAIL, "priority": 1, "start_day": 4, "end_day": 7},
        ]
    })
    assert len(l_actions) == 1
    assert any("overlapping" in e for e in l_errors)

    orders = get_pending_orders(data, disruption)
    assert orders[0]["total_horizon_demand"] == 700
