from backend.database.connection import connect
from backend.main import app
from tests.test_execution import API, register

DEMO = API + "/businesses/demo/furniture"


def test_demo_isolated_and_runnable(client):
    assert client.post(DEMO).status_code == 401
    register(client, "demo")
    seen = set()
    for _ in range(2):
        response = client.post(DEMO)
        assert response.status_code == 201, response.text
        draft = response.json()
        twin = draft["business_snapshot"]
        business = twin["business"]
        assert business["template_id"] == "furniture_v1"
        assert business["horizon_days"] == 7 and business["emergency_budget_minor"] == 6500000
        assert draft["status"] == "draft"
        url = API + "/businesses/" + business["id"]
        assert client.get(url + "/twin").json() == twin
        assert len(twin["connections"]) == 5
        ids = {business["id"], draft["id"]}
        for group in ("materials", "suppliers", "products", "orders", "factories", "warehouses", "connections"):
            ids.update(entry["id"] for entry in twin[group])
        assert ids.isdisjoint(seen)
        seen.update(ids)
        assert all(c["source_id"] in ids and c["target_id"] in ids for c in twin["connections"])
        assert draft["disruption"]["target_id"] == next(s["id"] for s in twin["suppliers"] if s["is_active"])
        path = API + "/simulations/" + draft["id"]
        assert client.post(path + "/baseline").json()["metrics"]["total_fulfilled"] == 700
        assert client.post(path + "/disruption").json()["metrics"]["total_fulfilled"] == 200
        assert client.get(path + "/comparison").json()["disrupted"]["metrics"]["final_backlog"] == 500
    assert len({b["name"] for b in client.get(API + "/businesses").json()}) == 2
    assert client.delete(url).status_code == 204
    assert len(client.get(API + "/businesses").json()) == 1
    register(client, "different")
    assert client.get(API + "/businesses").json() == []
    assert client.post(DEMO).status_code == 201


def test_demo_rolls_back_on_draft_failure(client, monkeypatch):
    register(client, "rollback")

    def fail(*args):
        raise RuntimeError("draft failure")

    monkeypatch.setattr("backend.demo.insert_simulation", fail)
    assert client.post(DEMO).status_code == 500
    with connect(app.state.database) as db:
        for table in ("businesses", "materials", "connections", "simulations"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
