import json

import httpx
import pytest
from pydantic import ValidationError

from app.routing.valhalla import (
    Coordinate,
    RoutingError,
    ValhallaClient,
    _parse_route_response,
)

ORIGIN = Coordinate(latitude=6.9337271, longitude=79.8500803)
DESTINATION = Coordinate(latitude=6.8699688, longitude=79.8882835)


def _success_body(length=4.25):
    return {
        "trip": {
            "status": 0,
            "status_message": "Found route between points",
            "summary": {"length": length},
            "locations": [
                {"lat": ORIGIN.latitude, "lon": ORIGIN.longitude, "distance": 0},
                {
                    "lat": DESTINATION.latitude,
                    "lon": DESTINATION.longitude,
                    "distance": 0,
                },
            ],
            "legs": [{"shape": "encoded-polyline6"}],
        }
    }


def test_coordinate_validation_rejects_out_of_range_and_missing_values():
    with pytest.raises(ValidationError):
        Coordinate(latitude=90.1, longitude=79.0)
    with pytest.raises(ValidationError):
        Coordinate(latitude=6.9)
    with pytest.raises(ValidationError):
        Coordinate(latitude=6.9, longitude="79.0")
    with pytest.raises(ValidationError):
        Coordinate(latitude=float("nan"), longitude=79.0)
    with pytest.raises(ValidationError):
        Coordinate(latitude=6.9, longitude=float("inf"))


def test_parses_distance_in_kilometers_to_integer_meters_and_geometry():
    result = _parse_route_response(
        _success_body(4.251),
        origin=ORIGIN,
        destination=DESTINATION,
        max_snap_distance_meters=1000,
    )
    assert result.distance_meters == 4251
    assert result.geometry == ("encoded-polyline6",)
    assert result.geometry_format == "polyline6"
    assert result.status == "ok"
    assert result.metadata["shortest"] is True
    assert result.metadata["optimality"] == "unverified"


def test_distance_conversion_uses_decimal_half_up_and_rejects_zero_metres():
    rounded = _parse_route_response(
        _success_body(0.0015),
        origin=ORIGIN,
        destination=DESTINATION,
        max_snap_distance_meters=1000,
    )
    assert rounded.distance_meters == 2

    with pytest.raises(RoutingError) as error:
        _parse_route_response(
            _success_body(0.0004),
            origin=ORIGIN,
            destination=DESTINATION,
            max_snap_distance_meters=1000,
        )
    assert error.value.code == "INVALID_ROUTING_RESPONSE"


def test_missing_distance_is_explicit_error():
    body = _success_body()
    del body["trip"]["summary"]["length"]
    with pytest.raises(RoutingError, match="distance"):
        _parse_route_response(
            body,
            origin=ORIGIN,
            destination=DESTINATION,
            max_snap_distance_meters=1000,
        )


def test_missing_geometry_is_explicit_error():
    body = _success_body()
    body["trip"]["legs"][0].pop("shape")
    with pytest.raises(RoutingError, match="geometry"):
        _parse_route_response(
            body,
            origin=ORIGIN,
            destination=DESTINATION,
            max_snap_distance_meters=1000,
        )


def test_rejects_excessive_coordinate_snap():
    body = _success_body()
    body["trip"]["locations"][0]["lat"] = 6.95
    with pytest.raises(RoutingError) as error:
        _parse_route_response(
            body,
            origin=ORIGIN,
            destination=DESTINATION,
            max_snap_distance_meters=1000,
        )
    assert error.value.code == "EXCESSIVE_SNAPPING_DISTANCE"


def test_missing_snapped_endpoints_are_invalid_response():
    body = _success_body()
    body["trip"].pop("locations")
    with pytest.raises(RoutingError) as error:
        _parse_route_response(
            body,
            origin=ORIGIN,
            destination=DESTINATION,
            max_snap_distance_meters=1000,
        )
    assert error.value.code == "INVALID_ROUTING_RESPONSE"


def test_snap_offset_is_derived_and_its_method_is_explicit():
    body = _success_body()
    body["trip"]["locations"][0].pop("distance")
    result = _parse_route_response(
        body,
        origin=ORIGIN,
        destination=DESTINATION,
        max_snap_distance_meters=1000,
    )
    assert result.metadata["endpoint_snap_distances_meters"][0] < 1
    assert result.metadata["snap_distance_method"].startswith("great-circle offset")


def test_excessive_geodesic_snap_offset_is_rejected():
    body = _success_body()
    body["trip"]["locations"][0].pop("distance")
    body["trip"]["locations"][0]["lat"] = 6.95
    with pytest.raises(RoutingError) as error:
        _parse_route_response(
            body,
            origin=ORIGIN,
            destination=DESTINATION,
            max_snap_distance_meters=1000,
        )
    assert error.value.code == "EXCESSIVE_SNAPPING_DISTANCE"


@pytest.mark.asyncio
async def test_route_request_uses_distance_only_costing_and_returns_geometry():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=_success_body())

    client = ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )
    result = await client.route(ORIGIN, DESTINATION)
    payload = json.loads(requests[0].content)
    assert requests[0].url.path == "/route"
    assert payload["costing"] == "auto"
    assert payload["costing_options"]["auto"] == {
        "shortest": True,
        "disable_hierarchy_pruning": True,
    }
    assert "date_time" not in payload
    assert result.distance_meters == 4250


@pytest.mark.asyncio
async def test_identical_coordinates_fail_without_calling_valhalla():
    client = ValhallaClient("http://valhalla.test")
    with pytest.raises(RoutingError) as error:
        await client.route(ORIGIN, ORIGIN)
    assert error.value.code == "IDENTICAL_COORDINATES"


@pytest.mark.asyncio
async def test_connection_failure_is_not_replaced_with_distance():
    def handler(request):
        raise httpx.ConnectError("offline", request=request)

    client = ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(RoutingError) as error:
        await client.route(ORIGIN, DESTINATION)
    assert error.value.code == "ROUTING_UNAVAILABLE"


@pytest.mark.asyncio
async def test_request_timeout_is_explicit():
    def handler(request):
        raise httpx.ReadTimeout("timed out", request=request)

    client = ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(RoutingError) as error:
        await client.route(ORIGIN, DESTINATION)
    assert error.value.code == "ROUTING_TIMEOUT"


@pytest.mark.asyncio
async def test_unroutable_endpoint_is_not_replaced_with_distance():
    def handler(_request):
        return httpx.Response(
            200,
            json={
                "trip": {
                    "status": 171,
                    "status_message": "No suitable edges near location",
                }
            },
        )

    client = ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(RoutingError) as error:
        await client.route(ORIGIN, DESTINATION)
    assert error.value.code == "LOCATION_NOT_ROUTABLE"


@pytest.mark.asyncio
async def test_unreachable_connected_locations_return_route_not_found():
    def handler(_request):
        return httpx.Response(
            200,
            json={
                "trip": {
                    "status": 442,
                    "status_message": "No path found",
                }
            },
        )

    client = ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(RoutingError) as error:
        await client.route(ORIGIN, DESTINATION)
    assert error.value.code == "ROUTE_NOT_FOUND"


@pytest.mark.asyncio
async def test_invalid_json_and_http_error_are_explicit():
    def invalid_json(_request):
        return httpx.Response(200, content=b"not-json")

    client = ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(invalid_json),
    )
    with pytest.raises(RoutingError) as error:
        await client.route(ORIGIN, DESTINATION)
    assert error.value.code == "INVALID_ROUTING_RESPONSE"

    def rejected(_request):
        return httpx.Response(400, json={"error_code": 442, "error": "No route"})

    client = ValhallaClient(
        "http://valhalla.test",
        transport=httpx.MockTransport(rejected),
    )
    with pytest.raises(RoutingError) as error:
        await client.route(ORIGIN, DESTINATION)
    assert error.value.code == "ROUTE_NOT_FOUND"
