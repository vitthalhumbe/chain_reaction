import json
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.auth import current_account
from backend.database.activity import has_active_simulation
from backend.database.connection import connect
from schemas.auth import Account
from schemas.business import Business, BusinessCreate, BusinessPatch

router = APIRouter(prefix="/businesses", tags=["Businesses"])
Owner = Annotated[Account, Depends(current_account)]


def business_from_row(row):
    if row is None:
        raise HTTPException(404, "Business not found")
    fields = dict(row)
    fields.pop("workspace_id")
    for key in ("objective", "constraints"):
        fields[key] = json.loads(fields.pop(key + "_json"))
    return Business(**fields)


@router.post("", status_code=201)
def create_business(request: Request, owner: Owner, data: BusinessCreate) -> Business:
    with connect(request.app.state.database) as db:
        return insert_business(db, owner.workspace_id, data)


def insert_business(db, workspace_id, data: BusinessCreate, *, template_id=None) -> Business:
    now = datetime.now(timezone.utc).isoformat()
    row = db.execute("""
        INSERT INTO businesses (id, workspace_id, template_id, name, horizon_days, emergency_budget_minor,
                                currency, objective_json, constraints_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING *
    """, (str(uuid4()), str(workspace_id), template_id, data.name, data.horizon_days,
          data.emergency_budget_minor, data.currency, json.dumps(data.objective),
          json.dumps(data.constraints), now, now)).fetchone()
    return business_from_row(row)


@router.get("")
def list_businesses(request: Request, owner: Owner) -> list[Business]:
    with connect(request.app.state.database) as db:
        rows = db.execute("""
            SELECT * FROM businesses WHERE workspace_id=? ORDER BY created_at DESC, id
        """, (str(owner.workspace_id),))
        return [business_from_row(row) for row in rows]


@router.get("/{business_id}")
def get_business(request: Request, owner: Owner, business_id: UUID) -> Business:
    with connect(request.app.state.database) as db:
        return business_from_row(db.execute(
            "SELECT * FROM businesses WHERE workspace_id=? AND id=?",
            (str(owner.workspace_id), str(business_id)),
        ).fetchone())


@router.patch("/{business_id}")
def update_business(request: Request, owner: Owner, business_id: UUID, data: BusinessPatch) -> Business:
    with connect(request.app.state.database) as db:
        row = db.execute("""
            UPDATE businesses SET name=coalesce(?,name), horizon_days=coalesce(?,horizon_days),
                emergency_budget_minor=coalesce(?,emergency_budget_minor),
                objective_json=coalesce(?,objective_json), constraints_json=coalesce(?,constraints_json),
                version=version+1, updated_at=?
            WHERE workspace_id=? AND id=? RETURNING *
        """, (data.name, data.horizon_days, data.emergency_budget_minor,
              json.dumps(data.objective) if data.objective is not None else None,
              json.dumps(data.constraints) if data.constraints is not None else None,
              datetime.now(timezone.utc).isoformat(), str(owner.workspace_id), str(business_id))).fetchone()
        return business_from_row(row)


@router.delete("/{business_id}", status_code=204)
def delete_business(request: Request, owner: Owner, business_id: UUID):
    with connect(request.app.state.database) as db:
        db.execute("BEGIN IMMEDIATE")
        if has_active_simulation(db, owner.workspace_id, business_id):
            raise HTTPException(409, "Business has an active simulation")
        deleted = db.execute("DELETE FROM businesses WHERE workspace_id=? AND id=?",
                             (str(owner.workspace_id), str(business_id)))
        if not deleted.rowcount:
            raise HTTPException(404, "Business not found")
