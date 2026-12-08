"""Unit and API tests for plain-English campaign management and parser interfaces."""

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
from backend.app.domains.safety.models import BusinessInvariant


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
    assert outcome.config.model_dump(mode="json") == {
        "campaign_name": "Weekend Sale",
        "discount_type": "percentage",
        "discount_value": 30,
        "eligible_categories": ["Jackets"],
        "allow_loyalty_coupon": True,
        "loyalty_points_enabled": True,
        "currency": "INR",
        "minimum_margin_percent": None,
        "inventory_validation": True,
        "price_validation": True,
        "refund_points_reversal": True,
    }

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
    # 1. Seeded sample Weekend Sale campaign is retrievable immediately
    list_res = client.get("/api/campaigns")
    assert list_res.status_code == 200
    campaigns = list_res.json()["data"]
    assert any(c["code"] == "WEEKEND-SALE" for c in campaigns)

    weekend_res = client.get("/api/campaigns/WEEKEND-SALE")
    assert weekend_res.status_code == 200
    weekend_data = weekend_res.json()["data"]
    assert weekend_data["name"] == "Weekend Sale"
    assert weekend_data["status"] == "draft"
    assert weekend_data["structured_config"] == {
        "campaign_name": "Weekend Sale",
        "discount_type": "percentage",
        "discount_value": 30,
        "eligible_categories": ["Jackets"],
        "allow_loyalty_coupon": True,
        "loyalty_points_enabled": True,
        "currency": "INR",
        "minimum_margin_percent": None,
        "inventory_validation": True,
        "price_validation": True,
        "refund_points_reversal": True,
    }
    assert len(weekend_data["rules"]) == 3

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
    )
    assert activate_res.status_code == 200
    assert activate_res.json()["data"]["status"] == "active"

    # Verify /api/v1/campaigns sees updated active campaign
    active_list = client.get("/api/v1/campaigns?status_filter=active")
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
