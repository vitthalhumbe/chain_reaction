"""FastAPI + SSE + SQLite end-to-end integration test with the LangGraph runner."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.agents import graph as agent_graph
from backend.agents import run_recovery
from backend.agents.models import (
    CrisisPlan,
    FinanceAssessment,
    LogisticsProposal,
    ProcurementProposal,
    ProductionProposal,
)
from tests.agents.test_recovery_graph import ScriptedLLM
from tests.test_execution import create, make_furniture
from tests.test_recovery import API, ORIGIN, application, events, start


def test_end_to_end_live_recovery_via_api(tmp_path, monkeypatch):
    app = application(tmp_path, run_recovery)
    with TestClient(app, base_url=ORIGIN) as client:
        base, _, stock, shutdown = make_furniture(client, "agentdemo")
        mat_id = stock.split("/")[-1]
        sup_b = create(
            client, base + "/suppliers", name="B", material_id=mat_id,
            capacity_per_day=80, unit_cost_minor=12000, lead_time_days=2,
            is_available=True, is_active=False,
        )
        sup_c = create(
            client, base + "/suppliers", name="C", material_id=mat_id,
            capacity_per_day=20, unit_cost_minor=15000, lead_time_days=2,
            is_available=True, is_active=False,
        )
        scenario = create(client, base + "/simulations", name="Shutdown", disruption=shutdown)
        path = API + "/simulations/" + scenario["id"]
        assert client.post(path + "/baseline").status_code == 200
        assert client.post(path + "/disruption").status_code == 200

        # Monkeypatch build_llm with exact created UUIDs
        def exact_llm(cfg):
            return ScriptedLLM({
                "CrisisPlan": [CrisisPlan(disruption_type="supplier_shutdown", severity="critical", strategy_focus="Activate B and C.")],
                "ProcurementProposal": [ProcurementProposal(
                    purchases=[
                        {"supplier_id": sup_b["id"], "material_id": mat_id, "quantity_per_day": 80, "start_day": 1, "end_day": 5},
                        {"supplier_id": sup_c["id"], "material_id": mat_id, "quantity_per_day": 20, "start_day": 1, "end_day": 5},
                    ],
                    reasoning="Restore 100% supply using B and C.",
                    risks=[],
                )],
                "ProductionProposal": [ProductionProposal(adjustments=[], reasoning="Run full capacity.", risks=[])],
                "LogisticsProposal": [LogisticsProposal(allocations=[], delayed_orders=[], reasoning="Standard priority.", risks=[])],
                "FinanceAssessment": [FinanceAssessment(budget_feasible=True, financially_viable=True, reasoning="₹63,000 <= ₹65,000.")],
            })

        monkeypatch.setattr(agent_graph, "build_llm", exact_llm)

        run_url = start(client, path)
        stream_events = events(client.get(run_url + "/events"))
        event_types = [e["event_type"] for e in stream_events]
        assert event_types[0] == "run_queued"
        assert "iteration_started" in event_types
        assert "agent_started" in event_types
        assert "agent_completed" in event_types
        assert "strategy_proposed" in event_types
        assert "simulation_completed" in event_types
        assert "strategy_ranked" in event_types
        assert event_types[-1] == "run_completed"

        plans = client.get(run_url + "/strategies").json()
        assert len(plans) == 3
        assert plans[0]["rank"] == 1
        assert plans[0]["result"]["metrics"]["total_fulfilled"] == 700
        assert plans[0]["result"]["metrics"]["emergency_procurement_cost_minor"] == 6_300_000
        assert plans[1]["result"]["metrics"]["total_fulfilled"] == 600
        assert plans[1]["result"]["metrics"]["emergency_procurement_cost_minor"] == 4_800_000

        comparison = client.get(path + "/comparison").json()
        assert comparison["recovery"]["outcome"] == "improved"
        best_id = comparison["recovery"]["best_strategy_id"]
        applied = client.post(path + "/apply-strategy", json={"strategy_id": best_id, "confirmed": True}).json()
        assert applied["selected_strategy_id"] == best_id
