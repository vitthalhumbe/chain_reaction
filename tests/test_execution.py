from uuid import uuid4

import pytest

from backend.database.connection import connect
from backend.main import app
from schemas.results import Comparison, SimulationResult

API = "/api/v1"


def create(client, path, **fields):
    response = client.post(path, json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def register(client, name):
    create(client, API + "/auth/register", email=f"{name}@example.com", password="a long test password")


@pytest.fixture
def furniture(client):
    return make_furniture(client, "owner")


def make_furniture(client, name):
    register(client, name)
    biz = create(client, API + "/businesses", name="Synthetic chairs", horizon_days=7,
                 emergency_budget_minor=6500000)
    base = API + "/businesses/" + biz["id"]
    wood = create(client, base + "/materials", name="Wood", unit="kit")["id"]
    supplier = create(client, base + "/suppliers", name="A", material_id=wood, capacity_per_day=100,
                      unit_cost_minor=10000, lead_time_days=1, is_available=True, is_active=True)
    product = create(client, base + "/products", name="Chair", selling_price_minor=50000)["id"]
    create(client, base + f"/products/{product}/materials", material_id=wood, units_required=1)
    create(client, base + "/factories", name="Plant", product_id=product, capacity_per_day=100,
           operating_cost_minor=0)
    warehouse = create(client, base + "/warehouses", name="Depot", storage_limit=1000)["id"]
    stock = base + f"/warehouses/{warehouse}/raw-inventory"
    create(client, stock, material_id=wood, quantity=200)
    create(client, base + "/orders", name="Customer", product_id=product, demand_type="daily",
           quantity=100, priority=1)
    shutdown = dict(type="supplier_shutdown", target_id=supplier["id"], start_day=1, duration_days=7)
    sim = create(client, base + "/simulations", name="Shutdown", disruption=shutdown)
    return base, API + "/simulations/" + sim["id"], stock + "/" + wood, shutdown


def test_real_engine_and_comparison(client, furniture):
    base, path, stock, shutdown = furniture
    original = client.get(path).json()
    assert client.get(path + "/results").json() == {"baseline": None, "disrupted": None}
    assert client.post(path + "/disruption").status_code == 409
    assert client.patch(stock, json={"quantity": 125}).status_code == 200
    baseline = client.post(path + "/baseline")
    assert baseline.status_code == 200
    normal = SimulationResult.model_validate(baseline.json())
    assert normal.metrics.total_fulfilled == 700
    assert normal.metrics.gross_revenue_minor == 35000000
    assert normal.metrics.normal_procurement_cost_minor == 6000000
    assert client.get(path).json()["status"] == "baseline_completed"
    assert client.patch(path, json={"disruption": None}).status_code == 409
    disruption = client.post(path + "/disruption")
    assert disruption.status_code == 200
    disrupted = SimulationResult.model_validate(disruption.json())
    assert disrupted.metrics.total_fulfilled == 200
    assert disrupted.metrics.gross_revenue_minor == 10000000
    assert disrupted.metrics.fulfillment_percentage == 28.57
    assert disrupted.metrics.final_backlog == 500
    assert [sum(d.production.values()) for d in disrupted.daily_results] == [100, 100, 0, 0, 0, 0, 0]
    assert client.post(path + "/baseline").json() == baseline.json()
    assert client.post(path + "/disruption").json() == disruption.json()
    assert client.get(path).json()["status"] == "disrupted_completed"
    assert client.get(path + "/results").json() == {"baseline": baseline.json(), "disrupted": disruption.json()}
    pair = Comparison.model_validate(client.get(path + "/comparison").json())
    assert pair.business_version == original["business_version"]
    assert pair.baseline == normal and pair.disrupted == disrupted and pair.recovery is None
    assert client.get(path + "/comparison?run_id=" + str(uuid4())).status_code == 404
    with connect(app.state.database) as db:
        assert db.execute("SELECT count(*) FROM simulation_results").fetchone()[0] == 2
    changed = create(client, base + "/simulations", name="New stock", disruption=shutdown)
    second = API + "/simulations/" + changed["id"]
    assert client.post(second + "/baseline").status_code == 200
    assert client.post(second + "/disruption").json()["metrics"]["total_fulfilled"] == 125
    assert client.delete(path).status_code == 204
    with connect(app.state.database) as db:
        assert db.execute("SELECT count(*) FROM simulation_results").fetchone()[0] == 2


def test_rejected_scenario_and_no_disruption(client, furniture):
    base, _, _, _ = furniture
    create(client, base + "/products", name="Table", selling_price_minor=100)
    bad = create(client, base + "/simulations", name="Two products")
    path = API + "/simulations/" + bad["id"]
    result = client.post(path + "/baseline")
    assert result.status_code == 422
    assert result.json()["error"]["details"][0]["code"] == "UNSUPPORTED_CONFIGURATION"
    assert client.get(path + "/results").json()["baseline"] is None
    assert client.get(path).json()["status"] == "draft"
    assert client.post(path + "/disruption").status_code == 409


def test_protected_endpoints(client, furniture):
    _, path, _, _ = furniture
    register(client, "other")
    for code in (404, 401):
        for endpoint in ("/baseline", "/disruption"):
            assert client.post(path + endpoint).status_code == code
        for endpoint in ("/results", "/comparison"):
            assert client.get(path + endpoint).status_code == code
        client.cookies.clear()


def test_no_lock_during_compute_and_reject_stale_results(client, furniture, monkeypatch):
    from backend import execution
    _, path, _, _ = furniture
    real = execution.simulate

    def concurrent_edit(*args):
        with connect(app.state.database) as db:
            db.execute("UPDATE simulations SET updated_at='2030-01-01T00:00:00Z'")
        return real(*args)

    monkeypatch.setattr(execution, "simulate", concurrent_edit)
    assert client.post(path + "/baseline").status_code == 409
    assert client.get(path + "/results").json()["baseline"] is None


def test_busy_and_engine_error_release_slot(client, furniture, monkeypatch):
    _, path, _, _ = furniture
    with app.state.simulation_slot:
        assert client.post(path + "/baseline").status_code == 429
    with monkeypatch.context() as patch:
        def fail(*args):
            raise RuntimeError("private engine error")
        patch.setattr("backend.execution.simulate", fail)
        result = client.post(path + "/baseline")
        assert result.status_code == 500 and "private engine error" not in result.text
    assert client.post(path + "/baseline").status_code == 200


def test_execution_documented(client):
    paths = client.get("/openapi.json").json()["paths"]
    for action in ("baseline", "disruption", "results", "comparison"):
        assert API + "/simulations/{simulation_id}/" + action in paths
    events = paths[API + "/recovery-runs/{run_id}/events"]["get"]["responses"]
    assert "text/event-stream" in events["200"]["content"]


def test_two_product_factory_breakdown(client, furniture):
    base, _, stock, _ = furniture
    original = client.get(base + "/twin").json()
    chair = original["products"][0]["id"]
    plant = original["factories"][0]["id"]
    table = create(client, base + "/products", name="Table", selling_price_minor=120000)["id"]
    create(client, base + f"/products/{table}/materials", material_id=stock.split("/")[-1], units_required=2)
    create(client, base + "/factories", name="Tables", product_id=table, capacity_per_day=50,
           operating_cost_minor=100)
    create(client, base + "/orders", name="Table buyer", product_id=table, demand_type="daily",
           quantity=20, priority=2)
    case = create(client, base + "/simulations", name="Chair breakdown", disruption={
        "type": "factory_breakdown", "target_id": plant, "start_day": 3, "duration_days": 4, "severity": .6,
    })
    path = API + "/simulations/" + case["id"]
    assert client.post(path + "/baseline").status_code == 200
    assert client.post(path + "/disruption").status_code == 200
    comparison = Comparison.model_validate(client.get(path + "/comparison").json())
    normal, broken = comparison.baseline, comparison.disrupted
    assert normal.metrics.total_demand == broken.metrics.total_demand == 840
    assert normal.metrics.total_fulfilled == 750
    assert normal.metrics.gross_revenue_minor == 41000000
    assert normal.metrics.operating_cost_minor == 5000
    assert broken.metrics.total_fulfilled == 600
    assert broken.metrics.final_backlog == 240
    assert broken.metrics.gross_revenue_minor == 39800000
    assert broken.metrics.operating_cost_minor == 14000
    assert [d.production[chair] for d in broken.daily_results] == [100, 100, 40, 40, 40, 40, 100]
    assert [d.production[table] for d in broken.daily_results] == [20] * 7
    for result in (normal, broken):
        wood = 200
        for day in result.daily_results:
            wood += sum(day.arrivals.values())
            wood -= day.production.get(chair, 0) + 2 * day.production.get(table, 0)
            assert wood == sum(day.raw_inventory.values()) >= 0


def test_multi_warehouse_combined_events(client, furniture):
    base, _, stock, shutdown = furniture
    depot = create(client, base + "/warehouses", name="East", storage_limit=50)["id"]
    create(client, base + f"/warehouses/{depot}/raw-inventory", material_id=stock.split("/")[-1], quantity=50)
    twin = client.get(base + "/twin").json()
    events = [
        dict(type="factory_breakdown", target_id=twin["factories"][0]["id"], start_day=1, duration_days=7,
             severity=.7),
        dict(type="demand_surge", target_id=twin["orders"][0]["id"], start_day=1, duration_days=1, multiplier=2),
    ]
    case = create(client, base + "/simulations", name="Combined", disruption={**shutdown, "additional": events})
    path = API + "/simulations/" + case["id"]
    bad = {**shutdown, "additional": [{**events[0], "target_id": str(uuid4())}]}
    assert client.patch(path, json={"disruption": bad}).status_code == 422
    assert len(client.get(path).json()["disruption"]["additional"]) == 2
    assert client.post(path + "/baseline").status_code == 200
    assert client.post(path + "/disruption").status_code == 200
    pair = Comparison.model_validate(client.get(path + "/comparison").json())
    assert pair.baseline.metrics.total_fulfilled == 700
    assert pair.disrupted.metrics.total_demand == 800
    assert pair.disrupted.metrics.total_fulfilled == 210
    last = pair.disrupted.daily_results[-1]
    assert len(last.warehouse_inventory) == 2
    assert sum(sum(w.raw_inventory.values()) for w in last.warehouse_inventory.values()) == 40
