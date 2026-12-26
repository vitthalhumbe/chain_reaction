import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from pydantic import ValidationError

from backend.auth import current_account
from backend.database.connection import connect
from schemas.auth import Account
from schemas.entities import (
    Order, OrderCreate, OrderPatch, Connection, ConnectionCreate, ConnectionPatch,
    Factory, FactoryCreate, FactoryPatch,
    Warehouse, WarehouseCreate, WarehousePatch,
    Product, ProductCreate, ProductPatch,
    Material, MaterialCreate, MaterialPatch, Supplier, SupplierCreate, SupplierPatch,
)

router = APIRouter(prefix="/businesses/{business_id}")
TABLES = {
    Material: "materials", Supplier: "suppliers", Product: "products",
    Factory: "factories", Warehouse: "warehouses", Order: "customer_orders", Connection: "connections",
}


NODES = {"supplier": Supplier, "factory": Factory, "warehouse": Warehouse,
         "customer": Order, "order": Order}


def stored_units(db, business_id, warehouse_id):
    key = (business_id, str(warehouse_id))
    rows = db.execute("""
        SELECT quantity FROM raw_inventory WHERE business_id=? AND warehouse_id=?
        UNION ALL
        SELECT quantity FROM finished_inventory WHERE business_id=? AND warehouse_id=?
    """, key + key)
    return sum(row["quantity"] for row in rows)


class BusinessEntities:
    def __init__(self, request: Request, business_id: UUID, owner: Account = Depends(current_account)):
        self.path = request.app.state.database
        self.business_id = str(business_id)
        self.workspace_id = str(owner.workspace_id)

    @contextmanager
    def transaction(self, *, write=False, bump_version=True):
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if not db.execute("SELECT 1 FROM businesses WHERE id=? AND workspace_id=?",
                              (self.business_id, self.workspace_id)).fetchone():
                raise HTTPException(404, "Business not found")
            yield db
            if write and bump_version:
                db.execute("UPDATE businesses SET version=version+1, updated_at=? WHERE id=?",
                           (datetime.now(timezone.utc).isoformat(), self.business_id))

    @staticmethod
    def decode(model, row):
        if row is None:
            raise HTTPException(404, f"{model.__name__} not found")
        fields = dict(row)
        if model is Supplier:
            for key in ("is_active", "is_available"):
                fields[key] = bool(fields[key])
        return model(**fields)

    def rows(self, db, model):
        ordering = "id" if model is Connection else "name, id"
        rows = db.execute(f"SELECT * FROM {TABLES[model]} WHERE business_id=? ORDER BY {ordering}",
                          (self.business_id,))
        return [self.decode(model, row) for row in rows]

    def list_all(self, model):
        with self.transaction() as db:
            return self.rows(db, model)

    def get(self, model, entity_id):
        with self.transaction() as db:
            row = db.execute(f"SELECT * FROM {TABLES[model]} WHERE business_id=? AND id=?",
                             (self.business_id, str(entity_id))).fetchone()
            return self.decode(model, row)

    def save(self, model, data, entity_id=None):
        # SQL identifiers come only from the model registry and declared schema fields.
        table = TABLES[model]
        values = data.model_dump(mode="json", exclude_unset=True)
        with self.transaction(write=True) as db:
            if model in (Order, Connection):
                fields = values
                if entity_id is not None:
                    previous = db.execute(f"SELECT * FROM {table} WHERE business_id=? AND id=?",
                                          (self.business_id, str(entity_id))).fetchone()
                    if previous is None:
                        raise HTTPException(404, f"{model.__name__} not found")
                    fields = dict(previous) | values
                    del fields["id"], fields["business_id"]
                try:
                    record = (OrderCreate if model is Order else ConnectionCreate)(**fields)
                except ValidationError as exc:
                    raise HTTPException(422, exc.errors()[0]["msg"]) from exc
                if model is Connection:
                    for side in ("source", "target"):
                        node = NODES[getattr(record, side + "_type")]
                        if not db.execute(f"SELECT 1 FROM {TABLES[node]} WHERE business_id=? AND id=?",
                                          (self.business_id, fields[side + "_id"])).fetchone():
                            raise HTTPException(422, f"Unknown {side} for this business")
            if values.get("material_id") is not None and not db.execute(
                "SELECT 1 FROM materials WHERE business_id=? AND id=?",
                (self.business_id, values["material_id"]),
            ).fetchone():
                raise HTTPException(422, "Unknown material for this business")
            if values.get("product_id") is not None and not db.execute(
                "SELECT 1 FROM products WHERE business_id=? AND id=?",
                (self.business_id, values["product_id"]),
            ).fetchone():
                raise HTTPException(422, "Unknown product for this business")
            if model is Warehouse and entity_id is not None and values.get("storage_limit") is not None:
                if stored_units(db, self.business_id, entity_id) > values["storage_limit"]:
                    raise HTTPException(409, "Storage limit is below current inventory")
            if entity_id is None:
                values.update(id=str(uuid4()), business_id=self.business_id)
                columns = ", ".join(values)
                placeholders = ", ".join("?" for _ in values)
                row = db.execute(
                    f"INSERT INTO {table} ({columns}) VALUES ({placeholders}) RETURNING *",
                    tuple(values.values()),
                ).fetchone()
            else:
                assignments = ", ".join(f"{key}=?" for key in values)
                row = db.execute(
                    f"UPDATE {table} SET {assignments} WHERE business_id=? AND id=? RETURNING *",
                    (*values.values(), self.business_id, str(entity_id)),
                ).fetchone()
            return self.decode(model, row)

    def delete(self, model, entity_id):
        with self.transaction(write=True) as db:
            key = (self.business_id, str(entity_id))
            if model is Warehouse and stored_units(db, *key):
                raise HTTPException(409, "Empty the warehouse before deleting it")
            if model in NODES.values() and db.execute(
                "SELECT 1 FROM connections WHERE business_id=? AND (source_id=? OR target_id=?)",
                (*key, str(entity_id)),
            ).fetchone():
                raise HTTPException(409, f"{model.__name__} is referenced by a connection")
            try:
                deleted = db.execute(f"DELETE FROM {TABLES[model]} WHERE business_id=? AND id=?", key)
            except sqlite3.IntegrityError as exc:
                if exc.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                    raise
                raise HTTPException(409, f"{model.__name__} is still in use") from exc
            if not deleted.rowcount:
                raise HTTPException(404, f"{model.__name__} not found")


Store = Annotated[BusinessEntities, Depends()]


@router.post("/materials", status_code=201, tags=["Materials"])
def create_material(store: Store, data: MaterialCreate) -> Material:
    return store.save(Material, data)


@router.get("/materials", tags=["Materials"])
def list_materials(store: Store) -> list[Material]:
    return store.list_all(Material)


@router.get("/materials/{material_id}", tags=["Materials"])
def get_material(store: Store, material_id: UUID) -> Material:
    return store.get(Material, material_id)


@router.patch("/materials/{material_id}", tags=["Materials"])
def update_material(store: Store, material_id: UUID, data: MaterialPatch) -> Material:
    return store.save(Material, data, material_id)


@router.delete("/materials/{material_id}", status_code=204, tags=["Materials"])
def delete_material(store: Store, material_id: UUID):
    store.delete(Material, material_id)


@router.post("/suppliers", status_code=201, tags=["Suppliers"])
def create_supplier(store: Store, data: SupplierCreate) -> Supplier:
    return store.save(Supplier, data)


@router.get("/suppliers", tags=["Suppliers"])
def list_suppliers(store: Store) -> list[Supplier]:
    return store.list_all(Supplier)


@router.get("/suppliers/{supplier_id}", tags=["Suppliers"])
def get_supplier(store: Store, supplier_id: UUID) -> Supplier:
    return store.get(Supplier, supplier_id)


@router.patch("/suppliers/{supplier_id}", tags=["Suppliers"])
def update_supplier(store: Store, supplier_id: UUID, data: SupplierPatch) -> Supplier:
    return store.save(Supplier, data, supplier_id)


@router.delete("/suppliers/{supplier_id}", status_code=204, tags=["Suppliers"])
def delete_supplier(store: Store, supplier_id: UUID):
    store.delete(Supplier, supplier_id)


@router.post("/products", status_code=201, tags=["Products"])
def create_product(store: Store, data: ProductCreate) -> Product:
    return store.save(Product, data)


@router.get("/products", tags=["Products"])
def list_products(store: Store) -> list[Product]:
    return store.list_all(Product)


@router.get("/products/{product_id}", tags=["Products"])
def get_product(store: Store, product_id: UUID) -> Product:
    return store.get(Product, product_id)


@router.patch("/products/{product_id}", tags=["Products"])
def update_product(store: Store, product_id: UUID, data: ProductPatch) -> Product:
    return store.save(Product, data, product_id)


@router.delete("/products/{product_id}", status_code=204, tags=["Products"])
def delete_product(store: Store, product_id: UUID):
    store.delete(Product, product_id)


@router.post("/factories", status_code=201, tags=["Factories"])
def create_factory(store: Store, data: FactoryCreate) -> Factory:
    return store.save(Factory, data)


@router.get("/factories", tags=["Factories"])
def list_factories(store: Store) -> list[Factory]:
    return store.list_all(Factory)


@router.get("/factories/{factory_id}", tags=["Factories"])
def get_factory(store: Store, factory_id: UUID) -> Factory:
    return store.get(Factory, factory_id)


@router.patch("/factories/{factory_id}", tags=["Factories"])
def update_factory(store: Store, factory_id: UUID, data: FactoryPatch) -> Factory:
    return store.save(Factory, data, factory_id)


@router.delete("/factories/{factory_id}", status_code=204, tags=["Factories"])
def delete_factory(store: Store, factory_id: UUID):
    store.delete(Factory, factory_id)


@router.post("/warehouses", status_code=201, tags=["Warehouses"])
def create_warehouse(store: Store, data: WarehouseCreate) -> Warehouse:
    return store.save(Warehouse, data)


@router.get("/warehouses", tags=["Warehouses"])
def list_warehouses(store: Store) -> list[Warehouse]:
    return store.list_all(Warehouse)


@router.get("/warehouses/{warehouse_id}", tags=["Warehouses"])
def get_warehouse(store: Store, warehouse_id: UUID) -> Warehouse:
    return store.get(Warehouse, warehouse_id)


@router.patch("/warehouses/{warehouse_id}", tags=["Warehouses"])
def update_warehouse(store: Store, warehouse_id: UUID, data: WarehousePatch) -> Warehouse:
    return store.save(Warehouse, data, warehouse_id)


@router.delete("/warehouses/{warehouse_id}", status_code=204, tags=["Warehouses"])
def delete_warehouse(store: Store, warehouse_id: UUID):
    store.delete(Warehouse, warehouse_id)


@router.post("/orders", status_code=201, tags=["Orders"])
def create_order(store: Store, data: OrderCreate) -> Order:
    return store.save(Order, data)


@router.get("/orders", tags=["Orders"])
def list_orders(store: Store) -> list[Order]:
    return store.list_all(Order)


@router.get("/orders/{order_id}", tags=["Orders"])
def get_order(store: Store, order_id: UUID) -> Order:
    return store.get(Order, order_id)


@router.patch("/orders/{order_id}", tags=["Orders"])
def update_order(store: Store, order_id: UUID, data: OrderPatch) -> Order:
    return store.save(Order, data, order_id)


@router.delete("/orders/{order_id}", status_code=204, tags=["Orders"])
def delete_order(store: Store, order_id: UUID):
    store.delete(Order, order_id)


@router.post("/connections", status_code=201, tags=["Connections"])
def create_connection(store: Store, data: ConnectionCreate) -> Connection:
    return store.save(Connection, data)


@router.get("/connections", tags=["Connections"])
def list_connections(store: Store) -> list[Connection]:
    return store.list_all(Connection)


@router.get("/connections/{connection_id}", tags=["Connections"])
def get_connection(store: Store, connection_id: UUID) -> Connection:
    return store.get(Connection, connection_id)


@router.patch("/connections/{connection_id}", tags=["Connections"])
def update_connection(store: Store, connection_id: UUID, data: ConnectionPatch) -> Connection:
    return store.save(Connection, data, connection_id)


@router.delete("/connections/{connection_id}", status_code=204, tags=["Connections"])
def delete_connection(store: Store, connection_id: UUID):
    store.delete(Connection, connection_id)
