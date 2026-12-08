import math
from collections.abc import Sequence

from app.routing.valhalla import RoutingError

POLYLINE6_PRECISION = 1_000_000
MAX_GEOMETRY_POINTS = 50_000


def decode_polyline6(encoded: str) -> list[tuple[float, float]]:
    if not encoded or len(encoded) > MAX_GEOMETRY_POINTS * 12:
        raise RoutingError(
            "INVALID_ROUTING_RESPONSE", "Valhalla returned invalid route geometry."
        )

    latitude = 0
    longitude = 0
    index = 0
    coordinates: list[tuple[float, float]] = []
    while index < len(encoded):
        latitude_delta, index = _decode_component(encoded, index)
        longitude_delta, index = _decode_component(encoded, index)
        latitude += latitude_delta
        longitude += longitude_delta
        lat = latitude / POLYLINE6_PRECISION
        lon = longitude / POLYLINE6_PRECISION
        if (
            not math.isfinite(lat)
            or not math.isfinite(lon)
            or not (-90 <= lat <= 90 and -180 <= lon <= 180)
        ):
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla returned out-of-range route coordinates.",
            )
        coordinate = (lon, lat)
        if not coordinates or coordinate != coordinates[-1]:
            coordinates.append(coordinate)
        if len(coordinates) > MAX_GEOMETRY_POINTS:
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla route geometry exceeds the supported size.",
            )

    if len(coordinates) < 2:
        raise RoutingError(
            "MISSING_ROUTE_GEOMETRY",
            "Valhalla route geometry must contain at least two distinct points.",
        )
    return coordinates


def combine_polyline6(shapes: Sequence[str]) -> list[tuple[float, float]]:
    coordinates: list[tuple[float, float]] = []
    for shape in shapes:
        leg = decode_polyline6(shape)
        if coordinates and coordinates[-1] == leg[0]:
            coordinates.extend(leg[1:])
        else:
            coordinates.extend(leg)
        if len(coordinates) > MAX_GEOMETRY_POINTS:
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla route geometry exceeds the supported size.",
            )
    if len(coordinates) < 2:
        raise RoutingError(
            "MISSING_ROUTE_GEOMETRY",
            "Valhalla route geometry must contain at least two distinct points.",
        )
    return coordinates


def great_circle_distance_meters(
    first: tuple[float, float], second: tuple[float, float]
) -> float:
    lon1, lat1 = first
    lon2, lat2 = second
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    haversine = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * 6_371_008.8 * math.asin(min(1.0, math.sqrt(haversine)))


def _decode_component(encoded: str, index: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        if index >= len(encoded) or shift > 60:
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla returned malformed encoded route geometry.",
            )
        value = ord(encoded[index]) - 63
        index += 1
        if value < 0 or value > 63:
            raise RoutingError(
                "INVALID_ROUTING_RESPONSE",
                "Valhalla returned malformed encoded route geometry.",
            )
        result |= (value & 0x1F) << shift
        if value < 0x20:
            break
        shift += 5
    delta = ~(result >> 1) if result & 1 else result >> 1
    return delta, index
