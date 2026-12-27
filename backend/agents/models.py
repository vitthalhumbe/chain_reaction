"""Pydantic schemas for structured outputs of all five ChainReaction AI agents.

Note: IDs are kept as plain strings so LLM structured outputs remain simple and
compatible across Groq models. Exact UUID validation against the frozen business
snapshot happens deterministically in Python (backend/agents/validation.py).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AgentName = Literal["orchestrator", "procurement", "production", "finance", "logistics"]


class CrisisPlan(BaseModel):
    model_config = ConfigDict(extra="ignore")

    disruption_type: str = Field(description="Classified disruption type.")
    severity: Literal["low", "medium", "high", "critical"] = "high"
    affected_departments: list[AgentName] = Field(
        default_factory=lambda: ["procurement", "production", "logistics", "finance"]
    )
    required_agents: list[Literal["procurement", "production", "logistics", "finance"]] = Field(
        default_factory=lambda: ["procurement", "production", "logistics", "finance"]
    )
    strategy_focus: str = Field(description="Concise 1-2 sentence recovery plan.")
    requires_recovery: bool = True


class PurchaseOrderProposal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    supplier_id: str = Field(description="Exact supplier UUID from the provided supplier list.")
    material_id: str = Field(description="Exact material UUID supplied by that supplier.")
    quantity_per_day: int = Field(gt=0, description="Daily order quantity within effective capacity.")
    start_day: int = Field(ge=1, description="First day to place the order (1-indexed).")
    end_day: int = Field(ge=1, description="Last day to place the order; must satisfy end_day + lead_time_days <= horizon.")


class ProcurementProposal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    purchases: list[PurchaseOrderProposal] = Field(default_factory=list)
    reasoning: str = Field(description="Concise summary of sourcing choice.")
    risks: list[str] = Field(default_factory=list)


class DailyProductionProposal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    factory_id: str = Field(description="Exact factory UUID from the input.")
    daily_cap: int = Field(ge=0, description="Daily production cap (units/day).")
    start_day: int = Field(ge=1)
    end_day: int = Field(ge=1)


class ProductionProposal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    adjustments: list[DailyProductionProposal] = Field(
        default_factory=list,
        description="Optional production caps; leave empty to run factories at full feasible capacity.",
    )
    priority_products: list[str] = Field(default_factory=list)
    reasoning: str = Field(description="Concise summary of manufacturing bottleneck and plan.")
    risks: list[str] = Field(default_factory=list)


class OrderAllocationProposal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    order_id: str = Field(description="Exact order UUID from the input.")
    priority: int = Field(ge=0, description="Priority integer (0 is highest priority).")
    start_day: int = Field(ge=1)
    end_day: int = Field(ge=1)


class LogisticsProposal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    allocations: list[OrderAllocationProposal] = Field(
        default_factory=list,
        description="Optional order priority overrides; lower priority number is fulfilled first.",
    )
    delayed_orders: list[str] = Field(default_factory=list)
    reasoning: str = Field(description="Concise summary of order fulfillment and delay plan.")
    risks: list[str] = Field(default_factory=list)


class FinanceAssessment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    budget_feasible: bool = Field(description="Must match the deterministic budget validation tool output.")
    financially_viable: bool = Field(description="Whether emergency spend is justified by computed revenue/fulfillment.")
    concerns: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    reasoning: str = Field(description="Concise financial assessment referencing only simulator metrics.")
