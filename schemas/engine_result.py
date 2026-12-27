"""Engine output types shared by strategies and comparisons."""
from pydantic import BaseModel, ConfigDict, Field

_Money = int   # integer paise


class Issue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    field: str
    message: str
    day: int | None = None
    action_index: int | None = None


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total_demand: int
    total_fulfilled: int
    fulfillment_percentage: float
    final_backlog: int
    gross_revenue_minor: _Money
    normal_procurement_cost_minor: _Money
    emergency_procurement_cost_minor: _Money
    operating_cost_minor: _Money
    total_cost_minor: _Money
    remaining_budget_minor: _Money


class WarehouseStock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    raw_inventory: dict[str, int]
    finished_inventory: dict[str, int]


class DailyResult(BaseModel):
    warehouse_inventory: dict[str, WarehouseStock] = Field(default_factory=dict)
    model_config = ConfigDict(extra="forbid")
    day: int
    # keys are UUID strings
    arrivals: dict[str, int] = Field(default_factory=dict)
    raw_inventory: dict[str, int] = Field(default_factory=dict)
    finished_inventory: dict[str, int] = Field(default_factory=dict)
    production: dict[str, int] = Field(default_factory=dict)
    demand: dict[str, int] = Field(default_factory=dict)
    fulfillment: dict[str, int] = Field(default_factory=dict)
    backlog: dict[str, int] = Field(default_factory=dict)
    gross_revenue_minor: _Money = 0
    normal_procurement_cost_minor: _Money = 0
    emergency_procurement_cost_minor: _Money = 0
    operating_cost_minor: _Money = 0
    emergency_committed_minor: _Money = 0   # cumulative


class SimulationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_feasible: bool
    metrics: Metrics | None = None
    daily_results: list[DailyResult] = Field(default_factory=list)
    validation_errors: list[Issue] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
