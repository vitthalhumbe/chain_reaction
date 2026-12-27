import asyncio
import json
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.auth import COOKIE
from backend.config import Settings
from backend.database.connection import connect
from backend.main import create_app
from schemas.strategy import RecoveryResult
from tests.test_execution import make_furniture

API = "/api/v1"
ROOT = API + "/recovery-runs/"
ORIGIN = "https://testserver"


def application(tmp_path, runner=None, **options):
    settings = Settings(database_path=tmp_path / "jobs.db", outbox=tmp_path / "mail",
                        app_origin=ORIGIN, job_timeout_seconds=5, **options)
    return create_app(settings, runner=runner)


def scenario(client, name="one", *, draft=False):
    if not draft:
        _, path, _, _ = make_furniture(client, name)
        assert client.post(path + "/baseline").status_code == 200
        assert client.post(path + "/disruption").status_code == 200
        return path
    result = client.post(API + "/auth/register", json={
        "email": name + "@example.com", "password": "a long test password",
    })
    assert result.status_code == 201
    business = client.post(API + "/businesses", json={
        "name": "Furniture", "horizon_days": 7, "emergency_budget_minor": 6500000,
    }).json()
    simulation = client.post(f"{API}/businesses/{business['id']}/simulations", json={"name": name}).json()
    return f"{API}/simulations/{simulation['id']}"


def start(client, sim, suffix=""):
    result = client.post(sim + "/recovery-runs" + suffix)
    assert result.status_code == 202, result.text
    assert result.json()["status"] == "queued"
    return ROOT + result.json()["run_id"]


def wait_for(client, url, status):
    until = time.monotonic() + 4
    while time.monotonic() < until:
        response = client.get(url)
        assert response.status_code == 200
        row = response.json()
        if row["status"] == status:
            return row
        time.sleep(.02)
    pytest.fail(f"Expected {status}, got {row}")


def events(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_check_and_reconnect(client):
    sim = scenario(client, draft=True)
    assert client.post(sim + "/recovery-runs").status_code == 503
    url = start(client, sim, "?mode=check")
    run = wait_for(client, url, "completed")
    assert run["last_sequence"] == 4
    stream = run["events_url"]
    messages = events(client.get(stream))
    assert [e["event_type"] for e in messages] == [
        "run_queued", "run_started", "snapshot_checked", "run_completed"]
    assert [e["sequence_number"] for e in messages] == [1, 2, 3, 4]
    assert events(client.get(stream + "?after=1", headers={"Last-Event-ID": "2"})) == messages[2:]
    assert events(client.get(stream + "?after=3")) == messages[3:]
    assert client.get(stream + "?after=4").status_code == 204
    assert client.get(stream + "?after=5").status_code == 400
    assert client.get(stream, headers={"Last-Event-ID": "bad"}).status_code == 422
    assert client.post(url + "/cancel").status_code == 409
    assert client.get(sim).json()["status"] == "draft"
    scenario(client, "other")
    assert client.get(stream).status_code == client.get(url).status_code == 404
    assert client.post(url + "/cancel").status_code == 404
    assert client.post(sim + "/recovery-runs?mode=check").status_code == 404
    client.cookies.clear()
    assert client.get(stream).status_code == 401


async def hold(context, emit):
    await emit(event_type="agent_started", agent_name="Test", message="Started")
    await asyncio.Event().wait()


def test_queue_and_cancellation(tmp_path):
    app = application(tmp_path, hold, job_queue_size=1)
    with TestClient(app, base_url=ORIGIN) as c:
        first = scenario(c)
        first_cookie = c.cookies[COOKIE]
        running = start(c, first)
        wait_for(c, running, "running")
        assert c.post(first + "/recovery-runs").status_code == 409
        assert c.patch(first, json={"name": "changed"}).status_code == 409
        assert c.delete(first).status_code == 409
        c.cookies.clear()
        second = scenario(c, "two")
        second_cookie = c.cookies[COOKIE]
        waiting = start(c, second)
        assert c.get(waiting).json()["status"] == "queued"
        c.cookies.clear()
        third = scenario(c, "three")
        assert c.post(third + "/recovery-runs").status_code == 429
        c.cookies.clear()
        c.cookies.set(COOKIE, second_cookie)
        assert c.post(waiting + "/cancel").json()["status"] == "cancelled"
        assert len(events(c.get(waiting + "/events"))) == 2
        next_job = start(c, second)
        c.cookies.clear()
        c.cookies.set(COOKIE, first_cookie)
        assert c.post(running + "/cancel").json()["status"] == "cancelled"
        assert events(c.get(running + "/events"))[-1]["event_type"] == "run_cancelled"
        c.cookies.clear()
        c.cookies.set(COOKIE, second_cookie)
        wait_for(c, next_job, "running")
    with TestClient(create_app(app.state.settings), base_url=ORIGIN) as c:
        c.cookies.set(COOKIE, second_cookie)
        assert c.get(next_job).json()["error_code"] == "INTERRUPTED"


@pytest.mark.parametrize("case", ["RUN_FAILED", "TIMEOUT", "EVENT_LIMIT"])
def test_worker_failures(tmp_path, case, caplog):
    async def runner(context, emit):
        if case == "RUN_FAILED":
            raise ValueError("secret-provider-response")
        if case == "TIMEOUT":
            await asyncio.sleep(10)
        for _ in range(2):
            await emit(event_type="iteration_started", message="Progress")
    settings = application(tmp_path).state.settings.model_copy(update={"job_timeout_seconds": 1, "job_event_limit": 1})
    with TestClient(create_app(settings, runner=runner), base_url=ORIGIN) as c:
        sim = scenario(c)
        url = start(c, sim)
        result = wait_for(c, url, "failed")
        assert result["error_code"] == case
        response = c.get(url + "/events")
        assert events(response)[-1]["event_type"] == "run_failed"
        assert "secret-provider-response" not in caplog.text + response.text + str(result)
        wait_for(c, start(c, sim, "?mode=check"), "completed")


def test_restart_and_replay(tmp_path):
    app = application(tmp_path)
    with TestClient(app, base_url=ORIGIN) as c:
        sim = scenario(c)
        cookie = c.cookies[COOKIE]
    ids = [str(uuid4()), str(uuid4())]
    with connect(app.state.database) as db:
        for run, state in zip(ids, ["running", "queued"]):
            db.execute("INSERT INTO recovery_runs(id,simulation_id,status,execution_mode) VALUES(?,?,?,'live')",
                       (run, sim.split("/")[-1], state))
    with TestClient(create_app(app.state.settings), base_url=ORIGIN) as c:
        c.cookies.set(COOKIE, cookie)
        for run in ids:
            assert c.get(ROOT + run).json()["error_code"] == "INTERRUPTED"
            assert events(c.get(ROOT + run + "/events"))[0]["event_type"] == "run_failed"


def test_many_events(tmp_path):
    async def runner(context, emit):
        await asyncio.gather(*(emit(event_type="tool_completed", message="line\nevent: fake",
                                    payload={"index": n}) for n in range(40)))
        return RecoveryResult(run_id=context.run_id, simulation_id=context.simulation.id,
                              iteration_count=1, outcome="infeasible", unmet_objectives=["No alternatives"])
    with TestClient(application(tmp_path, runner), base_url=ORIGIN) as c:
        url = start(c, scenario(c))
        messages = events(c.get(url + "/events"))
        assert [item["sequence_number"] for item in messages] == list(range(1, 44))
        assert sorted(item["payload"]["index"] for item in messages[2:-1]) == list(range(40))


def test_live_heartbeat_disconnect_and_resume(tmp_path):
    # TestClient buffers full responses. Observe ASGI sends directly while the job is blocked.
    app = application(tmp_path, hold, sse_heartbeat_seconds=1)
    with TestClient(app, base_url=ORIGIN) as c:
        url = start(c, scenario(c))
        path = url + "/events"
        cookie = f"{COOKIE}={c.cookies[COOKIE]}".encode()

        async def listen():
            scope = {
                "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
                "http_version": "1.1", "method": "GET", "path": path, "scheme": "https",
                "query_string": b"", "client": ("testclient", 123), "server": ("testserver", 443),
                "headers": [(b"host", b"testserver"), (b"cookie", cookie)],
            }
            received = []
            disconnect = asyncio.Event()

            async def send(message):
                if message["type"] == "http.response.body":
                    body = message["body"]
                    received.append(body)
                    if b": heartbeat" in body and any(b"event: agent_started" in b for b in received):
                        disconnect.set()

            async def receive():
                await disconnect.wait()
                return {"type": "http.disconnect"}

            await asyncio.wait_for(app(scope, receive, send), timeout=3)
            assert not app.state.jobs.streams
            return b"".join(received)

        body = c.portal.call(listen)
        assert b"event: agent_started" in body and b": heartbeat" in body
        assert c.get(url).json()["status"] == "running"
        assert c.post(url + "/cancel").status_code == 200
        resumed = events(c.get(path, headers={"Last-Event-ID": "3"}))
        assert [e["event_type"] for e in resumed] == ["run_cancelled"]
