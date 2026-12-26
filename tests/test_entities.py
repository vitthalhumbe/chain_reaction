import pytest

from backend.database.connection import connect
from backend.main import app

BASE = "/api/v1/businesses"
BUSINESS = {"name": "Furniture", "horizon_days": 7, "emergency_budget_minor": 6500000}
WOOD = {"name": "Wood", "unit": "kit"}


def register(client, email):
    assert client.post("/api/v1/auth/register", json={
        "email": email, "password": "a long test password",
    }).status_code == 201


def create(client, url, data):
    response = client.post(url, json=data)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def business(client):
    register(client, "owner@example.com")
    return BASE + "/" + create(client, BASE, BUSINESS)["id"]


def supplier(material):
    return {"name": "Supplier A", "material_id": material["id"], "capacity_per_day": 100,
            "unit_cost_minor": 10000, "lead_time_days": 1, "is_available": True, "is_active": True}


def test_lifecycle(client, business):
    materials, suppliers = business + "/materials", business + "/suppliers"
    wood = create(client, materials, WOOD)
    material = materials + "/" + wood["id"]
    assert client.get(material).json() == wood
    assert client.get(materials).json() == [wood]
    assert client.patch(material, json={"unit": "box"}).json()["unit"] == "box"
    source = create(client, suppliers, supplier(wood))
    path = suppliers + "/" + source["id"]
    assert client.get(suppliers).json() == [source]
    assert client.delete(material).status_code == 409
    assert client.get(business).json()["version"] == 4
    changed = client.patch(path, json={"is_active": False, "capacity_per_day": 0}).json()
    assert changed == dict(source, is_active=False, capacity_per_day=0)
    assert client.get(path).json() == changed
    assert client.delete(path).status_code == 204
    assert client.delete(material).status_code == 204
    assert client.get(path).status_code == client.get(material).status_code == 404
    assert client.get(business).json()["version"] == 7


def test_business_boundaries(client, business):
    wood = create(client, business + "/materials", WOOD)
    other = BASE + "/" + create(client, BASE, BUSINESS)["id"]
    other_wood = create(client, other + "/materials", WOOD)
    sources = business + "/suppliers"
    source = create(client, sources, supplier(wood))
    assert client.post(sources, json=supplier(other_wood)).status_code == 422
    assert client.patch(sources + "/" + source["id"], json={"material_id": other_wood["id"]}).status_code == 422
    assert client.get(other + "/materials/" + wood["id"]).status_code == 404
    assert client.delete(other + "/suppliers/" + source["id"]).status_code == 404
    assert client.get(business).json()["version"] == 3
    register(client, "other@example.com")
    for suffix, item in [("/materials", wood), ("/suppliers", source)]:
        url = business + suffix
        assert client.get(url).status_code == 404
        path = url + "/" + item["id"]
        assert client.get(path).status_code == 404
        assert client.patch(path, json={"name": "changed"}).status_code == 404
        assert client.delete(path).status_code == 404
    assert client.post(sources, json=supplier(wood)).status_code == 404
    client.post("/api/v1/auth/logout")
    assert client.get(sources).status_code == 401


def test_validation(client, business):
    materials = business + "/materials"
    assert client.post(materials, json=dict(WOOD, unit=" ")).status_code == 422
    wood = create(client, materials, WOOD)
    url = business + "/suppliers"
    entry = supplier(wood)
    for invalid in [{"lead_time_days": -1}, {"unit_cost_minor": 0.5}, {"is_active": 1},
                    {"capacity_per_day": True}, {"business_id": "other"}]:
        assert client.post(url, json=entry | invalid).status_code == 422
    path = url + "/" + create(client, url, entry)["id"]
    for invalid in [{}, {"name": None}, {"material_id": "bad"}]:
        assert client.patch(path, json=invalid).status_code == 422
    assert client.get(business).json()["version"] == 3


CHAIR = {"name": "Chair", "selling_price_minor": 50000}


def test_products_and_bom(client, business):
    products = business + "/products"
    chair = create(client, products, CHAIR)
    product = products + "/" + chair["id"]
    assert client.get(products).json() == [chair]
    assert client.get(product).json() == chair
    assert client.patch(product, json={"selling_price_minor": 0}).json() == dict(chair, selling_price_minor=0)

    wood = create(client, business + "/materials", WOOD)
    material = business + "/materials/" + wood["id"]
    bom = product + "/materials"
    entry = bom + "/" + wood["id"]
    data = {"material_id": wood["id"], "units_required": 2}
    item = create(client, bom, data)
    assert item == dict(data, product_id=chair["id"], business_id=chair["business_id"])
    assert client.get(bom).json() == [item]
    assert client.get(entry).json() == item
    assert client.post(bom, json=data).status_code == 409
    assert client.delete(material).status_code == 409
    assert client.get(business).json()["version"] == 5
    assert client.patch(entry, json={"units_required": 3}).json() == dict(item, units_required=3)
    assert client.delete(entry).status_code == 204
    assert client.get(entry).status_code == 404
    assert client.get(bom).json() == []
    create(client, bom, data)
    assert client.delete(product).status_code == 204
    assert client.get(bom).status_code == 404
    assert client.get(product).status_code == 404
    assert client.get(business).json()["version"] == 9
    assert client.delete(material).status_code == 204


def test_bom_boundaries(client, business):
    other = BASE + "/" + create(client, BASE, BUSINESS)["id"]
    chair = create(client, business + "/products", CHAIR)
    path = "/products/" + chair["id"] + "/materials"
    wood = create(client, other + "/materials", WOOD)
    data = {"material_id": wood["id"], "units_required": 1}
    assert client.post(business + path, json=data).status_code == 422
    assert client.post(other + path, json=data).status_code == 404
    data["material_id"] = create(client, business + "/materials", WOOD)["id"]
    create(client, business + path, data)
    register(client, "second@example.com")
    entry = business + path + "/" + data["material_id"]
    assert client.get(business + path).status_code == 404
    assert client.get(entry).status_code == 404
    assert client.patch(entry, json={"units_required": 2}).status_code == 404
    assert client.delete(entry).status_code == 404
    assert client.delete(business + "/products/" + chair["id"]).status_code == 404


def test_product_validation(client, business):
    products = business + "/products"
    assert client.post(products, json=dict(CHAIR, selling_price_minor=-1)).status_code == 422
    product = products + "/" + create(client, products, CHAIR)["id"]
    assert client.patch(product, json={}).status_code == 422
    wood = create(client, business + "/materials", WOOD)
    for units in [0, -1, 1.5, True, "1", None]:
        assert client.post(product + "/materials", json={
            "material_id": wood["id"], "units_required": units,
        }).status_code == 422
    assert client.get(business).json()["version"] == 3


def test_factory_crud(client, business):
    products = business + "/products"
    chair = create(client, products, CHAIR)
    factories = business + "/factories"
    data = {"name": "Plant", "product_id": chair["id"], "capacity_per_day": 100,
            "operating_cost_minor": 250}
    for invalid in [{"capacity_per_day": -1}, {"operating_cost_minor": True}, {"product_id": None}]:
        assert client.post(factories, json=data | invalid).status_code == 422
    factory = create(client, factories, data)
    path = factories + "/" + factory["id"]
    assert client.get(factories).json() == [factory]
    assert client.get(path).json() == factory
    assert client.delete(products + "/" + chair["id"]).status_code == 409
    change = {"capacity_per_day": 0, "operating_cost_minor": 0}
    assert client.patch(path, json=change).json() == factory | change
    assert client.get(business).json()["version"] == 4
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404
    assert client.delete(products + "/" + chair["id"]).status_code == 204


def test_warehouse_crud(client, business):
    warehouses = business + "/warehouses"
    warehouse = create(client, warehouses, {"name": "Depot"})
    assert warehouse["storage_limit"] is None
    path = warehouses + "/" + warehouse["id"]
    assert client.get(warehouses).json() == [warehouse]
    for invalid in [{}, {"name": None}, {"storage_limit": -1}, {"storage_limit": 1.5}]:
        assert client.patch(path, json=invalid).status_code == 422
    assert client.patch(path, json={"storage_limit": 0}).json()["storage_limit"] == 0
    assert client.patch(path, json={"name": "Main"}).json()["storage_limit"] == 0
    assert client.patch(path, json={"storage_limit": None}).json()["storage_limit"] is None
    assert client.get(path).json()["name"] == "Main"
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


def test_warehouse_stock_protection(client, business):
    wood = create(client, business + "/materials", WOOD)
    chair = create(client, business + "/products", CHAIR)
    warehouse = create(client, business + "/warehouses", {"name": "Depot"})
    path = business + "/warehouses/" + warehouse["id"]
    key = (warehouse["business_id"], warehouse["id"])
    with connect(app.state.database) as db:
        db.execute("INSERT INTO raw_inventory VALUES (?,?,?,4)", (*key, wood["id"]))
        db.execute("INSERT INTO finished_inventory VALUES (?,?,?,6)", (*key, chair["id"]))
    assert client.patch(path, json={"storage_limit": 9}).status_code == 409
    assert client.delete(path).status_code == 409
    assert client.get(business).json()["version"] == 4
    assert client.patch(path, json={"storage_limit": 10}).status_code == 200


def test_facility_boundaries(client, business):
    other = BASE + "/" + create(client, BASE, BUSINESS)["id"]
    product = create(client, business + "/products", CHAIR)
    foreign = create(client, other + "/products", CHAIR)
    data = {"name": "Plant", "product_id": product["id"], "capacity_per_day": 1,
            "operating_cost_minor": 0}
    assert client.post(other + "/factories", json=data).status_code == 422
    factory = create(client, business + "/factories", data)
    warehouse = create(client, business + "/warehouses", {"name": "Depot"})
    paths = ["/factories/" + factory["id"], "/warehouses/" + warehouse["id"]]
    assert client.patch(business + paths[0], json={"product_id": foreign["id"]}).status_code == 422
    for path in paths:
        assert client.get(other + path).status_code == 404
        assert client.delete(other + path).status_code == 404
    register(client, "second@example.com")
    for path in paths:
        assert client.get(business + path).status_code == 404
        assert client.patch(business + path, json={"name": "Changed"}).status_code == 404
        assert client.delete(business + path).status_code == 404


@pytest.fixture
def setup_twin(client, business):
    material = create(client, business + "/materials", WOOD)
    product = create(client, business + "/products", CHAIR)
    warehouse = create(client, business + "/warehouses", {"name": "Depot", "storage_limit": 10})
    return material["id"], product["id"], warehouse["id"]


def test_inventory_crud(client, business, setup_twin):
    material, product, warehouse = setup_twin
    prefix = business + "/warehouses/" + warehouse
    raw = prefix + "/raw-inventory"
    finished = prefix + "/finished-inventory"
    data = {"material_id": material, "quantity": 4}
    create(client, raw, data)
    assert client.post(raw, json=data).status_code == 409
    assert client.post(finished, json={"product_id": product, "quantity": 7}).status_code == 409
    assert client.get(finished).json() == []
    create(client, finished, {"product_id": product, "quantity": 6})
    for url, item, qty in [(raw, material, 4), (finished, product, 6)]:
        path = url + "/" + item
        assert client.patch(path, json={"quantity": -1}).status_code == 422
        assert client.patch(path, json={"quantity": qty + 1}).status_code == 409
        stock = client.get(path).json()
        assert stock["quantity"] == qty
        assert client.get(url).json() == [stock]
    assert client.get(business).json()["version"] == 6
    for path in (raw + "/" + material, finished + "/" + product):
        assert client.patch(path, json={"quantity": 0}).json()["quantity"] == 0
        assert client.delete(path).status_code == 204
        assert client.get(path).status_code == 404
    assert client.delete(prefix).status_code == 204


def test_orders_and_connections(client, business, setup_twin):
    material, product, warehouse = setup_twin
    orders = business + "/orders"
    data = {"product_id": product, "quantity": 2, "demand_type": "once", "name": "Customer", "priority": 1}
    assert client.post(orders, json=data).status_code == 422
    order = create(client, orders, dict(data, due_day=4))
    path = orders + "/" + order["id"]
    assert client.get(orders).json() == [order]
    assert client.get(path).json() == order
    assert client.patch(path, json={"due_day": None}).status_code == 422
    assert client.patch(path, json={"demand_type": "daily", "due_day": None}).status_code == 200
    edges = business + "/connections"
    edge = {"source_type": "warehouse", "source_id": warehouse, "target_type": "customer",
            "target_id": order["id"], "product_id": product}
    assert client.post(edges, json=dict(edge, target_type="supplier")).status_code == 422
    assert client.post(edges, json=dict(edge, material_id=material)).status_code == 422
    saved = create(client, edges, edge)
    link = edges + "/" + saved["id"]
    assert client.get(edges).json() == [saved]
    assert client.get(link).json() == saved
    assert client.patch(link, json={"capacity": 3}).json()["capacity"] == 3
    assert client.patch(link, json={"product_id": None}).status_code == 422
    assert client.patch(link, json={"target_id": warehouse}).status_code == 422
    assert client.delete(path).status_code == 409
    assert client.delete(business + "/warehouses/" + warehouse).status_code == 409
    assert client.delete(link).status_code == 204
    assert client.delete(path).status_code == 204


def test_snapshot_and_scenario_lifecycle(client, business, setup_twin):
    material, product, warehouse = setup_twin
    source = create(client, business + "/suppliers", supplier({"id": material}))
    create(client, business + "/products/" + product + "/materials", {"material_id": material, "units_required": 1})
    create(client, business + "/warehouses/" + warehouse + "/raw-inventory", {"material_id": material, "quantity": 5})
    twin = client.get(business + "/twin").json()
    assert twin["suppliers"] == [source]
    assert twin["product_materials"][0]["units_required"] == 1
    assert twin["raw_inventory"][0]["quantity"] == 5
    scenarios = business + "/simulations"
    effect = {"type": "supplier_shutdown", "target_id": source["id"], "start_day": 1, "duration_days": 7}
    for bad in [dict(effect, duration_days=8), dict(effect, target_id=product), dict(effect, severity=2)]:
        assert client.post(scenarios, json={"name": "test", "disruption": bad}).status_code == 422
    scenario = create(client, scenarios, {"name": "Shutdown", "disruption": effect})
    assert scenario["business_snapshot"] == twin
    assert client.get(business).json()["version"] == scenario["business_version"]
    assert "business_snapshot" not in client.get(scenarios).json()[0]
    path = "/api/v1/simulations/" + scenario["id"]
    assert client.delete(business + "/suppliers/" + source["id"]).status_code == 204
    assert client.get(path).json() == scenario
    assert client.patch(path, json={"status": "running"}).status_code == 422
    assert client.patch(path, json={"name": "Edited"}).json()["business_snapshot"] == twin
    assert client.patch(path, json={"disruption": None}).json()["disruption"] is None
    assert client.patch(path, json={"disruption": effect}).status_code == 200
    with connect(app.state.database) as db:
        db.execute("UPDATE simulations SET status='recovery_running'")
    assert client.patch(path, json={"name": "Blocked"}).status_code == 409
    assert client.delete(path).status_code == 409
    with connect(app.state.database) as db:
        db.execute("UPDATE simulations SET status='completed'")
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404
    assert client.get(scenarios).json() == []


def test_new_resource_isolation(client, business, setup_twin):
    material, product, warehouse = setup_twin
    other = BASE + "/" + create(client, BASE, BUSINESS)["id"]
    foreign = create(client, other + "/materials", WOOD)
    url = business + "/warehouses/" + warehouse + "/raw-inventory"
    assert client.post(url, json={"material_id": foreign["id"], "quantity": 1}).status_code == 422
    order = {"product_id": product, "quantity": 1, "name": "Test", "priority": 1, "demand_type": "daily"}
    assert client.post(other + "/orders", json=order).status_code == 422
    foreign_warehouse = create(client, other + "/warehouses", {"name": "Other"})
    edge = {"source_type": "warehouse", "source_id": warehouse, "target_type": "warehouse",
            "target_id": foreign_warehouse["id"], "material_id": material}
    assert client.post(business + "/connections", json=edge).status_code == 422
    scenario = create(client, business + "/simulations", {"name": "Mine"})
    path = "/api/v1/simulations/" + scenario["id"]
    register(client, "second@example.com")
    for resource in ["/orders", "/connections", "/twin", "/simulations"]:
        assert client.get(business + resource).status_code == 404
    assert client.get(url).status_code == 404
    assert client.get(path).status_code == 404
    assert client.patch(path, json={"name": "Changed"}).status_code == 404
    assert client.delete(path).status_code == 404


def test_business_delete_respects_active_recovery(client, business, setup_twin):
    scenario = create(client, business + "/simulations", {"name": "Busy"})
    path = "/api/v1/simulations/" + scenario["id"]
    with connect(app.state.database) as db:
        db.execute("""INSERT INTO recovery_runs(id,simulation_id,status,execution_mode)
                      VALUES('run',?,'queued','live')""", (scenario["id"],))
    assert client.delete(path).status_code == 409
    assert client.delete(business).status_code == 409
    with connect(app.state.database) as db:
        db.execute("UPDATE recovery_runs SET status='completed'")
    assert client.delete(business).status_code == 204
    assert client.get(path).status_code == 404
    with connect(app.state.database) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert not db.execute("SELECT 1 FROM recovery_runs").fetchall()
