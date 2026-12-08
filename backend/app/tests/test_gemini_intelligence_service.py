"""Unit tests for GeminiIntelligenceService, retries, quota errors, tools, and telemetry."""

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from pydantic import BaseModel, SecretStr

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.gemini.telemetry import AIUsageTracker
from backend.app.ai.service import GeminiIntelligenceService
from backend.app.core.config import Settings
from backend.app.core.exceptions import AIServiceError
from backend.app.domains.campaigns.parser import (
    DEFAULT_CAMPAIGN_DESCRIPTION,
    DEFAULT_CAMPAIGN_NAME,
    GeminiCampaignParserAdapter,
)
from backend.app.domains.campaigns.schemas import CampaignParseInput, StructuredCampaignConfig
from backend.app.main import create_app


class _FakeModelsAPI:
    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def generate_content(
        self,
        *,
        model: str,
        contents: str,
        config: Any,
    ) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        nxt = self._outcomes.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt


def _make_mock_sdk(outcomes: list[Any]) -> SimpleNamespace:
    models_api = _FakeModelsAPI(outcomes)
    return SimpleNamespace(aio=SimpleNamespace(models=models_api), _models_api=models_api)


def _mock_json_response(
    payload: dict[str, Any],
    *,
    prompt_tokens: int = 120,
    candidates_tokens: int = 45,
) -> SimpleNamespace:
    return SimpleNamespace(
        text=json.dumps(payload),
        function_calls=[],
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=candidates_tokens,
            total_token_count=prompt_tokens + candidates_tokens,
        ),
    )


def _mock_tool_response(
    tool_name: str,
    args: dict[str, Any],
    *,
    prompt_tokens: int = 90,
    candidates_tokens: int = 25,
) -> SimpleNamespace:
    return SimpleNamespace(
        text="",
        function_calls=[SimpleNamespace(name=tool_name, args=args)],
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=candidates_tokens,
            total_token_count=prompt_tokens + candidates_tokens,
        ),
    )


def _live_config(
    *,
    mode: str = "live",
    max_retries: int = 2,
    fallback_on_error: bool = False,
) -> GeminiConfig:
    return GeminiConfig(
        api_key=SecretStr("AIzaSyMockUnitTestKey1234567890"),
        model="gemini-2.5-flash",
        reasoning_model="gemini-2.5-pro",
        allowed_models=("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite"),
        mode=mode,  # type: ignore[arg-type]
        timeout_seconds=2.0,
        max_output_tokens=2048,
        temperature=0.2,
        max_retries=max_retries,
        retry_backoff_seconds=0.01,
        fallback_on_error=fallback_on_error,
    )


@pytest.mark.asyncio
async def test_configurable_model_selection_and_validation() -> None:
    cfg = _live_config()
    assert cfg.resolve_model() == "gemini-2.5-flash"
    assert cfg.resolve_model(prefer_reasoning=True) == "gemini-2.5-pro"
    assert cfg.resolve_model("gemini-2.5-flash-lite") == "gemini-2.5-flash-lite"

    with pytest.raises(AIServiceError) as exc_info:
        cfg.resolve_model("unapproved-external-model")
    assert exc_info.value.code == "DISALLOWED_GEMINI_MODEL"


@pytest.mark.asyncio
async def test_gemini_client_retries_quota_and_records_tokens() -> None:
    quota_err = genai_errors.ClientError(
        429,
        {"error": {"message": "RESOURCE_EXHAUSTED: Quota limit reached"}},
    )
    success_resp = _mock_json_response(
        {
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
        },
        prompt_tokens=150,
        candidates_tokens=60,
    )
    sdk = _make_mock_sdk([quota_err, success_resp])
    tracker = AIUsageTracker()
    delays: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        delays.append(seconds)

    client = GeminiClient(
        _live_config(mode="live", max_retries=2, fallback_on_error=False),
        sdk_client=sdk,
        usage_tracker=tracker,
        sleep_fn=fake_sleep,
    )
    service = GeminiIntelligenceService(client=client)

    parsed, meta = await service.understand_campaign(
        campaign_name=DEFAULT_CAMPAIGN_NAME,
        description=DEFAULT_CAMPAIGN_DESCRIPTION,
    )
    assert parsed.campaign_name == "Weekend Sale"
    assert meta.provider == "google_gemini"
    assert meta.attempts == 2
    assert delays == [0.01]

    summary = tracker.summary()
    assert summary.total_requests == 1
    assert summary.live_requests == 1
    assert summary.total_prompt_tokens == 150
    assert summary.total_candidates_tokens == 60
    assert summary.total_tokens == 210


@pytest.mark.asyncio
async def test_gemini_timeout_and_quota_exhaustion_graceful_fallback_vs_strict_error() -> None:
    async def no_sleep(_s: float) -> None:
        return None

    # 1. Strict live mode raises GEMINI_TIMEOUT
    sdk_timeout = _make_mock_sdk([TimeoutError(), TimeoutError()])
    strict_client = GeminiClient(
        _live_config(mode="live", max_retries=1, fallback_on_error=False),
        sdk_client=sdk_timeout,
        usage_tracker=AIUsageTracker(),
        sleep_fn=no_sleep,
    )
    service_strict = GeminiIntelligenceService(client=strict_client)
    with pytest.raises(AIServiceError) as timeout_exc:
        await service_strict.understand_campaign(
            campaign_name=DEFAULT_CAMPAIGN_NAME,
            description=DEFAULT_CAMPAIGN_DESCRIPTION,
        )
    assert timeout_exc.value.code == "GEMINI_TIMEOUT"
    assert timeout_exc.value.status_code == 504

    # 2. Auto mode falls back gracefully when 429 quota is exhausted
    quota_err = genai_errors.ClientError(429, {"error": {"message": "RESOURCE_EXHAUSTED"}})
    sdk_quota = _make_mock_sdk([quota_err, quota_err])
    auto_tracker = AIUsageTracker()
    auto_client = GeminiClient(
        _live_config(mode="auto", max_retries=1, fallback_on_error=True),
        sdk_client=sdk_quota,
        usage_tracker=auto_tracker,
        sleep_fn=no_sleep,
    )
    service_auto = GeminiIntelligenceService(client=auto_client)
    parsed, meta = await service_auto.understand_campaign(
        campaign_name=DEFAULT_CAMPAIGN_NAME,
        description=DEFAULT_CAMPAIGN_DESCRIPTION,
    )
    assert parsed.discount_value == 30
    assert meta.provider == "deterministic_fallback"
    assert meta.fallback_reason == "GEMINI_QUOTA_EXCEEDED"
    assert auto_tracker.summary().fallback_requests == 1


@pytest.mark.asyncio
async def test_gemini_intelligence_all_8_responsibilities_with_mocked_sdk() -> None:
    campaign_json = {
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
    personas_json = {
        "campaign_name": "Weekend Sale",
        "personas": [
            {
                "code": "P_STACKER",
                "name": "Stacking Hunter",
                "persona_type": "coupon_stacker",
                "description": "Applies Weekend 30% discount plus loyalty coupons together.",
                "behavioral_traits": {"coupon_aggression": 0.95},
                "preferred_channel": "ecommerce",
                "adversarial": True,
                "target_skus": ["US-FASH-004"],
                "max_budget_inr": "12000.00",
            }
        ],
    }
    root_cause_json = {
        "finding_code": "INV_MARGIN_FLOOR",
        "summary": "Stacking Weekend Sale discount with loyalty coupon breaks margin floor.",
        "mechanism": (
            "30% category discount combined with flat coupon reduced net price below cost."
        ),
        "affected_flow": "promotions",
        "evidence_references": ["ev-101"],
        "severity_assessment": "critical",
    }
    recommendation_json = {
        "title": "Enforce minimum margin floor and disable stacking",
        "target_module": "promotions",
        "recommended_actions": [
            "Set minimum_margin_percent to 18",
            "Disallow loyalty coupon stack",
        ],
        "config_patch": {"allow_loyalty_coupon": False, "minimum_margin_percent": 18},
        "expected_effect": "Protects jacket margin above 18%.",
        "requires_retest": True,
    }
    exec_summary_json = {
        "headline": "LAUNCH BLOCKED: Unbounded discount stacking detected on Jackets",
        "verdict_context": "Deterministic safety engine flagged 1 critical finding.",
        "key_risks": ["Margin erosion on US-FASH-004 when loyalty coupon stacks."],
        "estimated_exposure_note": "Estimated financial exposure INR 45000.00 (model estimate).",
        "recommended_next_steps": ["Apply minimum margin floor of 18% and retest."],
        "limitations": ["Based on synthetic shopper trace scenarios."],
    }

    class CustomStructuredMetric(BaseModel):
        risk_bucket: str
        score: int

    sdk = _make_mock_sdk(
        [
            _mock_json_response(campaign_json),
            _mock_json_response({"risk_bucket": "high_margin_erosion", "score": 92}),
            _mock_json_response(personas_json),
            _mock_tool_response(
                "place_order",
                {
                    "customer_id": "rohan_stacker",
                    "channel_type": "ecommerce",
                    "items": [{"product_id": "US-FASH-004", "quantity": 1}],
                    "coupon_codes": ["VIP500ONCE"],
                    "loyalty_points_to_redeem": 200,
                },
            ),
            _mock_json_response(root_cause_json),
            _mock_json_response(recommendation_json),
            _mock_json_response(exec_summary_json),
        ]
    )
    tracker = AIUsageTracker()
    client = GeminiClient(
        _live_config(mode="live"),
        sdk_client=sdk,
        usage_tracker=tracker,
    )
    service = GeminiIntelligenceService(client=client)

    # 1. Campaign understanding
    cfg, m1 = await service.understand_campaign(
        campaign_name=DEFAULT_CAMPAIGN_NAME,
        description=DEFAULT_CAMPAIGN_DESCRIPTION,
    )
    assert cfg.eligible_categories == ["Jackets"]
    assert m1.model == "gemini-2.5-flash"

    # 2. Structured JSON generation
    custom_obj, _ = await service.generate_structured(
        system_prompt="Classify bucket.",
        user_prompt="Classify margin erosion",
        response_schema=CustomStructuredMetric,
    )
    assert custom_obj.risk_bucket == "high_margin_erosion"
    assert custom_obj.score == 92

    # 3. Shopper persona generation
    persona_set, _ = await service.generate_shopper_personas(campaign=cfg, count=1)
    assert persona_set.personas[0].persona_type == "coupon_stacker"

    # 4 & 5. Autonomous shopper reasoning + tool/function calling
    plan, validated_args, _ = await service.reason_shopper_action(
        customer_id="rohan_stacker",
        persona_type="coupon_stacker",
        channel_type="ecommerce",
        observation={"target_sku": "US-FASH-004"},
    )
    assert plan.tool_name == "place_order"
    assert validated_args.model_dump()["customer_id"] == "rohan_stacker"

    # 6. Root-cause explanation (uses reasoning model override / preference)
    rc, m_rc = await service.explain_root_cause(
        finding={"invariant_code": "INV_MARGIN_FLOOR", "severity": "critical"}
    )
    assert rc.finding_code == "INV_MARGIN_FLOOR"
    assert m_rc.model == "gemini-2.5-pro"

    # 7. Corrective recommendation generation
    rec, m_rec = await service.generate_corrective_recommendation(
        finding={"invariant_code": "INV_MARGIN_FLOOR", "category": "promotions"},
        root_cause=rc,
    )
    assert rec.requires_retest is True
    assert rec.config_patch["minimum_margin_percent"] == 18
    assert m_rec.model == "gemini-2.5-pro"

    # 8. Executive summary generation
    summary, m_sum = await service.generate_executive_summary(
        simulation_summary={
            "verdict": "LAUNCH BLOCKED",
            "estimated_exposure_inr": "45000.00",
            "findings_count": 1,
        }
    )
    assert "LAUNCH BLOCKED" in summary.headline
    assert m_sum.model == "gemini-2.5-pro"
    assert tracker.summary().total_requests == 7


@pytest.mark.asyncio
async def test_gemini_blocks_raw_sql_and_disallowed_tool_calls() -> None:
    async def no_sleep(_s: float) -> None:
        return None

    # Disallowed tool name returned by Gemini must be blocked
    bad_tool_sdk = _make_mock_sdk(
        [_mock_tool_response("execute_sql", {"query": "DROP TABLE orders;"})]
    )
    service_bad_tool = GeminiIntelligenceService(
        client=GeminiClient(
            _live_config(mode="live"),
            sdk_client=bad_tool_sdk,
            usage_tracker=AIUsageTracker(),
            sleep_fn=no_sleep,
        )
    )
    with pytest.raises(AIServiceError) as exc1:
        await service_bad_tool.reason_shopper_action(
            customer_id="rohan_stacker",
            persona_type="coupon_stacker",
            channel_type="ecommerce",
            observation={},
        )
    assert exc1.value.code == "DISALLOWED_AI_TOOL_CALL"

    # SQL injection inside allowlisted tool argument must be blocked
    sql_arg_sdk = _make_mock_sdk(
        [_mock_tool_response("browse_product", {"product_id": "SELECT * FROM products"})]
    )
    service_sql_arg = GeminiIntelligenceService(
        client=GeminiClient(
            _live_config(mode="live"),
            sdk_client=sql_arg_sdk,
            usage_tracker=AIUsageTracker(),
            sleep_fn=no_sleep,
        )
    )
    with pytest.raises(AIServiceError) as exc2:
        await service_sql_arg.reason_shopper_action(
            customer_id="ananya_shopper",
            persona_type="normal",
            channel_type="ecommerce",
            observation={},
        )
    assert exc2.value.code == "DISALLOWED_AI_SQL_INPUT"


@pytest.mark.asyncio
async def test_campaign_parser_adapter_with_mocked_gemini_and_offline_fallback() -> None:
    sdk = _make_mock_sdk(
        [
            _mock_json_response(
                {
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
            )
        ]
    )
    client = GeminiClient(_live_config(mode="live"), sdk_client=sdk, usage_tracker=AIUsageTracker())
    adapter = GeminiCampaignParserAdapter(gemini_client=client)
    res = await adapter.parse_campaign(
        CampaignParseInput(
            campaign_name=DEFAULT_CAMPAIGN_NAME,
            description=DEFAULT_CAMPAIGN_DESCRIPTION,
        )
    )
    assert res.parser_provider == "gemini:gemini-2.5-flash"
    assert isinstance(res.config, StructuredCampaignConfig)

    # Full offline deterministic fallback without any API key
    offline_service = GeminiIntelligenceService(
        settings=Settings(app_env="test", gemini_api_key=None, gemini_mode="auto")
    )
    p_set, p_meta = await offline_service.generate_shopper_personas(campaign=res.config, count=3)
    assert p_meta.provider == "deterministic_fallback"
    assert len(p_set.personas) == 3

    rc, rc_meta = await offline_service.explain_root_cause(
        finding={"invariant_code": "INV_STOCK_NON_NEGATIVE", "severity": "critical"}
    )
    assert rc_meta.provider == "deterministic_fallback"
    assert rc.finding_code == "INV_STOCK_NON_NEGATIVE"

    await asyncio.sleep(0)


def test_ai_status_endpoint_never_exposes_api_key() -> None:
    secret = "AIzaSyKeepThisStrictlyServerSide99999"
    app = create_app(
        Settings(
            app_env="test",
            database_url="sqlite+aiosqlite:///:memory:",
            gemini_api_key=SecretStr(secret),
            gemini_model="gemini-2.5-flash",
            gemini_mode="auto",
        )
    )
    with TestClient(app) as client:
        res = client.get("/api/v1/ai/status")
    assert res.status_code == 200
    assert secret not in res.text
    body = res.json()["data"]
    assert body["gemini"]["configured"] is True
    assert body["gemini"]["model"] == "gemini-2.5-flash"
    assert "gemini-2.5-pro" in body["gemini"]["allowed_models"]
