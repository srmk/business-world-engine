"""Deterministic Digital Twin transaction engine with ACID locking and tracing."""

import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, text, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from backend.app.modules.configurations.models import BusinessConfigurationVersion
from simulation.commands.schemas import CommandExecutionResult, CommandRequest
from simulation.digital_twin.models import (
    DigitalTwinWorkspace,
    TwinCart,
    TwinCartLine,
    TwinCoupon,
    TwinCouponRedemption,
    TwinInventoryPosition,
    TwinLoyaltyAccount,
    TwinLoyaltyEntry,
    TwinOrder,
    TwinOrderLine,
    TwinPrice,
    TwinPromotion,
    TwinRefund,
    TwinReturn,
    TwinTraceEvent,
    TwinVariant,
)
from simulation.transactions.inventory_ops import (
    TransactionRejectionError,
    atomic_commit_checkout_stock,
    atomic_release_reservation,
    atomic_reserve_stock,
)
from simulation.transactions.policy import (
    HUNDRED,
    EffectiveChannelPolicy,
    calculate_promotion_discount,
    compute_available_to_sell,
    quantize_money,
    resolve_effective_policy,
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class TransactionEngine:
    """Executes allowlisted commands deterministically inside an isolated Digital Twin."""

    def __init__(self, session_factory: Callable[[], Session] | None = None) -> None:
        self._session_factory = session_factory

    @property
    def session_factory(self) -> Callable[[], Session] | None:
        return self._session_factory

    def execute(
        self,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        request: CommandRequest,
        session: Session | None = None,
    ) -> CommandExecutionResult:
        """Run one validated command inside a transactional boundary and trace the outcome."""
        if session is not None:
            return self._execute_with_existing_session(
                session, tenant_id=tenant_id, twin_id=twin_id, request=request
            )
        if self._session_factory is None:
            raise RuntimeError("TransactionEngine requires either session or session_factory.")

        max_attempts = 6
        for attempt in range(max_attempts):
            db = self._session_factory()
            try:
                return self._execute_in_owned_session(
                    db, tenant_id=tenant_id, twin_id=twin_id, request=request
                )
            except OperationalError as exc:
                db.rollback()
                if "locked" in str(exc).lower() and attempt < max_attempts - 1:
                    time.sleep(0.02 * (attempt + 1))
                    continue
                raise
            finally:
                db.close()
        raise RuntimeError("Exhausted retries acquiring database transaction lock.")

    def release_reservation(
        self,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        reservation_id: uuid.UUID,
        session: Session | None = None,
    ) -> dict[str, Any]:
        """Release an active inventory reservation inside a transaction."""
        if session is not None:
            res = atomic_release_reservation(
                session, twin_id=twin_id, tenant_id=tenant_id, reservation_id=reservation_id
            )
            return {"reservation_id": str(res.id), "status": res.status}

        if self._session_factory is None:
            raise RuntimeError("TransactionEngine requires either session or session_factory.")
        db = self._session_factory()
        try:
            if db.bind is not None and db.bind.dialect.name == "sqlite":
                db.execute(text("PRAGMA busy_timeout = 5000"))
                db.execute(text("BEGIN IMMEDIATE"))
            res = atomic_release_reservation(
                db, twin_id=twin_id, tenant_id=tenant_id, reservation_id=reservation_id
            )
            db.commit()
            return {"reservation_id": str(res.id), "status": res.status}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _execute_in_owned_session(
        self,
        db: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        request: CommandRequest,
    ) -> CommandExecutionResult:
        if db.bind is not None and db.bind.dialect.name == "sqlite":
            db.execute(text("PRAGMA busy_timeout = 5000"))
            db.execute(text("BEGIN IMMEDIATE"))

        replay = self._check_idempotent_replay(db, twin_id=twin_id, request=request)
        if replay is not None:
            db.rollback()
            return replay

        state_before: dict[str, Any] = {}
        try:
            workspace, policy, channel_code, location_code = self._load_workspace_and_policy(
                db, tenant_id=tenant_id, twin_id=twin_id, request=request
            )
            state_before = self._capture_state_snapshot(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                sku=self._extract_sku(request),
                location_code=location_code,
            )
            entity_refs, data = self._dispatch(
                db,
                workspace=workspace,
                policy=policy,
                request=request,
                channel_code=channel_code,
                location_code=location_code,
            )
            state_after = self._capture_state_snapshot(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                sku=self._extract_sku(request),
                location_code=location_code,
            )
            trace = TwinTraceEvent(
                twin_id=twin_id,
                tenant_id=tenant_id,
                run_id=request.run_id,
                scenario_id=request.scenario_id,
                actor_key=request.actor_key,
                channel_code=channel_code,
                command_name=request.command_name,
                validated_inputs=request.parameters,
                state_before=state_before,
                state_after=state_after,
                result_status="success",
                correlation_id=request.correlation_id,
                causation_id=request.causation_id,
                entity_refs=entity_refs,
                idempotency_key=request.idempotency_key,
            )
            db.add(trace)
            db.commit()
            return CommandExecutionResult(
                trace_id=trace.id,
                command_name=request.command_name,
                actor_key=request.actor_key,
                channel_code=channel_code,
                location_code=location_code,
                result_status="success",
                state_before=state_before,
                state_after=state_after,
                entity_refs=entity_refs,
                data=data,
            )
        except IntegrityError:
            db.rollback()
            replay_after = self._check_idempotent_replay(db, twin_id=twin_id, request=request)
            if replay_after is not None:
                return replay_after
            raise
        except TransactionRejectionError as rej:
            db.rollback()
            return self._record_rejected_trace(
                db,
                tenant_id=tenant_id,
                twin_id=twin_id,
                request=request,
                state_before=state_before,
                error_code=rej.code,
                error_message=rej.message,
            )

    def _execute_with_existing_session(
        self,
        db: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        request: CommandRequest,
    ) -> CommandExecutionResult:
        replay = self._check_idempotent_replay(db, twin_id=twin_id, request=request)
        if replay is not None:
            return replay

        workspace, policy, channel_code, location_code = self._load_workspace_and_policy(
            db, tenant_id=tenant_id, twin_id=twin_id, request=request
        )
        state_before = self._capture_state_snapshot(
            db,
            twin_id=twin_id,
            tenant_id=tenant_id,
            actor_key=request.actor_key,
            sku=self._extract_sku(request),
            location_code=location_code,
        )
        savepoint = db.begin_nested()
        try:
            entity_refs, data = self._dispatch(
                db,
                workspace=workspace,
                policy=policy,
                request=request,
                channel_code=channel_code,
                location_code=location_code,
            )
            state_after = self._capture_state_snapshot(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                sku=self._extract_sku(request),
                location_code=location_code,
            )
            trace = TwinTraceEvent(
                twin_id=twin_id,
                tenant_id=tenant_id,
                run_id=request.run_id,
                scenario_id=request.scenario_id,
                actor_key=request.actor_key,
                channel_code=channel_code,
                command_name=request.command_name,
                validated_inputs=request.parameters,
                state_before=state_before,
                state_after=state_after,
                result_status="success",
                correlation_id=request.correlation_id,
                causation_id=request.causation_id,
                entity_refs=entity_refs,
                idempotency_key=request.idempotency_key,
            )
            db.add(trace)
            savepoint.commit()
            db.flush()
            return CommandExecutionResult(
                trace_id=trace.id,
                command_name=request.command_name,
                actor_key=request.actor_key,
                channel_code=channel_code,
                location_code=location_code,
                result_status="success",
                state_before=state_before,
                state_after=state_after,
                entity_refs=entity_refs,
                data=data,
            )
        except TransactionRejectionError as rej:
            savepoint.rollback()
            trace = TwinTraceEvent(
                twin_id=twin_id,
                tenant_id=tenant_id,
                run_id=request.run_id,
                scenario_id=request.scenario_id,
                actor_key=request.actor_key,
                channel_code=channel_code,
                command_name=request.command_name,
                validated_inputs=request.parameters,
                state_before=state_before,
                state_after=state_before,
                result_status="rejected",
                error_code=rej.code,
                error_message=rej.message,
                correlation_id=request.correlation_id,
                causation_id=request.causation_id,
                entity_refs={},
                idempotency_key=request.idempotency_key,
            )
            db.add(trace)
            db.flush()
            return CommandExecutionResult(
                trace_id=trace.id,
                command_name=request.command_name,
                actor_key=request.actor_key,
                channel_code=channel_code,
                location_code=location_code,
                result_status="rejected",
                error_code=rej.code,
                error_message=rej.message,
                state_before=state_before,
                state_after=state_before,
                entity_refs={},
                data={},
            )

    def _record_rejected_trace(
        self,
        db: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        request: CommandRequest,
        state_before: dict[str, Any],
        error_code: str,
        error_message: str,
    ) -> CommandExecutionResult:
        if db.bind is not None and db.bind.dialect.name == "sqlite":
            db.execute(text("PRAGMA busy_timeout = 5000"))
            db.execute(text("BEGIN IMMEDIATE"))
        channel_code = request.resolved_channel_code()
        location_code = request.resolved_location_code()
        trace = TwinTraceEvent(
            twin_id=twin_id,
            tenant_id=tenant_id,
            run_id=request.run_id,
            scenario_id=request.scenario_id,
            actor_key=request.actor_key,
            channel_code=channel_code,
            command_name=request.command_name,
            validated_inputs=request.parameters,
            state_before=state_before,
            state_after=state_before,
            result_status="rejected",
            error_code=error_code,
            error_message=error_message[:500],
            correlation_id=request.correlation_id,
            causation_id=request.causation_id,
            entity_refs={},
            idempotency_key=request.idempotency_key,
        )
        db.add(trace)
        db.commit()
        return CommandExecutionResult(
            trace_id=trace.id,
            command_name=request.command_name,
            actor_key=request.actor_key,
            channel_code=channel_code,
            location_code=location_code,
            result_status="rejected",
            error_code=error_code,
            error_message=error_message,
            state_before=state_before,
            state_after=state_before,
            entity_refs={},
            data={},
        )

    def _check_idempotent_replay(
        self, db: Session, *, twin_id: uuid.UUID, request: CommandRequest
    ) -> CommandExecutionResult | None:
        if not request.idempotency_key:
            return None
        prior = db.scalar(
            select(TwinTraceEvent).where(
                TwinTraceEvent.twin_id == twin_id,
                TwinTraceEvent.command_name == request.command_name,
                TwinTraceEvent.idempotency_key == request.idempotency_key,
            )
        )
        if prior is None:
            return None
        return CommandExecutionResult(
            trace_id=prior.id,
            command_name=prior.command_name,
            actor_key=prior.actor_key,
            channel_code=prior.channel_code,
            location_code=request.resolved_location_code(),
            result_status="idempotent_replay",
            error_code=prior.error_code,
            error_message=prior.error_message,
            state_before=prior.state_before,
            state_after=prior.state_after,
            entity_refs=prior.entity_refs,
            data={"replayed_from_trace_id": str(prior.id), "original_status": prior.result_status},
        )

    def _load_workspace_and_policy(
        self,
        db: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        request: CommandRequest,
    ) -> tuple[DigitalTwinWorkspace, EffectiveChannelPolicy, str, str]:
        workspace = db.scalar(
            select(DigitalTwinWorkspace).where(
                DigitalTwinWorkspace.id == twin_id,
                DigitalTwinWorkspace.tenant_id == tenant_id,
            )
        )
        if workspace is None:
            raise TransactionRejectionError("TWIN_NOT_FOUND", "Digital Twin workspace not found.")

        cfg_ver = db.scalar(
            select(BusinessConfigurationVersion).where(
                BusinessConfigurationVersion.id == workspace.business_configuration_version_id,
                BusinessConfigurationVersion.tenant_id == tenant_id,
            )
        )
        if cfg_ver is None:
            raise TransactionRejectionError("CONFIG_NOT_FOUND", "Policy configuration not found.")

        channel_code = request.resolved_channel_code()
        explicit_loc = request.location_code or (
            str(request.parameters["location_code"]).strip().upper()
            if request.parameters.get("location_code")
            else None
        )
        location_code = explicit_loc or request.resolved_location_code()

        # If caller omitted explicit location and default location doesn't hold the SKU, pick first
        sku = self._extract_sku(request)
        if explicit_loc is None and sku:
            exact = db.scalar(
                select(TwinInventoryPosition).where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == tenant_id,
                    TwinInventoryPosition.sku == sku,
                    TwinInventoryPosition.location_code == location_code,
                )
            )
            if exact is None:
                fallback = db.scalar(
                    select(TwinInventoryPosition)
                    .where(
                        TwinInventoryPosition.twin_id == twin_id,
                        TwinInventoryPosition.tenant_id == tenant_id,
                        TwinInventoryPosition.sku == sku,
                    )
                    .order_by(TwinInventoryPosition.location_code.asc())
                )
                if fallback is not None:
                    location_code = fallback.location_code

        policy = resolve_effective_policy(
            cfg_ver.policy_payload, channel_code=channel_code, location_code=location_code
        )
        return workspace, policy, channel_code, location_code

    def _extract_sku(self, request: CommandRequest) -> str | None:
        raw = request.parameters.get("sku")
        return str(raw).strip() if raw else None

    def _capture_state_snapshot(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        actor_key: str,
        sku: str | None,
        location_code: str,
    ) -> dict[str, Any]:
        snap: dict[str, Any] = {}
        if sku:
            pos = db.scalar(
                select(TwinInventoryPosition).where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == tenant_id,
                    TwinInventoryPosition.sku == sku,
                    TwinInventoryPosition.location_code == location_code,
                )
            )
            if pos is not None:
                snap["inventory"] = {
                    "sku": sku,
                    "location_code": location_code,
                    "on_hand": pos.on_hand,
                    "reserved": pos.reserved,
                    "allocated": pos.allocated,
                }
        acct = db.scalar(
            select(TwinLoyaltyAccount).where(
                TwinLoyaltyAccount.twin_id == twin_id,
                TwinLoyaltyAccount.tenant_id == tenant_id,
                TwinLoyaltyAccount.actor_key == actor_key,
            )
        )
        if acct is not None:
            snap["loyalty_points"] = acct.points_balance
        return snap

    def _resolve_price(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        sku: str,
        channel_code: str,
    ) -> TwinPrice:
        price = db.scalar(
            select(TwinPrice).where(
                TwinPrice.twin_id == twin_id,
                TwinPrice.tenant_id == tenant_id,
                TwinPrice.sku == sku,
                TwinPrice.channel_code == channel_code,
            )
        )
        if price is None:
            price = db.scalar(
                select(TwinPrice)
                .where(
                    TwinPrice.twin_id == twin_id,
                    TwinPrice.tenant_id == tenant_id,
                    TwinPrice.sku == sku,
                )
                .order_by(TwinPrice.channel_code.asc())
            )
        if price is None:
            raise TransactionRejectionError(
                "PRICE_NOT_FOUND", f"No price configured for SKU '{sku}'."
            )
        return price

    def _get_or_create_active_cart(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        actor_key: str,
        channel_code: str,
        location_code: str,
    ) -> TwinCart:
        cart = db.scalar(
            select(TwinCart).where(
                TwinCart.twin_id == twin_id,
                TwinCart.tenant_id == tenant_id,
                TwinCart.actor_key == actor_key,
                TwinCart.channel_code == channel_code,
                TwinCart.status == "active",
            )
        )
        if cart is None:
            cart = TwinCart(
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=actor_key,
                channel_code=channel_code,
                location_code=location_code,
                applied_coupon_codes=[],
                applied_promotion_codes=[],
                redeemed_points=0,
                status="active",
            )
            db.add(cart)
            db.flush()
        return cart

    def _get_or_create_loyalty_account(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        actor_key: str,
    ) -> TwinLoyaltyAccount:
        acct = db.scalar(
            select(TwinLoyaltyAccount).where(
                TwinLoyaltyAccount.twin_id == twin_id,
                TwinLoyaltyAccount.tenant_id == tenant_id,
                TwinLoyaltyAccount.actor_key == actor_key,
            )
        )
        if acct is None:
            acct = TwinLoyaltyAccount(
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=actor_key,
                points_balance=0,
            )
            db.add(acct)
            db.flush()
        return acct

    def _dispatch(
        self,
        db: Session,
        *,
        workspace: DigitalTwinWorkspace,
        policy: EffectiveChannelPolicy,
        request: CommandRequest,
        channel_code: str,
        location_code: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        cmd = request.command_name
        params = request.parameters
        twin_id = workspace.id
        tenant_id = workspace.tenant_id

        if cmd == "browse_products":
            variants = list(
                db.scalars(
                    select(TwinVariant)
                    .where(TwinVariant.twin_id == twin_id, TwinVariant.tenant_id == tenant_id)
                    .order_by(TwinVariant.sku.asc())
                ).all()
            )
            return {}, {"skus": [v.sku for v in variants], "count": len(variants)}

        if cmd == "view_product":
            sku = str(params.get("sku", "")).strip()
            if not sku:
                raise TransactionRejectionError("MISSING_SKU", "Parameter 'sku' is required.")
            variant = db.scalar(
                select(TwinVariant).where(
                    TwinVariant.twin_id == twin_id,
                    TwinVariant.tenant_id == tenant_id,
                    TwinVariant.sku == sku,
                )
            )
            if variant is None:
                raise TransactionRejectionError("SKU_NOT_FOUND", f"Unknown SKU '{sku}'.")
            price = self._resolve_price(
                db, twin_id=twin_id, tenant_id=tenant_id, sku=sku, channel_code=channel_code
            )
            pos = db.scalar(
                select(TwinInventoryPosition).where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == tenant_id,
                    TwinInventoryPosition.sku == sku,
                    TwinInventoryPosition.location_code == location_code,
                )
            )
            avail = compute_available_to_sell(pos, policy) if pos is not None else 0
            eff_price = price.sale_price if price.sale_price is not None else price.list_price
            return {"sku": sku}, {
                "sku": sku,
                "title": variant.title,
                "unit_price": str(quantize_money(eff_price)),
                "available_to_sell": avail,
            }

        if cmd == "add_to_cart":
            sku = str(params.get("sku", "")).strip()
            qty = int(params.get("quantity", 1))
            if not sku or qty <= 0:
                raise TransactionRejectionError(
                    "INVALID_CART_INPUT", "Valid 'sku' and positive 'quantity' are required."
                )
            if policy.max_quantity_per_sku is not None and qty > policy.max_quantity_per_sku:
                raise TransactionRejectionError(
                    "MAX_QUANTITY_EXCEEDED",
                    f"Quantity {qty} exceeds max_quantity_per_sku ({policy.max_quantity_per_sku}).",
                )
            price = self._resolve_price(
                db, twin_id=twin_id, tenant_id=tenant_id, sku=sku, channel_code=channel_code
            )
            eff_price = quantize_money(
                price.sale_price if price.sale_price is not None else price.list_price
            )
            cart = self._get_or_create_active_cart(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                channel_code=channel_code,
                location_code=location_code,
            )
            line = db.scalar(
                select(TwinCartLine).where(
                    TwinCartLine.cart_id == cart.id, TwinCartLine.sku == sku
                )
            )
            if line is None:
                line = TwinCartLine(
                    twin_id=twin_id,
                    tenant_id=tenant_id,
                    cart_id=cart.id,
                    sku=sku,
                    quantity=qty,
                    unit_price=eff_price,
                )
                db.add(line)
            else:
                new_qty = line.quantity + qty
                if (
                    policy.max_quantity_per_sku is not None
                    and new_qty > policy.max_quantity_per_sku
                ):
                    raise TransactionRejectionError(
                        "MAX_QUANTITY_EXCEEDED",
                        f"Quantity {new_qty} exceeds max_quantity_per_sku.",
                    )
                line.quantity = new_qty
                line.unit_price = eff_price
            db.flush()
            return {"cart_id": str(cart.id), "sku": sku}, {
                "cart_id": str(cart.id),
                "sku": sku,
                "quantity": line.quantity,
            }

        if cmd == "apply_coupon":
            code = str(params.get("coupon_code") or params.get("code") or "").strip().upper()
            if not code:
                raise TransactionRejectionError(
                    "MISSING_COUPON", "Parameter 'coupon_code' required."
                )
            coupon = db.scalar(
                select(TwinCoupon).where(
                    TwinCoupon.twin_id == twin_id,
                    TwinCoupon.tenant_id == tenant_id,
                    TwinCoupon.code == code,
                )
            )
            if coupon is None:
                raise TransactionRejectionError("COUPON_NOT_FOUND", f"Unknown coupon '{code}'.")
            now = datetime.now(UTC)
            if (
                policy.enforce_validity_window
                and coupon.expires_at is not None
                and _as_utc(coupon.expires_at) < now
            ):
                raise TransactionRejectionError("COUPON_EXPIRED", f"Coupon '{code}' has expired.")

            cart = self._get_or_create_active_cart(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                channel_code=channel_code,
                location_code=location_code,
            )
            existing_coupons = list(cart.applied_coupon_codes)
            if code in existing_coupons:
                raise TransactionRejectionError(
                    "DUPLICATE_COUPON_IN_CART", f"Coupon '{code}' already applied."
                )
            if len(existing_coupons) + 1 > policy.max_coupons_per_order:
                raise TransactionRejectionError(
                    "COUPON_LIMIT_EXCEEDED",
                    f"Cannot exceed max_coupons_per_order ({policy.max_coupons_per_order}).",
                )
            if not policy.allow_coupon_with_promotion and cart.applied_promotion_codes:
                raise TransactionRejectionError(
                    "COUPON_PROMOTION_CONFLICT",
                    "Policy forbids combining coupons with promotions.",
                )
            self._check_coupon_usage_limits(
                db, twin_id=twin_id, tenant_id=tenant_id, coupon=coupon, actor_key=request.actor_key
            )
            existing_coupons.append(code)
            cart.applied_coupon_codes = existing_coupons
            promos = list(cart.applied_promotion_codes)
            if coupon.promotion_code not in promos:
                promos.append(coupon.promotion_code)
            cart.applied_promotion_codes = promos
            db.flush()
            return {"cart_id": str(cart.id), "coupon_code": code}, {
                "applied_coupons": existing_coupons
            }

        if cmd == "redeem_points":
            if not policy.loyalty_enabled or policy.point_redemption_value is None:
                raise TransactionRejectionError(
                    "LOYALTY_DISABLED", "Loyalty redemption is disabled in policy."
                )
            points = int(params.get("points", 0))
            if points <= 0:
                raise TransactionRejectionError("INVALID_POINTS", "Points must be positive.")
            cart = self._get_or_create_active_cart(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                channel_code=channel_code,
                location_code=location_code,
            )
            if not policy.allow_loyalty_with_coupons and cart.applied_coupon_codes:
                raise TransactionRejectionError(
                    "LOYALTY_COUPON_CONFLICT",
                    "Policy forbids combining loyalty redemption with coupons.",
                )
            acct = self._get_or_create_loyalty_account(
                db, twin_id=twin_id, tenant_id=tenant_id, actor_key=request.actor_key
            )
            if acct.points_balance < points:
                raise TransactionRejectionError(
                    "INSUFFICIENT_POINTS",
                    f"Actor has {acct.points_balance} points; requested {points}.",
                )
            cart.redeemed_points = points
            db.flush()
            return {"cart_id": str(cart.id), "loyalty_account_id": str(acct.id)}, {
                "redeemed_points": points
            }

        if cmd == "reserve_stock":
            sku = str(params.get("sku", "")).strip()
            qty = int(params.get("quantity", 1))
            if not sku:
                raise TransactionRejectionError("MISSING_SKU", "Parameter 'sku' is required.")
            res, before, after = atomic_reserve_stock(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                channel_code=channel_code,
                sku=sku,
                location_code=location_code,
                quantity=qty,
                policy=policy,
                idempotency_key=request.idempotency_key,
            )
            return {"reservation_id": str(res.id), "sku": sku}, {
                "reservation_id": str(res.id),
                "before": before,
                "after": after,
            }

        if cmd == "checkout":
            return self._handle_checkout(
                db,
                workspace=workspace,
                policy=policy,
                request=request,
                channel_code=channel_code,
                location_code=location_code,
            )

        if cmd == "cancel_order":
            return self._handle_cancel_order(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                policy=policy,
                request=request,
            )

        if cmd == "initiate_return":
            return self._handle_return(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                policy=policy,
                request=request,
                channel_code=channel_code,
                location_code=location_code,
            )

        if cmd == "issue_refund":
            return self._handle_refund(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                policy=policy,
                request=request,
            )

        if cmd == "earn_points":
            if not policy.loyalty_enabled:
                raise TransactionRejectionError("LOYALTY_DISABLED", "Loyalty is disabled.")
            points = int(params.get("points", 0))
            if points <= 0:
                raise TransactionRejectionError("INVALID_POINTS", "Points must be positive.")
            acct = self._get_or_create_loyalty_account(
                db, twin_id=twin_id, tenant_id=tenant_id, actor_key=request.actor_key
            )
            acct.points_balance += points
            entry = TwinLoyaltyEntry(
                twin_id=twin_id,
                tenant_id=tenant_id,
                account_id=acct.id,
                actor_key=request.actor_key,
                entry_type="earn",
                points_delta=points,
                idempotency_key=request.idempotency_key,
            )
            db.add(entry)
            db.flush()
            return {"loyalty_account_id": str(acct.id), "entry_id": str(entry.id)}, {
                "points_balance": acct.points_balance
            }

        if cmd == "reverse_points":
            if not policy.loyalty_enabled:
                raise TransactionRejectionError("LOYALTY_DISABLED", "Loyalty is disabled.")
            points = int(params.get("points", 0))
            if points <= 0:
                raise TransactionRejectionError("INVALID_POINTS", "Points must be positive.")
            acct = self._get_or_create_loyalty_account(
                db, twin_id=twin_id, tenant_id=tenant_id, actor_key=request.actor_key
            )
            acct.points_balance = max(0, acct.points_balance - points)
            entry = TwinLoyaltyEntry(
                twin_id=twin_id,
                tenant_id=tenant_id,
                account_id=acct.id,
                actor_key=request.actor_key,
                entry_type="reverse",
                points_delta=-points,
                idempotency_key=request.idempotency_key,
            )
            db.add(entry)
            db.flush()
            return {"loyalty_account_id": str(acct.id), "entry_id": str(entry.id)}, {
                "points_balance": acct.points_balance
            }

        raise TransactionRejectionError("UNSUPPORTED_COMMAND", f"Unsupported command '{cmd}'.")

    def _check_coupon_usage_limits(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        coupon: TwinCoupon,
        actor_key: str,
    ) -> None:
        if coupon.single_use and coupon.uses_count >= 1:
            raise TransactionRejectionError(
                "COUPON_SINGLE_USE_EXHAUSTED",
                f"Single-use coupon '{coupon.code}' has already been redeemed.",
            )
        if coupon.max_uses is not None and coupon.uses_count >= coupon.max_uses:
            raise TransactionRejectionError(
                "COUPON_MAX_USES_EXCEEDED",
                f"Coupon '{coupon.code}' reached max_uses ({coupon.max_uses}).",
            )
        if coupon.per_customer_limit is not None:
            used_by_actor = int(
                db.scalar(
                    select(func.count(TwinCouponRedemption.id)).where(
                        TwinCouponRedemption.twin_id == twin_id,
                        TwinCouponRedemption.tenant_id == tenant_id,
                        TwinCouponRedemption.coupon_code == coupon.code,
                        TwinCouponRedemption.actor_key == actor_key,
                    )
                )
                or 0
            )
            if used_by_actor >= coupon.per_customer_limit:
                raise TransactionRejectionError(
                    "COUPON_CUSTOMER_LIMIT_EXCEEDED",
                    f"Actor '{actor_key}' exceeded per_customer_limit for '{coupon.code}'.",
                )

    def _handle_checkout(
        self,
        db: Session,
        *,
        workspace: DigitalTwinWorkspace,
        policy: EffectiveChannelPolicy,
        request: CommandRequest,
        channel_code: str,
        location_code: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        twin_id = workspace.id
        tenant_id = workspace.tenant_id
        params = request.parameters

        # Check duplicate order by idempotency_key
        if request.idempotency_key:
            existing_order = db.scalar(
                select(TwinOrder).where(
                    TwinOrder.twin_id == twin_id,
                    TwinOrder.tenant_id == tenant_id,
                    TwinOrder.idempotency_key == request.idempotency_key,
                )
            )
            if existing_order is not None:
                return {"order_id": str(existing_order.id)}, {
                    "order_id": str(existing_order.id),
                    "total": str(quantize_money(existing_order.total)),
                }

        cart = db.scalar(
            select(TwinCart).where(
                TwinCart.twin_id == twin_id,
                TwinCart.tenant_id == tenant_id,
                TwinCart.actor_key == request.actor_key,
                TwinCart.channel_code == channel_code,
                TwinCart.status == "active",
            )
        )
        items: list[tuple[str, int]] = []
        if cart is not None:
            cart_lines = list(
                db.scalars(select(TwinCartLine).where(TwinCartLine.cart_id == cart.id)).all()
            )
            items = [(line.sku, line.quantity) for line in cart_lines]

        if not items and params.get("sku"):
            items = [(str(params["sku"]).strip(), int(params.get("quantity", 1)))]

        if not items:
            raise TransactionRejectionError(
                "EMPTY_CART", "No cart items or checkout SKU provided."
            )

        # Resolve line prices and cost basis
        subtotal = Decimal("0.00")
        line_specs: list[tuple[str, int, Decimal, Decimal | None]] = []
        for sku, qty in items:
            if qty <= 0:
                raise TransactionRejectionError("INVALID_QUANTITY", "Quantity must be positive.")
            if policy.max_quantity_per_sku is not None and qty > policy.max_quantity_per_sku:
                raise TransactionRejectionError(
                    "MAX_QUANTITY_EXCEEDED",
                    f"SKU '{sku}' quantity {qty} exceeds max_quantity_per_sku.",
                )
            price = self._resolve_price(
                db, twin_id=twin_id, tenant_id=tenant_id, sku=sku, channel_code=channel_code
            )
            unit_price = quantize_money(
                price.sale_price if price.sale_price is not None else price.list_price
            )
            subtotal += quantize_money(unit_price * qty)
            line_specs.append((sku, qty, unit_price, price.cost_basis))

        # Promotions & coupons
        coupon_codes: list[str] = list(cart.applied_coupon_codes) if cart else []
        if params.get("coupon_code"):
            c_code = str(params["coupon_code"]).strip().upper()
            if c_code and c_code not in coupon_codes:
                coupon_codes.append(c_code)
        if len(coupon_codes) > policy.max_coupons_per_order:
            raise TransactionRejectionError(
                "COUPON_LIMIT_EXCEEDED",
                f"Cannot exceed max_coupons_per_order ({policy.max_coupons_per_order}).",
            )

        promo_codes: list[str] = list(cart.applied_promotion_codes) if cart else []
        for raw_p in params.get("promotion_codes", []):
            p_code = str(raw_p).strip().upper()
            if p_code and p_code not in promo_codes:
                promo_codes.append(p_code)

        # Claim coupons atomically
        for c_code in coupon_codes:
            coupon = db.scalar(
                select(TwinCoupon).where(
                    TwinCoupon.twin_id == twin_id,
                    TwinCoupon.tenant_id == tenant_id,
                    TwinCoupon.code == c_code,
                )
            )
            if coupon is None:
                raise TransactionRejectionError(
                    "COUPON_NOT_FOUND", f"Unknown coupon '{c_code}'."
                )
            if coupon.promotion_code not in promo_codes:
                promo_codes.append(coupon.promotion_code)
            now = datetime.now(UTC)
            if (
                policy.enforce_validity_window
                and coupon.expires_at is not None
                and _as_utc(coupon.expires_at) < now
            ):
                raise TransactionRejectionError("COUPON_EXPIRED", f"Coupon '{c_code}' expired.")
            self._check_coupon_usage_limits(
                db, twin_id=twin_id, tenant_id=tenant_id, coupon=coupon, actor_key=request.actor_key
            )
            conds = [TwinCoupon.id == coupon.id, TwinCoupon.version == coupon.version]
            if coupon.single_use:
                conds.append(TwinCoupon.uses_count == 0)
            if coupon.max_uses is not None:
                conds.append(TwinCoupon.uses_count < coupon.max_uses)
            upd = cast(
                CursorResult[Any],
                db.execute(
                    update(TwinCoupon)
                    .where(*conds)
                    .values(
                        uses_count=TwinCoupon.uses_count + 1,
                        version=TwinCoupon.version + 1,
                    )
                ),
            )
            if upd.rowcount != 1:
                raise TransactionRejectionError(
                    "COUPON_ATOMIC_CONFLICT", f"Coupon '{c_code}' could not be redeemed."
                )

        if coupon_codes and promo_codes and not policy.allow_coupon_with_promotion:
            # Allow promotion solely owned by the coupon itself, disallow additional promos
            coupon_owned_promos = {
                c.promotion_code
                for c in db.scalars(
                    select(TwinCoupon).where(
                        TwinCoupon.twin_id == twin_id, TwinCoupon.code.in_(coupon_codes)
                    )
                ).all()
            }
            extra_promos = [p for p in promo_codes if p not in coupon_owned_promos]
            if extra_promos:
                raise TransactionRejectionError(
                    "COUPON_PROMOTION_CONFLICT",
                    "Cannot combine coupons with separate promotions.",
                )

        promotions = (
            list(
                db.scalars(
                    select(TwinPromotion).where(
                        TwinPromotion.twin_id == twin_id,
                        TwinPromotion.tenant_id == tenant_id,
                        TwinPromotion.code.in_(promo_codes),
                    )
                ).all()
            )
            if promo_codes
            else []
        )
        try:
            discount_total, applied_promos = calculate_promotion_discount(
                subtotal, promotions, policy
            )
        except ValueError as exc:
            raise TransactionRejectionError("PROMOTION_POLICY_VIOLATION", str(exc)) from exc

        # Loyalty redemption
        redeemed_points = cart.redeemed_points if cart else int(params.get("redeem_points", 0))
        loyalty_discount = Decimal("0.00")
        if redeemed_points > 0:
            if not policy.loyalty_enabled or policy.point_redemption_value is None:
                raise TransactionRejectionError(
                    "LOYALTY_DISABLED", "Loyalty redemption is disabled."
                )
            if not policy.allow_loyalty_with_coupons and coupon_codes:
                raise TransactionRejectionError(
                    "LOYALTY_COUPON_CONFLICT", "Cannot combine loyalty redemption with coupons."
                )
            acct = self._get_or_create_loyalty_account(
                db, twin_id=twin_id, tenant_id=tenant_id, actor_key=request.actor_key
            )
            if acct.points_balance < redeemed_points:
                raise TransactionRejectionError(
                    "INSUFFICIENT_POINTS", "Insufficient loyalty points balance."
                )
            loyalty_discount = min(
                max(Decimal("0.00"), subtotal - discount_total),
                quantize_money(Decimal(redeemed_points) * policy.point_redemption_value),
            )
            acct.points_balance -= redeemed_points

        net_total = quantize_money(
            max(Decimal("0.00"), subtotal - discount_total - loyalty_discount)
        )
        if policy.max_order_total is not None and net_total > policy.max_order_total:
            raise TransactionRejectionError(
                "MAX_ORDER_TOTAL_EXCEEDED",
                f"Order total {net_total} exceeds max_order_total ({policy.max_order_total}).",
            )

        # Price floor and margin floor enforcement per unit
        total_units = sum(q for _, q, _, _ in line_specs)
        avg_discount_per_unit = (
            (discount_total + loyalty_discount) / Decimal(total_units)
            if total_units > 0
            else Decimal("0.00")
        )
        for sku, _qty, unit_price, cost_basis in line_specs:
            effective_unit_price = quantize_money(
                max(Decimal("0.00"), unit_price - avg_discount_per_unit)
            )
            if (
                policy.minimum_selling_price is not None
                and effective_unit_price < policy.minimum_selling_price
            ):
                raise TransactionRejectionError(
                    "PRICE_FLOOR_VIOLATION",
                    f"Net price {effective_unit_price} for '{sku}' is below floor "
                    f"({policy.minimum_selling_price}).",
                )
            if cost_basis is not None and effective_unit_price > Decimal("0"):
                if not policy.allow_sale_below_cost and effective_unit_price < cost_basis:
                    raise TransactionRejectionError(
                        "SALE_BELOW_COST",
                        f"Net price {effective_unit_price} for '{sku}' is below cost "
                        f"({cost_basis}).",
                    )
                margin_pct = ((effective_unit_price - cost_basis) / effective_unit_price) * HUNDRED
                if margin_pct < policy.minimum_net_margin_pct:
                    raise TransactionRejectionError(
                        "MARGIN_FLOOR_VIOLATION",
                        f"Net margin {quantize_money(margin_pct)}% for '{sku}' is below floor "
                        f"({policy.minimum_net_margin_pct}%).",
                    )

        # Atomic inventory decrement / reservation commit for every SKU line
        for sku, qty, _up, _cb in line_specs:
            atomic_commit_checkout_stock(
                db,
                twin_id=twin_id,
                tenant_id=tenant_id,
                actor_key=request.actor_key,
                sku=sku,
                location_code=location_code,
                quantity=qty,
                policy=policy,
            )

        # Earn loyalty points
        points_earned = 0
        if policy.loyalty_enabled and policy.earn_points_per_currency_unit is not None:
            points_earned = int(net_total * policy.earn_points_per_currency_unit)

        order = TwinOrder(
            twin_id=twin_id,
            tenant_id=tenant_id,
            actor_key=request.actor_key,
            channel_code=channel_code,
            location_code=location_code,
            currency=workspace.currency,
            subtotal=subtotal,
            discount_total=discount_total,
            loyalty_discount_total=loyalty_discount,
            total=net_total,
            refunded_total=Decimal("0.0000"),
            points_earned=points_earned,
            points_redeemed=redeemed_points,
            applied_promotions=applied_promos,
            applied_coupons=coupon_codes,
            status="completed",
            idempotency_key=request.idempotency_key,
        )
        db.add(order)
        db.flush()

        for sku, qty, unit_price, cost_basis in line_specs:
            db.add(
                TwinOrderLine(
                    twin_id=twin_id,
                    tenant_id=tenant_id,
                    order_id=order.id,
                    sku=sku,
                    quantity=qty,
                    returned_quantity=0,
                    unit_price=unit_price,
                    unit_cost_basis=cost_basis,
                    line_total=quantize_money(unit_price * qty),
                )
            )

        for c_code in coupon_codes:
            db.add(
                TwinCouponRedemption(
                    twin_id=twin_id,
                    tenant_id=tenant_id,
                    coupon_code=c_code,
                    actor_key=request.actor_key,
                    order_id=order.id,
                    idempotency_key=request.idempotency_key,
                )
            )

        if points_earned > 0 or redeemed_points > 0:
            acct = self._get_or_create_loyalty_account(
                db, twin_id=twin_id, tenant_id=tenant_id, actor_key=request.actor_key
            )
            if redeemed_points > 0:
                db.add(
                    TwinLoyaltyEntry(
                        twin_id=twin_id,
                        tenant_id=tenant_id,
                        account_id=acct.id,
                        order_id=order.id,
                        actor_key=request.actor_key,
                        entry_type="redeem",
                        points_delta=-redeemed_points,
                        idempotency_key=request.idempotency_key,
                    )
                )
            if points_earned > 0:
                acct.points_balance += points_earned
                db.add(
                    TwinLoyaltyEntry(
                        twin_id=twin_id,
                        tenant_id=tenant_id,
                        account_id=acct.id,
                        order_id=order.id,
                        actor_key=request.actor_key,
                        entry_type="earn",
                        points_delta=points_earned,
                        idempotency_key=request.idempotency_key,
                    )
                )

        if cart is not None:
            cart.status = "checked_out"

        db.flush()
        return {"order_id": str(order.id)}, {
            "order_id": str(order.id),
            "channel_code": channel_code,
            "location_code": location_code,
            "subtotal": str(subtotal),
            "discount_total": str(discount_total),
            "loyalty_discount_total": str(loyalty_discount),
            "total": str(net_total),
            "points_earned": points_earned,
        }

    def _handle_cancel_order(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        policy: EffectiveChannelPolicy,
        request: CommandRequest,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        order_id_raw = request.parameters.get("order_id")
        order = self._find_order(
            db,
            twin_id=twin_id,
            tenant_id=tenant_id,
            actor_key=request.actor_key,
            raw_id=order_id_raw,
        )
        if order.status != "completed":
            raise TransactionRejectionError(
                "INVALID_ORDER_STATE",
                f"Order '{order.id}' in status '{order.status}' cannot be cancelled.",
            )
        order.status = "cancelled"
        lines = list(
            db.scalars(select(TwinOrderLine).where(TwinOrderLine.order_id == order.id)).all()
        )
        for line in lines:
            db.execute(
                update(TwinInventoryPosition)
                .where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == tenant_id,
                    TwinInventoryPosition.sku == line.sku,
                    TwinInventoryPosition.location_code == order.location_code,
                )
                .values(
                    on_hand=TwinInventoryPosition.on_hand + line.quantity,
                    version=TwinInventoryPosition.version + 1,
                )
            )
        if policy.loyalty_enabled and (order.points_earned > 0 or order.points_redeemed > 0):
            acct = self._get_or_create_loyalty_account(
                db, twin_id=twin_id, tenant_id=tenant_id, actor_key=order.actor_key
            )
            delta = order.points_redeemed - order.points_earned
            acct.points_balance = max(0, acct.points_balance + delta)
            db.add(
                TwinLoyaltyEntry(
                    twin_id=twin_id,
                    tenant_id=tenant_id,
                    account_id=acct.id,
                    order_id=order.id,
                    actor_key=order.actor_key,
                    entry_type="cancel_adjustment",
                    points_delta=delta,
                )
            )
        db.flush()
        return {"order_id": str(order.id)}, {"order_id": str(order.id), "status": "cancelled"}

    def _handle_return(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        policy: EffectiveChannelPolicy,
        request: CommandRequest,
        channel_code: str,
        location_code: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        params = request.parameters
        order = self._find_order(
            db,
            twin_id=twin_id,
            tenant_id=tenant_id,
            actor_key=request.actor_key,
            raw_id=params.get("order_id"),
        )
        if order.status not in {"completed", "partially_returned"}:
            raise TransactionRejectionError(
                "INVALID_ORDER_STATE",
                f"Order '{order.id}' in status '{order.status}' cannot accept returns.",
            )
        now = datetime.now(UTC)
        if now > _as_utc(order.created_at) + timedelta(days=policy.return_window_days):
            raise TransactionRejectionError(
                "RETURN_WINDOW_EXPIRED",
                f"Order exceeds return window ({policy.return_window_days} days).",
            )

        lines = list(
            db.scalars(select(TwinOrderLine).where(TwinOrderLine.order_id == order.id)).all()
        )
        sku = str(params.get("sku") or (lines[0].sku if lines else "")).strip()
        target_line = next((ln for ln in lines if ln.sku == sku), None)
        if target_line is None:
            raise TransactionRejectionError(
                "RETURN_SKU_NOT_IN_ORDER", f"SKU '{sku}' was not purchased in order '{order.id}'."
            )
        qty = int(params.get("quantity", 1))
        remaining = target_line.quantity - target_line.returned_quantity
        if qty <= 0 or qty > remaining:
            raise TransactionRejectionError(
                "RETURN_QTY_EXCEEDED",
                f"Requested return qty {qty} exceeds remaining eligible qty ({remaining}).",
            )
        if not policy.allow_partial_returns and qty < target_line.quantity:
            raise TransactionRejectionError(
                "PARTIAL_RETURN_DISALLOWED", "Policy disallows partial returns."
            )

        target_line.returned_quantity += qty
        all_returned = all(ln.returned_quantity >= ln.quantity for ln in lines)
        order.status = "returned" if all_returned else "partially_returned"

        if policy.restock_on_return:
            restock_loc = location_code or order.location_code
            pos = db.scalar(
                select(TwinInventoryPosition).where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == tenant_id,
                    TwinInventoryPosition.sku == sku,
                    TwinInventoryPosition.location_code == restock_loc,
                )
            )
            if pos is None:
                restock_loc = order.location_code
            db.execute(
                update(TwinInventoryPosition)
                .where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == tenant_id,
                    TwinInventoryPosition.sku == sku,
                    TwinInventoryPosition.location_code == restock_loc,
                )
                .values(
                    on_hand=TwinInventoryPosition.on_hand + qty,
                    version=TwinInventoryPosition.version + 1,
                )
            )

        ret = TwinReturn(
            twin_id=twin_id,
            tenant_id=tenant_id,
            order_id=order.id,
            actor_key=request.actor_key,
            channel_code=channel_code,
            location_code=location_code,
            sku=sku,
            quantity=qty,
            reason=str(params.get("reason")) if params.get("reason") else None,
            status="completed",
            idempotency_key=request.idempotency_key,
        )
        db.add(ret)
        db.flush()
        return {"return_id": str(ret.id), "order_id": str(order.id)}, {
            "return_id": str(ret.id),
            "order_status": order.status,
            "returned_quantity": qty,
        }

    def _handle_refund(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        policy: EffectiveChannelPolicy,
        request: CommandRequest,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        params = request.parameters
        if request.idempotency_key and policy.idempotent_refund_enforcement:
            prior = db.scalar(
                select(TwinRefund).where(
                    TwinRefund.twin_id == twin_id,
                    TwinRefund.tenant_id == tenant_id,
                    TwinRefund.idempotency_key == request.idempotency_key,
                )
            )
            if prior is not None:
                return {"refund_id": str(prior.id), "order_id": str(prior.order_id)}, {
                    "refund_id": str(prior.id),
                    "amount": str(quantize_money(prior.amount)),
                }

        order = self._find_order(
            db,
            twin_id=twin_id,
            tenant_id=tenant_id,
            actor_key=request.actor_key,
            raw_id=params.get("order_id"),
        )
        remaining_refundable = quantize_money(order.total - order.refunded_total)
        raw_amount = params.get("amount")
        amount = (
            quantize_money(Decimal(str(raw_amount)))
            if raw_amount is not None
            else remaining_refundable
        )
        if amount <= Decimal("0"):
            raise TransactionRejectionError(
                "REFUND_ALREADY_EXHAUSTED",
                "Refund amount must be positive and order has remaining balance.",
            )
        if not policy.max_refund_exceeds_paid_amount and amount > remaining_refundable:
            raise TransactionRejectionError(
                "REFUND_EXCEEDS_PAID_AMOUNT",
                f"Requested refund {amount} exceeds eligible balance {remaining_refundable}.",
            )

        order.refunded_total = quantize_money(order.refunded_total + amount)
        refund = TwinRefund(
            twin_id=twin_id,
            tenant_id=tenant_id,
            order_id=order.id,
            actor_key=request.actor_key,
            amount=amount,
            currency=order.currency,
            status="completed",
            idempotency_key=request.idempotency_key,
        )
        db.add(refund)

        points_reversed = 0
        if (
            policy.loyalty_enabled
            and order.points_earned > 0
            and order.total > Decimal("0")
            and policy.reverse_points_on_return != "none"
        ):
            if policy.reverse_points_on_return == "full_on_any_return":
                points_reversed = order.points_earned
            else:
                ratio = min(Decimal("1"), amount / order.total)
                points_reversed = int(Decimal(order.points_earned) * ratio)
            if points_reversed > 0:
                acct = self._get_or_create_loyalty_account(
                    db, twin_id=twin_id, tenant_id=tenant_id, actor_key=order.actor_key
                )
                acct.points_balance = max(0, acct.points_balance - points_reversed)
                db.add(
                    TwinLoyaltyEntry(
                        twin_id=twin_id,
                        tenant_id=tenant_id,
                        account_id=acct.id,
                        order_id=order.id,
                        actor_key=order.actor_key,
                        entry_type="refund_reversal",
                        points_delta=-points_reversed,
                        idempotency_key=request.idempotency_key,
                    )
                )

        db.flush()
        return {"refund_id": str(refund.id), "order_id": str(order.id)}, {
            "refund_id": str(refund.id),
            "amount": str(amount),
            "points_reversed": points_reversed,
        }

    def _find_order(
        self,
        db: Session,
        *,
        twin_id: uuid.UUID,
        tenant_id: uuid.UUID,
        actor_key: str,
        raw_id: Any,
    ) -> TwinOrder:
        if raw_id:
            try:
                order_uuid = uuid.UUID(str(raw_id))
            except ValueError as exc:
                raise TransactionRejectionError("INVALID_ORDER_ID", "Invalid order_id.") from exc
            order = db.scalar(
                select(TwinOrder).where(
                    TwinOrder.id == order_uuid,
                    TwinOrder.twin_id == twin_id,
                    TwinOrder.tenant_id == tenant_id,
                )
            )
        else:
            order = db.scalar(
                select(TwinOrder)
                .where(
                    TwinOrder.twin_id == twin_id,
                    TwinOrder.tenant_id == tenant_id,
                    TwinOrder.actor_key == actor_key,
                )
                .order_by(TwinOrder.created_at.desc())
            )
            if order is None:
                order = db.scalar(
                    select(TwinOrder)
                    .where(TwinOrder.twin_id == twin_id, TwinOrder.tenant_id == tenant_id)
                    .order_by(TwinOrder.created_at.desc())
                )
        if order is None:
            raise TransactionRejectionError("ORDER_NOT_FOUND", "Target order not found.")
        return order
