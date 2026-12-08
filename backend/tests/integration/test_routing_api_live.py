import os

import pytest
from fastapi.testclient import TestClient

from app.api.v1.health import get_valhalla_client
from app.core.config import Settings, get_settings
from app.main import app
from app.routing.valhalla import Coordinate, ValhallaClient

pytestmark = [
    pytest.mark.routing_integration,
    pytest.mark.skipif(
        os.environ.get("RUN_ROUTING_INTEGRATION") != "1",
        reason="Set RUN_ROUTING_INTEGRATION=1 to run live Valhalla tests.",
    ),
]

BASE_URL = os.environ.get("VALHALLA_INTEGRATION_URL", "http://127.0.0.1:8002")
LOCATIONS = {
    "colombo_fort": Coordinate(latitude=6.9337271, longitude=79.8500803),
    "nugegoda": Coordinate(latitude=6.8699688, longitude=79.8882835),
    "maharagama": Coordinate(latitude=6.8472783, longitude=79.9266082),
    "piliyandala": Coordinate(latitude=6.7999510, longitude=79.9231171),
    "moratuwa": Coordinate(latitude=6.7672786, longitude=79.8860393),
    "kandy": Coordinate(latitude=7.2931208, longitude=80.6350358),
    "galle": Coordinate(latitude=6.0328139, longitude=80.2149550),
    "kurunegala": Coordinate(latitude=7.4870464, longitude=80.3649080),
    "anuradhapura": Coordinate(latitude=8.3349850, longitude=80.4106096),
}
ROUTES = [
    ("colombo_fort", "nugegoda", 10_383),
    ("nugegoda", "maharagama", 5_066),
    ("maharagama", "piliyandala", 6_699),
    ("moratuwa", "colombo_fort", 21_378),
    ("colombo_fort", "kandy", 114_258),
    ("colombo_fort", "galle", 117_620),
    ("kurunegala", "anuradhapura", 106_787),
    ("nugegoda", "colombo_fort", 9_709),
]


@pytest.fixture
def live_api():
    app.dependency_overrides.clear()
    app.dependency_overrides[get_valhalla_client] = lambda: ValhallaClient(BASE_URL)
    app.dependency_overrides[get_settings] = lambda: Settings(
        valhalla_max_distance_disable_hierarchy_culling_meters=500_000,
        routing_dataset_identifier="geofabrik-sri-lanka-261206",
    )
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    if hasattr(app.state, "routing_readiness"):
        del app.state.routing_readiness


@pytest.mark.parametrize(("start", "end", "expected_meters"), ROUTES)
def test_public_route_api_returns_live_sri_lankan_road_distances(
    live_api, start, end, expected_meters
):
    readiness = live_api.get("/api/v1/health/ready")
    assert readiness.status_code == 200

    response = live_api.post(
        "/api/v1/routing/route",
        json={
            "origin": LOCATIONS[start].model_dump(),
            "destination": LOCATIONS[end].model_dump(),
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["distance_meters"] == expected_meters
    assert body["distance_kilometers"] == expected_meters / 1000
    assert body["geometry"]["type"] == "LineString"
    assert len(body["geometry"]["coordinates"]) >= 2
    assert body["routing"]["engine"] == "Valhalla"
    assert body["routing"]["engine_version"] == "3.9.3"
    assert body["routing"]["dataset_identifier"] == "geofabrik-sri-lanka-261206"
    assert body["routing"]["objective"] == "shortest_road_distance"
    assert body["routing"]["optimality_status"] == "unverified"
    for longitude, latitude in body["geometry"]["coordinates"]:
        assert -180 <= longitude <= 180
        assert -90 <= latitude <= 90


@pytest.mark.parametrize(
    ("origin", "destination", "expected_meters"),
    [
        (
            Coordinate(latitude=6.9232812, longitude=79.84563),
            Coordinate(latitude=6.9272155, longitude=79.8441735),
            466,
        ),
        (
            Coordinate(latitude=6.9054683, longitude=79.8630392),
            Coordinate(latitude=6.9053488, longitude=79.8622503),
            None,
        ),
    ],
)
def test_public_route_api_respects_real_one_way_and_auto_access_network(
    live_api, origin, destination, expected_meters
):
    response = live_api.post(
        "/api/v1/routing/route",
        json={
            "origin": origin.model_dump(),
            "destination": destination.model_dump(),
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    if expected_meters is not None:
        assert body["distance_meters"] == expected_meters
    assert body["distance_meters"] > 0
    assert body["routing"]["vehicle_profile"] == "auto"
    assert body["routing"]["shortest_requested"] is True
    assert body["routing"]["hierarchy_pruning_disabled_requested"] is True


def test_public_route_api_distinguishes_outside_region_and_unroutable_location(
    live_api,
):
    outside_region = live_api.post(
        "/api/v1/routing/route",
        json={
            "origin": LOCATIONS["colombo_fort"].model_dump(),
            "destination": {"latitude": 0.0, "longitude": 0.0},
        },
    )
    assert outside_region.status_code == 422
    assert outside_region.json()["error"]["code"] == "OUTSIDE_SUPPORTED_REGION"

    within_bounds_offshore = live_api.post(
        "/api/v1/routing/route",
        json={
            "origin": LOCATIONS["colombo_fort"].model_dump(),
            "destination": {"latitude": 5.75, "longitude": 79.5},
        },
    )
    assert within_bounds_offshore.status_code == 422
    assert within_bounds_offshore.json()["error"]["code"] in {
        "LOCATION_NOT_ROUTABLE",
        "EXCESSIVE_SNAPPING_DISTANCE",
    }
