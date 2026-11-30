"""Atomic inventory reservation, release, expiry, and checkout commit operations."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.orm import Session

from simulation.digital_twin.models import TwinInventoryPosition, TwinInventoryReservation
from simulation.transactions.policy import (
    EffectiveChannelPolicy,
    compute_available_to_sell,
    compute_effective_safety_stock,
)


class TransactionRejectionError(Exception):
    """Deterministic business-rule or stock rejection triggering transaction rollback."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _lock_inventory_position(
    session: Session,
    *,
    twin_id: uuid.UUID,
    tenant_id: uuid.UUID,
    sku: str,
    location_code: str,
    policy: EffectiveChannelPolicy,
) -> TwinInventoryPosition:
    stmt = select(TwinInventoryPosition).where(
        TwinInventoryPosition.twin_id == twin_id,
        TwinInventoryPosition.tenant_id == tenant_id,
        TwinInventoryPosition.sku == sku,
        TwinInventoryPosition.location_code == location_code,
    )
    if (
        policy.concurrency_control_mode == "atomic_row_lock"
        and session.bind is not None
        and session.bind.dialect.name == "postgresql"
    ):
        stmt = stmt.with_for_update()

    pos = session.scalar(stmt)
    if pos is None:
        raise TransactionRejectionError(
            "INVENTORY_NOT_FOUND",
            f"No inventory position for SKU '{sku}' at location '{location_code}'.",
        )
    return pos


def _availability_where_clause(
    pos: TwinInventoryPosition,
    qty: int,
    policy: EffectiveChannelPolicy,
) -> list[Any]:
    if policy.allow_negative_available_to_sell:
        return []
    if policy.availability_formula == "on_hand_only":
        return [TwinInventoryPosition.on_hand >= qty]
    if policy.availability_formula == "on_hand_minus_reserved":
        return [(TwinInventoryPosition.on_hand - TwinInventoryPosition.reserved) >= qty]
    eff_safety = compute_effective_safety_stock(pos, policy)
    return [
        (
            TwinInventoryPosition.on_hand
            - TwinInventoryPosition.reserved
            - TwinInventoryPosition.allocated
        )
        >= (qty + eff_safety)
    ]


def release_expired_reservations(
    session: Session,
    *,
    twin_id: uuid.UUID,
    tenant_id: uuid.UUID,
    now: datetime,
) -> int:
    """Release active reservations whose expires_at has passed."""
    expired = list(
        session.scalars(
            select(TwinInventoryReservation).where(
                TwinInventoryReservation.twin_id == twin_id,
                TwinInventoryReservation.tenant_id == tenant_id,
                TwinInventoryReservation.status == "active",
                TwinInventoryReservation.expires_at.is_not(None),
                TwinInventoryReservation.expires_at <= now,
            )
        ).all()
    )
    released_count = 0
    for res in expired:
        res.status = "expired"
        pos = session.scalar(
            select(TwinInventoryPosition).where(
                TwinInventoryPosition.twin_id == twin_id,
                TwinInventoryPosition.tenant_id == tenant_id,
                TwinInventoryPosition.sku == res.sku,
                TwinInventoryPosition.location_code == res.location_code,
            )
        )
        if pos is not None and pos.reserved >= res.quantity:
            session.execute(
                update(TwinInventoryPosition)
                .where(TwinInventoryPosition.id == pos.id)
                .values(
                    reserved=TwinInventoryPosition.reserved - res.quantity,
                    version=TwinInventoryPosition.version + 1,
                )
            )
        released_count += 1
    return released_count


def atomic_reserve_stock(
    session: Session,
    *,
    twin_id: uuid.UUID,
    tenant_id: uuid.UUID,
    actor_key: str,
    channel_code: str,
    sku: str,
    location_code: str,
    quantity: int,
    policy: EffectiveChannelPolicy,
    idempotency_key: str | None = None,
) -> tuple[TwinInventoryReservation, dict[str, int], dict[str, int]]:
    """Atomically reserve stock using row lock / conditional atomic SQL update."""
    if quantity <= 0:
        raise TransactionRejectionError("INVALID_QUANTITY", "Quantity must be positive.")

    now = datetime.now(UTC)
    release_expired_reservations(session, twin_id=twin_id, tenant_id=tenant_id, now=now)

    pos = _lock_inventory_position(
        session,
        twin_id=twin_id,
        tenant_id=tenant_id,
        sku=sku,
        location_code=location_code,
        policy=policy,
    )
    before = {
        "on_hand": pos.on_hand,
        "reserved": pos.reserved,
        "allocated": pos.allocated,
        "available_to_sell": compute_available_to_sell(pos, policy),
    }

    if policy.concurrency_control_mode == "unprotected_demo":
        # Deliberate vulnerable check-then-write only when explicitly configured for demo.
        if not policy.allow_negative_available_to_sell and before["available_to_sell"] < quantity:
            raise TransactionRejectionError(
                "INSUFFICIENT_STOCK",
                f"Insufficient available stock for '{sku}' at '{location_code}'.",
            )
        pos.reserved += quantity
        pos.version += 1
    else:
        conditions = [
            TwinInventoryPosition.id == pos.id,
            TwinInventoryPosition.version == pos.version,
            *_availability_where_clause(pos, quantity, policy),
        ]
        result = cast(
            CursorResult[Any],
            session.execute(
                update(TwinInventoryPosition)
                .where(*conditions)
                .values(
                    reserved=TwinInventoryPosition.reserved + quantity,
                    version=TwinInventoryPosition.version + 1,
                )
            ),
        )
        if result.rowcount != 1:
            raise TransactionRejectionError(
                "INSUFFICIENT_STOCK",
                f"Insufficient available stock for '{sku}' at '{location_code}'.",
            )

    expires_at = (
        now + timedelta(seconds=policy.reservation_ttl_seconds)
        if policy.reservation_ttl_seconds > 0
        else None
    )
    reservation = TwinInventoryReservation(
        twin_id=twin_id,
        tenant_id=tenant_id,
        actor_key=actor_key,
        channel_code=channel_code,
        sku=sku,
        location_code=location_code,
        quantity=quantity,
        status="active",
        expires_at=expires_at,
        idempotency_key=idempotency_key,
    )
    session.add(reservation)
    session.flush()
    session.expire(pos)
    updated = _lock_inventory_position(
        session,
        twin_id=twin_id,
        tenant_id=tenant_id,
        sku=sku,
        location_code=location_code,
        policy=policy,
    )
    after = {
        "on_hand": updated.on_hand,
        "reserved": updated.reserved,
        "allocated": updated.allocated,
        "available_to_sell": compute_available_to_sell(updated, policy),
    }
    return reservation, before, after


def atomic_commit_checkout_stock(
    session: Session,
    *,
    twin_id: uuid.UUID,
    tenant_id: uuid.UUID,
    actor_key: str,
    sku: str,
    location_code: str,
    quantity: int,
    policy: EffectiveChannelPolicy,
) -> tuple[dict[str, int], dict[str, int]]:
    """Atomically commit stock for checkout, consuming actor's active reservation if held."""
    if quantity <= 0:
        raise TransactionRejectionError("INVALID_QUANTITY", "Quantity must be positive.")

    now = datetime.now(UTC)
    release_expired_reservations(session, twin_id=twin_id, tenant_id=tenant_id, now=now)

    pos = _lock_inventory_position(
        session,
        twin_id=twin_id,
        tenant_id=tenant_id,
        sku=sku,
        location_code=location_code,
        policy=policy,
    )
    before = {
        "on_hand": pos.on_hand,
        "reserved": pos.reserved,
        "allocated": pos.allocated,
        "available_to_sell": compute_available_to_sell(pos, policy),
    }

    active_res = session.scalar(
        select(TwinInventoryReservation)
        .where(
            TwinInventoryReservation.twin_id == twin_id,
            TwinInventoryReservation.tenant_id == tenant_id,
            TwinInventoryReservation.actor_key == actor_key,
            TwinInventoryReservation.sku == sku,
            TwinInventoryReservation.location_code == location_code,
            TwinInventoryReservation.status == "active",
            TwinInventoryReservation.quantity >= quantity,
        )
        .order_by(TwinInventoryReservation.created_at.asc())
    )

    if active_res is not None:
        result = cast(
            CursorResult[Any],
            session.execute(
                update(TwinInventoryPosition)
                .where(
                    TwinInventoryPosition.id == pos.id,
                    TwinInventoryPosition.version == pos.version,
                    TwinInventoryPosition.on_hand >= quantity,
                    TwinInventoryPosition.reserved >= quantity,
                )
                .values(
                    on_hand=TwinInventoryPosition.on_hand - quantity,
                    reserved=TwinInventoryPosition.reserved - quantity,
                    version=TwinInventoryPosition.version + 1,
                )
            ),
        )
        if result.rowcount != 1:
            raise TransactionRejectionError(
                "INSUFFICIENT_STOCK",
                f"Unable to commit reserved stock for '{sku}' at '{location_code}'.",
            )
        if active_res.quantity == quantity:
            active_res.status = "committed"
        else:
            active_res.quantity -= quantity
    elif policy.concurrency_control_mode == "unprotected_demo":
        if not policy.allow_negative_available_to_sell and before["available_to_sell"] < quantity:
            raise TransactionRejectionError(
                "INSUFFICIENT_STOCK",
                f"Insufficient available stock for '{sku}' at '{location_code}'.",
            )
        pos.on_hand -= quantity
        pos.version += 1
    else:
        conditions = [
            TwinInventoryPosition.id == pos.id,
            TwinInventoryPosition.version == pos.version,
            *_availability_where_clause(pos, quantity, policy),
        ]
        result = cast(
            CursorResult[Any],
            session.execute(
                update(TwinInventoryPosition)
                .where(*conditions)
                .values(
                    on_hand=TwinInventoryPosition.on_hand - quantity,
                    version=TwinInventoryPosition.version + 1,
                )
            ),
        )
        if result.rowcount != 1:
            raise TransactionRejectionError(
                "INSUFFICIENT_STOCK",
                f"Insufficient available stock for '{sku}' at '{location_code}'.",
            )

    session.flush()
    session.expire(pos)
    updated = _lock_inventory_position(
        session,
        twin_id=twin_id,
        tenant_id=tenant_id,
        sku=sku,
        location_code=location_code,
        policy=policy,
    )
    after = {
        "on_hand": updated.on_hand,
        "reserved": updated.reserved,
        "allocated": updated.allocated,
        "available_to_sell": compute_available_to_sell(updated, policy),
    }
    return before, after


def atomic_release_reservation(
    session: Session,
    *,
    twin_id: uuid.UUID,
    tenant_id: uuid.UUID,
    reservation_id: uuid.UUID,
) -> TwinInventoryReservation:
    """Release an active inventory reservation and restore reserved count."""
    res = session.scalar(
        select(TwinInventoryReservation).where(
            TwinInventoryReservation.id == reservation_id,
            TwinInventoryReservation.twin_id == twin_id,
            TwinInventoryReservation.tenant_id == tenant_id,
        )
    )
    if res is None:
        raise TransactionRejectionError("RESERVATION_NOT_FOUND", "Reservation not found.")
    if res.status != "active":
        raise TransactionRejectionError(
            "INVALID_RESERVATION_STATE",
            f"Reservation is '{res.status}' and cannot be released.",
        )

    res.status = "released"
    session.execute(
        update(TwinInventoryPosition)
        .where(
            TwinInventoryPosition.twin_id == twin_id,
            TwinInventoryPosition.tenant_id == tenant_id,
            TwinInventoryPosition.sku == res.sku,
            TwinInventoryPosition.location_code == res.location_code,
            TwinInventoryPosition.reserved >= res.quantity,
        )
        .values(
            reserved=TwinInventoryPosition.reserved - res.quantity,
            version=TwinInventoryPosition.version + 1,
        )
    )
    session.flush()
    return res
