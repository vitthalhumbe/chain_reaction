from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request

from backend.businesses import Owner, business_from_row
from backend.database.activity import has_active_simulation
from backend.database.connection import connect
from backend.entities import Store, TABLES
from schemas.entities import Order
from schemas.simulation import BusinessSnapshot, ScenarioDisruption, Simulation, SimulationCreate, SimulationPatch, SimulationSummary

router = APIRouter(tags=["Simulations"])


def snapshot(db, store):
    key = (store.business_id,)
    business = business_from_row(db.execute("SELECT * FROM businesses WHERE id=?", key).fetchone())
    fields = {("orders" if model is Order else table): store.rows(db, model)
              for model, table in TABLES.items()}
    for table, ordering in (("product_materials", "product_id, material_id"),
                            ("raw_inventory", "warehouse_id, material_id"),
                            ("finished_inventory", "warehouse_id, product_id")):
        fields[table] = [dict(row) for row in db.execute(
            f"SELECT * FROM {table} WHERE business_id=? ORDER BY {ordering}", key)]
    return BusinessSnapshot(business=business, **fields)


@router.get("/businesses/{business_id}/twin", tags=["Businesses"])
def get_twin(store: Store) -> BusinessSnapshot:
    with store.transaction() as db:
        return snapshot(db, store)


def disruption_json(twin, disruption):
    if disruption is None:
        return None
    targets = {"supplier_shutdown": twin.suppliers, "factory_breakdown": twin.factories,
               "demand_surge": twin.orders}
    for event in [disruption, *disruption.additional]:
        if not any(item.id == event.target_id for item in targets[event.type]):
            raise HTTPException(422, "Target not found in this business snapshot")
        if event.start_day + event.duration_days - 1 > twin.business.horizon_days:
            raise HTTPException(422, "Disruption exceeds simulation horizon")
    return disruption.model_dump_json()


def decode(row):
    fields = dict(row)
    from_json = fields.pop("disruption_json")
    if from_json:
        fields["disruption"] = ScenarioDisruption.model_validate_json(from_json)
    if "business_snapshot_json" not in fields:
        return SimulationSummary(**fields)
    twin = BusinessSnapshot.model_validate_json(fields.pop("business_snapshot_json"))
    return Simulation(business_snapshot=twin, **fields)


@router.post("/businesses/{business_id}/simulations", status_code=201)
def create_simulation(store: Store, data: SimulationCreate) -> Simulation:
    with store.transaction(write=True, bump_version=False) as db:
        return insert_simulation(db, snapshot(db, store), data)


def insert_simulation(db, twin: BusinessSnapshot, data: SimulationCreate) -> Simulation:
    now = datetime.now(timezone.utc).isoformat()
    row = db.execute("""
        INSERT INTO simulations (id, business_id, name, business_version, business_snapshot_json,
                                 disruption_json, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?) RETURNING *
    """, (str(uuid4()), str(twin.business.id), data.name, twin.business.version,
          twin.model_dump_json(), disruption_json(twin, data.disruption), now, now)).fetchone()
    return decode(row)


@router.get("/businesses/{business_id}/simulations")
def list_simulations(store: Store) -> list[SimulationSummary]:
    with store.transaction() as db:
        rows = db.execute("""
            SELECT id, business_id, name, business_version, disruption_json, status,
                   selected_strategy_id, created_at, updated_at
            FROM simulations WHERE business_id=? ORDER BY created_at DESC, id
        """, (store.business_id,))
        return [decode(row) for row in rows]


@contextmanager
def owned_simulation(request, owner, simulation_id, *, write=False):
    with connect(request.app.state.database) as db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        row = db.execute("""
            SELECT s.* FROM simulations s JOIN businesses b ON b.id=s.business_id
            WHERE s.id=? AND b.workspace_id=?
        """, (str(simulation_id), str(owner.workspace_id))).fetchone()
        if row is None:
            raise HTTPException(404, "Simulation not found")
        yield db, row


@router.get("/simulations/{simulation_id}")
def get_simulation(request: Request, owner: Owner, simulation_id: UUID) -> Simulation:
    with owned_simulation(request, owner, simulation_id) as (_, row):
        return decode(row)


@router.patch("/simulations/{simulation_id}")
def update_simulation(request: Request, owner: Owner, simulation_id: UUID, data: SimulationPatch) -> Simulation:
    with owned_simulation(request, owner, simulation_id, write=True) as (db, row):
        if row["status"] != "draft" or has_active_simulation(db, owner.workspace_id, row["business_id"], row["id"]):
            raise HTTPException(409, "Only drafts can be edited")
        disruption = row["disruption_json"]
        if "disruption" in data.model_fields_set:
            disruption = disruption_json(decode(row).business_snapshot, data.disruption)
        result = db.execute("""
            UPDATE simulations SET name=?, disruption_json=?, updated_at=? WHERE id=? RETURNING *
        """, (data.name or row["name"], disruption, datetime.now(timezone.utc).isoformat(), row["id"]))
        return decode(result.fetchone())


@router.delete("/simulations/{simulation_id}", status_code=204)
def delete_simulation(request: Request, owner: Owner, simulation_id: UUID):
    with owned_simulation(request, owner, simulation_id, write=True) as (db, row):
        if has_active_simulation(db, owner.workspace_id, row["business_id"], row["id"]):
            raise HTTPException(409, "Simulation or recovery is active")
        db.execute("DELETE FROM simulations WHERE id=?", (row["id"],))
