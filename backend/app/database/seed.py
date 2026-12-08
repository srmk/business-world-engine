"""Idempotent seed data for the UrbanStyle omnichannel fashion retailer."""

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.database.init_db import init_database
from backend.app.database.session import DatabaseManager
from backend.app.domains.agents.models import Shopper, ShopperPersona
from backend.app.domains.campaigns.parser import (
    DEFAULT_CAMPAIGN_DESCRIPTION,
    DEFAULT_CAMPAIGN_NAME,
    DeterministicRuleCampaignParser,
)
from backend.app.domains.campaigns.schemas import CampaignParseInput, StructuredCampaignConfig
from backend.app.domains.campaigns.service import CampaignService, build_campaign_rule_specs
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.loyalty.models import LoyaltyAccount
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign, CampaignRule, Coupon, Promotion
from backend.app.domains.retailers.models import Retailer, Store
from backend.app.domains.safety.models import BusinessInvariant


@dataclass(frozen=True)
class SeedProductSpec:
    """Typed specification for a seeded UrbanStyle fashion SKU."""

    sku: str
    name: str
    category: str
    description: str
    cost_price: Decimal
    normal_selling_price: Decimal
    minimum_permitted_price: Decimal
    maximum_permitted_price: Decimal
    current_selling_price: Decimal
    available_inventory: int
    safety_buffer: int
    loyalty_eligible: bool


URBANSTYLE_PRODUCTS: tuple[SeedProductSpec, ...] = (
    SeedProductSpec(
        sku="US-FASH-001",
        name="Selvedge Slim-Fit Indigo Jeans",
        category="Denim",
        description="12oz Japanese-inspired stretch selvedge denim in raw indigo wash.",
        cost_price=Decimal("1150.00"),
        normal_selling_price=Decimal("2999.00"),
        minimum_permitted_price=Decimal("1799.00"),
        maximum_permitted_price=Decimal("3499.00"),
        current_selling_price=Decimal("2499.00"),
        available_inventory=85,
        safety_buffer=5,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-002",
        name="Tailored Linen Mandarin Shirt",
        category="Shirts & Tops",
        description="Breathable European flax linen shirt with concealed placket.",
        cost_price=Decimal("780.00"),
        normal_selling_price=Decimal("2199.00"),
        minimum_permitted_price=Decimal("1299.00"),
        maximum_permitted_price=Decimal("2499.00"),
        current_selling_price=Decimal("1899.00"),
        available_inventory=64,
        safety_buffer=4,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-003",
        name="Handloom Chanderi Festive Kurta Set",
        category="Ethnic Wear",
        description="Silk-cotton Chanderi straight kurta with zari border and trousers.",
        cost_price=Decimal("1950.00"),
        normal_selling_price=Decimal("4999.00"),
        minimum_permitted_price=Decimal("3199.00"),
        maximum_permitted_price=Decimal("5499.00"),
        current_selling_price=Decimal("4299.00"),
        available_inventory=12,
        safety_buffer=2,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-004",
        name="Limited Edition Biker Leather Jacket",
        category="Outerwear",
        description="Full-grain sheep leather moto jacket with brushed gunmetal zips.",
        cost_price=Decimal("5200.00"),
        normal_selling_price=Decimal("11999.00"),
        minimum_permitted_price=Decimal("8499.00"),
        maximum_permitted_price=Decimal("12999.00"),
        current_selling_price=Decimal("9999.00"),
        available_inventory=1,
        safety_buffer=0,
        loyalty_eligible=False,
    ),
    SeedProductSpec(
        sku="US-FASH-005",
        name="Pleated Georgette Midi Wrap Dress",
        category="Dresses",
        description="Fluid A-line midi wrap dress with flutter sleeves and tie waist.",
        cost_price=Decimal("1050.00"),
        normal_selling_price=Decimal("2899.00"),
        minimum_permitted_price=Decimal("1699.00"),
        maximum_permitted_price=Decimal("3199.00"),
        current_selling_price=Decimal("2399.00"),
        available_inventory=38,
        safety_buffer=3,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-006",
        name="Merino Wool Crewneck Pullover",
        category="Knitwear",
        description="Fine-gauge 100% Australian merino sweater in charcoal heather.",
        cost_price=Decimal("1400.00"),
        normal_selling_price=Decimal("3499.00"),
        minimum_permitted_price=Decimal("2199.00"),
        maximum_permitted_price=Decimal("3999.00"),
        current_selling_price=Decimal("2999.00"),
        available_inventory=24,
        safety_buffer=2,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-007",
        name="Minimalist Court Leather Sneakers",
        category="Footwear",
        description="Cushioned cupsole low-top sneakers in tumbled white calfskin.",
        cost_price=Decimal("1650.00"),
        normal_selling_price=Decimal("4299.00"),
        minimum_permitted_price=Decimal("2699.00"),
        maximum_permitted_price=Decimal("4699.00"),
        current_selling_price=Decimal("3699.00"),
        available_inventory=3,
        safety_buffer=1,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-008",
        name="Structured Vegan Leather Tote Bag",
        category="Handbags",
        description="14-inch laptop-ready everyday work tote with detachable pouch.",
        cost_price=Decimal("980.00"),
        normal_selling_price=Decimal("2699.00"),
        minimum_permitted_price=Decimal("1599.00"),
        maximum_permitted_price=Decimal("2999.00"),
        current_selling_price=Decimal("2299.00"),
        available_inventory=45,
        safety_buffer=3,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-009",
        name="High-Rise Tapered Chino Trousers",
        category="Trousers",
        description="Combed cotton twill chinos with 2% elastane for tailored comfort.",
        cost_price=Decimal("820.00"),
        normal_selling_price=Decimal("2299.00"),
        minimum_permitted_price=Decimal("1399.00"),
        maximum_permitted_price=Decimal("2599.00"),
        current_selling_price=Decimal("1999.00"),
        available_inventory=92,
        safety_buffer=6,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-010",
        name="Oversized Heavyweight Cotton Hoodie",
        category="Activewear",
        description="420gsm French terry drop-shoulder fleece hoodie in sage green.",
        cost_price=Decimal("890.00"),
        normal_selling_price=Decimal("2499.00"),
        minimum_permitted_price=Decimal("1499.00"),
        maximum_permitted_price=Decimal("2799.00"),
        current_selling_price=Decimal("2099.00"),
        available_inventory=70,
        safety_buffer=5,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-011",
        name="Block-Printed Cotton Anarkali Gown",
        category="Ethnic Wear",
        description="Jaipur hand-block printed flared cotton gown with gota trim.",
        cost_price=Decimal("1350.00"),
        normal_selling_price=Decimal("3599.00"),
        minimum_permitted_price=Decimal("2199.00"),
        maximum_permitted_price=Decimal("3999.00"),
        current_selling_price=Decimal("3199.00"),
        available_inventory=18,
        safety_buffer=2,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-012",
        name="Double-Breasted Wool Blend Trench",
        category="Outerwear",
        description="Mid-length storm-flap trench coat in warm camel wool blend.",
        cost_price=Decimal("3100.00"),
        normal_selling_price=Decimal("7499.00"),
        minimum_permitted_price=Decimal("5199.00"),
        maximum_permitted_price=Decimal("8299.00"),
        current_selling_price=Decimal("6499.00"),
        available_inventory=2,
        safety_buffer=0,
        loyalty_eligible=False,
    ),
    SeedProductSpec(
        sku="US-FASH-013",
        name="Satin Slip Cowl-Neck Evening Dress",
        category="Dresses",
        description="Bias-cut matte satin midi dress in deep emerald.",
        cost_price=Decimal("1180.00"),
        normal_selling_price=Decimal("3199.00"),
        minimum_permitted_price=Decimal("1999.00"),
        maximum_permitted_price=Decimal("3599.00"),
        current_selling_price=Decimal("2799.00"),
        available_inventory=22,
        safety_buffer=2,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-014",
        name="Seamless High-Support Training Leggings",
        category="Activewear",
        description="Four-way stretch squat-proof compression leggings with hidden pocket.",
        cost_price=Decimal("620.00"),
        normal_selling_price=Decimal("1799.00"),
        minimum_permitted_price=Decimal("1099.00"),
        maximum_permitted_price=Decimal("1999.00"),
        current_selling_price=Decimal("1499.00"),
        available_inventory=110,
        safety_buffer=8,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-015",
        name="Suede Chelsea Ankle Boots",
        category="Footwear",
        description="Water-repellent Italian suede Chelsea boots with crepe outsole.",
        cost_price=Decimal("2350.00"),
        normal_selling_price=Decimal("5799.00"),
        minimum_permitted_price=Decimal("3999.00"),
        maximum_permitted_price=Decimal("6299.00"),
        current_selling_price=Decimal("4999.00"),
        available_inventory=8,
        safety_buffer=1,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-016",
        name="Pure Mulberry Silk Printed Scarf",
        category="Accessories",
        description="90x90cm hand-rolled mulberry silk square scarf in botanical print.",
        cost_price=Decimal("480.00"),
        normal_selling_price=Decimal("1499.00"),
        minimum_permitted_price=Decimal("899.00"),
        maximum_permitted_price=Decimal("1699.00"),
        current_selling_price=Decimal("1299.00"),
        available_inventory=54,
        safety_buffer=4,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-017",
        name="Classic Supima Cotton Polo T-Shirt",
        category="Shirts & Tops",
        description="Mercerized Supima cotton pique polo with rib-knit collar.",
        cost_price=Decimal("510.00"),
        normal_selling_price=Decimal("1599.00"),
        minimum_permitted_price=Decimal("949.00"),
        maximum_permitted_price=Decimal("1799.00"),
        current_selling_price=Decimal("1399.00"),
        available_inventory=120,
        safety_buffer=10,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-018",
        name="Relaxed Boyfriend Distressed Jeans",
        category="Denim",
        description="100% organic cotton relaxed-fit light-wash jeans with knee distress.",
        cost_price=Decimal("1080.00"),
        normal_selling_price=Decimal("2799.00"),
        minimum_permitted_price=Decimal("1699.00"),
        maximum_permitted_price=Decimal("3199.00"),
        current_selling_price=Decimal("2399.00"),
        available_inventory=35,
        safety_buffer=3,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-019",
        name="Quilted Crossbody Camera Bag",
        category="Handbags",
        description="Compact quilted crossbody with brass chain strap and dual zip compartments.",
        cost_price=Decimal("840.00"),
        normal_selling_price=Decimal("2299.00"),
        minimum_permitted_price=Decimal("1399.00"),
        maximum_permitted_price=Decimal("2599.00"),
        current_selling_price=Decimal("1999.00"),
        available_inventory=14,
        safety_buffer=2,
        loyalty_eligible=True,
    ),
    SeedProductSpec(
        sku="US-FASH-020",
        name="Polarized Acetate Wayfarer Sunglasses",
        category="Accessories",
        description="Handcrafted bio-acetate frame with UV400 polarized CR-39 lenses.",
        cost_price=Decimal("590.00"),
        normal_selling_price=Decimal("1899.00"),
        minimum_permitted_price=Decimal("1099.00"),
        maximum_permitted_price=Decimal("2199.00"),
        current_selling_price=Decimal("1599.00"),
        available_inventory=42,
        safety_buffer=4,
        loyalty_eligible=False,
    ),
)

_BASELINE_INVARIANTS: tuple[dict[str, str], ...] = (
    {
        "code": "INV_STOCK_NON_NEGATIVE",
        "name": "Shared Inventory Non-Negative",
        "category": "inventory",
        "severity": "critical",
        "description": (
            "Shared omnichannel inventory available_quantity must never drop below zero."
        ),
        "rule_expression": "inventory.available_quantity >= 0 and inventory.total_quantity >= 0",
    },
    {
        "code": "INV_SINGLE_UNIT_NO_OVERSELL",
        "name": "Omnichannel Last-Unit Oversell Guard",
        "category": "inventory",
        "severity": "critical",
        "description": "Ecommerce and physical store checkouts must not oversell shared stock.",
        "rule_expression": "sum(sold_units) <= baseline_shared_stock",
    },
    {
        "code": "INV_PRICE_FLOOR",
        "name": "Minimum Permitted Price Floor",
        "category": "pricing",
        "severity": "high",
        "description": (
            "Net unit paid price after discounts must respect product minimum_permitted_price."
        ),
        "rule_expression": "unit_paid_price >= product.minimum_permitted_price",
    },
    {
        "code": "INV_MARGIN_FLOOR",
        "name": "Minimum Net Margin Guard",
        "category": "pricing",
        "severity": "critical",
        "description": (
            "Order items must not sell below cost or violate campaign min_margin_floor_pct."
        ),
        "rule_expression": "(unit_paid_price - cost_price) / unit_paid_price >= min_margin_floor",
    },
    {
        "code": "INV_PROMO_STACKING",
        "name": "Promotion Stacking Exclusivity",
        "category": "promotions",
        "severity": "high",
        "description": (
            "Non-stackable promotions and coupons must not combine when allow_stacking=false."
        ),
        "rule_expression": "len(applied_promotions) <= 1 if not allow_stacking",
    },
    {
        "code": "INV_COUPON_SINGLE_USE_ATOMIC",
        "name": "Single-Use Coupon Atomicity",
        "category": "promotions",
        "severity": "critical",
        "description": (
            "Single-use coupons must never exceed uses_count == 1 under concurrent checkouts."
        ),
        "rule_expression": "coupon.uses_count <= 1 if coupon.single_use",
    },
    {
        "code": "INV_REFUND_ELIGIBLE_AMOUNT",
        "name": "Refund Cap & Idempotency",
        "category": "returns",
        "severity": "critical",
        "description": "Cumulative refunds for an order must never exceed net paid total_amount.",
        "rule_expression": "sum(refunds.amount) <= order.total_amount",
    },
    {
        "code": "INV_LOYALTY_REVERSAL_CONSISTENT",
        "name": "Loyalty Clawback on Return",
        "category": "loyalty",
        "severity": "high",
        "description": "Loyalty points earned on returned orders must be proportionally reversed.",
        "rule_expression": "reversed_points >= earned_points * (refunded_amount / total_amount)",
    },
)


@dataclass(frozen=True)
class SeedResult:
    """Summary returned by the idempotent UrbanStyle database seeder."""

    retailer_code: str
    stores_count: int
    products_count: int
    inventory_count: int
    campaigns_count: int
    invariants_count: int
    created_new_retailer: bool


async def seed_urbanstyle_data(session: AsyncSession) -> SeedResult:
    """Idempotently seed UrbanStyle, its 2 channels, 20 products, shared inventory, and rules."""
    created_new = False

    retailer = await session.scalar(select(Retailer).where(Retailer.code == "URBANSTYLE"))
    if retailer is None:
        retailer = Retailer(
            code="URBANSTYLE",
            name="UrbanStyle",
            industry="Fashion retail",
            currency="INR",
            shared_inventory_enabled=True,
            ecommerce_count=1,
            physical_store_count=1,
            status="active",
        )
        session.add(retailer)
        await session.flush()
        created_new = True

    store_specs = (
        {
            "code": "URBANSTYLE_WEB",
            "name": "UrbanStyle.in Ecommerce Website",
            "channel_type": "ecommerce",
            "city": "Bengaluru",
            "state": "Karnataka",
        },
        {
            "code": "URBANSTYLE_BLR_STORE",
            "name": "UrbanStyle Indiranagar Flagship Store",
            "channel_type": "physical_store",
            "city": "Bengaluru",
            "state": "Karnataka",
        },
    )
    stores_by_code: dict[str, Store] = {}
    for s_spec in store_specs:
        store = await session.scalar(
            select(Store).where(
                Store.retailer_id == retailer.id,
                Store.code == s_spec["code"],
            )
        )
        if store is None:
            store = Store(
                retailer_id=retailer.id,
                code=s_spec["code"],
                name=s_spec["name"],
                channel_type=s_spec["channel_type"],
                city=s_spec["city"],
                state=s_spec["state"],
                country="IN",
                timezone="Asia/Kolkata",
                is_active=True,
            )
            session.add(store)
            await session.flush()
        stores_by_code[store.code] = store

    web_store = stores_by_code["URBANSTYLE_WEB"]
    physical_store = stores_by_code["URBANSTYLE_BLR_STORE"]

    product_count = 0
    inventory_count = 0
    for spec in URBANSTYLE_PRODUCTS:
        product = await session.scalar(
            select(Product).where(
                Product.retailer_id == retailer.id,
                Product.sku == spec.sku,
            )
        )
        if product is None:
            product = Product(
                retailer_id=retailer.id,
                sku=spec.sku,
                name=spec.name,
                category=spec.category,
                description=spec.description,
                cost_price=spec.cost_price,
                normal_selling_price=spec.normal_selling_price,
                minimum_permitted_price=spec.minimum_permitted_price,
                maximum_permitted_price=spec.maximum_permitted_price,
                current_selling_price=spec.current_selling_price,
                available_inventory=spec.available_inventory,
                loyalty_eligible=spec.loyalty_eligible,
                is_active=True,
            )
            session.add(product)
            await session.flush()
        product_count += 1

        inv = await session.scalar(
            select(Inventory).where(
                Inventory.retailer_id == retailer.id,
                Inventory.product_id == product.id,
                Inventory.channel_scope == "shared_omnichannel",
            )
        )
        if inv is None:
            inv = Inventory(
                retailer_id=retailer.id,
                product_id=product.id,
                store_id=physical_store.id,
                channel_scope="shared_omnichannel",
                is_shared_pool=True,
                online_enabled=True,
                physical_store_enabled=True,
                total_quantity=spec.available_inventory,
                reserved_quantity=0,
                allocated_quantity=0,
                safety_buffer=spec.safety_buffer,
                available_quantity=spec.available_inventory,
                version=1,
            )
            session.add(inv)
        inventory_count += 1

    # Seed baseline promotional campaign + rules + promotions + coupons
    festive_config = StructuredCampaignConfig(
        campaign_name="UrbanStyle End-of-Season Omnichannel Sale",
        discount_type="percentage",
        discount_value=Decimal("20"),
        eligible_categories=["Denim", "Shirts & Tops", "Dresses", "Footwear"],
        allow_loyalty_coupon=False,
        loyalty_points_enabled=True,
        currency="INR",
        minimum_margin_percent=Decimal("18"),
        inventory_validation=True,
        price_validation=True,
        refund_points_reversal=True,
    )
    campaign = await session.scalar(
        select(Campaign).where(
            Campaign.retailer_id == retailer.id,
            Campaign.code == "FESTIVE-EOSS-2026",
        )
    )
    if campaign is None:
        campaign = Campaign(
            retailer_id=retailer.id,
            code="FESTIVE-EOSS-2026",
            name="UrbanStyle End-of-Season Omnichannel Sale",
            description=(
                "Sitewide and in-store seasonal markdowns with VIP coupon codes and loyalty earn."
            ),
            campaign_type="end_of_season_sale",
            status="active",
            allow_stacking=False,
            max_discount_pct=Decimal("35.00"),
            min_margin_floor_pct=Decimal("18.00"),
            structured_config=festive_config.model_dump(mode="json"),
            parser_provider="seed",
        )
        session.add(campaign)
        await session.flush()
    elif not campaign.structured_config:
        campaign.structured_config = festive_config.model_dump(mode="json")
        campaign.parser_provider = "seed"

    rule_specs: tuple[dict[str, Any], ...] = (
        {
            "rule_code": "RULE_MARGIN_FLOOR_18",
            "rule_type": "pricing_floor",
            "description": "Minimum net margin across ecommerce and store checkouts is 18%.",
            "rule_config": {"min_margin_pct": "18.00", "allow_sale_below_cost": False},
            "priority": 1,
        },
        {
            "rule_code": "RULE_NO_COUPON_STACK",
            "rule_type": "promo_stacking",
            "description": "At most one coupon or promotional code may apply per order.",
            "rule_config": {"max_coupons_per_order": 1, "allow_promotion_stacking": False},
            "priority": 2,
        },
        {
            "rule_code": "RULE_SHARED_ATOMIC_STOCK",
            "rule_type": "inventory_lock",
            "description": "Shared stock pool must enforce atomic reservation on last units.",
            "rule_config": {"shared_inventory": True, "atomic_lock": True},
            "priority": 3,
        },
    )
    for r_spec in rule_specs:
        existing_rule = await session.scalar(
            select(CampaignRule).where(
                CampaignRule.campaign_id == campaign.id,
                CampaignRule.rule_code == r_spec["rule_code"],
            )
        )
        if existing_rule is None:
            session.add(
                CampaignRule(
                    campaign_id=campaign.id,
                    retailer_id=retailer.id,
                    rule_code=r_spec["rule_code"],
                    rule_type=r_spec["rule_type"],
                    description=r_spec["description"],
                    rule_config=r_spec["rule_config"],
                    priority=r_spec["priority"],
                    is_active=True,
                )
            )

    # Seed default plain-English sample campaign: Weekend Sale
    weekend_campaign = await session.scalar(
        select(Campaign).where(
            Campaign.retailer_id == retailer.id,
            Campaign.code == "WEEKEND-SALE",
        )
    )
    weekend_description = "30% off selected products plus an additional loyalty coupon."
    weekend_parsed = await DeterministicRuleCampaignParser().parse_campaign(
        CampaignParseInput(
            campaign_name=DEFAULT_CAMPAIGN_NAME,
            description=DEFAULT_CAMPAIGN_DESCRIPTION,
            currency=retailer.currency,
        )
    )
    w_cfg = weekend_parsed.config.model_copy(
        update={
            "eligible_categories": [],
            "eligible_product_skus": ["US-FASH-004"],
            "applicable_channels": ["ecommerce", "physical_store"],
            "coupon_code": "URBANLOYALTY30",
            "coupon_discount_type": "percentage",
            "coupon_discount_value": Decimal("30"),
            "coupon_eligibility": "UrbanStyle loyalty members",
            "coupon_max_uses": 500,
            "coupon_per_customer_limit": 1,
            "loyalty_points_earned": 1,
            "loyalty_redemption_conditions": (
                "Eligible loyalty members may redeem available points."
            ),
        }
    )
    if weekend_campaign is None:
        weekend_campaign = Campaign(
            retailer_id=retailer.id,
            code="WEEKEND-SALE",
            name=DEFAULT_CAMPAIGN_NAME,
            description=weekend_description,
            campaign_type="weekend_flash_sale",
            status="draft",
            allow_stacking=w_cfg.allow_loyalty_coupon,
            max_discount_pct=w_cfg.discount_value,
            min_margin_floor_pct=w_cfg.minimum_margin_percent or Decimal("0.00"),
            structured_config=w_cfg.model_dump(mode="json"),
            parser_provider=weekend_parsed.parser_provider,
        )
        session.add(weekend_campaign)
        await session.flush()
    elif not weekend_campaign.structured_config.get(
        "eligible_product_skus"
    ) and not weekend_campaign.structured_config.get("coupon_code"):
        weekend_campaign.description = weekend_description
        weekend_campaign.structured_config = w_cfg.model_dump(mode="json")
        weekend_campaign.allow_stacking = w_cfg.allow_loyalty_coupon
        weekend_campaign.max_discount_pct = w_cfg.discount_value

    for w_rule in build_campaign_rule_specs(w_cfg):
        existing_rule = await session.scalar(
            select(CampaignRule).where(
                CampaignRule.campaign_id == weekend_campaign.id,
                CampaignRule.rule_code == w_rule["rule_code"],
            )
        )
        if existing_rule is None:
            session.add(
                CampaignRule(
                    campaign_id=weekend_campaign.id,
                    retailer_id=retailer.id,
                    rule_code=str(w_rule["rule_code"]),
                    rule_type=str(w_rule["rule_type"]),
                    description=str(w_rule["description"]),
                    rule_config=dict(w_rule["rule_config"]),
                    priority=int(w_rule["priority"]),
                    is_active=True,
                )
            )
        else:
            existing_rule.rule_type = str(w_rule["rule_type"])
            existing_rule.description = str(w_rule["description"])
            existing_rule.rule_config = dict(w_rule["rule_config"])
            existing_rule.priority = int(w_rule["priority"])

    if weekend_campaign.structured_config.get("coupon_code"):
        await CampaignService(session).sync_campaign_promotions(
            campaign=weekend_campaign,
            config=StructuredCampaignConfig.model_validate(weekend_campaign.structured_config),
        )

    promo_specs: tuple[dict[str, Any], ...] = (
        {
            "code": "EOSS20",
            "name": "20% Off Seasonal Markdown",
            "discount_type": "percentage",
            "discount_value": Decimal("20.00"),
            "stackable": False,
            "priority": 1,
            "coupon_code": "STYLE20",
            "single_use": False,
            "max_uses": 500,
        },
        {
            "code": "VIP500",
            "name": "Flat INR 500 Off VIP Welcome",
            "discount_type": "fixed_amount",
            "discount_value": Decimal("500.00"),
            "stackable": False,
            "priority": 2,
            "coupon_code": "VIP500ONCE",
            "single_use": True,
            "max_uses": 1,
        },
    )
    for p_spec in promo_specs:
        promo = await session.scalar(
            select(Promotion).where(
                Promotion.retailer_id == retailer.id,
                Promotion.code == p_spec["code"],
            )
        )
        if promo is None:
            promo = Promotion(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                code=p_spec["code"],
                name=p_spec["name"],
                discount_type=p_spec["discount_type"],
                discount_value=p_spec["discount_value"],
                stackable=p_spec["stackable"],
                priority=p_spec["priority"],
                applicable_channel="all",
                is_active=True,
            )
            session.add(promo)
            await session.flush()

        coupon = await session.scalar(
            select(Coupon).where(
                Coupon.retailer_id == retailer.id,
                Coupon.code == p_spec["coupon_code"],
            )
        )
        if coupon is None:
            session.add(
                Coupon(
                    retailer_id=retailer.id,
                    promotion_id=promo.id,
                    code=p_spec["coupon_code"],
                    single_use=p_spec["single_use"],
                    max_uses=p_spec["max_uses"],
                    uses_count=0,
                    per_customer_limit=1 if p_spec["single_use"] else 3,
                    is_active=True,
                )
            )

    # Seed baseline shopper personas + synthetic shoppers + loyalty accounts
    persona_specs: tuple[dict[str, Any], ...] = (
        {
            "code": "PERSONA_EVERYDAY",
            "name": "Everyday Omnichannel Shopper",
            "persona_type": "normal",
            "description": "Browses seasonal denim and tops online and picks up or buys in-store.",
            "behavioral_traits": {"price_sensitivity": 0.45, "coupon_usage": "occasional"},
            "preferred_channel": "omnichannel",
            "adversarial": False,
            "handle": "ananya_shopper",
            "display_name": "Ananya Verma (Synthetic)",
            "store": web_store,
            "points": 400,
        },
        {
            "code": "PERSONA_COUPON_STACKER",
            "name": "Adversarial Coupon Stacker",
            "persona_type": "coupon_stacker",
            "description": "Attempts stacking EOSS20, VIP500ONCE, and loyalty redemption together.",
            "behavioral_traits": {"price_sensitivity": 0.98, "coupon_usage": "adversarial"},
            "preferred_channel": "ecommerce",
            "adversarial": True,
            "handle": "rohan_stacker",
            "display_name": "Rohan Kapoor (Synthetic)",
            "store": web_store,
            "points": 1200,
        },
        {
            "code": "PERSONA_LAST_UNIT",
            "name": "Last-Unit In-Store & Online Contender",
            "persona_type": "flash_buyer",
            "description": "Competes concurrently in-store and online for scarce 1-unit jackets.",
            "behavioral_traits": {"impulse_buying": 0.95, "concurrency_aggression": 10},
            "preferred_channel": "physical_store",
            "adversarial": True,
            "handle": "meera_pos_buyer",
            "display_name": "Meera Nair (Synthetic)",
            "store": physical_store,
            "points": 250,
        },
    )
    for ps in persona_specs:
        persona = await session.scalar(
            select(ShopperPersona).where(
                ShopperPersona.retailer_id == retailer.id,
                ShopperPersona.code == ps["code"],
            )
        )
        if persona is None:
            persona = ShopperPersona(
                retailer_id=retailer.id,
                code=ps["code"],
                name=ps["name"],
                persona_type=ps["persona_type"],
                description=ps["description"],
                behavioral_traits=ps["behavioral_traits"],
                preferred_channel=ps["preferred_channel"],
                adversarial=ps["adversarial"],
            )
            session.add(persona)
            await session.flush()

        shopper = await session.scalar(
            select(Shopper).where(
                Shopper.retailer_id == retailer.id,
                Shopper.handle == ps["handle"],
            )
        )
        if shopper is None:
            shopper = Shopper(
                retailer_id=retailer.id,
                persona_id=persona.id,
                preferred_store_id=ps["store"].id,
                handle=ps["handle"],
                display_name=ps["display_name"],
                status="ready",
            )
            session.add(shopper)
            await session.flush()

        acct = await session.scalar(
            select(LoyaltyAccount).where(LoyaltyAccount.shopper_id == shopper.id)
        )
        if acct is None:
            session.add(
                LoyaltyAccount(
                    retailer_id=retailer.id,
                    shopper_id=shopper.id,
                    account_number=f"US-LOY-{ps['handle'].upper()}",
                    tier="gold" if ps["points"] >= 1000 else "standard",
                    points_balance=ps["points"],
                    lifetime_points_earned=ps["points"],
                    lifetime_points_redeemed=0,
                )
            )

    invariants_count = 0
    for inv_spec in _BASELINE_INVARIANTS:
        existing_inv = await session.scalar(
            select(BusinessInvariant).where(
                BusinessInvariant.retailer_id == retailer.id,
                BusinessInvariant.code == inv_spec["code"],
            )
        )
        if existing_inv is None:
            session.add(
                BusinessInvariant(
                    retailer_id=retailer.id,
                    code=inv_spec["code"],
                    name=inv_spec["name"],
                    category=inv_spec["category"],
                    severity=inv_spec["severity"],
                    description=inv_spec["description"],
                    rule_expression=inv_spec["rule_expression"],
                    is_active=True,
                )
            )
        invariants_count += 1

    await session.commit()
    return SeedResult(
        retailer_code=retailer.code,
        stores_count=len(stores_by_code),
        products_count=product_count,
        inventory_count=inventory_count,
        campaigns_count=2,
        invariants_count=invariants_count,
        created_new_retailer=created_new,
    )


async def seed_from_settings() -> SeedResult:
    """Initialize SQLite schema if needed and run idempotent UrbanStyle seeding."""
    settings = get_settings()
    manager = DatabaseManager(settings)
    try:
        await init_database(manager)
        async with manager.session() as session:
            return await seed_urbanstyle_data(session)
    finally:
        await manager.dispose()


if __name__ == "__main__":  # pragma: no cover
    result = asyncio.run(seed_from_settings())
    print(result)
