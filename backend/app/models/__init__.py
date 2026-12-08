"""Central SQLAlchemy model registry imported by Alembic migrations and seeders."""

from backend.app.database.base import Base
from backend.app.domains.agents.models import (
    Shopper,
    ShopperCohortConfiguration,
    ShopperPersona,
)
from backend.app.domains.auth.models import PasswordResetRequest, UserAccount, UserSession
from backend.app.domains.carts.models import Cart, CartItem
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.inventory.movement_models import InventoryMovement
from backend.app.domains.loyalty.models import LoyaltyAccount, LoyaltyTransaction
from backend.app.domains.onboarding.models import RetailerOnboarding
from backend.app.domains.orders.models import Order, OrderItem
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign, CampaignRule, Coupon, Promotion
from backend.app.domains.reporting.models import SimulationReport
from backend.app.domains.retailers.models import Retailer, Store
from backend.app.domains.returns.models import Refund, ReturnRecord
from backend.app.domains.risk.models import AppliedFix, RiskAssessment
from backend.app.domains.safety.models import BusinessInvariant, Finding, InvariantCheckResult
from backend.app.domains.simulation.models import (
    AgentReasoningLog,
    ShopperSessionRecord,
    Simulation,
    SimulationEvent,
)

__all__ = [
    "AgentReasoningLog",
    "AppliedFix",
    "Base",
    "BusinessInvariant",
    "Campaign",
    "CampaignRule",
    "Cart",
    "CartItem",
    "Coupon",
    "Finding",
    "InvariantCheckResult",
    "Inventory",
    "InventoryMovement",
    "LoyaltyAccount",
    "LoyaltyTransaction",
    "Order",
    "OrderItem",
    "PasswordResetRequest",
    "Product",
    "Promotion",
    "Refund",
    "RetailerOnboarding",
    "Retailer",
    "ReturnRecord",
    "RiskAssessment",
    "Shopper",
    "ShopperCohortConfiguration",
    "ShopperPersona",
    "ShopperSessionRecord",
    "Simulation",
    "SimulationEvent",
    "SimulationReport",
    "Store",
    "UserAccount",
    "UserSession",
]
