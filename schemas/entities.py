from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from schemas.business import Name

NonNegative = Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]


class EntityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EntityPatch(EntityInput):
    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set or any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError("Provide at least one non-null field and omit unchanged fields")
        return self


class MaterialCreate(EntityInput):
    name: Name
    unit: Name


class MaterialPatch(EntityPatch):
    name: Name | None = None
    unit: Name | None = None


class Material(MaterialCreate):
    id: UUID
    business_id: UUID


class SupplierCreate(EntityInput):
    name: Name
    material_id: UUID
    capacity_per_day: NonNegative
    unit_cost_minor: NonNegative
    lead_time_days: NonNegative
    is_available: StrictBool
    is_active: StrictBool


class SupplierPatch(EntityPatch):
    name: Name | None = None
    material_id: UUID | None = None
    capacity_per_day: NonNegative | None = None
    unit_cost_minor: NonNegative | None = None
    lead_time_days: NonNegative | None = None
    is_available: StrictBool | None = None
    is_active: StrictBool | None = None


class Supplier(SupplierCreate):
    id: UUID
    business_id: UUID


class ProductCreate(EntityInput):
    name: Name
    selling_price_minor: NonNegative


class ProductPatch(EntityPatch):
    name: Name | None = None
    selling_price_minor: NonNegative | None = None


class Product(ProductCreate):
    id: UUID
    business_id: UUID


class BOMUpdate(EntityInput):
    units_required: Annotated[int, Field(strict=True, gt=0, le=2**53 - 1)]


class BOMCreate(BOMUpdate):
    material_id: UUID


class BOMItem(BOMCreate):
    product_id: UUID
    business_id: UUID


class FactoryCreate(EntityInput):
    name: Name
    product_id: UUID
    capacity_per_day: NonNegative
    operating_cost_minor: NonNegative


class FactoryPatch(EntityPatch):
    name: Name | None = None
    product_id: UUID | None = None
    capacity_per_day: NonNegative | None = None
    operating_cost_minor: NonNegative | None = None


class Factory(FactoryCreate):
    id: UUID
    business_id: UUID


class WarehouseCreate(EntityInput):
    name: Name
    storage_limit: NonNegative | None = None


class WarehousePatch(EntityInput):
    name: Name | None = None
    storage_limit: NonNegative | None = None

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set or ("name" in self.model_fields_set and self.name is None):
            raise ValueError("Only storage_limit may be cleared")
        return self


class Warehouse(WarehouseCreate):
    id: UUID
    business_id: UUID


class Quantity(EntityInput):
    quantity: NonNegative


class RawCreate(Quantity):
    material_id: UUID


class FinishedCreate(Quantity):
    product_id: UUID


class RawInventory(RawCreate):
    business_id: UUID
    warehouse_id: UUID


class FinishedInventory(FinishedCreate):
    business_id: UUID
    warehouse_id: UUID


Positive = Annotated[int, Field(strict=True, ge=1, le=2**53 - 1)]
Demand = Literal["daily", "once"]


class OrderCreate(EntityInput):
    name: Name
    product_id: UUID
    quantity: Positive
    demand_type: Demand
    due_day: Positive | None = None
    priority: NonNegative

    @model_validator(mode="after")
    def validate_due_day(self):
        if self.demand_type == "once" and self.due_day is None:
            raise ValueError("One-time orders require a due day")
        return self


class Order(OrderCreate):
    id: UUID
    business_id: UUID


class PartialInput(EntityInput):
    @model_validator(mode="after")
    def reject_empty(self):
        if not self.model_fields_set:
            raise ValueError("Provide a field to update")
        return self


class OrderPatch(PartialInput):
    name: Name | None = None
    product_id: UUID | None = None
    quantity: Positive | None = None
    demand_type: Demand | None = None
    due_day: Positive | None = None
    priority: NonNegative | None = None


Node = Literal["supplier", "factory", "warehouse", "customer", "order"]


class ConnectionOptions(EntityInput):
    material_id: UUID | None = None
    product_id: UUID | None = None
    capacity: NonNegative | None = None
    lead_time_days: NonNegative | None = None
    cost_minor: NonNegative | None = None


class ConnectionCreate(ConnectionOptions):
    source_type: Node
    target_type: Node
    source_id: UUID
    target_id: UUID

    @model_validator(mode="after")
    def validate_edge(self):
        if self.source_id == self.target_id:
            raise ValueError("Endpoints must differ")
        if (self.material_id is None) == (self.product_id is None):
            raise ValueError("Choose exactly one material or product")
        return self


class Connection(ConnectionCreate):
    id: UUID
    business_id: UUID


class ConnectionPatch(ConnectionOptions, PartialInput):
    source_type: Node | None = None
    target_type: Node | None = None
    source_id: UUID | None = None
    target_id: UUID | None = None
