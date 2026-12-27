"""Execute the deterministic engine on saved snapshots, never on browser-supplied state."""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from backend.businesses import Owner
from backend.database.activity import has_active_simulation
from backend.database.results import has_baseline, load_pair, save_result
from backend.database.strategies import load_recovery
from backend.security import error
from backend.simulation import simulate
from backend.simulations import decode, owned_simulation
from schemas.results import Comparison, SimulationResult, SimulationResultsPair

router = APIRouter(prefix="/simulations/{simulation_id}", tags=["Simulation execution"])


def check_ready(db, row, workspace_id, kind):
    if has_active_simulation(db, workspace_id, row["business_id"], row["id"]):
        raise HTTPException(409, "Wait for the active run to finish")
    if kind == "disrupted":
        if not row["disruption_json"]:
            raise HTTPException(409, "This scenario has no disruption. Choose a scenario with a disruption.")
        if not has_baseline(db, row["id"]):
            raise HTTPException(409, "Run the baseline first")


def execute(request, owner, simulation_id, kind):
    with owned_simulation(request, owner, simulation_id) as (db, row):
        check_ready(db, row, owner.workspace_id, kind)
        original = row

    # Sync routes run in FastAPI's thread pool. Release SQLite before doing CPU work.
    slot = request.app.state.simulation_slot
    if not slot.acquire(blocking=False):
        raise HTTPException(429, "Another simulation is running", headers={"Retry-After": "1"})
    try:
        scenario = decode(original)
        disruption = scenario.disruption if kind == "disrupted" else None
        result = simulate(scenario.business_snapshot, disruption)
        if not result.is_feasible:
            details = [dict(issue.model_dump(), reason=issue.code) for issue in result.validation_errors[:20]]
            message = " ".join(issue.message for issue in result.validation_errors[:3])
            return error(request.scope, 422, message or "Invalid simulation inputs", details)
        with owned_simulation(request, owner, simulation_id, write=True) as (db, current):
            if current["updated_at"] != original["updated_at"]:
                raise HTTPException(409, "Scenario changed during execution. Refresh and retry.")
            check_ready(db, current, owner.workspace_id, kind)
            save_result(db, current["id"], kind, result)
            # A baseline rerun uses identical frozen data and preserves an existing disruption.
            status = current["status"]
            if status in ("draft", "baseline_completed"):
                status = "baseline_completed" if kind == "baseline" else "disrupted_completed"
            db.execute("UPDATE simulations SET status=?, updated_at=? WHERE id=?",
                       (status, datetime.now(timezone.utc).isoformat(), current["id"]))
        return result
    finally:
        slot.release()


@router.post("/baseline", response_model=SimulationResult)
def baseline(request: Request, owner: Owner, simulation_id: UUID):
    return execute(request, owner, simulation_id, "baseline")


@router.post("/disruption", response_model=SimulationResult)
def disrupted(request: Request, owner: Owner, simulation_id: UUID):
    return execute(request, owner, simulation_id, "disrupted")


@router.get("/results")
def results(request: Request, owner: Owner, simulation_id: UUID) -> SimulationResultsPair:
    with owned_simulation(request, owner, simulation_id) as (db, row):
        return load_pair(db, row["id"])


@router.get("/comparison")
def comparison(request: Request, owner: Owner, simulation_id: UUID, run_id: UUID | None = None) -> Comparison:
    with owned_simulation(request, owner, simulation_id) as (db, row):
        if run_id is not None and not db.execute(
            "SELECT 1 FROM recovery_runs WHERE simulation_id=? AND id=?", (row["id"], str(run_id))
        ).fetchone():
            raise HTTPException(404, "Recovery run not found for this scenario")
        pair = load_pair(db, row["id"])
        return Comparison(simulation_id=simulation_id, business_version=row["business_version"],
                          baseline=pair.baseline, disrupted=pair.disrupted,
                          selected_strategy_id=row["selected_strategy_id"],
                          recovery=load_recovery(db, row["id"], str(run_id) if run_id else None))
