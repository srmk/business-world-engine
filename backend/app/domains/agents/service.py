"""Service layer persisting Gemini-generated shopper personas and shoppers in SQLite."""

import uuid
from typing import Any

import structlog
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.agents.persona_generator import ShopperPersonaGeneratorAgent
from backend.app.domains.agents.models import Shopper, ShopperPersona
from backend.app.domains.campaigns.schemas import StructuredCampaignConfig
from backend.app.domains.loyalty.models import LoyaltyAccount
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_retailer,
    resolve_store,
)

logger = structlog.get_logger(__name__)


class GeneratePersonaCohortRequest(BaseModel):
    """Trigger generation and persistence of 4 personas x 5 shoppers = 20 shoppers."""

    model_config = ConfigDict(extra="forbid")

    campaign_id: str | None = Field(default=None, max_length=64)
    simulation_id: uuid.UUID | None = None


class ShopperSummaryResponse(BaseModel):
    """Persisted shopper actor profile returned by API and used by simulation runtime."""

    id: uuid.UUID
    persona_id: uuid.UUID
    persona_code: str
    persona_name: str
    persona_type: str
    customer_id: str
    handle: str
    display_name: str
    preferred_channel: str
    profile: dict[str, Any]
    shopping_objective: str
    loyalty_points_balance: int
    status: str


class PersonaSummaryResponse(BaseModel):
    """Persisted shopper persona with goals, decision traits, risks, and assigned count."""

    id: uuid.UUID
    persona_id: str
    name: str
    persona_type: str
    shopping_goal: str
    behaviour_description: str
    shopping_preferences: dict[str, Any]
    preferred_channel: str
    decision_characteristics: dict[str, Any]
    potential_business_risks: list[str]
    adversarial: bool
    shopper_count: int


class PersonaCohortGenerationResponse(BaseModel):
    """Result returned after generating and persisting 4 personas + 20 shoppers in SQLite."""

    retailer_code: str
    personas_count: int
    shoppers_count: int
    provider: str
    model: str
    personas: list[PersonaSummaryResponse]
    shoppers: list[ShopperSummaryResponse]


class ShopperCohortService:
    """Persist and query Gemini-generated personas and shoppers in SQLite."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        generator: ShopperPersonaGeneratorAgent | None = None,
    ) -> None:
        self.session = session
        self.generator = generator or ShopperPersonaGeneratorAgent()

    async def generate_and_persist_cohort(
        self,
        payload: GeneratePersonaCohortRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> PersonaCohortGenerationResponse:
        """Generate 4 personas and 20 shoppers cleanly and persist them in SQLite."""
        retailer = await resolve_retailer(self.session, retailer_code)
        web_store = await resolve_store(self.session, retailer.id, channel_type="ecommerce")
        phys_store = await resolve_store(self.session, retailer.id, channel_type="physical_store")

        campaign_cfg: StructuredCampaignConfig | None = None
        if payload.campaign_id:
            campaign_row = await self._resolve_optional_campaign(retailer.id, payload.campaign_id)
            if campaign_row is not None and campaign_row.structured_config:
                campaign_cfg = StructuredCampaignConfig.model_validate(
                    campaign_row.structured_config
                )

        cohort, meta = await self.generator.generate_cohort(
            campaign=campaign_cfg,
            retailer_name=retailer.name,
        )

        persona_map: dict[str, ShopperPersona] = {}
        for p_spec in cohort.personas:
            existing = await self.session.scalar(
                select(ShopperPersona).where(
                    ShopperPersona.retailer_id == retailer.id,
                    ShopperPersona.code == p_spec.persona_id,
                )
            )
            if existing is None:
                existing = ShopperPersona(
                    retailer_id=retailer.id,
                    code=p_spec.persona_id,
                    name=p_spec.name,
                    persona_type=p_spec.persona_type,
                    description=p_spec.behaviour_description,
                    behavioral_traits={
                        "shopping_goal": p_spec.shopping_goal,
                        "shopping_preferences": p_spec.shopping_preferences,
                        "decision_characteristics": p_spec.decision_characteristics,
                        "potential_business_risks": p_spec.potential_business_risks,
                    },
                    preferred_channel=p_spec.preferred_channel,
                    adversarial=p_spec.adversarial,
                    shopping_goal=p_spec.shopping_goal,
                    shopping_preferences=p_spec.shopping_preferences,
                    decision_characteristics=p_spec.decision_characteristics,
                    potential_business_risks=p_spec.potential_business_risks,
                )
                self.session.add(existing)
                await self.session.flush()
            else:
                existing.name = p_spec.name
                existing.persona_type = p_spec.persona_type
                existing.description = p_spec.behaviour_description
                existing.preferred_channel = p_spec.preferred_channel
                existing.adversarial = p_spec.adversarial
                existing.shopping_goal = p_spec.shopping_goal
                existing.shopping_preferences = p_spec.shopping_preferences
                existing.decision_characteristics = p_spec.decision_characteristics
                existing.potential_business_risks = p_spec.potential_business_risks
                existing.behavioral_traits = {
                    "shopping_goal": p_spec.shopping_goal,
                    "shopping_preferences": p_spec.shopping_preferences,
                    "decision_characteristics": p_spec.decision_characteristics,
                    "potential_business_risks": p_spec.potential_business_risks,
                }
            persona_map[p_spec.persona_id] = existing

        generated_handles: list[str] = []
        for s_spec in cohort.shoppers:
            persona_row = persona_map[s_spec.persona_id]
            preferred_store = (
                phys_store if s_spec.preferred_channel == "physical_store" else web_store
            )
            shopper_row = await self.session.scalar(
                select(Shopper).where(
                    Shopper.retailer_id == retailer.id,
                    Shopper.handle == s_spec.handle,
                )
            )
            if shopper_row is None:
                shopper_row = Shopper(
                    retailer_id=retailer.id,
                    persona_id=persona_row.id,
                    simulation_id=payload.simulation_id,
                    preferred_store_id=preferred_store.id,
                    handle=s_spec.handle,
                    customer_id=s_spec.customer_id,
                    display_name=s_spec.display_name,
                    profile=s_spec.profile,
                    shopping_objective=s_spec.shopping_objective,
                    status="ready",
                )
                self.session.add(shopper_row)
                await self.session.flush()
            else:
                shopper_row.persona_id = persona_row.id
                shopper_row.customer_id = s_spec.customer_id
                shopper_row.display_name = s_spec.display_name
                shopper_row.preferred_store_id = preferred_store.id
                shopper_row.profile = s_spec.profile
                shopper_row.shopping_objective = s_spec.shopping_objective
                if payload.simulation_id is not None:
                    shopper_row.simulation_id = payload.simulation_id

            acct = await self.session.scalar(
                select(LoyaltyAccount).where(LoyaltyAccount.shopper_id == shopper_row.id)
            )
            if acct is None:
                seed_points = int(s_spec.profile.get("initial_loyalty_points", 300) or 300)
                tier = str(s_spec.profile.get("tier", "standard"))
                self.session.add(
                    LoyaltyAccount(
                        retailer_id=retailer.id,
                        shopper_id=shopper_row.id,
                        account_number=f"US-LOY-{s_spec.customer_id}",
                        tier=tier,
                        points_balance=seed_points,
                        lifetime_points_earned=seed_points,
                        lifetime_points_redeemed=0,
                    )
                )
            generated_handles.append(s_spec.handle)

        await self.session.commit()

        logger.info(
            "personas.cohort_persisted",
            retailer_code=retailer.code,
            personas_count=len(persona_map),
            shoppers_count=len(generated_handles),
            provider=meta["provider"],
        )

        generated_persona_codes = list(persona_map.keys())
        personas = [
            p
            for p in await self.list_personas(retailer_code=retailer.code)
            if p.persona_id in generated_persona_codes
        ]
        shoppers = [
            s
            for s in await self.list_shoppers(retailer_code=retailer.code)
            if s.handle in generated_handles
        ]
        return PersonaCohortGenerationResponse(
            retailer_code=retailer.code,
            personas_count=len(personas),
            shoppers_count=len(shoppers),
            provider=str(meta["provider"]),
            model=str(meta["model"]),
            personas=personas,
            shoppers=shoppers,
        )

    async def list_personas(
        self,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> list[PersonaSummaryResponse]:
        """List all persisted shopper personas stored in SQLite."""
        retailer = await resolve_retailer(self.session, retailer_code)
        personas = list(
            (
                await self.session.scalars(
                    select(ShopperPersona)
                    .where(ShopperPersona.retailer_id == retailer.id)
                    .order_by(ShopperPersona.code.asc())
                )
            ).all()
        )
        shoppers = list(
            (
                await self.session.scalars(
                    select(Shopper).where(Shopper.retailer_id == retailer.id)
                )
            ).all()
        )
        counts: dict[uuid.UUID, int] = {}
        for s in shoppers:
            counts[s.persona_id] = counts.get(s.persona_id, 0) + 1

        return [
            PersonaSummaryResponse(
                id=p.id,
                persona_id=p.code,
                name=p.name,
                persona_type=p.persona_type,
                shopping_goal=p.shopping_goal or p.description,
                behaviour_description=p.description,
                shopping_preferences=dict(p.shopping_preferences),
                preferred_channel=p.preferred_channel,
                decision_characteristics=dict(p.decision_characteristics),
                potential_business_risks=list(p.potential_business_risks),
                adversarial=p.adversarial,
                shopper_count=counts.get(p.id, 0),
            )
            for p in personas
        ]

    async def list_shoppers(
        self,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        persona_id: str | None = None,
    ) -> list[ShopperSummaryResponse]:
        """List persisted synthetic shoppers with persona and loyalty linkage."""
        retailer = await resolve_retailer(self.session, retailer_code)
        stmt = (
            select(Shopper, ShopperPersona, LoyaltyAccount)
            .join(ShopperPersona, Shopper.persona_id == ShopperPersona.id)
            .outerjoin(LoyaltyAccount, LoyaltyAccount.shopper_id == Shopper.id)
            .where(Shopper.retailer_id == retailer.id)
            .order_by(Shopper.customer_id.asc(), Shopper.handle.asc())
        )
        if persona_id:
            stmt = stmt.where(ShopperPersona.code == persona_id)

        rows = (await self.session.execute(stmt)).all()
        return [
            ShopperSummaryResponse(
                id=s.id,
                persona_id=p.id,
                persona_code=p.code,
                persona_name=p.name,
                persona_type=p.persona_type,
                customer_id=s.customer_id or s.handle.upper(),
                handle=s.handle,
                display_name=s.display_name,
                preferred_channel=p.preferred_channel,
                profile=dict(s.profile),
                shopping_objective=s.shopping_objective,
                loyalty_points_balance=loy.points_balance if loy is not None else 0,
                status=s.status,
            )
            for s, p, loy in rows
        ]

    async def _resolve_optional_campaign(
        self, retailer_id: uuid.UUID, campaign_ref: str
    ) -> Campaign | None:
        try:
            parsed_uuid: uuid.UUID | None = uuid.UUID(campaign_ref)
        except ValueError:
            parsed_uuid = None
        stmt = select(Campaign).where(Campaign.retailer_id == retailer_id)
        if parsed_uuid is not None:
            stmt = stmt.where(Campaign.id == parsed_uuid)
        else:
            stmt = stmt.where(Campaign.code == campaign_ref.strip().upper())
        return await self.session.scalar(stmt)
