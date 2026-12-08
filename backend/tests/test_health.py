import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.health import get_valhalla_client
from app.core.config import Settings
from app.main import app
from app.routing.valhalla import ValhallaClient

client = TestClient(app)


def _client_with_transport(handler):
    return ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )


@pytest.fixture(autouse=True)
def clear_readiness_cache():
    if hasattr(app.state, "routing_readiness"):
        del app.state.routing_readiness
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == "0.1.0"


def test_readiness_when_valhalla_has_colombo_road_data():
    def handler(request):
        if request.url.path == "/status":
            return httpx.Response(200, json={"version": "3.9.3"})
        if request.url.path == "/locate":
            assert b"+" not in request.url.query
            query = json.loads(request.url.params["json"])
            assert query["locations"][0]["lat"] == 6.9337271
            return httpx.Response(200, json=[{"edges": [{"way_id": 1}]}])
        raise AssertionError(f"Unexpected request path: {request.url.path}")

    app.dependency_overrides[get_valhalla_client] = lambda: _client_with_transport(
        handler
    )
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["dependencies"]["valhalla"]["available"] is True
    assert response.json()["dependencies"]["valhalla"]["version"] == "3.9.3"


@pytest.mark.parametrize(
    "handler",
    [
        lambda _request: (_ for _ in ()).throw(httpx.ConnectError("unavailable")),
        lambda _request: httpx.Response(200, json={"version": "3.9.3"}),
    ],
)
def test_readiness_when_valhalla_unavailable_or_missing_sri_lanka_data(handler):
    app.dependency_overrides[get_valhalla_client] = lambda: _client_with_transport(
        handler
    )
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_environment_settings_validation():
    settings = Settings(environment="test", app_version="1.2.3")
    assert settings.environment == "test"
    assert settings.app_version == "1.2.3"

    with pytest.raises(ValueError):
        Settings(valhalla_read_timeout_seconds=0)
