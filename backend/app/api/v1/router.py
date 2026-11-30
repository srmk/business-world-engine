"""Versioned API v1 router."""

from fastapi import APIRouter

from backend.app.api.v1.health import router as health_router
from backend.app.modules.businesses.routes import router as businesses_router
from backend.app.modules.campaigns.routes import router as campaigns_router
from backend.app.modules.canonical_data.routes import router as canonical_router
from backend.app.modules.channels.routes import router as channels_router
from backend.app.modules.configurations.routes import router as configurations_router
from backend.app.modules.digital_twin.routes import router as digital_twin_router
from backend.app.modules.findings.routes import router as findings_router
from backend.app.modules.identity.routes import router as identity_router
from backend.app.modules.integrations.routes import router as integrations_router
from backend.app.modules.locations.routes import router as locations_router
from backend.app.modules.personas.routes import router as personas_router
from backend.app.modules.readiness.routes import router as readiness_router
from backend.app.modules.reports.routes import router as reports_router
from backend.app.modules.scenarios.routes import router as scenarios_router
from backend.app.modules.simulations.routes import router as simulations_router
from backend.app.modules.tenants.routes import router as tenants_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(identity_router)
api_v1_router.include_router(tenants_router)
api_v1_router.include_router(businesses_router)
api_v1_router.include_router(locations_router)
api_v1_router.include_router(channels_router)
api_v1_router.include_router(integrations_router)
api_v1_router.include_router(canonical_router)
api_v1_router.include_router(configurations_router)
api_v1_router.include_router(campaigns_router)
api_v1_router.include_router(personas_router)
api_v1_router.include_router(scenarios_router)
api_v1_router.include_router(digital_twin_router)
api_v1_router.include_router(simulations_router)
api_v1_router.include_router(findings_router)
api_v1_router.include_router(readiness_router)
api_v1_router.include_router(reports_router)
