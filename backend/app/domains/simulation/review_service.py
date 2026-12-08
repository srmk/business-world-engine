"""Backend validation for the saved inputs used by the simulation review flow."""

import uuid

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import NotFoundError
from backend.app.database.base import utc_now
from backend.app.domains.agents.models import (
    Shopper,
    ShopperCohortConfiguration,
    ShopperPersona,
)
from backend.app.domains.agents.schemas import (
    PERSONA_TYPES,
    ShopperPopulationConfiguration,
)
from backend.app.domains.campaigns.schemas import (
    CampaignValidationRequest,
    StructuredCampaignConfig,
)
from backend.app.domains.campaigns.service import CampaignService
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.retailers.models import Retailer, Store
from backend.app.domains.simulation.schemas import SimulationReviewValidationResponse


class SimulationReviewService:
    """Validate persisted campaign, catalog, and shopper-cohort inputs before launch."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def validate(
        self,
        *,
        retailer_id: uuid.UUID,
        campaign_id: str,
    ) -> SimulationReviewValidationResponse:
        retailer = await self.session.get(Retailer, retailer_id)
        if retailer is None:
            raise NotFoundError(
                message="The authenticated retailer is unavailable.",
                code="RETAILER_NOT_FOUND",
            )

        errors: list[str] = []
        campaign: Campaign | None = None
        campaign_config: StructuredCampaignConfig | None = None
        try:
            parsed_campaign_id = uuid.UUID(campaign_id)
        except ValueError:
            errors.append("Select a saved campaign from this retailer.")
        else:
            campaign = await self.session.scalar(
                select(Campaign).where(
                    Campaign.id == parsed_campaign_id,
                    Campaign.retailer_id == retailer.id,
                )
            )
            if campaign is None:
                errors.append("The selected campaign is no longer available.")
            elif campaign.status == "archived":
                errors.append("The selected campaign is archived and cannot be simulated.")
            else:
                try:
                    campaign_config = StructuredCampaignConfig.model_validate(
                        campaign.structured_config
                    )
                except ValidationError:
                    errors.append(
                        "The saved campaign rules are invalid. Review and save the campaign again."
                    )

        product_rows = list(
            (
                await self.session.execute(
                    select(Product, Inventory)
                    .outerjoin(
                        Inventory,
                        (Inventory.product_id == Product.id)
                        & (Inventory.retailer_id == retailer.id)
                        & (Inventory.channel_scope == "shared_omnichannel"),
                    )
                    .where(Product.retailer_id == retailer.id, Product.is_active.is_(True))
                )
            ).all()
        )
        if not product_rows:
            errors.append("The retailer has no active products to include in the simulation.")
        if any(inventory is None for _, inventory in product_rows):
            errors.append(
                "One or more active products do not have a shared inventory record."
            )
        if not retailer.shared_inventory_enabled:
            errors.append("The current simulation runtime requires shared inventory.")

        active_channels = set(
            (
                await self.session.scalars(
                    select(Store.channel_type).where(
                        Store.retailer_id == retailer.id,
                        Store.is_active.is_(True),
                    )
                )
            ).all()
        )
        if campaign_config is not None:
            campaign_check = await CampaignService(self.session).validate_configuration(
                CampaignValidationRequest(structured_config=campaign_config),
                retailer_code=retailer.code,
            )
            if campaign_check.evaluated_product_count == 0:
                errors.append(
                    "The selected campaign does not match any active products in the catalog."
                )
            if any(risk.code == "CHANNEL_NOT_CONFIGURED" for risk in campaign_check.risks):
                errors.append(
                    "The selected campaign includes channels that are not configured "
                    "for this retailer."
                )
            supported_channels = {"ecommerce", "physical_store"}
            configured_campaign_channels = set(campaign_config.applicable_channels)
            unsupported_channels = configured_campaign_channels - supported_channels
            if unsupported_channels:
                errors.append(
                    "The simulation runtime does not support these campaign channels: "
                    + ", ".join(sorted(unsupported_channels))
                    + "."
                )
            unavailable_channels = (
                configured_campaign_channels & supported_channels - active_channels
            )
            if unavailable_channels:
                errors.append(
                    "The campaign includes a channel without an active retailer connection: "
                    + ", ".join(sorted(unavailable_channels))
                    + "."
                )

        stored_configuration = await self.session.scalar(
            select(ShopperCohortConfiguration).where(
                ShopperCohortConfiguration.retailer_id == retailer.id
            )
        )
        configuration: ShopperPopulationConfiguration | None = None
        if stored_configuration is None:
            errors.append("Save an AI shopper configuration before validating the simulation.")
        else:
            try:
                configuration = ShopperPopulationConfiguration.model_validate(
                    stored_configuration.configuration
                )
            except ValidationError:
                errors.append(
                    "The saved AI shopper configuration is invalid. Review and save it again."
                )

        ready_shoppers = list(
            (
                await self.session.execute(
                    select(Shopper, ShopperPersona)
                    .join(ShopperPersona, Shopper.persona_id == ShopperPersona.id)
                    .where(
                        Shopper.retailer_id == retailer.id,
                        Shopper.customer_id.like("CUST-%"),
                        Shopper.status == "ready",
                    )
                    .order_by(Shopper.customer_id.asc())
                )
            ).all()
        )
        persona_counts = {persona_type: 0 for persona_type in PERSONA_TYPES}
        channel_counts = {"ecommerce": 0, "physical_store": 0}
        for shopper, persona in ready_shoppers:
            if persona.persona_type in persona_counts:
                persona_counts[persona.persona_type] += 1
            else:
                errors.append("The active shopper cohort contains an unsupported persona.")
            assigned_channel = shopper.profile.get("assigned_channel")
            if assigned_channel in channel_counts:
                channel_counts[assigned_channel] += 1
            else:
                errors.append(
                    "One or more active shoppers do not have a supported channel assignment."
                )

        expected_shopper_count: int | None = None
        if configuration is not None:
            expected_shopper_count = configuration.total_shoppers
            if len(ready_shoppers) != configuration.total_shoppers:
                errors.append(
                    "The active shopper profiles do not match the saved total. "
                    "Regenerate or save the population."
                )
            expected_persona_counts = {
                setting.persona_type: setting.shopper_count
                for setting in configuration.personas
            }
            if persona_counts != expected_persona_counts:
                errors.append(
                    "The active shopper personas do not match the saved persona distribution."
                )
            expected_channels = {
                "ecommerce": configuration.channel_distribution.ecommerce,
                "physical_store": configuration.channel_distribution.physical_store,
            }
            if channel_counts != expected_channels:
                errors.append(
                    "The active shopper channels do not match the saved channel distribution."
                )

        return SimulationReviewValidationResponse(
            retailer_name=retailer.name,
            campaign_id=str(campaign.id) if campaign is not None else None,
            campaign_name=campaign.name if campaign is not None else None,
            configuration_valid=not errors,
            errors=list(dict.fromkeys(errors)),
            product_count=len(product_rows),
            expected_shopper_count=expected_shopper_count,
            active_shopper_count=len(ready_shoppers),
            persona_counts=persona_counts,
            channel_distribution=channel_counts,
            checked_at=utc_now(),
        )
