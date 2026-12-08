import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.routing.valhalla import Coordinate


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: Coordinate
    destination: Coordinate


class GeoJSONLineString(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["LineString"] = "LineString"
    coordinates: list[tuple[float, float]] = Field(min_length=2, max_length=50_000)

    @field_validator("coordinates")
    @classmethod
    def validate_coordinates(
        cls, coordinates: list[tuple[float, float]]
    ) -> list[tuple[float, float]]:
        for longitude, latitude in coordinates:
            if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
                raise ValueError("GeoJSON coordinates are outside valid ranges.")
        return coordinates


class RoutingMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine: Literal["Valhalla"] = "Valhalla"
    engine_version: str | None
    vehicle_profile: Literal["auto"] = "auto"
    objective: Literal["shortest_road_distance"] = "shortest_road_distance"
    shortest_requested: Literal[True] = True
    hierarchy_pruning_disabled_requested: Literal[True] = True
    configured_hierarchy_culling_limit_meters: int = Field(gt=0)
    hierarchy_pruning_effective: bool | None = None
    dataset_identifier: str | None
    snap_distance_method: str
    optimality_status: Literal["unverified"] = "unverified"
    optimality_note: str


class RouteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    origin: Coordinate
    destination: Coordinate
    snapped_origin: Coordinate
    snapped_destination: Coordinate
    origin_snap_distance_meters: float = Field(ge=0, allow_inf_nan=False)
    destination_snap_distance_meters: float = Field(ge=0, allow_inf_nan=False)
    distance_meters: int = Field(ge=0)
    distance_kilometers: float = Field(ge=0, allow_inf_nan=False)
    geometry: GeoJSONLineString
    routing: RoutingMetadata


class MatrixLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=128)
    latitude: float = Field(strict=True, ge=-90, le=90)
    longitude: float = Field(strict=True, ge=-180, le=180)
    name: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("id")
    @classmethod
    def validate_location_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Location IDs must not be blank.")
        if any(character.isspace() for character in value):
            raise ValueError("Location IDs must not contain whitespace.")
        return value

    @field_validator("latitude", "longitude")
    @classmethod
    def validate_finite_coordinate(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Coordinates must be finite.")
        return value


class MatrixRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: MatrixLocation
    destinations: list[MatrixLocation] = Field(min_length=1, max_length=15)


class UnreachablePair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_id: str
    to_id: str
    status: Literal[
        "unreachable",
        "location_not_routable",
        "excessive_snapping",
    ]
    reason: str


class UnresolvedPair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_id: str
    to_id: str
    status: Literal["routing_limit_exceeded", "invalid_routing_response"]
    reason: str


class MatrixRoutingMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine: Literal["Valhalla"] = "Valhalla"
    engine_version: str | None
    vehicle_profile: Literal["auto"] = "auto"
    objective: Literal["shortest_road_distance"] = "shortest_road_distance"
    strategy: Literal["pairwise"] = "pairwise"
    configured_hierarchy_culling_limit_meters: int = Field(gt=0)
    hierarchy_pruning_disabled_requested: Literal[True] = True
    hierarchy_pruning_effective: bool | None = None
    dataset_identifier: str | None
    max_snap_distance_meters: float = Field(gt=0)
    snap_distance_method: str
    road_optimality_status: Literal["unverified"] = "unverified"
    road_optimality_note: str


class MatrixResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["complete", "partial"]
    objective: Literal["minimum_road_distance"] = "minimum_road_distance"
    start_id: str
    location_ids: list[str]
    location_count: int = Field(ge=2)
    distance_unit: Literal["meters"] = "meters"
    distance_matrix: list[list[int | None]]
    pair_status_matrix: list[
        list[
            Literal[
                "diagonal",
                "ok",
                "identical_coordinates",
                "unreachable",
                "location_not_routable",
                "excessive_snapping",
                "routing_limit_exceeded",
                "invalid_routing_response",
            ]
        ]
    ]
    unreachable_pairs: list[UnreachablePair]
    unresolved_pairs: list[UnresolvedPair]
    routing: MatrixRoutingMetadata
    completeness: Literal["complete", "partial"]
    cache_hits: int = Field(ge=0)
    cache_misses: int = Field(ge=0)
    successful_pair_count: int = Field(ge=0)
    unreachable_pair_count: int = Field(ge=0)
    unresolved_pair_count: int = Field(ge=0)


class APIError(BaseModel):
    code: str
    message: str
    details: Any | None


class APIErrorResponse(BaseModel):
    error: APIError
