import heapq
import math
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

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
    pytest.mark.skipif(
        not os.environ.get("VALHALLA_FIXTURE_URL"),
        reason="Start the isolated fixture and set VALHALLA_FIXTURE_URL.",
    ),
]

FIXTURE = Path(__file__).parents[1] / "fixtures" / "distance_only_network.osm"
FIXTURE_URL = os.environ.get("VALHALLA_FIXTURE_URL", "http://127.0.0.1:8003")
START = {"latitude": 6.9, "longitude": 79.9}
DESTINATION = {"latitude": 6.9, "longitude": 79.91}


def _graph_from_osm():
    root = ET.parse(FIXTURE).getroot()
    nodes = {
        node.attrib["id"]: (
            float(node.attrib["lat"]),
            float(node.attrib["lon"]),
        )
        for node in root.findall("node")
    }
    graph = {node_id: [] for node_id in nodes}
    for way in root.findall("way"):
        tags = {tag.attrib["k"]: tag.attrib["v"] for tag in way.findall("tag")}
        if tags.get("access") == "no" or tags.get("motor_vehicle") == "no":
            continue
        references = [node.attrib["ref"] for node in way.findall("nd")]
        speed = float(re.sub(r"[^0-9.]", "", tags.get("maxspeed", "50")))
        if speed <= 0:
            raise AssertionError("Fixture maxspeed must be positive.")
        for first, second in zip(references, references[1:], strict=False):
            distance = _haversine_meters(nodes[first], nodes[second])
            graph[first].append(
                (second, distance, distance / (speed / 3.6), way.attrib["id"])
            )
            one_way = tags.get("oneway", "").lower() in {"yes", "1", "true"}
            reverse_only = tags.get("oneway") == "-1"
            if not one_way and not reverse_only:
                graph[second].append(
                    (first, distance, distance / (speed / 3.6), way.attrib["id"])
                )
            if reverse_only:
                graph[second].append(
                    (first, distance, distance / (speed / 3.6), way.attrib["id"])
                )
    return nodes, graph


def _dijkstra(graph, start, destination, weight_index):
    queue = [(0.0, start, (), 0.0)]
    best = {start: 0.0}
    while queue:
        cost, node, ways, distance_total = heapq.heappop(queue)
        if node == destination:
            return cost, ways, distance_total
        if cost != best[node]:
            continue
        for next_node, distance, duration, way_id in graph[node]:
            next_cost = cost + (distance if weight_index == 1 else duration)
            if next_cost < best.get(next_node, math.inf):
                best[next_node] = next_cost
                heapq.heappush(
                    queue,
                    (
                        next_cost,
                        next_node,
                        ways + (way_id,),
                        distance_total + distance,
                    ),
                )
    return None, (), None


def _haversine_meters(first, second):
    lat1, lon1 = map(math.radians, first)
    lat2, lon2 = map(math.radians, second)
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 2 * 6_371_008.8 * math.asin(min(1.0, math.sqrt(haversine)))


def _route_payload(origin, destination, *, shortest=True):
    payload = {
        "locations": [
            {
                "lat": origin["latitude"],
                "lon": origin["longitude"],
                "type": "break",
                "radius": 1000,
            },
            {
                "lat": destination["latitude"],
                "lon": destination["longitude"],
                "type": "break",
                "radius": 1000,
            },
        ],
        "costing": "auto",
        "units": "kilometers",
        "costing_options": {"auto": {"shortest": shortest}},
    }
    if shortest:
        payload["costing_options"]["auto"]["disable_hierarchy_pruning"] = True
    return payload


def _set_live_dependencies(target_app: FastAPI):
    target_app.dependency_overrides[get_valhalla_client] = lambda: ValhallaClient(
        FIXTURE_URL
    )
    target_app.dependency_overrides[get_settings] = lambda: Settings(
        valhalla_max_distance_disable_hierarchy_culling_meters=500_000,
        routing_dataset_identifier="controlled-fixture",
    )


@pytest.mark.asyncio
async def test_controlled_shortest_option_matches_independent_distance_dijkstra():
    nodes, graph = _graph_from_osm()
    shortest_distance, shortest_ways, _ = _dijkstra(graph, "100", "105", 1)
    fastest_time, fastest_ways, fastest_road_distance = _dijkstra(
        graph, "100", "105", 2
    )

    assert shortest_ways == ("1000", "1000")
    assert fastest_ways == ("2000", "2000", "2000")
    assert shortest_distance < fastest_road_distance
    assert fastest_time > 0

    app.dependency_overrides.clear()
    _set_live_dependencies(app)
    origin = {"latitude": nodes["100"][0], "longitude": nodes["100"][1]}
    destination = {"latitude": nodes["105"][0], "longitude": nodes["105"][1]}
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as api:
            response = await api.post(
                "/api/v1/routing/route",
                json={"origin": origin, "destination": destination},
            )
        async with httpx.AsyncClient(base_url=FIXTURE_URL, timeout=20) as valhalla:
            faster = await valhalla.post(
                "/route",
                json=_route_payload(origin, destination, shortest=False),
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200, response.text
    api_distance = response.json()["distance_meters"]
    fastest_distance = round(faster.json()["trip"]["summary"]["length"] * 1000)
    assert abs(api_distance - shortest_distance) <= 3
    assert fastest_distance > api_distance
    route_coordinates = response.json()["geometry"]["coordinates"]
    assert any(
        abs(longitude - 79.905) < 0.00001 and abs(latitude - 6.9004) < 0.00001
        for longitude, latitude in route_coordinates
    )


@pytest.mark.asyncio
async def test_controlled_one_way_distance_and_reverse_legal_detour_match_dijkstra():
    nodes, graph = _graph_from_osm()
    _, forward_ways, expected_forward = _dijkstra(graph, "105", "106", 1)
    _, reverse_ways, expected_reverse = _dijkstra(graph, "106", "105", 1)
    assert forward_ways == ("3000",)
    assert reverse_ways == ("3001", "3001")

    app.dependency_overrides.clear()
    _set_live_dependencies(app)
    endpoints = [
        ("105", "106", expected_forward),
        ("106", "105", expected_reverse),
    ]
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as api:
            results = []
            for start, end, expected in endpoints:
                response = await api.post(
                    "/api/v1/routing/route",
                    json={
                        "origin": {
                            "latitude": nodes[start][0],
                            "longitude": nodes[start][1],
                        },
                        "destination": {
                            "latitude": nodes[end][0],
                            "longitude": nodes[end][1],
                        },
                    },
                )
                assert response.status_code == 200, response.text
                results.append((response.json()["distance_meters"], expected))
    finally:
        app.dependency_overrides.clear()

    assert all(abs(actual - expected) <= 1 for actual, expected in results)
    assert results[1][0] > results[0][0]


@pytest.mark.asyncio
async def test_controlled_disconnected_component_returns_route_not_found():
    nodes, graph = _graph_from_osm()
    expected, _, _ = _dijkstra(graph, "100", "300", 1)
    assert expected is None

    app.dependency_overrides.clear()
    _set_live_dependencies(app)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as api:
            response = await api.post(
                "/api/v1/routing/route",
                json={
                    "origin": {
                        "latitude": nodes["100"][0],
                        "longitude": nodes["100"][1],
                    },
                    "destination": {
                        "latitude": nodes["300"][0],
                        "longitude": nodes["300"][1],
                    },
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ROUTE_NOT_FOUND"


@pytest.mark.asyncio
async def test_native_matrix_fixture_matches_pairwise_distance_and_one_way_behavior():
    nodes, _ = _graph_from_osm()
    locations = [
        {
            "lat": nodes["100"][0],
            "lon": nodes["100"][1],
        },
        {
            "lat": nodes["105"][0],
            "lon": nodes["105"][1],
        },
        {
            "lat": nodes["106"][0],
            "lon": nodes["106"][1],
        },
    ]
    payload = {
        "sources": locations,
        "targets": locations,
        "costing": "auto",
        "units": "kilometers",
        "costing_options": {
            "auto": {
                "shortest": True,
                "disable_hierarchy_pruning": True,
            }
        },
    }
    async with httpx.AsyncClient(
        base_url=FIXTURE_URL,
        timeout=20,
    ) as client:
        response = await client.post("/sources_to_targets", json=payload)

    assert response.status_code == 200, response.text
    body = response.json()
    matrix = body["sources_to_targets"]
    assert abs(round(matrix[0][1]["distance"] * 1000) - 1550) <= 3
    assert abs(round(matrix[1][2]["distance"] * 1000) - 347) <= 1
    assert abs(round(matrix[2][1]["distance"] * 1000) - 347) <= 1
