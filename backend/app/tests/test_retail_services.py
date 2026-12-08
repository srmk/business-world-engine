"""Unit and API integration tests for all 9 mock retail business services."""

import asyncio
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.init_db import init_database
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.database.session import DatabaseManager
from backend.app.domains.carts.service import CartService
from backend.app.domains.inventory.service import InventoryService
from backend.app.domains.loyalty.service import LoyaltyService
from backend.app.domains.orders.models import OrderItem
from backend.app.domains.orders.service import OrderService
from backend.app.domains.pricing.service import PricingService
from backend.app.domains.products.service import ProductService
from backend.app.domains.promotions.service import PromotionService
from backend.app.domains.refunds.service import RefundService
from backend.app.domains.returns.service import ReturnService
from backend.app.domains.simulation.modes import SimulationMode
from backend.app.main import create_app
from backend.app.schemas.retail import (
    ApplyPromotionsRequest,
    CartUpsertRequest,
    CreateOrderRequest,
    CreateRefundRequest,
    CreateReturnRequest,
    OrderItemInput,
    PricingLineInput,
)


async def _make_seeded_manager(tmp_path: Path, name: str = "retail.db") -> DatabaseManager:
    db_file = tmp_path / name
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    manager = DatabaseManager(settings)
    await init_database(manager)
    async with manager.session() as session:
        await seed_urbanstyle_data(session)
    return manager


@pytest.mark.asyncio
async def test_product_and_inventory_services(tmp_path: Path) -> None:
    manager = await _make_seeded_manager(tmp_path, "prod_inv.db")
    try:
        async with manager.session() as session:
            prod_svc = ProductService(session)
            all_products = await prod_svc.list_products()
            assert len(all_products) == 20

            denim = await prod_svc.list_products(category="Denim")
            assert len(denim) == 2

            by_sku = await prod_svc.get_product("US-FASH-004")
            by_uuid = await prod_svc.get_product(by_sku.id)
            assert by_sku.id == by_uuid.id
            assert by_sku.available_inventory == 1

            with pytest.raises(NotFoundError):
                await prod_svc.get_product("US-MISSING-999")

            inv_svc = InventoryService(session)
            inv_list = await inv_svc.list_inventory()
            assert len(inv_list) == 20

            jacket_inv = await inv_svc.get_inventory_by_product("US-FASH-004")
            assert jacket_inv.is_shared_pool is True
            assert jacket_inv.available_quantity == 1
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_pricing_service_validates_in_both_modes(tmp_path: Path) -> None:
    manager = await _make_seeded_manager(tmp_path, "pricing.db")
    try:
        async with manager.session() as session:
            pricing_svc = PricingService(session)

            for mode in (SimulationMode.VULNERABLE, SimulationMode.FIXED):
                valid_res = await pricing_svc.get_pricing("US-FASH-001", mode=mode)
                assert valid_res.current_selling_price == Decimal("2499.00")
                assert valid_res.price_validation.is_valid is True

                bad_res = await pricing_svc.get_pricing(
                    "US-FASH-001",
                    proposed_unit_price=Decimal("500.00"),
                    mode=mode,
                )
                assert bad_res.price_validation.is_valid is False

            # Tampered unit prices must fail in cart upsert in BOTH VULNERABLE and FIXED
            cart_svc = CartService(session)
            for mode in (SimulationMode.VULNERABLE, SimulationMode.FIXED):
                with pytest.raises(ValidationAppError) as exc_info:
                    await cart_svc.upsert_cart(
                        CartUpsertRequest(
                            customer_id="ananya_shopper",
                            product_id="US-FASH-001",
                            quantity=1,
                            proposed_unit_price=Decimal("100.00"),
                            mode=mode,
                        )
                    )
                assert exc_info.value.code == "PRICE_VALIDATION_FAILED"
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_promotion_service_vulnerable_stacking_vs_fixed_margin_enforcement(
    tmp_path: Path,
) -> None:
    manager = await _make_seeded_manager(tmp_path, "promotions.db")
    try:
        async with manager.session() as session:
            promo_svc = PromotionService(session)
            promos = await promo_svc.list_promotions()
            assert len(promos) == 2

            # Stacked coupons on US-FASH-016 (1299.00, cost 480.00):
            # 20% (259.80) + 500.00 = 759.80 -> net 539.20 -> margin 10.98% (< 18% floor!)
            vuln_res = await promo_svc.apply_promotions(
                ApplyPromotionsRequest(
                    coupon_codes=["STYLE20", "VIP500ONCE"],
                    items=[PricingLineInput(product_id="US-FASH-016", quantity=1)],
                    mode=SimulationMode.VULNERABLE,
                )
            )
            assert vuln_res.stacking_occurred is True
            assert vuln_res.margin_violated is True
            assert vuln_res.net_total_amount == Decimal("539.20")
            assert vuln_res.net_margin_pct < Decimal("18.00")

            # FIXED rejects coupon stacking
            with pytest.raises(ValidationAppError) as stack_exc:
                await promo_svc.apply_promotions(
                    ApplyPromotionsRequest(
                        coupon_codes=["STYLE20", "VIP500ONCE"],
                        items=[PricingLineInput(product_id="US-FASH-016", quantity=1)],
                        mode=SimulationMode.FIXED,
                    )
                )
            assert stack_exc.value.code == "COUPON_STACKING_NOT_ALLOWED"

            # FIXED rejects a single large fixed discount that breaks max discount / margin floor
            with pytest.raises(ValidationAppError) as margin_exc:
                await promo_svc.apply_promotions(
                    ApplyPromotionsRequest(
                        coupon_codes=["VIP500ONCE"],
                        items=[PricingLineInput(product_id="US-FASH-016", quantity=1)],
                        mode=SimulationMode.FIXED,
                    )
                )
            assert margin_exc.value.code == "MIN_MARGIN_VIOLATION"

            # Single valid coupon within floor succeeds in FIXED
            ok_fixed = await promo_svc.apply_promotions(
                ApplyPromotionsRequest(
                    coupon_codes=["STYLE20"],
                    items=[PricingLineInput(product_id="US-FASH-001", quantity=1)],
                    mode=SimulationMode.FIXED,
                )
            )
            assert ok_fixed.margin_violated is False
            assert ok_fixed.net_total_amount == Decimal("1999.20")
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_cart_order_return_and_refund_fixed_vs_vulnerable_loyalty(
    tmp_path: Path,
) -> None:
    manager = await _make_seeded_manager(tmp_path, "lifecycle.db")
    try:
        # 1. FIXED flow: Cart -> Order -> Cross-channel Return -> Refund reverses loyalty points
        async with manager.session() as session:
            cart_svc = CartService(session)
            cart = await cart_svc.upsert_cart(
                CartUpsertRequest(
                    customer_id="ananya_shopper",
                    channel_type="ecommerce",
                    product_id="US-FASH-001",
                    quantity=1,
                    mode=SimulationMode.FIXED,
                )
            )
            assert cart.subtotal_amount == Decimal("2499.00")
            assert len(cart.items) == 1

            loyalty_svc = LoyaltyService(session)
            acct_before = await loyalty_svc.get_account("ananya_shopper")
            assert acct_before.points_balance == 400

            order_svc = OrderService(session)
            order = await order_svc.create_order(
                CreateOrderRequest(
                    customer_id="ananya_shopper",
                    channel_type="ecommerce",
                    coupon_codes=["STYLE20"],
                    mode=SimulationMode.FIXED,
                    idempotency_key="fixed-order-1",
                )
            )
            # 2499.00 * 0.80 = 1999.20 -> 19 earned points
            assert order.total_amount == Decimal("1999.20")
            assert order.loyalty_points_earned == 19

            # Cart was converted cleanly
            cart_after = await cart_svc.get_cart("ananya_shopper")
            assert cart_after.status == "empty"

            # Return online purchase at physical store (restocks shared pool)
            inv_before_ret = await InventoryService(session).get_inventory_by_product("US-FASH-001")
            assert inv_before_ret.available_quantity == 84

            ret_svc = ReturnService(session)
            ret = await ret_svc.create_return(
                CreateReturnRequest(
                    order_id=str(order.id),
                    channel_type="physical_store",
                    quantity=1,
                    reason="Size issue",
                )
            )
            assert ret.restocked is True
            assert ret.shared_inventory_available_after == 85

            # Excess return must fail
            with pytest.raises(ConflictError) as ret_exc:
                await ret_svc.create_return(
                    CreateReturnRequest(order_id=str(order.id), quantity=1)
                )
            assert ret_exc.value.code == "RETURN_QUANTITY_EXCEEDED"

            # FIXED Refund reverses the 19 earned points
            refund_svc = RefundService(session)
            refund = await refund_svc.create_refund(
                CreateRefundRequest(
                    return_id=ret.id,
                    mode=SimulationMode.FIXED,
                    idempotency_key="fixed-refund-1",
                )
            )
            assert refund.amount == Decimal("1999.20")
            assert refund.loyalty_points_reversed == 19
            assert refund.loyalty_reversal_skipped is False

            acct_after_fixed = await loyalty_svc.get_account("ananya_shopper")
            assert acct_after_fixed.points_balance == 400

            txs = await loyalty_svc.list_transactions("ananya_shopper")
            assert [t.transaction_type for t in txs[:2]] == ["reversal", "earn"]

        # 2. VULNERABLE refund: completes refund WITHOUT reversing loyalty points
        async with manager.session() as session:
            order_svc = OrderService(session)
            v_order = await order_svc.create_order(
                CreateOrderRequest(
                    customer_id="meera_pos_buyer",
                    channel_type="physical_store",
                    items=[OrderItemInput(product_id="US-FASH-002", quantity=1)],
                    mode=SimulationMode.VULNERABLE,
                )
            )
            assert v_order.loyalty_points_earned == 18

            acct_mid = await LoyaltyService(session).get_account("meera_pos_buyer")
            assert acct_mid.points_balance == 268  # 250 + 18

            v_ret = await ReturnService(session).create_return(
                CreateReturnRequest(order_id=str(v_order.id), channel_type="ecommerce", quantity=1)
            )
            v_refund = await RefundService(session).create_refund(
                CreateRefundRequest(return_id=v_ret.id, mode=SimulationMode.VULNERABLE)
            )
            assert v_refund.loyalty_points_reversed == 0
            assert v_refund.loyalty_reversal_skipped is True

            acct_after_vuln = await LoyaltyService(session).get_account("meera_pos_buyer")
            assert acct_after_vuln.points_balance == 268  # Points never clawed back!
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_concurrent_last_unit_race_vulnerable_vs_fixed_via_api(tmp_path: Path) -> None:
    # Mode 1: VULNERABLE permits controlled TOCTOU race condition on 1-unit US-FASH-004
    vuln_db = tmp_path / "race_vuln.db"
    vuln_app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{vuln_db.as_posix()}",
        )
    )
    async with vuln_app.router.lifespan_context(vuln_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=vuln_app),
            base_url="http://testserver",
        ) as async_client:
            r1, r2 = await asyncio.gather(
                async_client.post(
                    "/api/orders",
                    json={
                        "customer_id": "ananya_shopper",
                        "channel_type": "ecommerce",
                        "items": [{"product_id": "US-FASH-004", "quantity": 1}],
                        "mode": "VULNERABLE",
                        "race_delay_ms": 40,
                    },
                ),
                async_client.post(
                    "/api/orders",
                    json={
                        "customer_id": "meera_pos_buyer",
                        "channel_type": "physical_store",
                        "items": [{"product_id": "US-FASH-004", "quantity": 1}],
                        "mode": "VULNERABLE",
                        "race_delay_ms": 40,
                    },
                ),
            )
            assert r1.status_code == 201
            assert r2.status_code == 201

        db_mgr = vuln_app.state.db_manager
        async with db_mgr.session() as check_session:
            sold_vuln = await check_session.scalar(
                select(func.coalesce(func.sum(OrderItem.quantity), 0)).where(
                    OrderItem.sku == "US-FASH-004"
                )
            )
            assert sold_vuln == 2  # Controlled race condition oversold the 1-unit jacket

    # Mode 2: FIXED enforces atomic inventory reservation (only 1 winner, 1 gets 409 Conflict)
    fixed_db = tmp_path / "race_fixed.db"
    fixed_app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{fixed_db.as_posix()}",
        )
    )
    async with fixed_app.router.lifespan_context(fixed_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=fixed_app),
            base_url="http://testserver",
        ) as async_client:
            f1, f2 = await asyncio.gather(
                async_client.post(
                    "/api/orders",
                    json={
                        "customer_id": "ananya_shopper",
                        "channel_type": "ecommerce",
                        "items": [{"product_id": "US-FASH-004", "quantity": 1}],
                        "mode": "FIXED",
                    },
                ),
                async_client.post(
                    "/api/orders",
                    json={
                        "customer_id": "meera_pos_buyer",
                        "channel_type": "physical_store",
                        "items": [{"product_id": "US-FASH-004", "quantity": 1}],
                        "mode": "FIXED",
                    },
                ),
            )
            statuses = sorted([f1.status_code, f2.status_code])
            assert statuses == [201, 409]
            loser = f1 if f1.status_code == 409 else f2
            assert loser.json()["error"]["code"] == "INSUFFICIENT_INVENTORY"

        fixed_mgr = fixed_app.state.db_manager
        async with fixed_mgr.session() as check_session:
            sold_fixed = await check_session.scalar(
                select(func.coalesce(func.sum(OrderItem.quantity), 0)).where(
                    OrderItem.sku == "US-FASH-004"
                )
            )
            assert sold_fixed == 1


def test_all_retail_api_endpoints_end_to_end(client: TestClient) -> None:
    demo = client.post("/api/v1/auth/demo")
    assert demo.status_code == 200
    client.headers.update(
        {"Authorization": f"Bearer {demo.json()['data']['access_token']}"}
    )

    # GET /api/products & GET /api/products/{id}
    prods = client.get("/api/products")
    assert prods.status_code == 200
    assert len(prods.json()["data"]) == 20

    one_prod = client.get("/api/products/US-FASH-001")
    assert one_prod.status_code == 200
    prod_uuid = one_prod.json()["data"]["id"]
    assert client.get(f"/api/products/{prod_uuid}").status_code == 200

    # GET /api/inventory & GET /api/inventory/{product_id}
    inv_all = client.get("/api/inventory")
    assert inv_all.status_code == 200
    assert len(inv_all.json()["data"]) == 20
    inv_one = client.get(f"/api/inventory/{prod_uuid}")
    assert inv_one.status_code == 200
    assert inv_one.json()["data"]["available_quantity"] == 85

    # GET /api/pricing/{product_id}
    pricing = client.get("/api/pricing/US-FASH-001")
    assert pricing.status_code == 200
    assert pricing.json()["data"]["price_validation"]["is_valid"] is True

    # GET /api/promotions & POST /api/promotions/apply
    promos = client.get("/api/promotions")
    assert promos.status_code == 200
    assert len(promos.json()["data"]) == 2

    apply_res = client.post(
        "/api/promotions/apply",
        json={
            "coupon_codes": ["STYLE20"],
            "items": [{"product_id": "US-FASH-001", "quantity": 1}],
            "mode": "FIXED",
        },
    )
    assert apply_res.status_code == 200
    assert apply_res.json()["data"]["net_total_amount"] == "1999.20"

    # POST /api/cart & GET /api/cart/{customer_id}
    cart_post = client.post(
        "/api/cart",
        json={
            "customer_id": "ananya_shopper",
            "product_id": "US-FASH-001",
            "quantity": 1,
            "channel_type": "ecommerce",
        },
    )
    assert cart_post.status_code == 200
    assert cart_post.json()["data"]["subtotal_amount"] == "2499.00"

    cart_get = client.get("/api/cart/ananya_shopper")
    assert cart_get.status_code == 200
    assert len(cart_get.json()["data"]["items"]) == 1

    # POST /api/orders & GET /api/orders/{id}
    order_post = client.post(
        "/api/orders",
        json={
            "customer_id": "ananya_shopper",
            "channel_type": "ecommerce",
            "coupon_codes": ["STYLE20"],
            "mode": "FIXED",
        },
    )
    assert order_post.status_code == 201
    order_id = order_post.json()["data"]["id"]

    order_get = client.get(f"/api/orders/{order_id}")
    assert order_get.status_code == 200
    assert order_get.json()["data"]["total_amount"] == "1999.20"

    # POST /api/returns & POST /api/refunds
    ret_post = client.post(
        "/api/returns",
        json={
            "order_id": order_id,
            "channel_type": "physical_store",
            "quantity": 1,
            "reason": "Prefers another size",
        },
    )
    assert ret_post.status_code == 201
    return_id = ret_post.json()["data"]["id"]

    refund_post = client.post(
        "/api/refunds",
        json={"return_id": return_id, "mode": "FIXED"},
    )
    assert refund_post.status_code == 201
    assert refund_post.json()["data"]["loyalty_points_reversed"] == 19

    # GET /api/loyalty/{customer_id} & GET /api/loyalty/{customer_id}/transactions
    loy = client.get("/api/loyalty/ananya_shopper")
    assert loy.status_code == 200
    assert loy.json()["data"]["points_balance"] == 400

    loy_txs = client.get("/api/loyalty/ananya_shopper/transactions")
    assert loy_txs.status_code == 200
    assert len(loy_txs.json()["data"]) == 2
