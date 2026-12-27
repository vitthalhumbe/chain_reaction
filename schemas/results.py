"""Public result contracts, including compatible imports for existing callers."""
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from schemas.engine_result import DailyResult, Issue, Metrics, SimulationResult
from schemas.strategy import Candidate, RecoveryResult

__all__ = ["DailyResult", "Issue", "Metrics", "SimulationResult", "Candidate", "RecoveryResult", "Comparison"]


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    simulation_id: UUID
    business_version: int
    baseline: SimulationResult | None = None
    disrupted: SimulationResult | None = None
    recovery: RecoveryResult | None = None
    selected_strategy_id: UUID | None = None
