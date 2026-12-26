from contextlib import contextmanager
from uuid import UUID

from fastapi import APIRouter, HTTPException

from backend.entities import Store
from schemas.entities import BOMCreate, BOMItem, BOMUpdate

router = APIRouter(
    prefix="/businesses/{business_id}/products/{product_id}/materials",
    tags=["Bill of materials"],
)


@contextmanager
def product_transaction(store, product_id, *, write=False):
    with store.transaction(write=write) as db:
        key = (store.business_id, str(product_id))
        if not db.execute("SELECT 1 FROM products WHERE business_id=? AND id=?", key).fetchone():
            raise HTTPException(404, "Product not found")
        yield db, key


def require_item(row):
    if row is None:
        raise HTTPException(404, "Material not found in this product's bill of materials")
    return BOMItem(**dict(row))


@router.post("", status_code=201)
def add_material(store: Store, product_id: UUID, data: BOMCreate) -> BOMItem:
    with product_transaction(store, product_id, write=True) as (db, key):
        material = str(data.material_id)
        if not db.execute("SELECT 1 FROM materials WHERE business_id=? AND id=?",
                          (store.business_id, material)).fetchone():
            raise HTTPException(422, "Unknown material for this business")
        row = db.execute("""
            INSERT INTO product_materials (business_id, product_id, material_id, units_required)
            VALUES (?, ?, ?, ?) ON CONFLICT(product_id, material_id) DO NOTHING RETURNING *
        """, (*key, material, data.units_required)).fetchone()
        if row is None:
            raise HTTPException(409, "Material already added to this product")
        return BOMItem(**dict(row))


@router.get("")
def list_bom(store: Store, product_id: UUID) -> list[BOMItem]:
    with product_transaction(store, product_id) as (db, key):
        rows = db.execute("""
            SELECT * FROM product_materials WHERE business_id=? AND product_id=? ORDER BY material_id
        """, key)
        return [BOMItem(**dict(row)) for row in rows]


@router.get("/{material_id}")
def get_bom_item(store: Store, product_id: UUID, material_id: UUID) -> BOMItem:
    with product_transaction(store, product_id) as (db, key):
        return require_item(db.execute("""
            SELECT * FROM product_materials WHERE business_id=? AND product_id=? AND material_id=?
        """, (*key, str(material_id))).fetchone())


@router.patch("/{material_id}")
def update_bom_item(store: Store, product_id: UUID, material_id: UUID, data: BOMUpdate) -> BOMItem:
    with product_transaction(store, product_id, write=True) as (db, key):
        return require_item(db.execute("""
            UPDATE product_materials SET units_required=?
            WHERE business_id=? AND product_id=? AND material_id=? RETURNING *
        """, (data.units_required, *key, str(material_id))).fetchone())


@router.delete("/{material_id}", status_code=204)
def remove_material(store: Store, product_id: UUID, material_id: UUID):
    with product_transaction(store, product_id, write=True) as (db, key):
        require_item(db.execute("""
            DELETE FROM product_materials WHERE business_id=? AND product_id=? AND material_id=?
            RETURNING *
        """, (*key, str(material_id))).fetchone())
