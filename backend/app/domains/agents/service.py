"""Service layer persisting Gemini-generated shopper personas and shoppers in SQLite."""

import uuid
from typing import Any

import structlog
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.agents.persona_generator import ShopperPersonaGeneratorAgent
from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.domains.agents.models import (
    Shopper,
    ShopperCohortConfiguration,
    ShopperPersona,
)
from backend.app.domains.agents.schemas import (
    PERSONA_TYPES,
    BehaviorIntensity,
    PersonaPopulationSetting,
    PersonaType,
    ShopperChannel,
    ShopperPopulationConfiguration,
)
from backend.app.domains.campaigns.schemas import StructuredCampaignConfig
from backend.app.domains.loyalty.models import LoyaltyAccount
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_retailer,
    resolve_store,
)
from backend.app.domains.simulation.models import Simulation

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


def default_population_configuration() -> ShopperPopulationConfiguration:
    """Return UrbanStyle's supported 20-shopper, four-persona default."""
    channels: dict[PersonaType, ShopperChannel] = {
        "coupon_stacker": "ecommerce",
        "cross_channel_returner": "omnichannel",
        "flash_buyer": "physical_store",
        "normal_shopper": "omnichannel",
    }
    intensities: dict[PersonaType, BehaviorIntensity] = {
        "coupon_stacker": "high",
        "cross_channel_returner": "high",
        "flash_buyer": "high",
        "normal_shopper": "medium",
    }
    return ShopperPopulationConfiguration(
        total_shoppers=20,
        personas=[
            PersonaPopulationSetting(
                persona_type=persona_type,
                enabled=True,
                shopper_count=5,
                behavior_intensity=intensities[persona_type],
                preferred_channel=channels[persona_type],
            )
            for persona_type in PERSONA_TYPES
        ],
        channel_distribution={"ecommerce": 10, "physical_store": 10},
    )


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
        persist_default_configuration: bool = False,
    ) -> PersonaCohortGenerationResponse:
        """Generate 4 personas and 20 shoppers cleanly and persist them in SQLite."""
        retailer = await resolve_retailer(self.session, retailer_code)
        if payload.simulation_id is not None:
            simulation = await self.session.scalar(
                select(Simulation).where(
                    Simulation.id == payload.simulation_id,
                    Simulation.retailer_id == retailer.id,
                )
            )
            if simulation is None:
                raise NotFoundError(
                    message="Simulation not found for the authenticated retailer.",
                    code="SIMULATION_NOT_FOUND",
                )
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
                shopper_row.status = "ready"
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

        stored_configuration = await self.session.scalar(
            select(ShopperCohortConfiguration).where(
                ShopperCohortConfiguration.retailer_id == retailer.id
            )
        )
        saved_configuration = (
            ShopperPopulationConfiguration.model_validate(stored_configuration.configuration)
            if stored_configuration is not None
            else (
                default_population_configuration()
                if persist_default_configuration
                else None
            )
        )
        await self.session.commit()
        if saved_configuration is not None:
            await self.save_population_configuration(
                saved_configuration,
                retailer_code=retailer.code,
            )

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

    async def get_population_configuration(
        self,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> ShopperPopulationConfiguration:
        retailer = await resolve_retailer(self.session, retailer_code)
        row = await self.session.scalar(
            select(ShopperCohortConfiguration).where(
                ShopperCohortConfiguration.retailer_id == retailer.id
            )
        )
        if row is None:
            return default_population_configuration()
        return ShopperPopulationConfiguration.model_validate(row.configuration)

    async def save_population_configuration(
        self,
        configuration: ShopperPopulationConfiguration,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> ShopperPopulationConfiguration:
        retailer = await resolve_retailer(self.session, retailer_code)
        persona_rows = list(
            (
                await self.session.scalars(
                    select(ShopperPersona).where(
                        ShopperPersona.retailer_id == retailer.id,
                        ShopperPersona.persona_type.in_(PERSONA_TYPES),
                    )
                )
            ).all()
        )
        persona_by_type = {persona.persona_type: persona for persona in persona_rows}
        if set(persona_by_type) != set(PERSONA_TYPES):
            raise ConflictError(
                message="Generate the four backend shopper personas before saving configuration.",
                code="SHOPPER_POPULATION_NOT_GENERATED",
            )

        actors = list(
            (
                await self.session.scalars(
                    select(Shopper)
                    .where(
                        Shopper.retailer_id == retailer.id,
                        Shopper.customer_id.like("CUST-%"),
                    )
                    .order_by(Shopper.customer_id.asc())
                )
            ).all()
        )
        if len(actors) < 20:
            raise ConflictError(
                message="The generated shopper population is incomplete; generate it again.",
                code="SHOPPER_POPULATION_INCOMPLETE",
            )

        remaining = list(actors)
        assignments: list[tuple[Shopper, ShopperPersona, PersonaPopulationSetting]] = []
        for setting in configuration.personas:
            persona = persona_by_type[setting.persona_type]
            remaining.sort(
                key=lambda actor: (
                    actor.persona_id != persona.id,
                    actor.customer_id,
                )
            )
            selected = remaining[: setting.shopper_count]
            remaining = remaining[setting.shopper_count :]
            assignments.extend((actor, persona, setting) for actor in selected)

            persona.preferred_channel = setting.preferred_channel
            persona.decision_characteristics = {
                **persona.decision_characteristics,
                "behavior_intensity": setting.behavior_intensity,
            }
            if setting.shopping_objective is not None:
                persona.shopping_goal = setting.shopping_objective

        online_count = configuration.channel_distribution.ecommerce
        assignments.sort(key=lambda item: item[0].customer_id)
        for index, (actor, persona, setting) in enumerate(assignments):
            actor.persona_id = persona.id
            actor.status = "ready"
            actor.shopping_objective = (
                setting.shopping_objective or persona.shopping_goal or persona.description
            )
            actor.profile = {
                **actor.profile,
                "assigned_channel": "ecommerce" if index < online_count else "physical_store",
                "behavior_intensity": setting.behavior_intensity,
                "population_enabled": True,
            }
        for actor in remaining:
            actor.status = "disabled"
            actor.profile = {**actor.profile, "population_enabled": False}

        row = await self.session.scalar(
            select(ShopperCohortConfiguration).where(
                ShopperCohortConfiguration.retailer_id == retailer.id
            )
        )
        stored = configuration.model_dump(mode="json")
        if row is None:
            row = ShopperCohortConfiguration(
                retailer_id=retailer.id,
                configuration=stored,
            )
            self.session.add(row)
        else:
            row.configuration = stored
        await self.session.commit()
        return configuration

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
            if s.status == "ready":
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
                preferred_channel=str(
                    s.profile.get("assigned_channel", p.preferred_channel)
                ),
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
