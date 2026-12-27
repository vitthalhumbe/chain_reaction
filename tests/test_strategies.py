from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.auth import COOKIE
from backend.database.connection import connect
from backend.main import create_app
from schemas.strategy import Candidate, RecoveryResult, Strategy
from tests.test_execution import create, make_furniture, register
from tests.test_recovery import API, ORIGIN, application, events, start, wait_for


def ready(client):
    base, _, stock, shutdown = make_furniture(client, "demo")
    for name, limit, price in [("B", 80, 12000), ("C", 20, 15000)]:
        create(client, base + "/suppliers", name=name, material_id=stock.split("/")[-1],
               capacity_per_day=limit, unit_cost_minor=price, lead_time_days=2,
               is_available=True, is_active=False)
    scenario = create(client, base + "/simulations", name="Alternatives", disruption=shutdown)
    path = API + "/simulations/" + scenario["id"]
    assert client.post(path + "/recovery-runs").status_code == 409
    assert client.post(path + "/baseline").status_code == 200
    assert client.post(path + "/recovery-runs").status_code == 409
    assert client.post(path + "/disruption").status_code == 200
    return path


async def proposals(context, emit):
    assert context.baseline.metrics.total_fulfilled == 700
    assert context.disrupted.metrics.total_fulfilled == 200
    await emit(event_type="iteration_started", message="Testing alternatives")
    suppliers = {s.name: s for s in context.simulation.business_snapshot.suppliers}

    def buy(name, qty):
        s = suppliers[name]
        return dict(type="purchase_material", supplier_id=s.id, material_id=s.material_id,
                    quantity_per_day=qty, start_day=1, end_day=5)

    def candidate(name, actions):
        plan = Strategy(id=uuid4(), name=name, rationale="Test", source_agents=["procurement"], actions=actions)
        # Deliberately wrong claims. Only the backend simulator can supply results.
        return Candidate(strategy=plan, rank=1, result=context.baseline)

    return RecoveryResult(run_id=context.run_id, simulation_id=context.simulation.id,
                          iteration_count=1, outcome="no_improvement", candidates=[
                              candidate("Too much", [buy("B", 81)]),
                              candidate("B", [buy("B", 80)]),
                              candidate("Both", [buy("B", 80), buy("C", 20)]),
                          ])


def test_publish_select_restart_and_delete(tmp_path):
    app = application(tmp_path, proposals)
    with TestClient(app, base_url=ORIGIN) as client:
        path = ready(client)
        pair = client.get(path + "/results").json()
        url = start(client, path)
        assert events(client.get(url + "/events"))[-1]["event_type"] == "run_completed"
        plans = client.get(url + "/strategies").json()
        assert [c["rank"] for c in plans] == [1, 2, None]
        assert [c["result"]["metrics"]["total_fulfilled"] for c in plans[:2]] == [700, 600]
        assert [c["result"]["metrics"]["emergency_procurement_cost_minor"] for c in plans[:2]] == [6300000, 4800000]
        assert plans[2]["result"]["validation_errors"][0]["code"] == "CAPACITY_EXCEEDED"
        best, other, invalid = [c["strategy"]["id"] for c in plans]
        detail = API + "/strategies/" + best
        assert client.get(detail).json() == plans[0]
        comparison = path + "/comparison"
        report = client.get(comparison).json()["recovery"]
        assert report["outcome"] == "improved" and report["best_strategy_id"] == best
        assert report["iteration_count"] == 1 and report["candidates"] == plans
        apply = path + "/apply-strategy"
        for confirm in (False, 1, "true", None):
            assert client.post(apply, json={"strategy_id": best, "confirmed": confirm}).status_code == 422
        assert client.post(apply, json={"strategy_id": invalid, "confirmed": True}).status_code == 422
        data = {"strategy_id": other, "confirmed": True}
        base = API + "/businesses/" + client.get(path).json()["business_id"]
        different = API + "/simulations/" + create(client, base + "/simulations", name="Other")["id"]
        assert client.post(different + "/apply-strategy", json=data).status_code == 422
        assert client.get(different + "/comparison?run_id=" + report["run_id"]).status_code == 404
        selected = client.post(apply, json=data).json()
        assert selected["selected_strategy_id"] == other
        assert client.post(apply, json=data).json() == selected
        assert client.get(path + "/results").json() == pair
        second = start(client, path)
        wait_for(client, second, "completed")
        check = start(client, path, "?mode=check")
        wait_for(client, check, "completed")
        assert client.get(check + "/strategies").json() == []
        assert client.get(comparison).json()["recovery"]["run_id"] == second.split("/")[-1]
        assert client.get(comparison + "?run_id=" + report["run_id"]).json()["recovery"] == report
        cookie = client.cookies[COOKIE]
        client.cookies.clear()
        register(client, "foreign")
        assert client.get(detail).status_code == client.get(url + "/strategies").status_code == 404
        assert client.post(apply, json=data).status_code == 404
        client.cookies.clear()
        assert client.get(detail).status_code == client.get(url + "/strategies").status_code == 401
        assert client.post(apply, json=data).status_code == 401

    with TestClient(create_app(app.state.settings), base_url=ORIGIN) as client:
        client.cookies.set(COOKIE, cookie)
        assert client.get(comparison).json()["selected_strategy_id"] == other
        assert client.get(detail).json() == plans[0]
        assert client.delete(path).status_code == 204
        with connect(app.state.database) as db:
            for table in ("strategies", "simulation_results", "recovery_summaries", "recovery_runs"):
                assert not db.execute(f"SELECT 1 FROM {table}").fetchone()
            assert not db.execute("PRAGMA foreign_key_check").fetchall()


@pytest.mark.parametrize("case", ["no_improvement", "infeasible", "partial", "wrong_run", "missing"])
def test_recovery_outcomes(tmp_path, case):
    async def runner(context, emit):
        result = await proposals(context, emit)
        if case == "missing":
            return None
        if case == "wrong_run":
            result.run_id = uuid4()
        elif case == "infeasible":
            result.candidates = result.candidates[:1]
        else:
            result.candidates = result.candidates[1:2]
            if case == "no_improvement":
                result.candidates[0].strategy.actions = []
        return result

    with TestClient(application(tmp_path, runner), base_url=ORIGIN) as client:
        path = ready(client)
        url = start(client, path)
        failed = case in ("wrong_run", "missing")
        wait_for(client, url, "failed" if failed else "completed")
        recovery = client.get(path + "/comparison").json()["recovery"]
        if failed:
            assert recovery is None and client.get(url + "/strategies").json() == []
        elif case == "partial":
            assert recovery["outcome"] == "improved" and recovery["unmet_objectives"]
        else:
            assert recovery["outcome"] == case and recovery["best_strategy_id"] is None


def test_strategy_collision_rolls_back_and_worker_continues(tmp_path):
    fixed = uuid4()

    async def runner(context, emit):
        result = await proposals(context, emit)
        result.candidates[1].strategy.id = fixed
        return result

    with TestClient(application(tmp_path, runner), base_url=ORIGIN) as client:
        path = ready(client)
        first = start(client, path)
        wait_for(client, first, "completed")
        second = start(client, path)
        wait_for(client, second, "failed")
        assert client.get(second + "/strategies").json() == []
        assert client.get(path + "/comparison").json()["recovery"]["run_id"] == first.split("/")[-1]
        with connect(client.app.state.database) as db:
            assert db.execute("SELECT count(*) FROM strategies").fetchone()[0] == 3
            assert db.execute("SELECT count(*) FROM simulation_results").fetchone()[0] == 5
        wait_for(client, start(client, path, "?mode=check"), "completed")


def test_cancel_during_publication(tmp_path, monkeypatch):
    from threading import Event
    from backend.database import runs

    entered, release = Event(), Event()
    real_finish = runs.finish

    def delayed_finish(path, run_id, status, code=None, report=None):
        if report is not None:
            entered.set()
            assert release.wait(5)
        real_finish(path, run_id, status, code, report)

    monkeypatch.setattr(runs, "finish", delayed_finish)
    with TestClient(application(tmp_path, proposals), base_url=ORIGIN) as client:
        path = ready(client)
        url = start(client, path)
        try:
            assert entered.wait(4)
            assert client.post(url + "/cancel").json()["status"] == "cancelled"
        finally:
            release.set()
        wait_for(client, start(client, path, "?mode=check"), "completed")
        assert client.get(url + "/strategies").json() == []
        assert client.get(path + "/comparison").json()["recovery"] is None
        assert events(client.get(url + "/events"))[-1]["event_type"] == "run_cancelled"


def test_v2_upgrade_preserves_scenarios(tmp_path):
    from pathlib import Path
    from backend.database.connection import initialize

    path = tmp_path / "v2.db"
    with connect(path) as db:
        for script in ("schema.sql", "auth_v2.sql"):
            db.executescript((Path("backend/database") / script).read_text())
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        db.execute("INSERT INTO users(id,email,password_hash) VALUES ('old','old@example.com','hash')")
        db.execute("INSERT INTO workspaces(id,user_id) VALUES ('w','old')")
        db.execute("""INSERT INTO businesses(id,workspace_id,name,horizon_days,emergency_budget_minor)
                      VALUES('b','w','Example',7,100)""")
        db.execute("""INSERT INTO simulations(id,business_id,name,business_version,business_snapshot_json,status)
                      VALUES('s','b','Saved',1,'{}','draft')""")
    initialize(path)
    initialize(path)
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert db.execute("SELECT name FROM simulations WHERE id='s'").fetchone()[0] == 'Saved'
        assert not db.execute("SELECT * FROM recovery_summaries").fetchall()
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
