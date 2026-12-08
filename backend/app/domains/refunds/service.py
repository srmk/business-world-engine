"""Refund domain service implementing VULNERABLE vs FIXED loyalty point clawback."""

from decimal import ROUND_HALF_UP, Decimal

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.loyalty.service import LoyaltyService
from backend.app.domains.orders.models import Order, OrderItem
from backend.app.domains.retailers.lookup import DEFAULT_RETAILER_CODE, resolve_retailer
from backend.app.domains.returns.models import Refund, ReturnRecord
from backend.app.domains.simulation.modes import SimulationMode, quantize_money
from backend.app.schemas.retail import CreateRefundRequest, RefundResponse

logger = structlog.get_logger(__name__)


class RefundService:
    """Issue simulated monetary refunds for returns and enforce loyalty point reversal."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.loyalty_service = LoyaltyService(session)

    async def create_refund(
        self,
        payload: CreateRefundRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> RefundResponse:
        """Process a refund in SQLite, reversing loyalty points in FIXED mode only."""
        retailer = await resolve_retailer(self.session, retailer_code)

        if payload.idempotency_key:
            existing_by_key = await self.session.scalar(
                select(Refund).where(
                    Refund.retailer_id == retailer.id,
                    Refund.idempotency_key == payload.idempotency_key,
                )
            )
            if existing_by_key is not None:
                order_row = await self.session.scalar(
                    select(Order).where(Order.id == existing_by_key.order_id)
                )
                return RefundResponse(
                    id=existing_by_key.id,
                    return_id=existing_by_key.return_id,
                    order_id=existing_by_key.order_id,
                    currency=existing_by_key.currency,
                    amount=existing_by_key.amount,
                    status=existing_by_key.status,
                    idempotency_key=existing_by_key.idempotency_key,
                    mode=payload.mode,
                    order_refunded_total=(
                        order_row.refunded_amount
                        if order_row is not None
                        else existing_by_key.amount
                    ),
                    loyalty_points_reversed=0,
                    loyalty_reversal_skipped=payload.mode == SimulationMode.VULNERABLE,
                    created_at=existing_by_key.created_at,
                )

        return_rec = await self.session.scalar(
            select(ReturnRecord).where(
                ReturnRecord.id == payload.return_id,
                ReturnRecord.retailer_id == retailer.id,
            )
        )
        if return_rec is None:
            raise NotFoundError(
                message=f"Return record '{payload.return_id}' not found.",
                code="RETURN_NOT_FOUND",
            )

        existing_for_return = await self.session.scalar(
            select(Refund).where(Refund.return_id == return_rec.id)
        )
        if existing_for_return is not None:
            raise ConflictError(
                message=f"Return '{return_rec.id}' has already been refunded.",
                code="RETURN_ALREADY_REFUNDED",
            )

        order = await self.session.scalar(select(Order).where(Order.id == return_rec.order_id))
        order_item = await self.session.scalar(
            select(OrderItem).where(OrderItem.id == return_rec.order_item_id)
        )
        assert order is not None and order_item is not None

        remaining_refundable = quantize_money(
            max(Decimal("0.00"), order.total_amount - order.refunded_amount)
        )

        if payload.amount is not None:
            refund_amount = quantize_money(payload.amount)
        else:
            proportional = (
                order_item.line_total * Decimal(return_rec.quantity) / Decimal(order_item.quantity)
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            refund_amount = min(remaining_refundable, proportional)

        if refund_amount > remaining_refundable:
            raise ValidationAppError(
                message=(
                    f"Requested refund amount {refund_amount} exceeds remaining "
                    f"refundable order balance {remaining_refundable}."
                ),
                code="REFUND_EXCEEDS_ORDER_TOTAL",
            )

        refund = Refund(
            retailer_id=retailer.id,
            return_id=return_rec.id,
            order_id=order.id,
            simulation_id=payload.simulation_id or return_rec.simulation_id,
            currency=order.currency,
            amount=refund_amount,
            status="completed",
            idempotency_key=payload.idempotency_key,
        )
        self.session.add(refund)

        order.refunded_amount = quantize_money(order.refunded_amount + refund_amount)
        order.status = (
            "refunded" if order.refunded_amount >= order.total_amount else "partially_refunded"
        )
        order.updated_at = utc_now()

        if payload.mode == SimulationMode.FIXED:
            points_reversed = await self.loyalty_service.reverse_points_for_refund(
                order=order,
                refund_amount=refund_amount,
                simulation_id=payload.simulation_id or return_rec.simulation_id,
                idempotency_key=payload.idempotency_key,
            )
            reversal_skipped = False
        else:
            # VULNERABLE mode: refund completes without reversing loyalty points
            points_reversed = 0
            reversal_skipped = True

        await self.session.commit()
        await self.session.refresh(refund)

        logger.info(
            "refund.created",
            order_number=order.order_number,
            amount=str(refund.amount),
            mode=payload.mode.value,
            loyalty_points_reversed=points_reversed,
            loyalty_reversal_skipped=reversal_skipped,
        )
        return RefundResponse(
            id=refund.id,
            return_id=refund.return_id,
            order_id=refund.order_id,
            currency=refund.currency,
            amount=refund.amount,
            status=refund.status,
            idempotency_key=refund.idempotency_key,
            mode=payload.mode,
            order_refunded_total=order.refunded_amount,
            loyalty_points_reversed=points_reversed,
            loyalty_reversal_skipped=reversal_skipped,
            created_at=refund.created_at,
        )
