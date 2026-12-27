"""Create the synthetic furniture network and a frozen draft in one transaction."""
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Request

from backend.businesses import Owner, insert_business
from backend.database.connection import connect
from backend.entities import BusinessEntities, TABLES
from backend.simulations import insert_simulation, snapshot
from schemas.entities import Connection, Order
from schemas.simulation import BusinessSnapshot, ScenarioDisruption, Simulation, SimulationCreate

router = APIRouter(tags=["Businesses"])
FURNITURE = Path(__file__).parent / "datasets" / "furniture_v1.json"


def insert_entity(db, table, entity, ids):
    # Table and column names come only from backend models. Never accept a client snapshot.
    values = entity.model_dump(mode="json")
    for key, value in values.items():
        if value is not None and (key == "id" or key.endswith("_id")):
            values[key] = ids[value]
    columns = ", ".join(values)
    placeholders = ", ".join("?" for _ in values)
    db.execute(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", tuple(values.values()))


def furniture_network():
    twin = BusinessSnapshot.model_validate_json(FURNITURE.read_bytes())
    for supplier in twin.suppliers:
        supplier.name = f"Supplier {supplier.name}"
    primary, = [s for s in twin.suppliers if s.is_active]
    warehouse, = twin.warehouses
    factory, = twin.factories
    order, = twin.orders
    warehouse.name = "Pune Central Warehouse"
    warehouse.storage_limit = 1000
    factory.name = "Pune Manufacturing Plant"
    order.name = "IKEA Demo Retailers"
    twin.products[0].name = "Wooden Chair"

    def link(source, start, target, end, **cargo):
        twin.connections.append(Connection(
            id=uuid4(), business_id=twin.business.id, source_type=source, source_id=start.id,
            target_type=target, target_id=end.id, **cargo,
        ))

    for supplier in twin.suppliers:
        link("supplier", supplier, "warehouse", warehouse, material_id=supplier.material_id)
    link("warehouse", warehouse, "factory", factory, material_id=primary.material_id)
    link("factory", factory, "order", order, product_id=order.product_id)
    return twin, primary.id


@router.post("/businesses/demo/furniture", status_code=201)
def create_furniture_demo(request: Request, owner: Owner) -> Simulation:
    template, primary_id = furniture_network()
    with connect(request.app.state.database) as db:
        db.execute("BEGIN IMMEDIATE")
        name = "Apex Furniture (Synthetic Demo)"
        existing = {row["name"] for row in db.execute(
            "SELECT name FROM businesses WHERE workspace_id=?", (str(owner.workspace_id),)
        )}
        base = name
        index = 1
        while name in existing:
            index += 1
            name = f"{base} {index}"
        template.business.name = name
        business = insert_business(db, owner.workspace_id, template.business,
                                   template_id=template.business.template_id)
        ids = {str(template.business.id): str(business.id)}
        for model, table in TABLES.items():
            for entity in getattr(template, "orders" if model is Order else table):
                ids[str(entity.id)] = str(uuid4())
                insert_entity(db, table, entity, ids)
        for table in ("product_materials", "raw_inventory", "finished_inventory"):
            for entity in getattr(template, table):
                insert_entity(db, table, entity, ids)

        store = BusinessEntities(request, business.id, owner)
        draft = SimulationCreate(name="Primary Supplier Shutdown", disruption=ScenarioDisruption(
            type="supplier_shutdown", target_id=ids[str(primary_id)], start_day=1,
            duration_days=business.horizon_days, severity=1,
        ))
        return insert_simulation(db, snapshot(db, store), draft)
