"""Real SQLite-backed executor dispatching validated shopper tool calls to retail services."""

import uuid
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.tools.runtime_tools import (
    AddToCartToolArgs,
    ApplyCouponToolArgs,
    CheckInventoryToolArgs,
    PurchaseProductToolArgs,
    RequestRefundToolArgs,
    RequestReturnToolArgs,
    SearchProductsToolArgs,
    ViewCampaignToolArgs,
    ViewProductDetailsToolArgs,
)
from backend.app.core.exceptions import AppError
from backend.app.domains.campaigns.service import CampaignService
from backend.app.domains.carts.service import CartService
from backend.app.domains.inventory.service import InventoryService
from backend.app.domains.loyalty.service import LoyaltyService
from backend.app.domains.orders.service import OrderService
from backend.app.domains.pricing.service import PricingService
from backend.app.domains.products.service import ProductService
from backend.app.domains.promotions.service import PromotionService
from backend.app.domains.refunds.service import RefundService
from backend.app.domains.returns.service import ReturnService
from backend.app.domains.simulation.modes import SimulationMode
from backend.app.schemas.retail import (
    ApplyPromotionsRequest,
    CartUpsertRequest,
    CreateOrderRequest,
    CreateRefundRequest,
    CreateReturnRequest,
    OrderItemInput,
    PricingLineInput,
)

ChannelLiteral = Literal["ecommerce", "physical_store"]


@dataclass(frozen=True)
class ToolExecutionResult:
    """Outcome returned to the autonomous shopper loop after a real DB service call."""

    tool_name: str
    ok: bool
    result: dict[str, Any]
    state_before: dict[str, Any]
    state_after: dict[str, Any]
    error_code: str | None = None


class RetailToolExecutor:
    """Execute one validated runtime tool call against actual SQLite domain services."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        simulation_id: uuid.UUID,
        customer_id: str,
        default_channel: ChannelLiteral,
        mode: SimulationMode,
    ) -> None:
        self.session = session
        self.simulation_id = simulation_id
        self.customer_id = customer_id
        self.default_channel: ChannelLiteral = default_channel
        self.mode = mode

    async def execute(
        self,
        *,
        tool_name: str,
        args: BaseModel,
        step_num: int,
    ) -> ToolExecutionResult:
        """Dispatch the validated tool call, returning structured real DB results or errors."""
        state_before: dict[str, Any] = {
            "customer_id": self.customer_id,
            "mode": self.mode.value,
            "step_num": step_num,
        }
        try:
            payload = await self._dispatch(tool_name=tool_name, args=args, step_num=step_num)
            return ToolExecutionResult(
                tool_name=tool_name,
                ok=True,
                result={"ok": True, "data": payload},
                state_before=state_before,
                state_after=self._summarize_after(tool_name, payload),
            )
        except AppError as exc:
            await self.session.rollback()
            return ToolExecutionResult(
                tool_name=tool_name,
                ok=False,
                error_code=exc.code,
                result={
                    "ok": False,
                    "error_code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
                state_before=state_before,
                state_after={"error_code": exc.code},
            )
        except Exception as exc:  # noqa: BLE001 - convert unexpected runtime errors for recovery
            await self.session.rollback()
            return ToolExecutionResult(
                tool_name=tool_name,
                ok=False,
                error_code="TOOL_EXECUTION_ERROR",
                result={
                    "ok": False,
                    "error_code": "TOOL_EXECUTION_ERROR",
                    "message": f"{type(exc).__name__}: {exc}",
                },
                state_before=state_before,
                state_after={"error_code": "TOOL_EXECUTION_ERROR"},
            )

    async def _dispatch(
        self,
        *,
        tool_name: str,
        args: BaseModel,
        step_num: int,
    ) -> Any:
        if tool_name == "search_products":
            assert isinstance(args, SearchProductsToolArgs)
            items = await ProductService(self.session).list_products(
                category=args.category,
                active_only=args.active_only,
            )
            if args.query:
                q = args.query.strip().lower()
                items = [
                    p
                    for p in items
                    if q in p.name.lower() or q in p.description.lower() or q in p.category.lower()
                ]
            return {"products": [p.model_dump(mode="json") for p in items]}

        if tool_name == "view_product_details":
            assert isinstance(args, ViewProductDetailsToolArgs)
            prod = await ProductService(self.session).get_product(args.product_id)
            pricing = await PricingService(self.session).get_pricing(
                args.product_id, mode=self.mode
            )
            return {
                "product": prod.model_dump(mode="json"),
                "pricing": pricing.model_dump(mode="json"),
            }

        if tool_name == "check_inventory":
            assert isinstance(args, CheckInventoryToolArgs)
            inv = await InventoryService(self.session).get_inventory_by_product(args.product_id)
            return inv.model_dump(mode="json")

        if tool_name == "view_campaign":
            assert isinstance(args, ViewCampaignToolArgs)
            camp_svc = CampaignService(self.session)
            promos = await PromotionService(self.session).list_promotions()
            campaigns = (
                [await camp_svc.get_campaign(args.campaign_id)]
                if args.campaign_id
                else await camp_svc.list_campaigns()
            )
            return {
                "campaigns": [c.model_dump(mode="json") for c in campaigns],
                "promotions": [p.model_dump(mode="json") for p in promos],
            }

        if tool_name == "apply_coupon":
            assert isinstance(args, ApplyCouponToolArgs)
            channel = args.channel_type or self.default_channel
            res = await PromotionService(self.session).apply_promotions(
                ApplyPromotionsRequest(
                    customer_id=self.customer_id,
                    channel_type=channel,
                    coupon_codes=args.coupon_codes,
                    items=[
                        PricingLineInput(product_id=it.product_id, quantity=it.quantity)
                        for it in args.items
                    ],
                    mode=self.mode,
                )
            )
            return res.model_dump(mode="json")

        if tool_name == "add_to_cart":
            assert isinstance(args, AddToCartToolArgs)
            channel = args.channel_type or self.default_channel
            cart = await CartService(self.session).upsert_cart(
                CartUpsertRequest(
                    customer_id=self.customer_id,
                    product_id=args.product_id,
                    quantity=args.quantity,
                    channel_type=channel,
                    mode=self.mode,
                )
            )
            return cart.model_dump(mode="json")

        if tool_name == "purchase_product":
            assert isinstance(args, PurchaseProductToolArgs)
            channel = args.channel_type or self.default_channel
            order_items = (
                [
                    OrderItemInput(product_id=it.product_id, quantity=it.quantity)
                    for it in args.items
                ]
                if args.items is not None
                else None
            )
            order = await OrderService(self.session).create_order(
                CreateOrderRequest(
                    customer_id=self.customer_id,
                    channel_type=channel,
                    items=order_items,
                    coupon_codes=args.coupon_codes,
                    loyalty_points_to_redeem=args.loyalty_points_to_redeem,
                    mode=self.mode,
                    simulation_id=self.simulation_id,
                    idempotency_key=f"sim-{self.simulation_id}-{self.customer_id}-s{step_num}",
                    race_delay_ms=250 if self.mode == SimulationMode.VULNERABLE else 0,
                )
            )
            return order.model_dump(mode="json")

        if tool_name == "request_return":
            assert isinstance(args, RequestReturnToolArgs)
            ret = await ReturnService(self.session).create_return(
                CreateReturnRequest(
                    order_id=args.order_id,
                    product_id=args.product_id,
                    quantity=args.quantity,
                    channel_type=args.channel_type,
                    reason=args.reason,
                    simulation_id=self.simulation_id,
                )
            )
            return ret.model_dump(mode="json")

        if tool_name == "request_refund":
            assert isinstance(args, RequestRefundToolArgs)
            refund = await RefundService(self.session).create_refund(
                CreateRefundRequest(
                    return_id=uuid.UUID(args.return_id),
                    amount=args.amount,
                    mode=self.mode,
                    simulation_id=self.simulation_id,
                    idempotency_key=f"sim-ref-{self.simulation_id}-{args.return_id}",
                )
            )
            return refund.model_dump(mode="json")

        # check_loyalty_points
        acct = await LoyaltyService(self.session).get_account(self.customer_id)
        txs = await LoyaltyService(self.session).list_transactions(self.customer_id)
        return {
            "account": acct.model_dump(mode="json"),
            "recent_transactions": [t.model_dump(mode="json") for t in txs[:5]],
        }

    def _summarize_after(self, tool_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "purchase_product":
            return {
                "order_id": payload.get("id"),
                "order_number": payload.get("order_number"),
                "total_amount": payload.get("total_amount"),
                "net_margin_pct": payload.get("net_margin_pct"),
                "applied_coupon_codes": payload.get("applied_coupon_codes", []),
                "oversell_detected": payload.get("oversell_detected"),
            }
        if tool_name == "request_return":
            return {
                "return_id": payload.get("id"),
                "shared_inventory_available_after": payload.get("shared_inventory_available_after"),
            }
        if tool_name == "request_refund":
            return {
                "refund_id": payload.get("id"),
                "amount": payload.get("amount"),
                "loyalty_points_reversed": payload.get("loyalty_points_reversed"),
            }
        if tool_name == "apply_coupon":
            return {
                "net_total_amount": payload.get("net_total_amount"),
                "margin_violated": payload.get("margin_violated"),
            }
        if tool_name == "check_inventory":
            return {
                "sku": payload.get("sku"),
                "available_quantity": payload.get("available_quantity"),
            }
        return {"tool_name": tool_name, "status": "ok"}
