"""Quick import and smoke test — write result to verify_result.txt"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

lines = []

try:
    from schemas.strategy import Strategy, PurchaseMaterial, SetProductionCap, AllocateInventory, Action
    lines.append("PASS schemas.strategy")
except Exception as e:
    lines.append(f"FAIL schemas.strategy: {e}")

try:
    from schemas.results import Issue, Metrics, DailyResult, SimulationResult, Candidate, RecoveryResult, Comparison
    lines.append("PASS schemas.results")
except Exception as e:
    lines.append(f"FAIL schemas.results: {e}")

try:
    from backend.simulation import simulate, rank_candidates
    lines.append("PASS backend.simulation imports")
except Exception as e:
    lines.append(f"FAIL backend.simulation: {e}")

try:
    from schemas.simulation import Simulation
    import json, pathlib
    data = json.loads(pathlib.Path("tests/simulation/fixtures/simulation.json").read_text())
    sim = Simulation.model_validate(data)
    snap = sim.business_snapshot
    r = simulate(snap)
    assert r.is_feasible and r.metrics.total_fulfilled == 700
    lines.append("PASS baseline smoke test (700 fulfilled)")
except Exception as e:
    lines.append(f"FAIL smoke: {e}")

try:
    from backend.datasets import furniture_v1  # doesn't exist as module
except:
    pass

import pathlib
ds = pathlib.Path("backend/datasets/furniture_v1.json")
if ds.exists():
    lines.append(f"PASS dataset file exists ({ds.stat().st_size} bytes)")
else:
    lines.append("FAIL dataset file missing")

result = "\n".join(lines)
pathlib.Path("verify_result.txt").write_text(result, encoding="utf-8")
