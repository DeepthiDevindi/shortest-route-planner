import asyncio
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.routing.valhalla import ValhallaClient

router = APIRouter(tags=["health"])


def get_valhalla_client(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ValhallaClient:
    return ValhallaClient(
        str(settings.valhalla_url),
        connect_timeout_seconds=settings.valhalla_connect_timeout_seconds,
        read_timeout_seconds=settings.valhalla_read_timeout_seconds,
        request_timeout_seconds=settings.valhalla_request_timeout_seconds,
        max_snap_distance_meters=settings.valhalla_max_snap_distance_meters,
        http_client=getattr(request.app.state, "valhalla_http_client", None),
    )


@router.get("/health")
async def health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@router.get("/health/ready")
async def readiness(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    valhalla: Annotated[ValhallaClient, Depends(get_valhalla_client)],
):
    now = time.monotonic()
    cached = getattr(request.app.state, "routing_readiness", None)
    if cached is None or now - cached["checked_at"] >= settings.readiness_cache_seconds:
        lock = getattr(request.app.state, "routing_readiness_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            request.app.state.routing_readiness_lock = lock
        async with lock:
            cached = getattr(request.app.state, "routing_readiness", None)
            now = time.monotonic()
            if (
                cached is None
                or now - cached["checked_at"] >= settings.readiness_cache_seconds
            ):
                probe = await valhalla.readiness()
                cached = {
                    "checked_at": now,
                    "available": probe.available,
                    "version": probe.version,
                    "reason": probe.reason,
                }
                request.app.state.routing_readiness = cached
                if probe.version is not None:
                    request.app.state.routing_engine_version = probe.version

    dependencies = {
        "valhalla": {
            "required": True,
            "available": cached["available"],
            "version": cached["version"],
            "reason": cached["reason"],
        },
        "nominatim": {"required": False, "available": None},
        "map_tiles": {"required": False, "available": None},
    }

    ready = all(
        not dependency["required"] or dependency["available"]
        for dependency in dependencies.values()
    )
    body = {"status": "ready" if ready else "not_ready", "dependencies": dependencies}
    if not ready:
        return JSONResponse(status_code=503, content=body)
    return body
