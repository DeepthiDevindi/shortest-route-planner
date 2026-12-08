import os

import pytest

from app.routing.valhalla import Coordinate, RoutingError, ValhallaClient

pytestmark = [
    pytest.mark.routing_integration,
    pytest.mark.skipif(
        os.environ.get("RUN_ROUTING_INTEGRATION") != "1",
        reason="Set RUN_ROUTING_INTEGRATION=1 to run live Valhalla tests.",
    ),
]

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
    ("colombo_fort", "nugegoda"),
    ("nugegoda", "maharagama"),
    ("maharagama", "piliyandala"),
    ("moratuwa", "colombo_fort"),
    ("colombo_fort", "kandy"),
    ("colombo_fort", "galle"),
    ("kurunegala", "anuradhapura"),
    ("nugegoda", "colombo_fort"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("origin", "destination"), ROUTES)
async def test_real_sri_lankan_route_has_distance_and_geometry(origin, destination):
    base_url = os.environ.get("VALHALLA_INTEGRATION_URL", "http://127.0.0.1:8002")
    client = ValhallaClient(base_url)
    result = await client.route(LOCATIONS[origin], LOCATIONS[destination])

    assert result.status == "ok"
    assert result.distance_meters > 0
    assert result.geometry
    assert result.metadata["shortest"] is True
    assert result.metadata["disable_hierarchy_pruning_requested"] is True


@pytest.mark.asyncio
async def test_location_outside_sri_lanka_network_is_not_given_fallback_distance():
    base_url = os.environ.get("VALHALLA_INTEGRATION_URL", "http://127.0.0.1:8002")
    client = ValhallaClient(base_url)
    outside_network = Coordinate(latitude=0.0, longitude=0.0)

    with pytest.raises(RoutingError) as error:
        await client.route(LOCATIONS["colombo_fort"], outside_network)
    assert error.value.code == "ROUTING_LIMIT_EXCEEDED"


@pytest.mark.asyncio
async def test_one_way_road_matches_independent_osm_distance_and_reverse_detour():
    base_url = os.environ.get("VALHALLA_INTEGRATION_URL", "http://127.0.0.1:8002")
    client = ValhallaClient(base_url)
    # OSM way 18598833, between nodes 3164313473 and 91030417.
    start = Coordinate(latitude=6.9232812, longitude=79.84563)
    end = Coordinate(latitude=6.9272155, longitude=79.8441735)

    forward = await client.route(start, end)
    reverse = await client.route(end, start)

    assert abs(forward.distance_meters - 466.38) <= 1
    assert reverse.distance_meters > forward.distance_meters * 3
    assert forward.metadata["shortest"] is True
    assert forward.metadata["disable_hierarchy_pruning_requested"] is True


@pytest.mark.asyncio
async def test_auto_costing_avoids_osm_motor_vehicle_prohibited_road():
    base_url = os.environ.get("VALHALLA_INTEGRATION_URL", "http://127.0.0.1:8002")
    client = ValhallaClient(base_url)
    # OSM way 116896784 is tagged motor_vehicle=no in the pinned PBF.
    start = Coordinate(latitude=6.9054683, longitude=79.8630392)
    end = Coordinate(latitude=6.9053488, longitude=79.8622503)
    prohibited_road_length_meters = 88.11

    forward = await client.route(start, end)
    reverse = await client.route(end, start)

    assert forward.distance_meters > prohibited_road_length_meters * 2
    assert reverse.distance_meters > prohibited_road_length_meters * 2
    assert forward.metadata["costing"] == "auto"
    assert forward.metadata["shortest"] is True
