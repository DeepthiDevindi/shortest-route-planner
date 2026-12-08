from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request

from app.api.v1.health import get_valhalla_client
from app.core.config import Settings, get_settings
from app.routing.schemas import APIErrorResponse, RouteRequest, RouteResponse
from app.routing.service import RouteService
from app.routing.valhalla import ValhallaClient

router = APIRouter(prefix="/routing", tags=["routing"])


def get_route_service(
    valhalla: Annotated[ValhallaClient, Depends(get_valhalla_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RouteService:
    return RouteService(
        valhalla,
        dataset_identifier=settings.routing_dataset_identifier,
        hierarchy_culling_limit_meters=settings.valhalla_max_distance_disable_hierarchy_culling_meters,
    )


@router.post(
    "/route",
    response_model=RouteResponse,
    summary="Calculate a shortest-distance road route",
    description=(
        "Routes an automobile between two Sri Lankan coordinates using Valhalla's "
        "distance-only shortest-route options. Distances are integer metres rounded "
        "half-up from Valhalla's kilometre summary. Geometry is a GeoJSON LineString "
        "with coordinates ordered [longitude, latitude]. Snaps farther than the "
        "configured threshold are rejected. The response never claims global "
        "mathematical optimality; Valhalla may apply hierarchy culling beyond its "
        "configured no-culling distance limit."
    ),
    responses={
        200: {"description": "A road route with validated geometry and snap metadata."},
        404: {
            "model": APIErrorResponse,
            "description": "No connected road route exists between the locations.",
        },
        422: {
            "model": APIErrorResponse,
            "description": (
                "Invalid request or coordinates, unsupported region, no routable "
                "snap, excessive snap distance, or Valhalla's route-distance limit."
            ),
        },
        413: {
            "model": APIErrorResponse,
            "description": "Request body exceeds the accepted 8 KiB limit.",
        },
        502: {
            "model": APIErrorResponse,
            "description": "Valhalla returned an invalid routing response.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "The routing service is unavailable.",
        },
        504: {
            "model": APIErrorResponse,
            "description": "The routing request exceeded its time limit.",
        },
        500: {
            "model": APIErrorResponse,
            "description": "An unexpected API error occurred.",
        },
    },
)
async def route(
    request: Request,
    payload: Annotated[
        RouteRequest,
        Body(
            openapi_examples={
                "verified-colombo-suburbs": {
                    "summary": "Nugegoda to Maharagama",
                    "description": (
                        "Coordinates from the Day 2 live Sri Lanka routing checks."
                    ),
                    "value": {
                        "origin": {
                            "latitude": 6.8699688,
                            "longitude": 79.8882835,
                        },
                        "destination": {
                            "latitude": 6.8472783,
                            "longitude": 79.9266082,
                        },
                    },
                }
            }
        ),
    ],
    service: Annotated[RouteService, Depends(get_route_service)],
) -> RouteResponse:
    readiness = getattr(request.app.state, "routing_readiness", None)
    engine_version = (
        readiness.get("version")
        if isinstance(readiness, dict) and readiness.get("available")
        else None
    )
    return await service.route(
        payload.origin,
        payload.destination,
        engine_version=engine_version,
    )
