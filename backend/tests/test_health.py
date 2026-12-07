import httpx
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == "0.1.0"


def test_readiness_when_valhalla_available(monkeypatch):
    settings = Settings(valhalla_url="http://valhalla.test")
    app.dependency_overrides[get_settings] = lambda: settings

    class AvailableClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, _url):
            return httpx.Response(200)

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda *_args, **_kwargs: AvailableClient()
    )
    response = client.get("/api/v1/health/ready")
    app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["dependencies"]["valhalla"]["available"] is True


def test_readiness_when_valhalla_unavailable(monkeypatch):
    settings = Settings(valhalla_url="http://valhalla.test")
    app.dependency_overrides[get_settings] = lambda: settings

    class UnavailableClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, _url):
            raise httpx.ConnectError("unavailable")

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda *_args, **_kwargs: UnavailableClient()
    )
    response = client.get("/api/v1/health/ready")
    app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_environment_settings():
    settings = Settings(environment="test", app_version="1.2.3")
    assert settings.environment == "test"
    assert settings.app_version == "1.2.3"
