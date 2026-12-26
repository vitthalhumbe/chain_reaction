"""
Shared action and strategy schemas.
Owned by the simulator role; published for the agent and backend roles to import.
"""
from __future__ import annotations

from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from schemas.business import Name

# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------

_Positive = Annotated[int, Field(strict=True, ge=1, le=2**53 - 1)]
_NonNeg = Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]
_Day = Annotated[int, Field(strict=True, ge=1, le=365)]

Agent = Literal["orchestrator", "procurement", "production", "finance", "logistics"]


class PurchaseMaterial(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    type: Literal["purchase_material"]
    supplier_id: UUID
    material_id: UUID
    quantity_per_day: _Positive
    start_day: _Day
    end_day: _Day


class SetProductionCap(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    type: Literal["set_production_cap"]
    factory_id: UUID
    daily_cap: _NonNeg
    start_day: _Day
    end_day: _Day


class AllocateInventory(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    type: Literal["allocate_inventory"]
    order_id: UUID
    priority: _NonNeg
    start_day: _Day
    end_day: _Day


Action = Annotated[
    Union[PurchaseMaterial, SetProductionCap, AllocateInventory],
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# Strategy
# ---------------------------------------------------------------------------

class Strategy(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: UUID
    name: Name
    actions: list[Action]
    rationale: str
    source_agents: list[Agent]
