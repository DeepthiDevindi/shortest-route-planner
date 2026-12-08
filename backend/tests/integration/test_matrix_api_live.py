import os

import pytest
from fastapi.testclient import TestClient

from app.api.v1.health import get_valhalla_client
from app.core.config import Settings, get_settings
from app.main import app
from app.routing.valhalla import ValhallaClient

pytestmark = [
    pytest.mark.routing_integration,
    pytest.mark.skipif(
        os.environ.get("RUN_ROUTING_INTEGRATION") != "1",
        reason="Set RUN_ROUTING_INTEGRATION=1 to run live Valhalla tests.",
    ),
]

BASE_URL = os.environ.get("VALHALLA_INTEGRATION_URL", "http://127.0.0.1:8002")


@pytest.fixture
def live_matrix_api():
    app.dependency_overrides.clear()
    app.state.matrix_service = None
    app.dependency_overrides[get_valhalla_client] = lambda: ValhallaClient(BASE_URL)
    app.dependency_overrides[get_settings] = lambda: Settings(
        valhalla_url=BASE_URL,
        valhalla_max_distance_disable_hierarchy_culling_meters=500_000,
        routing_dataset_identifier="geofabrik-sri-lanka-261206",
    )
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    app.state.matrix_service = None


def test_live_matrix_matches_direct_sri_lanka_routes(live_matrix_api):
    start = {"id": "colombo", "latitude": 6.9337271, "longitude": 79.8500803}
    nugegoda = {
        "id": "nugegoda",
        "latitude": 6.8699688,
        "longitude": 79.8882835,
    }
    maharagama = {
        "id": "maharagama",
        "latitude": 6.8472783,
        "longitude": 79.9266082,
    }

    response = live_matrix_api.post(
        "/api/v1/routing/matrix",
        json={"start": start, "destinations": [nugegoda, maharagama]},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "complete"
    assert body["location_ids"] == ["colombo", "nugegoda", "maharagama"]
    assert body["location_count"] == 3
    assert body["distance_matrix"][0][0] == 0
    assert body["distance_matrix"][1][1] == 0
    assert body["distance_matrix"][2][2] == 0
    assert body["distance_matrix"][0][1] == 10383
    assert body["distance_matrix"][1][0] == 9709
    assert body["distance_matrix"][1][2] == 5066

    direct = live_matrix_api.post(
        "/api/v1/routing/route",
        json={
            "origin": {
                "latitude": start["latitude"],
                "longitude": start["longitude"],
            },
            "destination": {
                "latitude": nugegoda["latitude"],
                "longitude": nugegoda["longitude"],
            },
        },
    )
    assert direct.status_code == 200
    assert abs(body["distance_matrix"][0][1] - direct.json()["distance_meters"]) <= 1


def test_live_matrix_one_way_pairs_are_asymmetric(live_matrix_api):
    forward = {"id": "forward", "latitude": 6.9232812, "longitude": 79.84563}
    reverse = {
        "id": "reverse",
        "latitude": 6.9272155,
        "longitude": 79.8441735,
    }
    response = live_matrix_api.post(
        "/api/v1/routing/matrix",
        json={"start": forward, "destinations": [reverse]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["distance_matrix"][0][1] == 466
    assert body["distance_matrix"][1][0] == 1677
