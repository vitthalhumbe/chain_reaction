from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Days = Annotated[int, Field(strict=True, ge=1, le=365)]
Budget = Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]


class BusinessCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: Name
    horizon_days: Days
    emergency_budget_minor: Budget
    currency: Literal["INR"] = "INR"
    objective: dict[str, JsonValue] = Field(default_factory=dict)
    constraints: dict[str, JsonValue] = Field(default_factory=dict)


class BusinessPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: Name | None = None
    horizon_days: Days | None = None
    emergency_budget_minor: Budget | None = None
    objective: dict[str, JsonValue] | None = None
    constraints: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set or any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError("Provide at least one field and omit unchanged fields")
        return self


class Business(BusinessCreate):
    id: UUID
    template_id: str | None
    version: int
    created_at: datetime
    updated_at: datetime
