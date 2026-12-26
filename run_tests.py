"""
Run simulation tests and write results to run_tests_result.txt
Execute: python run_tests.py from the repo root
"""
import sys
import os

# Add repo root to path
sys.path.insert(0, os.path.dirname(__file__))

import io
import traceback

results = []

def run(label, fn):
    try:
        fn()
        results.append(f"PASS  {label}")
    except Exception as e:
        results.append(f"FAIL  {label}: {e}")
        results.append("      " + traceback.format_exc().replace("\n", "\n      "))

# ---- Import the engine ----
try:
    from backend.simulation import simulate, rank_candidates
    from schemas.simulation import Simulation, BusinessSnapshot, Disruption
    from schemas.strategy import Strategy
    from schemas.results import Candidate
    results.append("PASS  imports ok")
except Exception as e:
    results.append(f"FAIL  imports: {e}")
    with open("run_tests_result.txt", "w") as f:
        f.write("\n".join(results))
    sys.exit(1)

# ---- Load fixtures ----
import json, pathlib
fix = pathlib.Path("tests/simulation/fixtures")
sim_data = json.loads((fix / "simulation.json").read_text())
strat_data = json.loads((fix / "strategy_bc.json").read_text())

simulation = Simulation.model_validate(sim_data)
snapshot = simulation.business_snapshot
disruption = simulation.disruption
strategy_bc = Strategy.model_validate(strat_data)

strat_b_data = dict(strat_data)
strat_b_data["id"] = "00000000-0000-4000-8000-000000000020"
strat_b_data["name"] = "B only"
strat_b_data["actions"] = [strat_data["actions"][0]]
strategy_b = Strategy.model_validate(strat_b_data)

MAT_ID   = "00000000-0000-4000-8000-000000000002"
PROD_ID  = "00000000-0000-4000-8000-000000000006"
ORDER_ID = "00000000-0000-4000-8000-000000000009"
SUP_A    = "00000000-0000-4000-8000-000000000003"
SUP_B    = "00000000-0000-4000-8000-000000000004"
SUP_C    = "00000000-0000-4000-8000-000000000005"
FACT_ID  = "00000000-0000-4000-8000-000000000007"
WH_ID    = "00000000-0000-4000-8000-000000000008"
BIZ_ID   = "00000000-0000-4000-8000-000000000001"

# ======================================================================
# REGRESSION TESTS
# ======================================================================

# --- Case 1: Baseline ---
def t_baseline_fulfilled():
    m = simulate(snapshot).metrics
    assert m.total_fulfilled == 700, f"expected 700 got {m.total_fulfilled}"
run("Baseline: 700 fulfilled", t_baseline_fulfilled)

def t_baseline_revenue():
    m = simulate(snapshot).metrics
    assert m.gross_revenue_minor == 35_000_000, f"got {m.gross_revenue_minor}"
run("Baseline: 35000000 revenue", t_baseline_revenue)

def t_baseline_emergency():
    m = simulate(snapshot).metrics
    assert m.emergency_procurement_cost_minor == 0
run("Baseline: 0 emergency cost", t_baseline_emergency)

def t_baseline_backlog():
    m = simulate(snapshot).metrics
    assert m.final_backlog == 0
run("Baseline: 0 backlog", t_baseline_backlog)

def t_baseline_fulfillment_pct():
    m = simulate(snapshot).metrics
    assert m.fulfillment_percentage == 100.0
run("Baseline: 100% fulfillment", t_baseline_fulfillment_pct)

def t_baseline_normal_cost():
    # A: 100 kits/day × 10000 paise × 6 orders (days 1-6, arrival 2-7) = 6000000
    m = simulate(snapshot).metrics
    assert m.normal_procurement_cost_minor == 6_000_000, f"got {m.normal_procurement_cost_minor}"
run("Baseline: 6000000 normal procurement cost", t_baseline_normal_cost)

# --- Case 2: No recovery ---
def t_no_recovery_fulfilled():
    m = simulate(snapshot, disruption).metrics
    assert m.total_fulfilled == 200, f"got {m.total_fulfilled}"
run("No recovery: 200 fulfilled", t_no_recovery_fulfilled)

def t_no_recovery_pct():
    m = simulate(snapshot, disruption).metrics
    assert m.fulfillment_percentage == 28.57, f"got {m.fulfillment_percentage}"
run("No recovery: 28.57% fulfillment", t_no_recovery_pct)

def t_no_recovery_revenue():
    m = simulate(snapshot, disruption).metrics
    assert m.gross_revenue_minor == 10_000_000, f"got {m.gross_revenue_minor}"
run("No recovery: 10000000 revenue", t_no_recovery_revenue)

def t_no_recovery_backlog():
    m = simulate(snapshot, disruption).metrics
    assert m.final_backlog == 500, f"got {m.final_backlog}"
run("No recovery: 500 backlog", t_no_recovery_backlog)

def t_no_recovery_days():
    r = simulate(snapshot, disruption)
    # Day 1 & 2: produce 100 from opening stock; days 3-7: 0
    dr = r.daily_results
    assert dr[0].production.get(PROD_ID, 0) == 100, f"day1 prod={dr[0].production}"
    assert dr[1].production.get(PROD_ID, 0) == 100, f"day2 prod={dr[1].production}"
    for i in range(2, 7):
        assert dr[i].production.get(PROD_ID, 0) == 0, f"day{i+1} prod={dr[i].production}"
run("No recovery: production pattern 100,100,0,0,0,0,0", t_no_recovery_days)

# --- Case 3: B only ---
def t_b_only_fulfilled():
    m = simulate(snapshot, disruption, strategy_b).metrics
    assert m.total_fulfilled == 600, f"got {m.total_fulfilled}"
run("B only: 600 fulfilled", t_b_only_fulfilled)

def t_b_only_pct():
    m = simulate(snapshot, disruption, strategy_b).metrics
    assert m.fulfillment_percentage == 85.71, f"got {m.fulfillment_percentage}"
run("B only: 85.71% fulfillment", t_b_only_pct)

def t_b_only_revenue():
    m = simulate(snapshot, disruption, strategy_b).metrics
    assert m.gross_revenue_minor == 30_000_000, f"got {m.gross_revenue_minor}"
run("B only: 30000000 revenue", t_b_only_revenue)

def t_b_only_emergency():
    m = simulate(snapshot, disruption, strategy_b).metrics
    assert m.emergency_procurement_cost_minor == 4_800_000, f"got {m.emergency_procurement_cost_minor}"
run("B only: 4800000 emergency cost", t_b_only_emergency)

def t_b_only_backlog():
    m = simulate(snapshot, disruption, strategy_b).metrics
    assert m.final_backlog == 100, f"got {m.final_backlog}"
run("B only: 100 backlog", t_b_only_backlog)

# --- Case 4: B+C ---
def t_bc_fulfilled():
    m = simulate(snapshot, disruption, strategy_bc).metrics
    assert m.total_fulfilled == 700, f"got {m.total_fulfilled}"
run("B+C: 700 fulfilled", t_bc_fulfilled)

def t_bc_pct():
    m = simulate(snapshot, disruption, strategy_bc).metrics
    assert m.fulfillment_percentage == 100.0, f"got {m.fulfillment_percentage}"
run("B+C: 100% fulfillment", t_bc_pct)

def t_bc_revenue():
    m = simulate(snapshot, disruption, strategy_bc).metrics
    assert m.gross_revenue_minor == 35_000_000, f"got {m.gross_revenue_minor}"
run("B+C: 35000000 revenue", t_bc_revenue)

def t_bc_emergency():
    m = simulate(snapshot, disruption, strategy_bc).metrics
    assert m.emergency_procurement_cost_minor == 6_300_000, f"got {m.emergency_procurement_cost_minor}"
run("B+C: 6300000 emergency cost", t_bc_emergency)

def t_bc_remaining_budget():
    m = simulate(snapshot, disruption, strategy_bc).metrics
    assert m.remaining_budget_minor == 200_000, f"got {m.remaining_budget_minor}"
run("B+C: 200000 remaining budget", t_bc_remaining_budget)

def t_bc_backlog():
    m = simulate(snapshot, disruption, strategy_bc).metrics
    assert m.final_backlog == 0, f"got {m.final_backlog}"
run("B+C: 0 backlog", t_bc_backlog)

def t_bc_last_day_committed():
    r = simulate(snapshot, disruption, strategy_bc)
    ec = r.daily_results[-1].emergency_committed_minor
    assert ec == 6_300_000, f"got {ec}"
run("B+C: last day cumulative committed=6300000", t_bc_last_day_committed)

def t_bc_last_day_emerg_cost_zero():
    r = simulate(snapshot, disruption, strategy_bc)
    ec = r.daily_results[-1].emergency_procurement_cost_minor
    assert ec == 0, f"day7 emergency_procurement_cost_minor={ec}"
run("B+C: day7 emergency_procurement_cost_minor=0", t_bc_last_day_emerg_cost_zero)

def t_bc_arrivals_day3():
    r = simulate(snapshot, disruption, strategy_bc)
    # B lead=2: orders day 1→arrive day 3; C same
    assert r.daily_results[0].arrivals.get(MAT_ID, 0) == 0, "day1 should have no arrivals"
    assert r.daily_results[1].arrivals.get(MAT_ID, 0) == 0, "day2 should have no arrivals"
    assert r.daily_results[2].arrivals.get(MAT_ID, 0) == 100, f"day3 arrivals={r.daily_results[2].arrivals}"
run("B+C: arrivals start day 3", t_bc_arrivals_day3)

def t_bc_immutable():
    import copy
    snap_copy = copy.deepcopy(snapshot)
    simulate(snapshot, disruption, strategy_bc)
    assert snapshot.model_dump() == snap_copy.model_dump()
run("B+C: input immutability", t_bc_immutable)

def t_bc_idempotent():
    r1 = simulate(snapshot, disruption, strategy_bc)
    r2 = simulate(snapshot, disruption, strategy_bc)
    assert r1.model_dump() == r2.model_dump()
run("B+C: idempotent", t_bc_idempotent)

# ======================================================================
# VALIDATION TESTS
# ======================================================================

def _disruption_fixture():
    return Disruption.model_validate({
        "type": "supplier_shutdown",
        "target_id": SUP_A,
        "start_day": 1,
        "duration_days": 7,
        "severity": 1,
        "multiplier": None,
    })

def _snap_with_budget(budget):
    d = snapshot.model_dump(mode="json")
    d["business"]["emergency_budget_minor"] = budget
    return BusinessSnapshot.model_validate(d)

def _bc_strategy(sid="00000000-0000-4000-8000-000000000099"):
    return Strategy.model_validate({
        "id": sid, "name": "test", "rationale": "test",
        "source_agents": ["procurement"],
        "actions": [
            {"type": "purchase_material", "supplier_id": SUP_B, "material_id": MAT_ID,
             "quantity_per_day": 80, "start_day": 1, "end_day": 5},
            {"type": "purchase_material", "supplier_id": SUP_C, "material_id": MAT_ID,
             "quantity_per_day": 20, "start_day": 1, "end_day": 5},
        ],
    })

def t_budget_6299999_fails():
    snap = _snap_with_budget(6_299_999)
    r = simulate(snap, _disruption_fixture(), _bc_strategy())
    assert not r.is_feasible
    codes = [e.code for e in r.validation_errors]
    assert "BUDGET_EXCEEDED" in codes, f"got {codes}"
run("Validation: 6299999 budget → BUDGET_EXCEEDED", t_budget_6299999_fails)

def t_budget_6300000_passes():
    snap = _snap_with_budget(6_300_000)
    r = simulate(snap, _disruption_fixture(), _bc_strategy())
    assert r.is_feasible, f"errors: {r.validation_errors}"
run("Validation: 6300000 budget → feasible", t_budget_6300000_passes)

def t_unavailable_supplier():
    d = snapshot.model_dump(mode="json")
    for s in d["suppliers"]:
        if s["id"] == SUP_B:
            s["is_available"] = False
    snap = BusinessSnapshot.model_validate(d)
    strat = Strategy.model_validate({
        "id": "00000000-0000-4000-8000-000000000099", "name": "test", "rationale": "test",
        "source_agents": ["procurement"],
        "actions": [{"type": "purchase_material", "supplier_id": SUP_B, "material_id": MAT_ID,
                     "quantity_per_day": 80, "start_day": 1, "end_day": 5}],
    })
    r = simulate(snap, _disruption_fixture(), strat)
    assert not r.is_feasible
    assert any(e.code == "UNAVAILABLE_SUPPLIER" for e in r.validation_errors)
run("Validation: unavailable supplier → UNAVAILABLE_SUPPLIER", t_unavailable_supplier)

def t_unknown_supplier_id():
    FAKE = "00000000-dead-4000-8000-000000000000"
    strat = Strategy.model_validate({
        "id": "00000000-0000-4000-8000-000000000099", "name": "test", "rationale": "test",
        "source_agents": ["procurement"],
        "actions": [{"type": "purchase_material", "supplier_id": FAKE, "material_id": MAT_ID,
                     "quantity_per_day": 10, "start_day": 1, "end_day": 3}],
    })
    r = simulate(snapshot, _disruption_fixture(), strat)
    assert not r.is_feasible
    assert any(e.code == "INVALID_ID" for e in r.validation_errors)
run("Validation: unknown supplier_id → INVALID_ID", t_unknown_supplier_id)

def t_wrong_material_for_supplier():
    FAKE = "00000000-dead-4000-8000-000000000000"
    d = snapshot.model_dump(mode="json")
    d["materials"].append({"id": FAKE, "business_id": BIZ_ID, "name": "Steel", "unit": "bar"})
    snap = BusinessSnapshot.model_validate(d)
    strat = Strategy.model_validate({
        "id": "00000000-0000-4000-8000-000000000099", "name": "test", "rationale": "test",
        "source_agents": ["procurement"],
        "actions": [{"type": "purchase_material", "supplier_id": SUP_B, "material_id": FAKE,
                     "quantity_per_day": 10, "start_day": 1, "end_day": 3}],
    })
    r = simulate(snap, _disruption_fixture(), strat)
    assert not r.is_feasible
    assert any(e.code == "INVALID_ID" for e in r.validation_errors)
run("Validation: wrong material for supplier → INVALID_ID", t_wrong_material_for_supplier)

def t_capacity_exceeded():
    strat = Strategy.model_validate({
        "id": "00000000-0000-4000-8000-000000000099", "name": "test", "rationale": "test",
        "source_agents": ["procurement"],
        "actions": [{"type": "purchase_material", "supplier_id": SUP_B, "material_id": MAT_ID,
                     "quantity_per_day": 81, "start_day": 1, "end_day": 5}],
    })
    r = simulate(snapshot, _disruption_fixture(), strat)
    assert not r.is_feasible
    assert any(e.code == "CAPACITY_EXCEEDED" for e in r.validation_errors)
run("Validation: B qty=81 > cap 80 → CAPACITY_EXCEEDED", t_capacity_exceeded)

def t_late_arrival():
    # B lead=2, end_day=6 → arrives day 8 > horizon 7
    strat = Strategy.model_validate({
        "id": "00000000-0000-4000-8000-000000000099", "name": "test", "rationale": "test",
        "source_agents": ["procurement"],
        "actions": [{"type": "purchase_material", "supplier_id": SUP_B, "material_id": MAT_ID,
                     "quantity_per_day": 80, "start_day": 1, "end_day": 6}],
    })
    r = simulate(snapshot, _disruption_fixture(), strat)
    assert not r.is_feasible
    assert any(e.code == "INVALID_WINDOW" for e in r.validation_errors)
run("Validation: B end_day=6 arrives day 8 > horizon → INVALID_WINDOW", t_late_arrival)

def t_overlapping_caps():
    strat = Strategy.model_validate({
        "id": "00000000-0000-4000-8000-000000000099", "name": "test", "rationale": "test",
        "source_agents": ["production"],
        "actions": [
            {"type": "set_production_cap", "factory_id": FACT_ID, "daily_cap": 80, "start_day": 1, "end_day": 4},
            {"type": "set_production_cap", "factory_id": FACT_ID, "daily_cap": 50, "start_day": 3, "end_day": 7},
        ],
    })
    r = simulate(snapshot, _disruption_fixture(), strat)
    assert not r.is_feasible
    assert any(e.code == "CONFLICTING_ACTIONS" for e in r.validation_errors)
run("Validation: overlapping production caps → CONFLICTING_ACTIONS", t_overlapping_caps)

def t_storage_overflow():
    d = snapshot.model_dump(mode="json")
    d["warehouses"][0]["storage_limit"] = 100   # opening raw=200 > 100
    snap = BusinessSnapshot.model_validate(d)
    r = simulate(snap, _disruption_fixture())
    assert not r.is_feasible
    assert any(e.code == "STORAGE_EXCEEDED" for e in r.validation_errors)
run("Validation: storage_limit=100 with 200 opening stock → STORAGE_EXCEEDED", t_storage_overflow)

def t_once_demand_counted_once():
    d = snapshot.model_dump(mode="json")
    d["orders"] = [{"id": ORDER_ID, "business_id": BIZ_ID, "name": "Once",
                    "product_id": PROD_ID, "quantity": 100,
                    "demand_type": "once", "due_day": 3, "priority": 1}]
    snap = BusinessSnapshot.model_validate(d)
    r = simulate(snap)
    assert r.is_feasible
    assert r.metrics.total_demand == 100
    assert r.daily_results[0].demand == {}
    assert r.daily_results[2].demand.get(ORDER_ID, 0) == 100
run("Validation: once order demand counted once", t_once_demand_counted_once)

def t_two_factories_rejected():
    d = snapshot.model_dump(mode="json")
    d["factories"].append({"id": "00000000-0000-4000-8000-000000000099", "business_id": BIZ_ID,
                           "name": "Plant2", "product_id": PROD_ID, "capacity_per_day": 50, "operating_cost_minor": 0})
    snap = BusinessSnapshot.model_validate(d)
    r = simulate(snap)
    assert not r.is_feasible
    assert any(e.code == "UNSUPPORTED_CONFIGURATION" for e in r.validation_errors)
run("Validation: two factories → UNSUPPORTED_CONFIGURATION", t_two_factories_rejected)

def t_edge_lead_time_override_rejected():
    d = snapshot.model_dump(mode="json")
    d["connections"].append({"id": "00000000-0000-4000-8000-000000000098", "business_id": BIZ_ID,
                              "source_type": "supplier", "source_id": SUP_A,
                              "target_type": "warehouse", "target_id": WH_ID,
                              "material_id": MAT_ID, "product_id": None,
                              "capacity": None, "lead_time_days": 3, "cost_minor": None})
    snap = BusinessSnapshot.model_validate(d)
    r = simulate(snap)
    assert not r.is_feasible
    assert any(e.code == "UNSUPPORTED_CONFIGURATION" for e in r.validation_errors)
run("Validation: edge lead_time override → UNSUPPORTED_CONFIGURATION", t_edge_lead_time_override_rejected)

# ======================================================================
# RANKING TESTS
# ======================================================================

import uuid as uuid_mod

def _make_candidate(total_fulfilled, emergency_cost, cid=None):
    cid = cid or str(uuid_mod.uuid4())
    from schemas.results import Metrics, SimulationResult
    strat = Strategy(
        id=uuid_mod.UUID(cid), name="test", rationale="test",
        source_agents=["procurement"], actions=[],
    )
    m = Metrics(
        total_demand=700, total_fulfilled=total_fulfilled,
        fulfillment_percentage=round(100*total_fulfilled/700, 2),
        final_backlog=700-total_fulfilled,
        gross_revenue_minor=total_fulfilled*50_000,
        normal_procurement_cost_minor=0,
        emergency_procurement_cost_minor=emergency_cost,
        operating_cost_minor=0, total_cost_minor=emergency_cost,
        remaining_budget_minor=6_500_000-emergency_cost,
    )
    res = SimulationResult(is_feasible=True, metrics=m, daily_results=[], validation_errors=[], assumptions=[])
    return Candidate(strategy=strat, result=res, rank=None)

def _make_infeasible_candidate(cid=None):
    from schemas.results import SimulationResult
    cid = cid or str(uuid_mod.uuid4())
    strat = Strategy(id=uuid_mod.UUID(cid), name="bad", rationale="test", source_agents=["procurement"], actions=[])
    res = SimulationResult(is_feasible=False, metrics=None, daily_results=[],
                           validation_errors=[{"code":"BUDGET_EXCEEDED","field":"x","message":"x"}], assumptions=[])
    return Candidate(strategy=strat, result=res, rank=None)

def t_rank_higher_fulfilled_first():
    a = _make_candidate(600, 0)
    b = _make_candidate(700, 0)
    ranked = rank_candidates([a, b])
    assert ranked[0].result.metrics.total_fulfilled == 700
    assert ranked[0].rank == 1
run("Ranking: higher fulfilled ranks first", t_rank_higher_fulfilled_first)

def t_rank_lower_emergency_wins_on_tie():
    a = _make_candidate(700, 6_300_000)
    b = _make_candidate(700, 4_800_000)
    ranked = rank_candidates([a, b])
    assert ranked[0].result.metrics.emergency_procurement_cost_minor == 4_800_000
run("Ranking: lower emergency cost wins on fulfilled tie", t_rank_lower_emergency_wins_on_tie)

def t_rank_uuid_tiebreak():
    lo = "00000000-0000-4000-8000-000000000001"
    hi = "00000000-0000-4000-8000-000000000002"
    a = _make_candidate(700, 0, hi)
    b = _make_candidate(700, 0, lo)
    ranked = rank_candidates([a, b])
    assert str(ranked[0].strategy.id) == lo
run("Ranking: ascending UUID tiebreak", t_rank_uuid_tiebreak)

def t_rank_infeasible_after_feasible():
    good = _make_candidate(700, 0)
    bad = _make_infeasible_candidate()
    ranked = rank_candidates([bad, good])
    assert ranked[0].rank == 1
    assert ranked[0].result.is_feasible
    assert ranked[1].rank is None
run("Ranking: infeasible after feasible", t_rank_infeasible_after_feasible)

def t_rank_no_mutation():
    a = _make_candidate(600, 0)
    b = _make_candidate(700, 0)
    rank_candidates([a, b])
    assert a.rank is None
    assert b.rank is None
run("Ranking: does not mutate inputs", t_rank_no_mutation)

def t_rank_bc_beats_b(snapshot=snapshot, disruption=disruption, strategy_bc=strategy_bc, strategy_b=strategy_b):
    result_bc = simulate(snapshot, disruption, strategy_bc)
    result_b  = simulate(snapshot, disruption, strategy_b)
    c_bc = Candidate(strategy=strategy_bc, result=result_bc, rank=None)
    c_b  = Candidate(strategy=strategy_b,  result=result_b,  rank=None)
    ranked = rank_candidates([c_b, c_bc])
    assert ranked[0].strategy.id == strategy_bc.id
    assert ranked[0].rank == 1
run("Ranking: B+C (700) beats B-only (600)", t_rank_bc_beats_b)

def t_rank_impossible_budget_null():
    d = snapshot.model_dump(mode="json")
    d["business"]["emergency_budget_minor"] = 1
    snap = BusinessSnapshot.model_validate(d)
    strat = Strategy.model_validate({
        "id": "00000000-0000-4000-8000-000000000050", "name": "imp", "rationale": "test",
        "source_agents": ["procurement"],
        "actions": [{"type": "purchase_material", "supplier_id": SUP_B, "material_id": MAT_ID,
                     "quantity_per_day": 80, "start_day": 1, "end_day": 5}],
    })
    result = simulate(snap, _disruption_fixture(), strat)
    c = Candidate(strategy=strat, result=result, rank=None)
    ranked = rank_candidates([c])
    assert ranked[0].rank is None
run("Ranking: impossible budget candidate → rank=None", t_rank_impossible_budget_null)

# ======================================================================
# Summary
# ======================================================================
passed = sum(1 for r in results if r.startswith("PASS"))
failed = sum(1 for r in results if r.startswith("FAIL"))
results.append(f"\n{'='*60}")
results.append(f"TOTAL: {passed} passed, {failed} failed out of {passed+failed} tests")

output = "\n".join(results)
with open("run_tests_result.txt", "w", encoding="utf-8") as f:
    f.write(output)
# print with safe encoding
safe = output.encode("ascii", errors="replace").decode("ascii")
print(safe)
