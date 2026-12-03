from fastapi import APIRouter

from backend.app.api.routers import buildings, events, explanations, health, incidents, overview

api_router = APIRouter()
for module in (health, overview, incidents, events, explanations, buildings):
    api_router.include_router(module.router)
