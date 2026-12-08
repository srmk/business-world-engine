"""SQLAlchemy models for shopper personas and virtual shopper instances."""

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.domains.loyalty.models import LoyaltyAccount
    from backend.app.domains.orders.models import Order
    from backend.app.domains.retailers.models import Retailer
    from backend.app.domains.returns.models import ReturnRecord
    from backend.app.domains.simulation.models import Simulation, SimulationEvent


class ShopperPersona(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Behavioral persona blueprint driving Gemini autonomous shoppers."""

    __tablename__ = "shopper_personas"
    __table_args__ = (
        UniqueConstraint("retailer_id", "code", name="uq_shopper_personas_retailer_code"),
        Index("ix_shopper_personas_type", "retailer_id", "persona_type"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    persona_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    behavioral_traits: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    preferred_channel: Mapped[str] = mapped_column(
        String(32), nullable=False, default="omnichannel"
    )
    adversarial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shopping_goal: Mapped[str] = mapped_column(Text, nullable=False, default="")
    shopping_preferences: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    decision_characteristics: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    potential_business_risks: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )

    retailer: Mapped["Retailer"] = relationship(back_populates="shopper_personas")
    shoppers: Mapped[list["Shopper"]] = relationship(back_populates="persona")


class ShopperCohortConfiguration(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persist the retailer-scoped active virtual shopper population and run settings."""

    __tablename__ = "shopper_cohort_configurations"
    __table_args__ = (
        UniqueConstraint("retailer_id", name="uq_shopper_cohort_configurations_retailer"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    configuration: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )


class Shopper(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Concrete synthetic shopper actor operating in simulated retail channels."""

    __tablename__ = "shoppers"
    __table_args__ = (
        UniqueConstraint("retailer_id", "handle", name="uq_shoppers_retailer_handle"),
        Index("ix_shoppers_sim_status", "simulation_id", "status"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    persona_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shopper_personas.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    simulation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    preferred_store_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("stores.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    handle: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    profile: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    shopping_objective: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ready")

    retailer: Mapped["Retailer"] = relationship(back_populates="shoppers")
    persona: Mapped["ShopperPersona"] = relationship(back_populates="shoppers")
    simulation: Mapped["Simulation | None"] = relationship(back_populates="shoppers")
    loyalty_account: Mapped["LoyaltyAccount | None"] = relationship(
        back_populates="shopper", uselist=False, cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="shopper")
    returns: Mapped[list["ReturnRecord"]] = relationship(back_populates="shopper")
    events: Mapped[list["SimulationEvent"]] = relationship(back_populates="shopper")
