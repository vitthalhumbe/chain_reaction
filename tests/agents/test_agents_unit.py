"""Unit tests for LLM helper and individual specialist agent nodes."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.agents.finance import make_finance_node
from backend.agents.llm import LLMConfigError, LLMInvocationError, build_llm, invoke_structured
from backend.agents.models import (
    CrisisPlan,
    FinanceAssessment,
    LogisticsProposal,
    ProcurementProposal,
    ProductionProposal,
)
from backend.agents.procurement import make_procurement_node
from backend.simulation import simulate
from schemas.simulation import BusinessSnapshot, ScenarioDisruption

FIXTURE = Path(__file__).parents[2] / "backend" / "datasets" / "furniture_v1.json"
SUP_A = "00000000-0000-4000-8000-000000000003"
SUP_B = "00000000-0000-4000-8000-000000000004"
MAT_WOOD = "00000000-0000-4000-8000-000000000002"


class FakeStructuredLLM:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0

    def with_structured_output(self, schema):
        parent = self

        class _Runnable:
            async def ainvoke(self, messages):
                parent.calls += 1
                item = parent._responses.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item

        return _Runnable()

    async def ainvoke(self, messages):
        self.calls += 1
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item

        class _Msg:
            content = item

        return _Msg()


class RateLimitError(Exception):
    status_code = 429


def test_build_llm_requires_config(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    with pytest.raises(LLMConfigError):
        build_llm({"api_key": "", "model": "some-model", "timeout_seconds": 10})
    with pytest.raises(LLMConfigError):
        build_llm({"api_key": "replace_with_your_key", "model": "some-model", "timeout_seconds": 10})
    with pytest.raises(LLMConfigError):
        build_llm({"api_key": "gsk_test", "model": "", "timeout_seconds": 10})


def test_invoke_structured_retries_429_and_recovers_json():
    async def run():
        llm = FakeStructuredLLM([
            RateLimitError("429 Too Many Requests"),
            "not valid json",  # triggers repair fallback
            json.dumps({
                "disruption_type": "supplier_shutdown",
                "severity": "critical",
                "affected_departments": ["procurement", "production"],
                "required_agents": ["procurement", "production"],
                "strategy_focus": "Activate backup suppliers B and C.",
                "requires_recovery": True,
            }),
        ])
        out = await invoke_structured(
            llm, CrisisPlan, "system", {"test": True}, max_retries=2, timeout_seconds=5
        )
        assert out.severity == "critical"
        assert llm.calls == 3

    asyncio.run(run())


def test_invoke_structured_sanitizes_provider_error():
    class AuthError(Exception):
        status_code = 401

    async def run():
        llm = FakeStructuredLLM([AuthError("secret-token-should-not-leak")])
        with pytest.raises(LLMInvocationError) as exc_info:
            await invoke_structured(llm, CrisisPlan, "system", {"x": 1}, max_retries=0, timeout_seconds=5)
        assert "secret-token" not in str(exc_info.value)

    asyncio.run(run())


def test_finance_deterministic_budget_overrides_llm():
    async def run():
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        # Set infeasible scenario result
        data["business"]["emergency_budget_minor"] = 100
        snap = BusinessSnapshot.model_validate(data)
        from schemas.strategy import PurchaseMaterial, Strategy
        from uuid import uuid4

        strat = Strategy(
            id=uuid4(),
            name="Over budget",
            rationale="test",
            source_agents=["procurement"],
            actions=[PurchaseMaterial(
                type="purchase_material",
                supplier_id=SUP_B,
                material_id=MAT_WOOD,
                quantity_per_day=80,
                start_day=1,
                end_day=5,
            )],
        )
        res = simulate(snap, None, strat)
        assert not res.is_feasible

        events = []

        async def emit(**kw):
            events.append(kw)

        # LLM optimistically claims budget_feasible=True
        fake = FakeStructuredLLM([FinanceAssessment(
            budget_feasible=True,
            financially_viable=True,
            concerns=[],
            recommendations=[],
            reasoning="Looks fine",
        )])
        node = make_finance_node(fake, emit, timeout_seconds=5, max_retries=0)
        out = await node({
            "iteration": 1,
            "business_data": data,
            "disrupted_result": None,
            "business_objective": {"target_fulfillment_pct": 100},
            "current_candidates": [{"strategy": strat.model_dump(mode="json"), "result": res.model_dump(mode="json")}],
            "agent_logs": [],
        })
        assert out["finance_assessment"]["budget_feasible"] is False
        assert any(e["event_type"] == "tool_completed" for e in events)

    asyncio.run(run())


def test_procurement_node_emits_events():
    async def run():
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        disruption = {"type": "supplier_shutdown", "target_id": SUP_A, "start_day": 1, "duration_days": 7, "severity": 1.0}
        events = []

        async def emit(**kw):
            events.append(kw)

        fake = FakeStructuredLLM([ProcurementProposal(
            purchases=[{"supplier_id": SUP_B, "material_id": MAT_WOOD, "quantity_per_day": 80, "start_day": 1, "end_day": 5}],
            reasoning="Use supplier B",
            risks=["Partial shortage remains"],
        )])
        node = make_procurement_node(fake, emit, timeout_seconds=5, max_retries=0)
        out = await node({
            "iteration": 1,
            "selected_agents": ["procurement"],
            "business_data": data,
            "disruption": disruption,
            "dependency_analysis": {"affected_materials": [{"id": MAT_WOOD, "name": "Wood"}], "material_shortages": {MAT_WOOD: 500}},
            "disrupted_result": None,
            "agent_logs": [],
        })
        assert len(out["procurement_proposal"]["purchases"]) == 1
        assert [e["event_type"] for e in events] == ["agent_started", "tool_completed", "agent_completed"]

    asyncio.run(run())
