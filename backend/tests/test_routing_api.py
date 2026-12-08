import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.health import get_valhalla_client
from app.core.config import Settings, get_settings
from app.main import app
from app.routing.valhalla import ValhallaClient

ORIGIN = {"latitude": 6.8699688, "longitude": 79.8882835}
DESTINATION = {"latitude": 6.8472783, "longitude": 79.9266082}


def _encode_polyline6(coordinates):
    previous_latitude = 0
    previous_longitude = 0
    encoded = []
    for longitude, latitude in coordinates:
        scaled_latitude = round(latitude * 1_000_000)
        scaled_longitude = round(longitude * 1_000_000)
        for delta in (
            scaled_latitude - previous_latitude,
            scaled_longitude - previous_longitude,
        ):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                encoded.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            encoded.append(chr(value + 63))
        previous_latitude = scaled_latitude
        previous_longitude = scaled_longitude
    return "".join(encoded)


def _success_body(
    *,
    origin=ORIGIN,
    destination=DESTINATION,
    snap_distance=0.1,
    distance_kilometers=5.066,
):
    shape = _encode_polyline6(
        [
            (round(origin["longitude"], 6), round(origin["latitude"], 6)),
            (round(destination["longitude"], 6), round(destination["latitude"], 6)),
        ]
    )
    return {
        "trip": {
            "status": 0,
            "summary": {"length": distance_kilometers},
            "locations": [
                {
                    "lat": round(origin["latitude"], 6),
                    "lon": round(origin["longitude"], 6),
                    "distance": snap_distance,
                },
                {
                    "lat": round(destination["latitude"], 6),
                    "lon": round(destination["longitude"], 6),
                    "distance": snap_distance,
                },
            ],
            "legs": [{"shape": shape}],
        }
    }


@pytest.fixture
def api_client():
    app.dependency_overrides.clear()
    if hasattr(app.state, "routing_readiness"):
        del app.state.routing_readiness

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    if hasattr(app.state, "routing_readiness"):
        del app.state.routing_readiness


def _set_valhalla(app_client, handler):
    app.dependency_overrides[get_valhalla_client] = lambda: ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )
    app.dependency_overrides[get_settings] = lambda: Settings(
        routing_dataset_identifier="geofabrik-sri-lanka-261206"
    )


def test_route_response_contains_distance_snaps_and_geojson(api_client):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=_success_body())

    _set_valhalla(api_client, handler)
    response = api_client.post(
        "/api/v1/routing/route",
        json={"origin": ORIGIN, "destination": DESTINATION},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["distance_meters"] == 5066
    assert body["distance_kilometers"] == 5.066
    assert "time" not in body
    assert body["origin"] == ORIGIN
    assert body["destination"] == DESTINATION
    assert body["origin_snap_distance_meters"] < 1
    assert body["destination_snap_distance_meters"] < 1
    assert body["geometry"]["type"] == "LineString"
    assert body["geometry"]["coordinates"][0] == [
        round(ORIGIN["longitude"], 6),
        round(ORIGIN["latitude"], 6),
    ]
    assert body["geometry"]["coordinates"][-1] == [
        round(DESTINATION["longitude"], 6),
        round(DESTINATION["latitude"], 6),
    ]
    assert body["routing"] == {
        "engine": "Valhalla",
        "engine_version": None,
        "vehicle_profile": "auto",
        "objective": "shortest_road_distance",
        "shortest_requested": True,
        "hierarchy_pruning_disabled_requested": True,
        "configured_hierarchy_culling_limit_meters": 500000,
        "hierarchy_pruning_effective": None,
        "dataset_identifier": "geofabrik-sri-lanka-261206",
        "snap_distance_method": (
            "great-circle offset from requested coordinate to Valhalla "
            "correlated coordinate"
        ),
        "optimality_status": "unverified",
        "optimality_note": body["routing"]["optimality_note"],
    }

    payload = json.loads(requests[0].content)
    assert payload["costing"] == "auto"
    assert payload["costing_options"]["auto"]["shortest"] is True
    assert payload["costing_options"]["auto"]["disable_hierarchy_pruning"] is True
    assert "date_time" not in payload


@pytest.mark.parametrize(
    ("body", "error_code"),
    [
        ({"destination": DESTINATION}, "INVALID_COORDINATES"),
        (
            {
                "origin": {"latitude": 91.0, "longitude": 79.8},
                "destination": DESTINATION,
            },
            "INVALID_COORDINATES",
        ),
        (
            {
                "origin": {"latitude": "6.8", "longitude": 79.8},
                "destination": DESTINATION,
            },
            "INVALID_COORDINATES",
        ),
        (
            {
                "origin": {"latitude": 6.8, "longitude": 181},
                "destination": DESTINATION,
            },
            "INVALID_COORDINATES",
        ),
        (
            {
                "origin": {"latitude": float("nan"), "longitude": 79.8},
                "destination": DESTINATION,
            },
            "INVALID_COORDINATES",
        ),
        (
            {
                "origin": ORIGIN,
                "destination": DESTINATION,
                "costing": "auto",
            },
            "UNSUPPORTED_ROUTING_OPTIONS",
        ),
    ],
)
def test_route_rejects_invalid_coordinates_and_client_routing_options(
    api_client, body, error_code
):
    response = api_client.post(
        "/api/v1/routing/route",
        content=json.dumps(body),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == error_code


def test_route_rejects_coordinates_outside_supported_region_before_routing(api_client):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=_success_body())

    _set_valhalla(api_client, handler)
    response = api_client.post(
        "/api/v1/routing/route",
        json={
            "origin": ORIGIN,
            "destination": {"latitude": 0.0, "longitude": 0.0},
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "OUTSIDE_SUPPORTED_REGION"
    assert calls == []


def test_route_defines_identical_coordinates_as_invalid(api_client):
    response = api_client.post(
        "/api/v1/routing/route",
        json={"origin": ORIGIN, "destination": ORIGIN},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_COORDINATES"


def test_route_reports_dependency_timeout_and_connection_errors(api_client):
    def offline(request):
        raise httpx.ConnectError("private URL must not leak", request=request)

    _set_valhalla(api_client, offline)
    response = api_client.post(
        "/api/v1/routing/route",
        json={"origin": ORIGIN, "destination": DESTINATION},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ROUTING_UNAVAILABLE"
    assert "valhalla.test" not in response.text

    def timeout(request):
        raise httpx.ReadTimeout("private URL must not leak", request=request)

    _set_valhalla(api_client, timeout)
    response = api_client.post(
        "/api/v1/routing/route",
        json={"origin": ORIGIN, "destination": DESTINATION},
    )
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "ROUTING_TIMEOUT"


def test_route_derives_snap_offset_and_rejects_excessive_snapping(api_client):
    body = _success_body()
    body["trip"]["locations"][0].pop("distance")
    _set_valhalla(api_client, lambda _request: httpx.Response(200, json=body))
    response = api_client.post(
        "/api/v1/routing/route",
        json={"origin": ORIGIN, "destination": DESTINATION},
    )
    assert response.status_code == 200
    assert response.json()["origin_snap_distance_meters"] < 1
    assert response.json()["routing"]["snap_distance_method"].startswith(
        "great-circle offset"
    )

    body = _success_body()
    body["trip"]["locations"][0]["lat"] = 6.95
    _set_valhalla(api_client, lambda _request: httpx.Response(200, json=body))
    response = api_client.post(
        "/api/v1/routing/route",
        json={"origin": ORIGIN, "destination": DESTINATION},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EXCESSIVE_SNAPPING_DISTANCE"


def test_route_rejects_oversized_request_body(api_client):
    response = api_client.post(
        "/api/v1/routing/route",
        content=b" " * 8193,
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "REQUEST_TOO_LARGE"


def test_openapi_documents_route_request_and_structured_error_responses(api_client):
    schema = api_client.get("/openapi.json").json()
    operation = schema["paths"]["/api/v1/routing/route"]["post"]

    assert operation["requestBody"]["content"]["application/json"]["examples"][
        "verified-colombo-suburbs"
    ]["value"] == {
        "origin": {"latitude": 6.8699688, "longitude": 79.8882835},
        "destination": {"latitude": 6.8472783, "longitude": 79.9266082},
    }
    assert (
        operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        == "#/components/schemas/RouteResponse"
    )
    for status in ("404", "413", "422", "500", "502", "503", "504"):
        assert (
            operation["responses"][status]["content"]["application/json"]["schema"][
                "$ref"
            ]
            == "#/components/schemas/APIErrorResponse"
        )
