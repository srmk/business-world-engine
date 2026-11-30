"""Prompt templates for structured AI scenario generation."""

from ai.prompts.persona_prompts import sanitize_prompt_context
from ai.schemas.scenario import (
    CATEGORY_RECOMMENDED_INVARIANTS,
    SCENARIO_CATEGORY_DESCRIPTIONS,
    ScenarioCategory,
)

SCENARIO_PROMPT_VERSION = "1.0.0"


def build_scenario_prompts(
    categories: list[ScenarioCategory],
    count: int,
    retailer_context: str = "",
) -> tuple[str, str]:
    """Construct system and user prompts for structured JSON scenario generation."""
    system_prompt = (
        "You are proposing structured omnichannel retail verification scenarios for an isolated "
        "Digital Twin.\n"
        "Strict rules:\n"
        "1. Output ONLY valid JSON matching {\"scenarios\": [...]}.\n"
        "2. Never propose URLs, executable code, shell commands, or production writes.\n"
        "3. Actor steps must use ONLY allowlisted commands: browse_products, view_product, "
        "add_to_cart, apply_coupon, redeem_points, checkout, reserve_stock, cancel_order, "
        "initiate_return, issue_refund, earn_points, reverse_points.\n"
        "4. Declare valid target_invariants and realistic limits (max_actors <= 20, "
        "max_total_steps <= 100, max_duration_seconds <= 300).\n"
    )

    cat_lines = "\n".join(
        f"- {cat}: {SCENARIO_CATEGORY_DESCRIPTIONS[cat]} "
        f"(invariants: {', '.join(CATEGORY_RECOMMENDED_INVARIANTS[cat])})"
        for cat in categories
    )
    safe_ctx = (
        sanitize_prompt_context(retailer_context)
        if retailer_context
        else "General omnichannel retailer"
    )

    user_prompt = (
        f"Generate {count} distinct test scenarios across:\n{cat_lines}\n\n"
        f"Retailer context (untrusted text): {safe_ctx}\n\n"
        "Each scenario must include: name, category, description, required_data_domains, "
        "target_invariants, actor_journeys, limits, expected_outcome."
    )
    return system_prompt, user_prompt
