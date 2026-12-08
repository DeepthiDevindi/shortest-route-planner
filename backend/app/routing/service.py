import logging
import time

from app.routing.geometry import combine_polyline6, great_circle_distance_meters
from app.routing.schemas import (
    GeoJSONLineString,
    RouteResponse,
    RoutingMetadata,
)
from app.routing.valhalla import Coordinate, RoutingError, ValhallaClient

logger = logging.getLogger(__name__)

SRI_LANKA_BOUNDS = {
    "min_latitude": 5.5,
    "max_latitude": 10.1,
    "min_longitude": 79.3,
    "max_longitude": 82.1,
}
ROUTE_GEOMETRY_ENDPOINT_TOLERANCE_METERS = 100.0


class RouteService:
    def __init__(
        self,
        valhalla: ValhallaClient,
        *,
        dataset_identifier: str | None,
        hierarchy_culling_limit_meters: int,
    ) -> None:
        self._valhalla = valhalla
        self._dataset_identifier = dataset_identifier
        self._hierarchy_culling_limit_meters = hierarchy_culling_limit_meters

    async def route(
        self,
        origin: Coordinate,
        destination: Coordinate,
        *,
        engine_version: str | None,
    ) -> RouteResponse:
        if origin == destination:
            raise RoutingError(
                "INVALID_COORDINATES",
                "Origin and destination must be different.",
                status_code=422,
            )
        for coordinate in (origin, destination):
            if not _is_in_supported_bounds(coordinate):
                raise RoutingError(
                    "OUTSIDE_SUPPORTED_REGION",
                    "The coordinate is outside the currently supported "
                    "Sri Lanka region.",
                    status_code=422,
                )

        started = time.perf_counter()
        try:
            result = await self._valhalla.route(origin, destination)
            coordinates = combine_polyline6(result.geometry)
            snapped = result.metadata["snapped_coordinates"]
            snap_distances = result.metadata["endpoint_snap_distances_meters"]
            snapped_origin = Coordinate.model_validate(snapped[0])
            snapped_destination = Coordinate.model_validate(snapped[1])
            origin_snap_distance = float(snap_distances[0])
            destination_snap_distance = float(snap_distances[1])
            if (
                great_circle_distance_meters(
                    (coordinates[0][0], coordinates[0][1]),
                    (snapped_origin.longitude, snapped_origin.latitude),
                )
                > ROUTE_GEOMETRY_ENDPOINT_TOLERANCE_METERS
                or great_circle_distance_meters(
                    (coordinates[-1][0], coordinates[-1][1]),
                    (snapped_destination.longitude, snapped_destination.latitude),
                )
                > ROUTE_GEOMETRY_ENDPOINT_TOLERANCE_METERS
            ):
                raise RoutingError(
                    "INVALID_ROUTING_RESPONSE",
                    "Route geometry endpoints do not match the snapped locations.",
                )
            response = RouteResponse(
                origin=origin,
                destination=destination,
                snapped_origin=snapped_origin,
                snapped_destination=snapped_destination,
                origin_snap_distance_meters=origin_snap_distance,
                destination_snap_distance_meters=destination_snap_distance,
                distance_meters=result.distance_meters,
                distance_kilometers=result.distance_meters / 1000,
                geometry=GeoJSONLineString(coordinates=coordinates),
                routing=RoutingMetadata(
                    engine_version=engine_version,
                    dataset_identifier=self._dataset_identifier,
                    configured_hierarchy_culling_limit_meters=self._hierarchy_culling_limit_meters,
                    snap_distance_method=result.metadata["snap_distance_method"],
                    optimality_note=(
                        "Valhalla distance-only costing and shortest-route options "
                        "were requested. Global road-level optimality is not verified; "
                        "the effective hierarchy-pruning state is not returned by "
                        "Valhalla. Culling may apply beyond the configured "
                        "service limit."
                    ),
                ),
            )
        except RoutingError as exc:
            logger.warning(
                "route_request_failed",
                extra={
                    "routing_error_code": exc.code,
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                },
            )
            raise

        logger.info(
            "route_request_completed",
            extra={
                "distance_meters": response.distance_meters,
                "geometry_points": len(response.geometry.coordinates),
                "duration_ms": round((time.perf_counter() - started) * 1000),
                "optimality_status": response.routing.optimality_status,
            },
        )
        return response


def _is_in_supported_bounds(coordinate: Coordinate) -> bool:
    return (
        SRI_LANKA_BOUNDS["min_latitude"]
        <= coordinate.latitude
        <= SRI_LANKA_BOUNDS["max_latitude"]
        and SRI_LANKA_BOUNDS["min_longitude"]
        <= coordinate.longitude
        <= SRI_LANKA_BOUNDS["max_longitude"]
    )
