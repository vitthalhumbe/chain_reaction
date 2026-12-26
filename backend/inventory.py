from contextlib import contextmanager
from uuid import UUID

from fastapi import APIRouter, HTTPException

from backend.entities import Store, stored_units
from schemas.entities import FinishedCreate, FinishedInventory, Quantity, RawCreate, RawInventory

router = APIRouter(prefix="/businesses/{business_id}/warehouses/{warehouse_id}",
                   tags=["Inventory"])
KINDS = {
    RawInventory: ("raw_inventory", "material_id", "materials"),
    FinishedInventory: ("finished_inventory", "product_id", "products"),
}


@contextmanager
def warehouse(store, warehouse_id, *, write=False):
    with store.transaction(write=write) as db:
        key = (store.business_id, str(warehouse_id))
        row = db.execute("SELECT storage_limit FROM warehouses WHERE business_id=? AND id=?", key).fetchone()
        if row is None:
            raise HTTPException(404, "Warehouse not found")
        yield db, key
        limit = row["storage_limit"]
        if write and limit is not None and stored_units(db, *key) > limit:
            raise HTTPException(409, "Warehouse capacity exceeded")


def list_stock(store, warehouse_id, model):
    table, column, _ = KINDS[model]
    with warehouse(store, warehouse_id) as (db, key):
        rows = db.execute(f"SELECT * FROM {table} WHERE business_id=? AND warehouse_id=? ORDER BY {column}", key)
        return [model(**dict(row)) for row in rows]


def add_stock(store, warehouse_id, model, data):
    table, column, parent = KINDS[model]
    item = str(getattr(data, column))
    with warehouse(store, warehouse_id, write=True) as (db, key):
        if not db.execute(f"SELECT 1 FROM {parent} WHERE business_id=? AND id=?",
                          (store.business_id, item)).fetchone():
            raise HTTPException(422, f"Invalid {column} for this business")
        row = db.execute(f"""
            INSERT INTO {table} (business_id,warehouse_id,{column},quantity)
            VALUES (?,?,?,?) ON CONFLICT(warehouse_id,{column}) DO NOTHING RETURNING *
        """, (*key, item, data.quantity)).fetchone()
        if row is None:
            raise HTTPException(409, "Inventory entry already exists")
        return model(**dict(row))


def stock_item(store, warehouse_id, model, item_id, *, update=None, delete=False):
    table, column, _ = KINDS[model]
    where = f"WHERE business_id=? AND warehouse_id=? AND {column}=?"
    with warehouse(store, warehouse_id, write=delete or update is not None) as (db, key):
        args = (*key, str(item_id))
        if delete:
            row = db.execute(f"DELETE FROM {table} {where} RETURNING *", args).fetchone()
        elif update is not None:
            row = db.execute(f"UPDATE {table} SET quantity=? {where} RETURNING *",
                             (update.quantity, *args)).fetchone()
        else:
            row = db.execute(f"SELECT * FROM {table} {where}", args).fetchone()
        if row is None:
            raise HTTPException(404, "Inventory entry not found")
        return model(**dict(row))


@router.post("/raw-inventory", status_code=201)
def add_raw(store: Store, warehouse_id: UUID, data: RawCreate) -> RawInventory:
    return add_stock(store, warehouse_id, RawInventory, data)


@router.get("/raw-inventory")
def list_raw(store: Store, warehouse_id: UUID) -> list[RawInventory]:
    return list_stock(store, warehouse_id, RawInventory)


@router.get("/raw-inventory/{material_id}")
def get_raw(store: Store, warehouse_id: UUID, material_id: UUID) -> RawInventory:
    return stock_item(store, warehouse_id, RawInventory, material_id)


@router.patch("/raw-inventory/{material_id}")
def update_raw(store: Store, warehouse_id: UUID, material_id: UUID, data: Quantity) -> RawInventory:
    return stock_item(store, warehouse_id, RawInventory, material_id, update=data)


@router.delete("/raw-inventory/{material_id}", status_code=204)
def delete_raw(store: Store, warehouse_id: UUID, material_id: UUID):
    stock_item(store, warehouse_id, RawInventory, material_id, delete=True)


@router.post("/finished-inventory", status_code=201)
def add_finished(store: Store, warehouse_id: UUID, data: FinishedCreate) -> FinishedInventory:
    return add_stock(store, warehouse_id, FinishedInventory, data)


@router.get("/finished-inventory")
def list_finished(store: Store, warehouse_id: UUID) -> list[FinishedInventory]:
    return list_stock(store, warehouse_id, FinishedInventory)


@router.get("/finished-inventory/{product_id}")
def get_finished(store: Store, warehouse_id: UUID, product_id: UUID) -> FinishedInventory:
    return stock_item(store, warehouse_id, FinishedInventory, product_id)


@router.patch("/finished-inventory/{product_id}")
def update_finished(store: Store, warehouse_id: UUID, product_id: UUID, data: Quantity) -> FinishedInventory:
    return stock_item(store, warehouse_id, FinishedInventory, product_id, update=data)


@router.delete("/finished-inventory/{product_id}", status_code=204)
def delete_finished(store: Store, warehouse_id: UUID, product_id: UUID):
    stock_item(store, warehouse_id, FinishedInventory, product_id, delete=True)
