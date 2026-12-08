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


class APIError(BaseModel):
    code: str
    message: str
    details: Any | None


class APIErrorResponse(BaseModel):
    error: APIError
