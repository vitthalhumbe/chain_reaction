from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from schemas.business import Business, Name
from schemas.entities import (
    BOMItem, Connection, EntityInput, Factory, FinishedInventory, Material,
    Order, PartialInput, Positive, Product, RawInventory, Supplier, Warehouse,
)


class BusinessSnapshot(EntityInput):
    business: Business
    materials: list[Material]
    suppliers: list[Supplier]
    products: list[Product]
    product_materials: list[BOMItem]
    factories: list[Factory]
    warehouses: list[Warehouse]
    raw_inventory: list[RawInventory]
    finished_inventory: list[FinishedInventory]
    orders: list[Order]
    connections: list[Connection]


class Disruption(EntityInput):
    type: Literal["supplier_shutdown", "factory_breakdown", "demand_surge"]
    target_id: UUID
    start_day: Positive
    duration_days: Positive
    severity: float | None = Field(default=None, strict=True, gt=0, le=1)
    multiplier: float | None = Field(default=None, strict=True, gt=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_effect(self):
        if self.type == "demand_surge":
            if self.multiplier is None or self.severity is not None:
                raise ValueError("Demand surge requires a multiplier only")
        elif self.multiplier is not None:
            raise ValueError("Use severity for shutdowns and breakdowns")
        else:
            self.severity = self.severity if self.severity is not None else 1.0
        return self


class ScenarioDisruption(Disruption):
    additional: list[Disruption] = Field(default_factory=list)


class SimulationCreate(EntityInput):
    name: Name
    disruption: ScenarioDisruption | None = None


class SimulationPatch(PartialInput):
    name: Name | None = None
    disruption: ScenarioDisruption | None = None

    @model_validator(mode="after")
    def check_name(self):
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Name cannot be null")
        return self


class SimulationSummary(SimulationCreate):
    id: UUID
    business_id: UUID
    business_version: int
    status: str
    selected_strategy_id: UUID | None
    created_at: datetime
    updated_at: datetime


class Simulation(SimulationSummary):
    business_snapshot: BusinessSnapshot
