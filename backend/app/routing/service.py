import asyncio
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass

from app.routing.geometry import combine_polyline6, great_circle_distance_meters
from app.routing.schemas import (
    GeoJSONLineString,
    MatrixRequest,
    MatrixResponse,
    MatrixRoutingMetadata,
    RouteResponse,
    RoutingMetadata,
    UnreachablePair,
    UnresolvedPair,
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


@dataclass(frozen=True)
class MatrixCacheKey:
    origin_latitude: float
    origin_longitude: float
    destination_latitude: float
    destination_longitude: float
    dataset_identifier: str | None
    engine_version: str | None
    culling_limit_meters: int
    max_snap_distance_meters: float


class BoundedMatrixCache:
    def __init__(self, *, max_entries: int, ttl_seconds: float) -> None:
        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds
        self._entries: OrderedDict[MatrixCacheKey, tuple[float, int]] = OrderedDict()

    def get(self, key: MatrixCacheKey) -> int | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, distance = entry
        if expires_at <= time.monotonic():
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return distance

    def set(self, key: MatrixCacheKey, distance_meters: int) -> None:
        self._entries[key] = (
            time.monotonic() + self._ttl_seconds,
            distance_meters,
        )
        self._entries.move_to_end(key)
        while len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)

    def clear(self) -> None:
        self._entries.clear()


class MatrixService:
    def __init__(
        self,
        valhalla: ValhallaClient,
        *,
        dataset_identifier: str | None,
        hierarchy_culling_limit_meters: int,
        max_snap_distance_meters: float,
        max_concurrency: int = 4,
        request_timeout_seconds: float = 60.0,
        cache_max_entries: int = 256,
        cache_ttl_seconds: float = 300.0,
    ) -> None:
        self._valhalla = valhalla
        self._dataset_identifier = dataset_identifier
        self._hierarchy_culling_limit_meters = hierarchy_culling_limit_meters
        self._max_snap_distance_meters = max_snap_distance_meters
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._request_timeout_seconds = request_timeout_seconds
        self._cache = BoundedMatrixCache(
            max_entries=cache_max_entries,
            ttl_seconds=cache_ttl_seconds,
        )
        self.cache_hits = 0
        self.cache_misses = 0

    async def calculate(
        self,
        payload: MatrixRequest,
        *,
        engine_version: str | None,
    ) -> MatrixResponse:
        locations = [payload.start, *payload.destinations]
        location_ids = [location.id for location in locations]
        if len(location_ids) != len(set(location_ids)):
            raise RoutingError(
                "DUPLICATE_LOCATION_IDS",
                "Location IDs must be unique.",
                status_code=422,
            )

        for location in locations:
            coordinate = Coordinate(
                latitude=location.latitude,
                longitude=location.longitude,
            )
            if not _is_in_supported_bounds(coordinate):
                raise RoutingError(
                    "OUTSIDE_SUPPORTED_REGION",
                    "A matrix coordinate is outside the currently supported "
                    "Sri Lanka region.",
                    status_code=422,
                )

        size = len(locations)
        distance_matrix: list[list[int | None]] = [
            [None for _ in range(size)] for _ in range(size)
        ]
        pair_status_matrix: list[list[str]] = [
            ["diagonal" for _ in range(size)] for _ in range(size)
        ]
        unreachable_pairs: list[UnreachablePair] = []
        unresolved_pairs: list[UnresolvedPair] = []

        async def calculate_pair(
            source_index: int,
            target_index: int,
        ) -> tuple[
            int, int, int | None, str, UnreachablePair | None, UnresolvedPair | None
        ]:
            async with self._semaphore:
                source = locations[source_index]
                target = locations[target_index]

                if source_index == target_index:
                    return source_index, target_index, 0, "diagonal", None, None

                if (
                    source.latitude == target.latitude
                    and source.longitude == target.longitude
                ):
                    return (
                        source_index,
                        target_index,
                        0,
                        "identical_coordinates",
                        None,
                        None,
                    )

                key = MatrixCacheKey(
                    origin_latitude=source.latitude,
                    origin_longitude=source.longitude,
                    destination_latitude=target.latitude,
                    destination_longitude=target.longitude,
                    dataset_identifier=self._dataset_identifier,
                    engine_version=engine_version,
                    culling_limit_meters=self._hierarchy_culling_limit_meters,
                    max_snap_distance_meters=self._max_snap_distance_meters,
                )
                cached = self._cache.get(key)
                if cached is not None:
                    self.cache_hits += 1
                    return source_index, target_index, cached, "ok", None, None

                self.cache_misses += 1
                try:
                    result = await self._valhalla.route(
                        Coordinate(
                            latitude=source.latitude,
                            longitude=source.longitude,
                        ),
                        Coordinate(
                            latitude=target.latitude,
                            longitude=target.longitude,
                        ),
                    )
                except RoutingError as exc:
                    if exc.code == "ROUTE_NOT_FOUND":
                        unreachable = UnreachablePair(
                            from_id=source.id,
                            to_id=target.id,
                            status="unreachable",
                            reason="No connected road route was found.",
                        )
                        return (
                            source_index,
                            target_index,
                            None,
                            "unreachable",
                            unreachable,
                            None,
                        )
                    if exc.code == "LOCATION_NOT_ROUTABLE":
                        unreachable = UnreachablePair(
                            from_id=source.id,
                            to_id=target.id,
                            status="location_not_routable",
                            reason="No routable road was found near an endpoint.",
                        )
                        return (
                            source_index,
                            target_index,
                            None,
                            "location_not_routable",
                            unreachable,
                            None,
                        )
                    if exc.code == "EXCESSIVE_SNAPPING_DISTANCE":
                        unreachable = UnreachablePair(
                            from_id=source.id,
                            to_id=target.id,
                            status="excessive_snapping",
                            reason="The endpoint snap exceeds the configured limit.",
                        )
                        return (
                            source_index,
                            target_index,
                            None,
                            "excessive_snapping",
                            unreachable,
                            None,
                        )
                    if exc.code == "ROUTING_LIMIT_EXCEEDED":
                        unresolved = UnresolvedPair(
                            from_id=source.id,
                            to_id=target.id,
                            status="routing_limit_exceeded",
                            reason="Valhalla's routing-distance limit was exceeded.",
                        )
                        return (
                            source_index,
                            target_index,
                            None,
                            "routing_limit_exceeded",
                            None,
                            unresolved,
                        )
                    if exc.code in {
                        "ROUTING_TIMEOUT",
                        "ROUTING_UNAVAILABLE",
                        "INVALID_ROUTING_RESPONSE",
                    }:
                        raise
                    unresolved = UnresolvedPair(
                        from_id=source.id,
                        to_id=target.id,
                        status="invalid_routing_response",
                        reason=f"Routing could not produce a valid result: {exc.code}.",
                    )
                    return (
                        source_index,
                        target_index,
                        None,
                        "invalid_routing_response",
                        None,
                        unresolved,
                    )

                self._cache.set(key, result.distance_meters)
                return (
                    source_index,
                    target_index,
                    result.distance_meters,
                    "ok",
                    None,
                    None,
                )

        tasks = [
            asyncio.create_task(calculate_pair(source_index, target_index))
            for source_index in range(size)
            for target_index in range(size)
        ]
        try:
            async with asyncio.timeout(self._request_timeout_seconds):
                results = await asyncio.gather(*tasks)
        except TimeoutError as exc:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise RoutingError(
                "MATRIX_REQUEST_TIMEOUT",
                "The matrix request exceeded its supported deadline.",
                status_code=504,
            ) from exc

        successful_pair_count = 0
        unreachable_pair_count = 0
        unresolved_pair_count = 0
        for (
            source_index,
            target_index,
            distance,
            status,
            unreachable,
            unresolved,
        ) in results:
            distance_matrix[source_index][target_index] = distance
            pair_status_matrix[source_index][target_index] = status
            if status in {"diagonal", "ok", "identical_coordinates"}:
                successful_pair_count += 1
            if unreachable is not None:
                unreachable_pairs.append(unreachable)
                unreachable_pair_count += 1
            if unresolved is not None:
                unresolved_pairs.append(unresolved)
                unresolved_pair_count += 1

        status = "partial" if unresolved_pairs else "complete"
        return MatrixResponse(
            status=status,
            start_id=payload.start.id,
            location_ids=location_ids,
            location_count=size,
            distance_matrix=distance_matrix,
            pair_status_matrix=pair_status_matrix,
            unreachable_pairs=unreachable_pairs,
            unresolved_pairs=unresolved_pairs,
            routing=MatrixRoutingMetadata(
                engine_version=engine_version,
                configured_hierarchy_culling_limit_meters=self._hierarchy_culling_limit_meters,
                dataset_identifier=self._dataset_identifier,
                max_snap_distance_meters=self._max_snap_distance_meters,
                snap_distance_method=(
                    "great-circle offset from requested coordinate to Valhalla "
                    "correlated coordinate"
                ),
                road_optimality_note=(
                    "Pairwise Valhalla shortest-distance routing was requested "
                    "for every directed pair. Per-request hierarchy-pruning "
                    "effectiveness is not returned, and road-level global "
                    "optimality remains unverified."
                ),
            ),
            completeness=status,
            cache_hits=self.cache_hits,
            cache_misses=self.cache_misses,
            successful_pair_count=successful_pair_count,
            unreachable_pair_count=unreachable_pair_count,
            unresolved_pair_count=unresolved_pair_count,
        )
