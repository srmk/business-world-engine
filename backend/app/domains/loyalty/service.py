"""Loyalty account and immutable points ledger domain service."""

import uuid
from decimal import ROUND_HALF_UP, Decimal

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.agents.models import Shopper
from backend.app.domains.loyalty.models import LoyaltyAccount, LoyaltyTransaction
from backend.app.domains.orders.models import Order
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_retailer,
    resolve_shopper,
)
from backend.app.schemas.retail import LoyaltyAccountResponse, LoyaltyTransactionResponse

logger = structlog.get_logger(__name__)

INR_PER_EARNED_POINT = Decimal("100.00")
INR_VALUE_PER_POINT = Decimal("1.00")


class LoyaltyService:
    """Manage customer loyalty balances, earn/redeem postings, and refund clawbacks."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_account(
        self,
        customer_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> LoyaltyAccountResponse:
        """Fetch loyalty balance summary for a customer UUID or handle."""
        retailer = await resolve_retailer(self.session, retailer_code)
        shopper = await resolve_shopper(self.session, retailer.id, customer_ref)
        account = await self._load_account_for_shopper(retailer.id, shopper.id)
        return LoyaltyAccountResponse(
            id=account.id,
            customer_id=shopper.id,
            customer_handle=shopper.handle,
            account_number=account.account_number,
            tier=account.tier,
            points_balance=account.points_balance,
            lifetime_points_earned=account.lifetime_points_earned,
            lifetime_points_redeemed=account.lifetime_points_redeemed,
            updated_at=account.updated_at,
        )

    async def list_transactions(
        self,
        customer_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> list[LoyaltyTransactionResponse]:
        """Return immutable loyalty ledger transactions for a customer newest-first."""
        retailer = await resolve_retailer(self.session, retailer_code)
        shopper = await resolve_shopper(self.session, retailer.id, customer_ref)
        account = await self._load_account_for_shopper(retailer.id, shopper.id)
        rows = list(
            (
                await self.session.scalars(
                    select(LoyaltyTransaction)
                    .where(LoyaltyTransaction.loyalty_account_id == account.id)
                    .order_by(LoyaltyTransaction.created_at.desc(), LoyaltyTransaction.id.desc())
                )
            ).all()
        )
        return [LoyaltyTransactionResponse.model_validate(tx) for tx in rows]

    async def redeem_points(
        self,
        *,
        retailer_id: uuid.UUID,
        shopper: Shopper,
        points: int,
        simulation_id: uuid.UUID | None,
        order_id: uuid.UUID | None = None,
        reason: str = "Checkout loyalty points redemption",
        idempotency_key: str | None = None,
    ) -> Decimal:
        """Redeem customer loyalty points toward checkout discount (1 point = INR 1.00)."""
        if points <= 0:
            return Decimal("0.00")

        account = await self._load_account_for_shopper(retailer_id, shopper.id)
        if account.points_balance < points:
            raise ConflictError(
                message=(
                    f"Insufficient loyalty points: requested {points}, "
                    f"available {account.points_balance}."
                ),
                code="INSUFFICIENT_LOYALTY_POINTS",
            )

        new_balance = account.points_balance - points
        account.points_balance = new_balance
        account.lifetime_points_redeemed += points
        account.updated_at = utc_now()

        self.session.add(
            LoyaltyTransaction(
                retailer_id=retailer_id,
                loyalty_account_id=account.id,
                order_id=order_id,
                simulation_id=simulation_id,
                transaction_type="redeem",
                points_delta=-points,
                balance_after=new_balance,
                reason=reason,
                idempotency_key=idempotency_key,
            )
        )
        await self.session.flush()
        return (Decimal(points) * INR_VALUE_PER_POINT).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    async def award_points_for_order(
        self,
        *,
        order: Order,
        eligible_net_amount: Decimal,
        shopper_id: uuid.UUID,
    ) -> int:
        """Award loyalty points on eligible net spend (1 point per INR 100)."""
        if eligible_net_amount <= Decimal("0.00"):
            return 0

        points_earned = int(eligible_net_amount // INR_PER_EARNED_POINT)
        if points_earned <= 0:
            return 0

        account = await self.session.scalar(
            select(LoyaltyAccount).where(
                LoyaltyAccount.retailer_id == order.retailer_id,
                LoyaltyAccount.shopper_id == shopper_id,
            )
        )
        if account is None:
            return 0

        new_balance = account.points_balance + points_earned
        account.points_balance = new_balance
        account.lifetime_points_earned += points_earned
        account.updated_at = utc_now()

        self.session.add(
            LoyaltyTransaction(
                retailer_id=order.retailer_id,
                loyalty_account_id=account.id,
                order_id=order.id,
                simulation_id=order.simulation_id,
                transaction_type="earn",
                points_delta=points_earned,
                balance_after=new_balance,
                reason=f"Earned on order {order.order_number}",
            )
        )
        await self.session.flush()
        logger.info(
            "loyalty.points_awarded",
            order_number=order.order_number,
            points_earned=points_earned,
            balance_after=new_balance,
        )
        return points_earned

    async def reverse_points_for_refund(
        self,
        *,
        order: Order,
        refund_amount: Decimal,
        simulation_id: uuid.UUID | None = None,
        idempotency_key: str | None = None,
    ) -> int:
        """Proportionally reverse loyalty points earned on an order when refunded in FIXED mode."""
        if order.shopper_id is None or order.total_amount <= Decimal("0.00"):
            return 0

        account = await self.session.scalar(
            select(LoyaltyAccount).where(
                LoyaltyAccount.retailer_id == order.retailer_id,
                LoyaltyAccount.shopper_id == order.shopper_id,
            )
        )
        if account is None:
            return 0

        earned_total = int(
            await self.session.scalar(
                select(func.coalesce(func.sum(LoyaltyTransaction.points_delta), 0)).where(
                    LoyaltyTransaction.loyalty_account_id == account.id,
                    LoyaltyTransaction.order_id == order.id,
                    LoyaltyTransaction.transaction_type == "earn",
                )
            )
            or 0
        )
        already_reversed = abs(
            int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(LoyaltyTransaction.points_delta), 0)).where(
                        LoyaltyTransaction.loyalty_account_id == account.id,
                        LoyaltyTransaction.order_id == order.id,
                        LoyaltyTransaction.transaction_type == "reversal",
                    )
                )
                or 0
            )
        )
        remaining_to_reverse = max(0, earned_total - already_reversed)
        if remaining_to_reverse == 0:
            return 0

        ratio = min(Decimal("1.00"), refund_amount / order.total_amount)
        proportional_target = int(
            (Decimal(earned_total) * ratio).to_integral_value(rounding=ROUND_HALF_UP)
        )
        nonzero_floor = 1 if refund_amount > 0 else 0
        target_reversal = min(remaining_to_reverse, max(nonzero_floor, proportional_target))
        actual_reversal = min(account.points_balance, target_reversal)
        if actual_reversal <= 0:
            return 0

        new_balance = account.points_balance - actual_reversal
        account.points_balance = new_balance
        account.updated_at = utc_now()

        self.session.add(
            LoyaltyTransaction(
                retailer_id=order.retailer_id,
                loyalty_account_id=account.id,
                order_id=order.id,
                simulation_id=simulation_id or order.simulation_id,
                transaction_type="reversal",
                points_delta=-actual_reversal,
                balance_after=new_balance,
                reason=f"Refund clawback for order {order.order_number}",
                idempotency_key=idempotency_key,
            )
        )
        await self.session.flush()
        logger.info(
            "loyalty.points_reversed",
            order_number=order.order_number,
            points_reversed=actual_reversal,
            balance_after=new_balance,
        )
        return actual_reversal

    async def _load_account_for_shopper(
        self, retailer_id: uuid.UUID, shopper_id: uuid.UUID
    ) -> LoyaltyAccount:
        account = await self.session.scalar(
            select(LoyaltyAccount).where(
                LoyaltyAccount.retailer_id == retailer_id,
                LoyaltyAccount.shopper_id == shopper_id,
            )
        )
        if account is None:
            raise NotFoundError(
                message=f"Loyalty account for customer '{shopper_id}' not found.",
                code="LOYALTY_ACCOUNT_NOT_FOUND",
            )
        if account.points_balance < 0:
            raise ValidationAppError(
                message="Loyalty account balance is invalid.",
                code="INVALID_LOYALTY_BALANCE",
            )
        return account
