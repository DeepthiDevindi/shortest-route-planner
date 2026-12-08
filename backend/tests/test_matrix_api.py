import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.health import get_valhalla_client
from app.core.config import Settings, get_settings
from app.main import app
from app.routing.valhalla import ValhallaClient


def _shape(origin, destination):
    coordinates = [
        (
            round(origin["longitude"] * 1_000_000),
            round(origin["latitude"] * 1_000_000),
        ),
        (
            round(destination["longitude"] * 1_000_000),
            round(destination["latitude"] * 1_000_000),
        ),
    ]
    previous_longitude = 0
    previous_latitude = 0
    encoded = []
    for longitude, latitude in coordinates:
        for delta in (latitude - previous_latitude, longitude - previous_longitude):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                encoded.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            encoded.append(chr(value + 63))
        previous_latitude = latitude
        previous_longitude = longitude
    return "".join(encoded)


@pytest.fixture
def api_client():
    app.dependency_overrides.clear()
    app.state.matrix_service = None
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    app.state.matrix_service = None


def _set_mock(app_client, handler):
    app.state.matrix_service = None
    app.dependency_overrides[get_valhalla_client] = lambda: ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )
    app.dependency_overrides[get_settings] = lambda: Settings(
        routing_dataset_identifier="test-dataset",
        matrix_max_destinations=15,
        matrix_max_concurrency=4,
    )


def _route_response(origin, destination, distance_km):
    lat1 = round(origin["latitude"], 6)
    lon1 = round(origin["longitude"], 6)
    lat2 = round(destination["latitude"], 6)
    lon2 = round(destination["longitude"], 6)
    return {
        "trip": {
            "status": 0,
            "summary": {"length": distance_km},
            "locations": [
                {"lat": lat1, "lon": lon1},
                {"lat": lat2, "lon": lon2},
            ],
            "legs": [
                {
                    "shape": _shape(
                        {"latitude": lat1, "longitude": lon1},
                        {"latitude": lat2, "longitude": lon2},
                    )
                }
            ],
        }
    }


def test_matrix_16_locations_is_directed_ordered_and_has_240_pairs(api_client):
    def handler(request):
        payload = json.loads(request.content)
        origin = payload["locations"][0]
        destination = payload["locations"][1]
        origin_coordinate = {"latitude": origin["lat"], "longitude": origin["lon"]}
        destination_coordinate = {
            "latitude": destination["lat"],
            "longitude": destination["lon"],
        }
        forward = abs(origin["lon"] - destination["lon"]) * 100_000
        reverse = forward + 137
        distance = (reverse if origin["lon"] > destination["lon"] else forward) / 1000
        return httpx.Response(
            200,
            json=_route_response(
                origin_coordinate,
                destination_coordinate,
                max(distance, 0.001),
            ),
        )

    _set_mock(api_client, handler)
    locations = [
        {
            "id": f"location_{index}",
            "latitude": 6.9,
            "longitude": 79.8 + index * 0.001,
        }
        for index in range(16)
    ]
    response = api_client.post(
        "/api/v1/routing/matrix",
        json={"start": locations[0], "destinations": locations[1:]},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "complete"
    assert body["location_count"] == 16
    assert body["location_ids"] == [location["id"] for location in locations]
    assert len(body["distance_matrix"]) == 16
    assert all(len(row) == 16 for row in body["distance_matrix"])
    assert all(body["distance_matrix"][index][index] == 0 for index in range(16))
    assert body["successful_pair_count"] == 256
    assert body["unreachable_pair_count"] == 0
    assert body["routing"]["strategy"] == "pairwise"
    assert body["routing"]["road_optimality_status"] == "unverified"


def test_matrix_rejects_duplicate_ids_and_identical_coordinates_are_preserved(
    api_client,
):
    _set_mock(
        api_client,
        lambda request: httpx.Response(
            200,
            json=_route_response(
                {"latitude": 6.9, "longitude": 79.8},
                {"latitude": 6.901, "longitude": 79.801},
                0.25,
            ),
        ),
    )
    duplicate = api_client.post(
        "/api/v1/routing/matrix",
        json={
            "start": {"id": "same", "latitude": 6.9, "longitude": 79.8},
            "destinations": [{"id": "same", "latitude": 6.901, "longitude": 79.801}],
        },
    )
    assert duplicate.status_code == 422
    assert duplicate.json()["error"]["code"] == "DUPLICATE_LOCATION_IDS"

    identical = api_client.post(
        "/api/v1/routing/matrix",
        json={
            "start": {"id": "start", "latitude": 6.9, "longitude": 79.8},
            "destinations": [{"id": "same_spot", "latitude": 6.9, "longitude": 79.8}],
        },
    )
    assert identical.status_code == 200
    body = identical.json()
    assert body["distance_matrix"][0][1] == 0
    assert body["distance_matrix"][1][0] == 0
    assert body["pair_status_matrix"][0][1] == "identical_coordinates"


@pytest.mark.parametrize(
    "payload",
    [
        {"destinations": [{"id": "d", "latitude": 6.9, "longitude": 79.8}]},
        {"start": {"id": "start", "latitude": 6.9, "longitude": 79.8}},
        {
            "start": {"id": "start", "latitude": "6.9", "longitude": 79.8},
            "destinations": [{"id": "d", "latitude": 6.901, "longitude": 79.801}],
        },
        {
            "start": {"id": "start", "latitude": 6.9, "longitude": 79.8},
            "destinations": [
                {"id": f"d{index}", "latitude": 6.9, "longitude": 79.8}
                for index in range(16)
            ],
        },
    ],
)
def test_matrix_request_validation(api_client, payload):
    _set_mock(api_client, lambda request: httpx.Response(500))
    response = api_client.post("/api/v1/routing/matrix", json=payload)
    assert response.status_code == 422
    assert "error" in response.json()


def test_matrix_distinguishes_unreachable_and_dependency_failure(api_client):
    def unreachable(request):
        return httpx.Response(
            400,
            json={"error_code": 442, "error": "No path", "status": "Bad Request"},
        )

    _set_mock(api_client, unreachable)
    disconnected = api_client.post(
        "/api/v1/routing/matrix",
        json={
            "start": {"id": "start", "latitude": 6.9, "longitude": 79.8},
            "destinations": [
                {"id": "disconnected", "latitude": 6.901, "longitude": 79.801}
            ],
        },
    )
    assert disconnected.status_code == 200
    body = disconnected.json()
    assert body["status"] == "complete"
    assert body["distance_matrix"][0][1] is None
    assert body["unreachable_pair_count"] == 2
    assert all(pair["status"] == "unreachable" for pair in body["unreachable_pairs"])

    def unavailable(request):
        raise httpx.ConnectError("private URL", request=request)

    _set_mock(api_client, unavailable)
    failed = api_client.post(
        "/api/v1/routing/matrix",
        json={
            "start": {"id": "start", "latitude": 6.9, "longitude": 79.8},
            "destinations": [{"id": "d", "latitude": 6.901, "longitude": 79.801}],
        },
    )
    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "ROUTING_UNAVAILABLE"
