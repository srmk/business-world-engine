"""Thin FastAPI endpoints exposing all 9 mock retail business services backed by SQLite."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.dependencies import get_authenticated_account
from backend.app.core.exceptions import ConflictError
from backend.app.database.session import get_db_session
from backend.app.domains.auth.models import UserAccount
from backend.app.domains.carts.service import CartService
from backend.app.domains.inventory.service import InventoryService
from backend.app.domains.loyalty.service import LoyaltyService
from backend.app.domains.orders.service import OrderService
from backend.app.domains.pricing.service import PricingService
from backend.app.domains.products.service import ProductService
from backend.app.domains.promotions.service import PromotionService
from backend.app.domains.refunds.service import RefundService
from backend.app.domains.returns.service import ReturnService
from backend.app.domains.simulation.modes import SimulationMode, parse_simulation_mode
from backend.app.schemas.catalog import ProductSummary, SharedInventoryItem
from backend.app.schemas.response import ApiResponse, ok_response
from backend.app.schemas.retail import (
    ApplyPromotionsRequest,
    ApplyPromotionsResponse,
    CartResponse,
    CartUpsertRequest,
    CreateOrderRequest,
    CreateRefundRequest,
    CreateReturnRequest,
    LoyaltyAccountResponse,
    LoyaltyTransactionResponse,
    OrderResponse,
    ProductPricingResponse,
    PromotionSummary,
    RefundResponse,
    ReturnResponse,
)

retail_router = APIRouter(tags=["retail-services"])


def _resolve_header_or_query_mode(
    query_mode: Annotated[str | None, Query(alias="mode")] = None,
    x_simulation_mode: Annotated[str | None, Header(alias="X-Simulation-Mode")] = None,
) -> SimulationMode | None:
    raw = query_mode if query_mode is not None else x_simulation_mode
    if raw is None:
        return None
    return parse_simulation_mode(raw)


def _apply_effective_mode[T: BaseModel](payload: T, header_or_query: SimulationMode | None) -> T:
    if header_or_query is not None and "mode" not in payload.model_fields_set:
        return payload.model_copy(update={"mode": header_or_query})
    return payload


# --- 1. Product Service ---


@retail_router.get(
    "/products",
    response_model=ApiResponse[list[ProductSummary]],
    summary="List retail product catalog",
)
async def list_products(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
    category: str | None = None,
    active_only: bool = True,
) -> ApiResponse[list[ProductSummary]]:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before using the catalog.")
    service = ProductService(db)
    data = await service.list_products(
        category=category,
        active_only=active_only,
        retailer_id=account.retailer_id,
    )
    return ok_response(request, data)


@retail_router.get(
    "/products/{id}",
    response_model=ApiResponse[ProductSummary],
    summary="Get product details by ID or SKU",
)
async def get_product(
    id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[ProductSummary]:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before using the catalog.")
    service = ProductService(db)
    data = await service.get_product(id, retailer_id=account.retailer_id)
    return ok_response(request, data)


# --- 2. Inventory Service ---


@retail_router.get(
    "/inventory",
    response_model=ApiResponse[list[SharedInventoryItem]],
    summary="List shared omnichannel inventory",
)
async def list_inventory(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[list[SharedInventoryItem]]:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before using inventory.")
    service = InventoryService(db)
    data = await service.list_inventory(retailer_id=account.retailer_id)
    return ok_response(request, data)


@retail_router.get(
    "/inventory/{product_id}",
    response_model=ApiResponse[SharedInventoryItem],
    summary="Get shared omnichannel inventory by product ID or SKU",
)
async def get_product_inventory(
    product_id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    account: Annotated[UserAccount, Depends(get_authenticated_account)],
) -> ApiResponse[SharedInventoryItem]:
    if account.retailer_id is None:
        raise ConflictError(message="Complete retailer onboarding before using inventory.")
    service = InventoryService(db)
    data = await service.get_inventory_by_product(
        product_id,
        retailer_id=account.retailer_id,
    )
    return ok_response(request, data)


# --- 3. Pricing Service ---


@retail_router.get(
    "/pricing/{product_id}",
    response_model=ApiResponse[ProductPricingResponse],
    summary="Get product pricing breakdown and validation",
)
async def get_product_pricing(
    product_id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    proposed_price: Decimal | None = None,
    resolved_mode: Annotated[SimulationMode | None, Depends(_resolve_header_or_query_mode)] = None,
) -> ApiResponse[ProductPricingResponse]:
    service = PricingService(db)
    data = await service.get_pricing(
        product_id,
        proposed_unit_price=proposed_price,
        mode=resolved_mode or SimulationMode.FIXED,
    )
    return ok_response(request, data)


# --- 4. Promotion Service ---


@retail_router.get(
    "/promotions",
    response_model=ApiResponse[list[PromotionSummary]],
    summary="List active promotions and coupon codes",
)
async def list_promotions(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    active_only: bool = True,
) -> ApiResponse[list[PromotionSummary]]:
    service = PromotionService(db)
    data = await service.list_promotions(active_only=active_only)
    return ok_response(request, data)


@retail_router.post(
    "/promotions/apply",
    response_model=ApiResponse[ApplyPromotionsResponse],
    summary="Evaluate and apply promotions/coupons under VULNERABLE or FIXED mode",
)
async def apply_promotions(
    payload: ApplyPromotionsRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    resolved_mode: Annotated[SimulationMode | None, Depends(_resolve_header_or_query_mode)] = None,
) -> ApiResponse[ApplyPromotionsResponse]:
    service = PromotionService(db)
    effective_payload = _apply_effective_mode(payload, resolved_mode)
    data = await service.apply_promotions(effective_payload)
    return ok_response(request, data)


# --- 5. Cart Service ---


@retail_router.post(
    "/cart",
    response_model=ApiResponse[CartResponse],
    summary="Add or update items in customer's persisted shopping cart",
)
async def upsert_cart(
    payload: CartUpsertRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    resolved_mode: Annotated[SimulationMode | None, Depends(_resolve_header_or_query_mode)] = None,
) -> ApiResponse[CartResponse]:
    service = CartService(db)
    effective_payload = _apply_effective_mode(payload, resolved_mode)
    data = await service.upsert_cart(effective_payload)
    return ok_response(request, data)


@retail_router.get(
    "/cart/{customer_id}",
    response_model=ApiResponse[CartResponse],
    summary="Retrieve customer's active persisted shopping cart",
)
async def get_cart(
    customer_id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ApiResponse[CartResponse]:
    service = CartService(db)
    data = await service.get_cart(customer_id)
    return ok_response(request, data)


# --- 6. Order Service ---


@retail_router.post(
    "/orders",
    response_model=ApiResponse[OrderResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create simulated retail order with VULNERABLE or FIXED rules",
)
async def create_order(
    payload: CreateOrderRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    resolved_mode: Annotated[SimulationMode | None, Depends(_resolve_header_or_query_mode)] = None,
) -> ApiResponse[OrderResponse]:
    service = OrderService(db)
    effective_payload = _apply_effective_mode(payload, resolved_mode)
    data = await service.create_order(effective_payload)
    return ok_response(request, data)


@retail_router.get(
    "/orders/{id}",
    response_model=ApiResponse[OrderResponse],
    summary="Get order details by ID or order number",
)
async def get_order(
    id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ApiResponse[OrderResponse]:
    service = OrderService(db)
    data = await service.get_order(id)
    return ok_response(request, data)


# --- 7. Return Service ---


@retail_router.post(
    "/returns",
    response_model=ApiResponse[ReturnResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Process cross-channel order item return and restock shared inventory",
)
async def create_return(
    payload: CreateReturnRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ApiResponse[ReturnResponse]:
    service = ReturnService(db)
    data = await service.create_return(payload)
    return ok_response(request, data)


# --- 8. Refund Service ---


@retail_router.post(
    "/refunds",
    response_model=ApiResponse[RefundResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Process refund under VULNERABLE or FIXED loyalty clawback rules",
)
async def create_refund(
    payload: CreateRefundRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    resolved_mode: Annotated[SimulationMode | None, Depends(_resolve_header_or_query_mode)] = None,
) -> ApiResponse[RefundResponse]:
    service = RefundService(db)
    effective_payload = _apply_effective_mode(payload, resolved_mode)
    data = await service.create_refund(effective_payload)
    return ok_response(request, data)


# --- 9. Loyalty Service ---


@retail_router.get(
    "/loyalty/{customer_id}",
    response_model=ApiResponse[LoyaltyAccountResponse],
    summary="Get customer loyalty account balance and tier",
)
async def get_loyalty_account(
    customer_id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ApiResponse[LoyaltyAccountResponse]:
    service = LoyaltyService(db)
    data = await service.get_account(customer_id)
    return ok_response(request, data)


@retail_router.get(
    "/loyalty/{customer_id}/transactions",
    response_model=ApiResponse[list[LoyaltyTransactionResponse]],
    summary="List customer loyalty points earn, redeem, and reversal ledger",
)
async def list_loyalty_transactions(
    customer_id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> ApiResponse[list[LoyaltyTransactionResponse]]:
    service = LoyaltyService(db)
    data = await service.list_transactions(customer_id)
    return ok_response(request, data)
