from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings

router = APIRouter(tags=["health"])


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
    settings: Annotated[Settings, Depends(get_settings)],
):
    valhalla_url = str(settings.valhalla_url).rstrip("/")
    dependencies = {
        "valhalla": {"required": True, "available": False},
        "nominatim": {"required": False, "available": None},
        "map_tiles": {"required": False, "available": None},
    }

    try:
        async with httpx.AsyncClient(
            timeout=settings.request_timeout_seconds
        ) as client:
            response = await client.get(f"{valhalla_url}/status")
        if response.status_code == status.HTTP_200_OK:
            dependencies["valhalla"]["available"] = True
    except (httpx.HTTPError, httpx.TimeoutException):
        pass

    ready = all(
        not dependency["required"] or dependency["available"]
        for dependency in dependencies.values()
    )
    body = {"status": "ready" if ready else "not_ready", "dependencies": dependencies}
    if not ready:
        return JSONResponse(status_code=503, content=body)
    return body
