import asyncio
import json
import math
from contextlib import asynccontextmanager
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, AsyncIterator

import httpx
from pydantic import BaseModel, ConfigDict, Field

EARTH_RADIUS_METERS = 6_371_008.8


class Coordinate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    latitude: float = Field(strict=True, ge=-90, le=90)
    longitude: float = Field(strict=True, ge=-180, le=180)


class RoutingError(Exception):
    def __init__(self, code: str, message: str, *, status_code: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class RouteResult:
    distance_meters: int
    geometry: tuple[str, ...]
    geometry_format: str
    status: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class RoutingReadiness:
    available: bool
    version: str | None = None
    reason: str | None = None


class ValhallaClient:
    def __init__(
        self,
        base_url: str,
        *,
        connect_timeout_seconds: float = 2.0,
        read_timeout_seconds: float = 15.0,
        request_timeout_seconds: float = 20.0,
        max_snap_distance_meters: float = 1000.0,
        transport: httpx.AsyncBaseTransport | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(
            connect=connect_timeout_seconds,
            read=read_timeout_seconds,
            write=connect_timeout_seconds,
            pool=connect_timeout_seconds,
        )
        self._request_timeout_seconds = request_timeout_seconds
        self._max_snap_distance_meters = max_snap_distance_meters
        self._transport = transport
        self._http_client = http_client

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._http_client is not None:
            yield self._http_client
            return
        async with httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            transport=self._transport,
        ) as client:
            yield client

    async def readiness(self) -> RoutingReadiness:
        location = Coordinate(latitude=6.9337271, longitude=79.8500803)
        try:
            async with asyncio.timeout(self._request_timeout_seconds):
                async with self._client() as client:
                    status_response = await client.get("/status")
                    status_response.raise_for_status()
                    status_data = status_response.json()
                    if not isinstance(status_data, dict):
                        return RoutingReadiness(
                            False, reason="Valhalla status response was not an object."
                        )
                    version = status_data.get("version")
                    if not isinstance(version, str) or not version:
                        return RoutingReadiness(
                            False, reason="Valhalla status omitted version."
                        )

                    locate_response = await client.get(
                        "/locate",
                        params={
                            "json": json.dumps(
                                {
                                    "locations": [
                                        {
                                            "lat": location.latitude,
                                            "lon": location.longitude,
                                        }
                                    ]
                                },
                                separators=(",", ":"),
                            )
                        },
                    )
                    locate_response.raise_for_status()
                    locate_data = locate_response.json()
                    if (
                        not isinstance(locate_data, list)
                        or not locate_data
                        or not isinstance(locate_data[0], dict)
                        or not locate_data[0].get("edges")
                    ):
                        return RoutingReadiness(
                            False,
                            version=version,
                            reason=(
                                "Valhalla has no routable road edge near Colombo Fort."
                            ),
                        )
                    return RoutingReadiness(True, version=version)
        except TimeoutError:
            return RoutingReadiness(
                False, reason="Valhalla readiness request timed out."
            )
        except httpx.TimeoutException:
            return RoutingReadiness(
                False, reason="Valhalla readiness request timed out."
            )
        except httpx.HTTPStatusError as exc:
            return RoutingReadiness(
                False,
                reason=f"Valhalla returned HTTP {exc.response.status_code}.",
            )
        except (httpx.RequestError, ValueError):
            return RoutingReadiness(
                False,
                reason="Valhalla is unavailable or returned invalid readiness data.",
            )

    async def route(self, origin: Coordinate, destination: Coordinate) -> RouteResult:
        if origin == destination:
            raise RoutingError(
                "IDENTICAL_COORDINATES",
                "Origin and destination must be different.",
                status_code=422,
            )

        payload = {
            "locations": [
                _route_location(origin, self._max_snap_distance_meters),
                _route_location(destination, self._max_snap_distance_meters),
            ],
            "costing": "auto",
            "costing_options": {
                "auto": {
                    "shortest": True,
                    "disable_hierarchy_pruning": True,
                }
            },
            "units": "kilometers",
        }

        try:
            async with asyncio.timeout(self._request_timeout_seconds):
                async with self._client() as client:
                    response = await client.post("/route", json=payload)
        except TimeoutError as exc:
            raise RoutingError(
                "ROUTING_TIMEOUT", "Valhalla route request timed out.", status_code=504
            ) from exc
        except httpx.TimeoutException as exc:
            raise RoutingError(
                "ROUTING_TIMEOUT", "Valhalla route request timed out.", status_code=504
            ) from exc
        except httpx.RequestError as exc:
            raise RoutingError(
                "ROUTING_UNAVAILABLE",
                "Unable to connect to Valhalla.",
                status_code=503,
            ) from exc

        if response.status_code >= 500:
            raise RoutingError(
                "ROUTING_UNAVAILABLE",
                f"Valhalla returned HTTP {response.status_code}.",
                status_code=503,
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE", "Valhalla returned invalid JSON."
            ) from exc

        if response.status_code >= 400:
            error_code = body.get("error_code") if isinstance(body, dict) else None
            if error_code == 171:
                raise RoutingError(
                    "LOCATION_NOT_ROUTABLE",
                    "No suitable routable road was found near an endpoint.",
                    status_code=422,
                )
            if error_code == 442:
                raise RoutingError(
                    "ROUTE_NOT_FOUND",
                    "Valhalla could not find a connected road route.",
                    status_code=404,
                )
            if error_code == 154:
                raise RoutingError(
                    "ROUTING_LIMIT_EXCEEDED",
                    "Valhalla's maximum route-distance limit was exceeded.",
                    status_code=422,
                )
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla rejected the route request.",
                status_code=502,
            )

        return _parse_route_response(
            body,
            origin=origin,
            destination=destination,
            max_snap_distance_meters=self._max_snap_distance_meters,
        )


def _route_location(coordinate: Coordinate, radius_meters: float) -> dict[str, Any]:
    return {
        "lat": coordinate.latitude,
        "lon": coordinate.longitude,
        "type": "break",
        "radius": radius_meters,
    }


def _parse_route_response(
    body: Any,
    *,
    origin: Coordinate,
    destination: Coordinate,
    max_snap_distance_meters: float,
) -> RouteResult:
    if not isinstance(body, dict):
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE", "Valhalla response is not an object."
        )
    trip = body.get("trip")
    if not isinstance(trip, dict):
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE", "Valhalla response omitted trip data."
        )
    route_status = trip.get("status")
    if isinstance(route_status, bool) or not isinstance(route_status, int):
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE", "Valhalla returned an invalid route status."
        )
    if route_status != 0:
        if route_status == 171:
            raise RoutingError(
                "LOCATION_NOT_ROUTABLE",
                "No suitable routable road was found near an endpoint.",
                status_code=422,
            )
        raise RoutingError(
            "ROUTE_NOT_FOUND",
            "Valhalla could not find a connected road route.",
            status_code=404,
        )

    summary = trip.get("summary")
    if not isinstance(summary, dict):
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE", "Valhalla response omitted route summary."
        )
    length_kilometers = summary.get("length")
    if (
        isinstance(length_kilometers, bool)
        or not isinstance(length_kilometers, (float, int))
        or not math.isfinite(length_kilometers)
        or length_kilometers < 0
    ):
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE",
            "Valhalla response omitted a valid route distance.",
        )

    legs = trip.get("legs")
    if not isinstance(legs, list) or not legs:
        raise RoutingError(
            "MISSING_ROUTE_GEOMETRY", "Valhalla response omitted route geometry."
        )
    shapes = tuple(leg.get("shape") if isinstance(leg, dict) else None for leg in legs)
    if any(not isinstance(shape, str) or not shape for shape in shapes):
        raise RoutingError(
            "MISSING_ROUTE_GEOMETRY", "Valhalla response omitted route geometry."
        )

    locations = trip.get("locations")
    if not isinstance(locations, list) or len(locations) != 2:
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE", "Valhalla response omitted snapped endpoints."
        )
    snap_distances = []
    snapped_coordinates = []
    for requested, snapped in zip((origin, destination), locations, strict=True):
        if not isinstance(snapped, dict):
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla returned an invalid snapped endpoint.",
            )
        lat, lon = snapped.get("lat"), snapped.get("lon")
        if (
            isinstance(lat, bool)
            or isinstance(lon, bool)
            or not isinstance(lat, (int, float))
            or not isinstance(lon, (int, float))
            or not math.isfinite(lat)
            or not math.isfinite(lon)
            or not -90 <= lat <= 90
            or not -180 <= lon <= 180
        ):
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla returned invalid snapped coordinates.",
            )
        snap_distance = _great_circle_distance(
            requested.latitude,
            requested.longitude,
            float(lat),
            float(lon),
        )
        if snap_distance > max_snap_distance_meters:
            raise RoutingError(
                "EXCESSIVE_SNAPPING_DISTANCE",
                "A route endpoint snapped farther than the configured limit.",
                status_code=422,
            )
        snap_distances.append(snap_distance)
        snapped_coordinates.append({"latitude": float(lat), "longitude": float(lon)})

    if length_kilometers == 0:
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE",
            "Valhalla returned a zero distance for distinct endpoints.",
        )
    try:
        rounded_distance_meters = int(
            (Decimal(str(length_kilometers)) * 1000).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
    except (InvalidOperation, ValueError, OverflowError) as exc:
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE",
            "Valhalla returned an invalid route distance.",
        ) from exc
    if rounded_distance_meters <= 0:
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE",
            "Valhalla distance is below the supported integer-metre precision.",
        )
    return RouteResult(
        distance_meters=rounded_distance_meters,
        geometry=shapes,
        geometry_format="polyline6",
        status="ok",
        metadata={
            "costing": "auto",
            "shortest": True,
            "disable_hierarchy_pruning_requested": True,
            "reported_distance_kilometers": float(length_kilometers),
            "integer_conversion": "decimal half-up from Valhalla's kilometre summary",
            "snap_distance_limit_meters": max_snap_distance_meters,
            "snap_distance_method": (
                "great-circle offset from requested coordinate to Valhalla "
                "correlated coordinate"
            ),
            "endpoint_snap_distances_meters": snap_distances,
            "snapped_coordinates": snapped_coordinates,
            "valhalla_status": trip.get("status"),
            "optimality": "unverified",
        },
    )


def _great_circle_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    haversine = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_METERS * math.asin(min(1.0, math.sqrt(haversine)))
