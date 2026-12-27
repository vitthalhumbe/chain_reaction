"""Public result contracts, including compatible imports for existing callers."""
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from schemas.engine_result import DailyResult, Issue, Metrics, SimulationResult
from schemas.strategy import Candidate, RecoveryResult

__all__ = ["DailyResult", "Issue", "Metrics", "SimulationResult", "Candidate", "RecoveryResult", "SimulationResultsPair", "Comparison"]


class SimulationResultsPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baseline: SimulationResult | None = None
    disrupted: SimulationResult | None = None


class Comparison(SimulationResultsPair):
    simulation_id: UUID
    business_version: int
    recovery: RecoveryResult | None = None
    selected_strategy_id: UUID | None = None
