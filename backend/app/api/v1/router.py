"""Versioned API v1 router."""

from fastapi import APIRouter

from backend.app.api.agents import agents_router
from backend.app.api.auth import auth_router
from backend.app.api.campaigns import campaigns_router
from backend.app.api.onboarding import router as onboarding_router
from backend.app.api.retail import retail_router
from backend.app.api.simulations import simulations_router
from backend.app.api.v1.catalog import router as catalog_router
from backend.app.api.v1.health import router as health_router
from backend.app.api.v1.products import router as product_management_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(onboarding_router)
api_v1_router.include_router(catalog_router)
api_v1_router.include_router(product_management_router)
api_v1_router.include_router(campaigns_router)
api_v1_router.include_router(agents_router)
api_v1_router.include_router(simulations_router)
api_v1_router.include_router(retail_router)
