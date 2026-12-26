import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import app, create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    settings = Settings(database_path=tmp_path / "test.db", outbox=tmp_path / "mail",
                        app_origin="https://testserver")
    monkeypatch.setattr(app, "state", create_app(settings).state)
    with TestClient(app, base_url=settings.app_origin) as c:
        yield c
