from fastapi import APIRouter

from app.api.v1 import health, matrix, routing

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(routing.router)
api_router.include_router(matrix.router)
