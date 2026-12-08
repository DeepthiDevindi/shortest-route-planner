from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.v1.health import get_valhalla_client
from app.core.config import Settings, get_settings
from app.routing.schemas import APIErrorResponse, MatrixRequest, MatrixResponse
from app.routing.service import MatrixService
from app.routing.valhalla import ValhallaClient

router = APIRouter(prefix="/routing", tags=["routing"])


def get_matrix_service(
    request: Request,
    valhalla: Annotated[ValhallaClient, Depends(get_valhalla_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MatrixService:
    service = getattr(request.app.state, "matrix_service", None)
    if service is None:
        service = MatrixService(
            valhalla,
            dataset_identifier=settings.routing_dataset_identifier,
            hierarchy_culling_limit_meters=(
                settings.valhalla_max_distance_disable_hierarchy_culling_meters
            ),
            max_snap_distance_meters=settings.valhalla_max_snap_distance_meters,
            max_concurrency=settings.matrix_max_concurrency,
            request_timeout_seconds=settings.matrix_request_timeout_seconds,
            cache_max_entries=settings.matrix_cache_max_entries,
            cache_ttl_seconds=settings.matrix_cache_ttl_seconds,
        )
        request.app.state.matrix_service = service
    return service


@router.post(
    "/matrix",
    response_model=MatrixResponse,
    summary="Calculate a directed road distance matrix",
    description=(
        "Calculates all directed automobile distance pairs with pairwise "
        "Valhalla shortest-road-distance routing. The start is index 0; "
        "destination order is preserved. Disconnected pairs are null, while "
        "infrastructure failures are structured dependency errors."
    ),
    responses={
        200: {"description": "A complete or partial directed distance matrix."},
        422: {
            "model": APIErrorResponse,
            "description": "Invalid request, coordinates, or matrix size.",
        },
        503: {
            "model": APIErrorResponse,
            "description": "Valhalla is unavailable.",
        },
        504: {
            "model": APIErrorResponse,
            "description": "The matrix deadline was exceeded.",
        },
    },
)
async def calculate_matrix(
    request: Request,
    payload: MatrixRequest,
    service: Annotated[MatrixService, Depends(get_matrix_service)],
) -> MatrixResponse:
    readiness = getattr(request.app.state, "routing_readiness", None)
    engine_version = (
        readiness.get("version")
        if isinstance(readiness, dict) and readiness.get("available")
        else None
    )
    return await service.calculate(payload, engine_version=engine_version)
