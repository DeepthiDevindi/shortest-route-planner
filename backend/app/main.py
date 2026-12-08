import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.routing.valhalla import RoutingError

configure_logging()
settings = get_settings()
logger = logging.getLogger(__name__)
MAX_REQUEST_BODY_BYTES = 8_192


class _RequestBodyTooLarge(Exception):
    pass


class RequestBodyLimitMiddleware:
    def __init__(self, app, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", ()))
        content_length = headers.get(b"content-length")
        if content_length is not None and int(content_length) > self.max_bytes:
            await self._reject(scope, receive, send)
            return

        bytes_received = 0

        async def limited_receive():
            nonlocal bytes_received
            message = await receive()
            if message["type"] == "http.request":
                bytes_received += len(message.get("body", b""))
                if bytes_received > self.max_bytes:
                    raise _RequestBodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _RequestBodyTooLarge:
            await self._reject(scope, receive, send)

    async def _reject(self, scope, receive, send) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "REQUEST_TOO_LARGE",
                    "message": "The request body exceeds the supported size.",
                    "details": None,
                }
            },
        )
        await response(scope, receive, send)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    timeout = httpx.Timeout(
        connect=settings.valhalla_connect_timeout_seconds,
        read=settings.valhalla_read_timeout_seconds,
        write=settings.valhalla_connect_timeout_seconds,
        pool=settings.valhalla_connect_timeout_seconds,
    )
    async with httpx.AsyncClient(
        base_url=str(settings.valhalla_url), timeout=timeout
    ) as client:
        application.state.valhalla_http_client = client
        yield


app = FastAPI(
    title="Shortest Route Planner API",
    version=settings.app_version,
    docs_url="/docs",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(RequestBodyLimitMiddleware, max_bytes=MAX_REQUEST_BODY_BYTES)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = [
        {key: value for key, value in error.items() if key != "input"}
        for error in exc.errors()
    ]
    error_fields = {
        str(part)
        for error in errors
        for part in error.get("loc", ())
        if isinstance(part, str)
    }
    if error_fields.intersection({"costing", "options", "routing_options"}):
        code = "UNSUPPORTED_ROUTING_OPTIONS"
        message = "Routing options are fixed by the service and cannot be supplied."
    elif error_fields.intersection({"origin", "destination", "latitude", "longitude"}):
        code = "INVALID_COORDINATES"
        message = "The request contains missing or invalid coordinates."
    else:
        code = "INVALID_REQUEST"
        message = "The request contains unsupported or invalid fields."
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": errors,
            }
        },
    )


@app.exception_handler(RoutingError)
async def routing_error_handler(_request: Request, exc: RoutingError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": None,
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, _exc: Exception) -> JSONResponse:
    logger.exception("unhandled_api_error", extra={"path": request.url.path})
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected server error occurred.",
                "details": None,
            }
        },
    )


app.include_router(api_router, prefix="/api/v1")
