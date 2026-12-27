from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StrictBool, model_validator

from schemas.simulation import Simulation
from schemas.engine_result import SimulationResult

Mode = Literal["live", "check"]
Status = Literal["queued", "running", "completed", "failed", "cancelled"]
ProgressType = Literal[
    "iteration_started", "iteration_completed", "agent_started", "agent_completed",
    "tool_started", "tool_completed", "strategy_proposed", "validation_failed",
    "simulation_completed", "strategy_ranked", "snapshot_checked",
]


class RecoveryContext(BaseModel):
    run_id: UUID
    simulation: Simulation
    baseline: SimulationResult | None = None
    disrupted: SimulationResult | None = None


class ApplyStrategy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strategy_id: UUID
    confirmed: StrictBool

    @model_validator(mode="after")
    def require_confirmation(self):
        if not self.confirmed:
            raise ValueError("Explicit confirmation is required")
        return self


class Progress(BaseModel):
    """Only public summaries and structured tool outcomes belong in this callback."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    event_type: ProgressType
    message: str = Field(min_length=1, max_length=512)
    agent_name: str | None = Field(default=None, max_length=80)
    payload: dict[str, JsonValue] = Field(default_factory=dict)


class Run(BaseModel):
    run_id: UUID
    simulation_id: UUID
    execution_mode: Mode
    status: Status
    iteration_count: int
    started_at: datetime | None
    completed_at: datetime | None
    error_code: str | None
    error_message: str | None
    last_sequence: int
    events_url: str
