"""Unit and API tests for plain-English campaign management and parser interfaces."""

from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.database.init_db import init_database
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.database.session import DatabaseManager
from backend.app.domains.campaigns.parser import (
    DEFAULT_CAMPAIGN_DESCRIPTION,
    DEFAULT_CAMPAIGN_NAME,
    DeterministicRuleCampaignParser,
    GeminiCampaignParserAdapter,
)
from backend.app.domains.campaigns.schemas import (
    CampaignParseInput,
    StructuredCampaignConfig,
)
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.promotions.service import PromotionService, ResolvedLinePricing
from backend.app.domains.safety.models import BusinessInvariant
from backend.app.domains.simulation.modes import SimulationMode


@pytest.mark.asyncio
async def test_campaign_parser_weekend_sale_exact_structured_output() -> None:
    parser = DeterministicRuleCampaignParser()
    outcome = await parser.parse_campaign(
        CampaignParseInput(
            campaign_name=DEFAULT_CAMPAIGN_NAME,
            description=DEFAULT_CAMPAIGN_DESCRIPTION,
            currency="INR",
        )
    )
    assert outcome.config.campaign_name == "Weekend Sale"
    assert outcome.config.discount_type == "percentage"
    assert outcome.config.discount_value == Decimal("30")
    assert outcome.config.eligible_categories == ["Jackets"]
    assert outcome.config.allow_loyalty_coupon is True
    assert outcome.config.loyalty_points_enabled is True
    assert outcome.config.applicable_channels == []
    assert outcome.config.coupon_code is None

    # Phase-ready Gemini adapter works cleanly in deterministic fallback mode
    adapter = GeminiCampaignParserAdapter(
        settings=Settings(app_env="test", gemini_mode="deterministic_fallback")
    )
    gemini_outcome = await adapter.parse_campaign(
        CampaignParseInput(
            campaign_name=DEFAULT_CAMPAIGN_NAME,
            description=DEFAULT_CAMPAIGN_DESCRIPTION,
            currency="INR",
        )
    )
    assert gemini_outcome.parser_provider == "gemini_deterministic_fallback"
    assert gemini_outcome.config == outcome.config


def test_structured_campaign_config_rejects_unsafe_or_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        StructuredCampaignConfig.model_validate(
            {
                "campaign_name": "Weekend Sale",
                "discount_type": "percentage",
                "discount_value": 150,  # > 100% rejected
            }
        )

    with pytest.raises(ValidationError):
        StructuredCampaignConfig.model_validate(
            {
                "campaign_name": "Bad; <script>alert(1)</script>",
                "discount_type": "percentage",
                "discount_value": 20,
            }
        )

    with pytest.raises(ValidationError):
        StructuredCampaignConfig.model_validate(
            {
                "campaign_name": "Weekend Sale",
                "discount_type": "percentage",
                "discount_value": 20,
                "executable_code": "eval('rm -rf /')",  # extra fields forbidden
            }
        )


def test_campaign_crud_parse_edit_status_and_rule_separation(client: TestClient) -> None:
    assert client.get("/api/v1/campaigns").status_code == 401
    demo_login = client.post("/api/v1/auth/demo")
    assert demo_login.status_code == 200
    headers = {
        "Authorization": f"Bearer {demo_login.json()['data']['access_token']}",
    }

    # 1. Seeded sample Weekend Sale campaign is retrievable immediately
    list_res = client.get("/api/campaigns", headers=headers)
    assert list_res.status_code == 200
    campaigns = list_res.json()["data"]
    assert any(c["code"] == "WEEKEND-SALE" for c in campaigns)

    weekend_res = client.get("/api/campaigns/WEEKEND-SALE", headers=headers)
    assert weekend_res.status_code == 200
    weekend_data = weekend_res.json()["data"]
    assert weekend_data["name"] == "Weekend Sale"
    assert weekend_data["status"] == "draft"
    assert weekend_data["description"] == (
        "30% off selected products plus an additional loyalty coupon."
    )
    assert weekend_data["structured_config"]["discount_value"] == 30
    assert weekend_data["structured_config"]["eligible_product_skus"] == ["US-FASH-004"]
    assert weekend_data["structured_config"]["coupon_code"] == "URBANLOYALTY30"
    assert weekend_data["structured_config"]["coupon_discount_value"] == 30
    assert len(weekend_data["rules"]) == 3

    validate_res = client.post(
        "/api/v1/campaigns/validate",
        headers=headers,
        json={"structured_config": weekend_data["structured_config"]},
    )
    assert validate_res.status_code == 200
    validation = validate_res.json()["data"]
    assert validation["safety_verdict"] == "not_evaluated"
    assert validation["evaluated_product_count"] == 1
    assert {risk["code"] for risk in validation["risks"]} >= {
        "DISCOUNT_STACKING_ALLOWED",
        "POTENTIAL_BELOW_COST_PRICE",
    }

    # 2. Parse preview endpoint from plain English
    parse_res = client.post(
        "/api/campaigns/parse",
        json={
            "campaign_name": "Denim Drop 25",
            "description": (
                "Offer 25% off denim jeans with a minimum margin of 20%. "
                "No loyalty coupon allowed. Refunds must reverse loyalty points."
            ),
            "currency": "INR",
        },
        headers=headers,
    )
    assert parse_res.status_code == 200
    parsed = parse_res.json()["data"]["config"]
    assert parsed["discount_value"] == 25
    assert parsed["eligible_categories"] == ["Denim"]
    assert parsed["minimum_margin_percent"] == 20
    assert parsed["allow_loyalty_coupon"] is False

    # 3. Create campaign from plain English -> stored in SQLite
    create_res = client.post(
        "/api/campaigns",
        json={
            "name": "Winter Outerwear Flash",
            "description": (
                "Offer 30% off outerwear jackets. Customers can additionally apply available "
                "loyalty coupons. Refunds must reverse loyalty points."
            ),
            "campaign_type": "flash_sale",
            "status": "draft",
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    created = create_res.json()["data"]
    created_id = created["id"]
    assert created["status"] == "draft"
    assert created["structured_config"]["discount_value"] == 30
    assert created["structured_config"]["eligible_categories"] == ["Jackets", "Outerwear"]
    assert len(created["rules"]) == 3

    # 4. Edit campaign description + reparse AND apply edited structured rule override
    edit_res = client.patch(
        f"/api/campaigns/{created_id}",
        json={
            "name": "Winter Outerwear Guarded",
            "description": "Offer 20% off jackets with minimum margin of 18%.",
            "reparse_from_description": True,
        },
        headers=headers,
    )
    assert edit_res.status_code == 200
    edited = edit_res.json()["data"]
    assert edited["name"] == "Winter Outerwear Guarded"
    assert edited["structured_config"]["discount_value"] == 20
    assert edited["structured_config"]["minimum_margin_percent"] == 18
    assert edited["min_margin_floor_pct"] == "18.00"

    # 5. Toggle activation status
    activate_res = client.patch(
        f"/api/campaigns/{created_id}/status",
        json={"status": "active"},
        headers=headers,
    )
    assert activate_res.status_code == 200
    assert activate_res.json()["data"]["status"] == "active"

    # Verify /api/v1/campaigns sees updated active campaign
    active_list = client.get("/api/v1/campaigns?status_filter=active", headers=headers)
    assert active_list.status_code == 200
    active_ids = {c["id"] for c in active_list.json()["data"]}
    assert created_id in active_ids


@pytest.mark.asyncio
async def test_campaign_rules_stay_separate_from_business_invariants(tmp_path: Path) -> None:
    db_file = tmp_path / "campaigns_sep.db"
    manager = DatabaseManager(
        Settings(app_env="test", database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
    )
    try:
        await init_database(manager)
        async with manager.session() as session:
            seed_res = await seed_urbanstyle_data(session)
            assert seed_res.campaigns_count == 2
            inv_count = len(list((await session.scalars(select(BusinessInvariant))).all()))
            assert inv_count == 8
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_weekend_sale_rules_can_reproduce_below_cost_in_simulation_mode(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "weekend_sale_risk.db"
    manager = DatabaseManager(
        Settings(app_env="test", database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
    )
    try:
        await init_database(manager)
        async with manager.session() as session:
            await seed_urbanstyle_data(session)
            campaign = await session.scalar(select(Campaign).where(Campaign.code == "WEEKEND-SALE"))
            product = await session.scalar(select(Product).where(Product.sku == "US-FASH-004"))
            assert campaign is not None
            assert product is not None

            result, _ = await PromotionService(session).evaluate_discounts(
                retailer_id=campaign.retailer_id,
                currency="INR",
                channel_type="ecommerce",
                resolved_lines=[
                    ResolvedLinePricing(
                        product=product,
                        quantity=1,
                        unit_price=product.current_selling_price,
                        line_subtotal=product.current_selling_price,
                        line_cost=product.cost_price,
                    )
                ],
                coupon_codes=["WEEKEND-SALE-BASE", "URBANLOYALTY30"],
                promotion_codes=[],
                mode=SimulationMode.VULNERABLE,
                campaign_id=campaign.id,
            )
            assert result.net_total_amount < product.cost_price
            assert result.net_margin_pct < Decimal("0")
    finally:
        await manager.dispose()
