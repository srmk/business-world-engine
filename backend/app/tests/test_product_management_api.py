"""API tests for authenticated, retailer-scoped catalog and inventory management."""

import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.products.models import Product
from backend.app.domains.retailers.models import Retailer
from backend.app.domains.simulation.runtime import SimulationOrchestrator
from backend.app.main import create_app


def _product_payload(**overrides: object) -> dict[str, object]:
    return {
        "sku": "TEST-001",
        "name": "Test Jacket",
        "category": "Outerwear",
        "description": "A test product",
        "cost_price": "500.00",
        "selling_price": "1000.00",
        "available_stock": 4,
        "safety_buffer": 2,
        "minimum_margin_percent": "20.00",
        "normal_price_min": "600.00",
        "normal_price_max": "1200.00",
        "online_enabled": True,
        "physical_store_enabled": True,
        **overrides,
    }


@pytest.mark.asyncio
async def test_catalog_crud_csv_activity_and_simulation_baseline(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'products.db').as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            unauthorized = await client.get("/api/v1/catalog/products")
            assert unauthorized.status_code == 401
            assert (await client.get("/api/v1/products")).status_code == 401

            demo = await client.post("/api/v1/auth/demo")
            token = demo.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            page = await client.get(
                "/api/v1/catalog/products",
                params={"page": 1, "page_size": 5},
                headers=headers,
            )
            assert page.status_code == 200
            page_data = page.json()["data"]
            assert page_data["total_items"] == 20
            assert len(page_data["items"]) == 5
            assert page_data["summary"]["total_products"] == 20
            assert page_data["currency"] == "INR"

            created = await client.post(
                "/api/v1/catalog/products",
                json=_product_payload(),
                headers=headers,
            )
            assert created.status_code == 201
            created_item = created.json()["data"]
            assert created_item["available_stock"] == 4
            assert created_item["online_available_quantity"] == 4
            assert created_item["physical_store_available_quantity"] == 4

            duplicate = await client.post(
                "/api/v1/catalog/products",
                json=_product_payload(),
                headers=headers,
            )
            assert duplicate.status_code == 409
            assert duplicate.json()["error"]["code"] == "DUPLICATE_SKU"

            updated_payload = _product_payload(available_stock=7, safety_buffer=8)
            updated = await client.patch(
                f"/api/v1/catalog/products/{created_item['id']}",
                json=updated_payload,
                headers=headers,
            )
            assert updated.status_code == 200
            assert updated.json()["data"]["total_stock"] == 7

            low_stock = await client.get(
                "/api/v1/catalog/products",
                params={"stock_status": "low_stock"},
                headers=headers,
            )
            assert low_stock.status_code == 200
            assert any(
                item["id"] == created_item["id"]
                for item in low_stock.json()["data"]["items"]
            )

            activity = await client.get(
                f"/api/v1/catalog/products/{created_item['id']}/activity",
                headers=headers,
            )
            assert activity.status_code == 200
            activity_data = activity.json()["data"]
            assert len(activity_data["movements"]) == 2
            assert activity_data["current_reserved_quantity"] == 0
            assert activity_data["reservation_history_available"] is False
            assert all(movement["actor_user_id"] for movement in activity_data["movements"])

            exported = await client.get(
                "/api/v1/catalog/products/export",
                headers=headers,
            )
            assert exported.status_code == 200
            assert "safety_buffer" in exported.text
            assert "TEST-001" in exported.text

            invalid_csv = (
                "sku,name,category,description,cost_price,selling_price,available_stock,"
                "safety_buffer,minimum_margin_percent,normal_price_min,normal_price_max,"
                "online_enabled,physical_store_enabled\n"
                "CSV-INVALID,Invalid,Outerwear,,500,700,1,1,40,600,900,true,true\n"
            )
            invalid_import = await client.post(
                "/api/v1/catalog/products/import",
                content=invalid_csv,
                headers={**headers, "Content-Type": "text/csv"},
            )
            assert invalid_import.status_code == 422
            assert invalid_import.json()["error"]["code"] == "CSV_VALIDATION_FAILED"

            import_csv = (
                "sku,name,category,description,cost_price,selling_price,available_stock,"
                "safety_buffer,minimum_margin_percent,normal_price_min,normal_price_max,"
                "online_enabled,physical_store_enabled\n"
                "CSV-002,CSV Shirt,Shirts,Imported,300,700,3,1,20,360,900,true,false\n"
            )
            imported = await client.post(
                "/api/v1/catalog/products/import",
                content=import_csv,
                headers={**headers, "Content-Type": "text/csv"},
            )
            assert imported.status_code == 200
            assert imported.json()["data"] == {"created_count": 1, "updated_count": 0}

            exported_after_import = await client.get(
                "/api/v1/catalog/products/export",
                headers=headers,
            )
            roundtrip = await client.post(
                "/api/v1/catalog/products/import",
                content=exported_after_import.text,
                headers={**headers, "Content-Type": "text/csv"},
            )
            assert roundtrip.status_code == 200
            assert roundtrip.json()["data"] == {"created_count": 0, "updated_count": 22}

            retail_products = await client.get("/api/v1/products", headers=headers)
            assert retail_products.status_code == 200
            managed_product = next(
                item for item in retail_products.json()["data"] if item["sku"] == "TEST-001"
            )
            assert managed_product["available_inventory"] == 7

            archived = await client.delete(
                f"/api/v1/catalog/products/{created_item['id']}",
                headers=headers,
            )
            assert archived.status_code == 204
            restored = await client.post(
                f"/api/v1/catalog/products/{created_item['id']}/restore",
                headers=headers,
            )
            assert restored.status_code == 200

            user = await client.get("/api/v1/auth/me", headers=headers)
            retailer_id = uuid.UUID(user.json()["data"]["retailer_id"])
            async with app.state.db_manager.session() as db:
                await SimulationOrchestrator._reset_sandbox_state(
                    db,
                    retailer_id=retailer_id,
                )
                product = await db.scalar(
                    select(Product).where(
                        Product.id == uuid.UUID(created_item["id"]),
                        Product.retailer_id == retailer_id,
                    )
                )
                inventory = await db.scalar(
                    select(Inventory).where(
                        Inventory.product_id == uuid.UUID(created_item["id"]),
                        Inventory.retailer_id == retailer_id,
                    )
                )
                assert product is not None and product.available_inventory == 7
                assert inventory is not None and inventory.available_quantity == 7


@pytest.mark.asyncio
async def test_catalog_operations_are_scoped_to_authenticated_retailer(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'tenant-products.db').as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            registration = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Retail Owner",
                    "email": "owner@example.com",
                    "company_name": "Example Retail",
                    "password": "StrongPass!2026",
                    "accepted_terms": True,
                },
            )
            account_headers = {
                "Authorization": f"Bearer {registration.json()['data']['access_token']}"
            }
            onboarding = await client.post(
                "/api/v1/onboarding/complete",
                headers=account_headers,
                json={
                    "configuration": {
                        "business_name": "Example Retail",
                        "industry": "Fashion Retail",
                        "country": "IN",
                        "currency": "INR",
                        "business_description": "Retail test environment",
                        "physical_store_count": 1,
                        "ecommerce_website_url": "https://example.test",
                        "selected_channels": ["ecommerce", "physical_retail"],
                        "inventory_model": "shared",
                    }
                },
            )
            assert onboarding.status_code == 200

            demo_login = await client.post("/api/v1/auth/demo")
            demo_headers = {
                "Authorization": f"Bearer {demo_login.json()['data']['access_token']}"
            }
            account_catalog = await client.get(
                "/api/v1/catalog/products",
                headers=account_headers,
            )
            assert account_catalog.status_code == 200
            assert account_catalog.json()["data"]["total_items"] == 0

            created = await client.post(
                "/api/v1/catalog/products",
                headers=account_headers,
                json=_product_payload(sku="TENANT-1"),
            )
            assert created.status_code == 201
            foreign_activity = await client.get(
                f"/api/v1/catalog/products/{created.json()['data']['id']}/activity",
                headers=demo_headers,
            )
            assert foreign_activity.status_code == 404

            async with app.state.db_manager.session() as db:
                retailer_ids = list((await db.scalars(select(Retailer.id))).all())
                assert len(set(retailer_ids)) == 2
