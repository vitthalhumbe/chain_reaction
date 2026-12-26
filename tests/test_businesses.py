URL = "/api/v1/businesses"
DATA = {"name": "Chairs", "horizon_days": 7, "emergency_budget_minor": 6500000,
        "objective": {"priority": "fulfillment"}, "constraints": {"max": 5}}


def register(client, name="owner"):
    result = client.post("/api/v1/auth/register", json={
        "email": f"{name}@example.com", "password": "a long test password"})
    assert result.status_code == 201


def test_crud(client):
    register(client)
    result = client.post(URL, json=DATA)
    assert result.status_code == 201
    item = result.json()
    path = URL + "/" + item["id"]
    assert item["version"] == 1 and item["currency"] == "INR"
    assert client.get(URL).json() == [item]
    assert client.get(path).json() == item
    updated = client.patch(path, json={"emergency_budget_minor": 0, "constraints": {}}).json()
    assert updated["version"] == 2 and updated["emergency_budget_minor"] == 0
    assert updated["constraints"] == {} and updated["objective"] == DATA["objective"]
    assert client.get(path).json() == updated
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404
    assert client.get(URL).json() == []


def test_isolation(client):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json=DATA).status_code == 401
    register(client)
    path = URL + "/" + client.post(URL, json=DATA).json()["id"]
    assert client.delete(path, headers={"origin": "https://evil.example"}).status_code == 403
    register(client, "other")
    assert client.get(URL).json() == []
    assert client.get(path).status_code == 404
    assert client.patch(path, json={"name": "Changed"}).status_code == 404
    assert client.delete(path).status_code == 404


def test_validation(client):
    register(client)
    path = URL + "/" + client.post(URL, json=DATA).json()["id"]
    for invalid in [{"name": " "}, {"horizon_days": 0}, {"emergency_budget_minor": -1},
                    {"workspace_id": "other"}, {"name": None}, {"horizon_days": True}]:
        assert client.post(URL, json=DATA | invalid).status_code == 422
        assert client.patch(path, json=invalid).status_code == 422
    assert client.patch(path, json={}).status_code == 422
    assert client.get(path).json()["version"] == 1
