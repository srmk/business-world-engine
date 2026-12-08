"""Async Google Gemini client with retries, timeout, quota handling, telemetry, and fallback."""

import asyncio
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.gemini.schemas import GeminiGenerationResult
from backend.app.ai.gemini.telemetry import (
    AIRequestLogEntry,
    AIUsageTracker,
    TokenUsageRecord,
    get_ai_usage_tracker,
)
from backend.app.core.exceptions import AIServiceError

ModelT = TypeVar("ModelT", bound=BaseModel)
SleepFn = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class ToolTurnDecision:
    """Single multi-turn decision returned by Gemini or deterministic fallback policy."""

    tool_name: str | None
    tool_arguments: dict[str, Any]
    reasoning_text: str
    goal_completed: bool
    provider: str
    model: str
    token_usage: TokenUsageRecord
    attempts: int
    latency_ms: float
    fallback_reason: str | None = None


def _extract_token_usage(response: Any) -> TokenUsageRecord:
    usage_meta = getattr(response, "usage_metadata", None)
    if usage_meta is None:
        return TokenUsageRecord()
    prompt_t = int(getattr(usage_meta, "prompt_token_count", 0) or 0)
    cand_t = int(getattr(usage_meta, "candidates_token_count", 0) or 0)
    total_t = int(getattr(usage_meta, "total_token_count", 0) or (prompt_t + cand_t))
    return TokenUsageRecord(
        prompt_tokens=max(0, prompt_t),
        candidates_tokens=max(0, cand_t),
        total_tokens=max(0, total_t),
    )


def _classify_api_error(exc: Exception) -> tuple[str, int, bool]:
    """Map SDK exceptions into (error_code, http_status, retryable)."""
    if isinstance(exc, TimeoutError):
        return ("GEMINI_TIMEOUT", 504, True)

    status_code = int(getattr(exc, "code", 0) or 0)
    msg_lower = str(exc).lower()
    if status_code == 429 or "resource_exhausted" in msg_lower or "quota" in msg_lower:
        return ("GEMINI_QUOTA_EXCEEDED", 429, True)
    if "rate limit" in msg_lower or "too many requests" in msg_lower:
        return ("GEMINI_RATE_LIMITED", 429, True)
    if status_code in {500, 502, 503, 504} or isinstance(exc, genai_errors.ServerError):
        return ("GEMINI_UPSTREAM_ERROR", 502, True)
    if status_code in {401, 403}:
        return ("GEMINI_AUTH_ERROR", status_code, False)
    if isinstance(exc, genai_errors.APIError):
        return ("GEMINI_API_ERROR", status_code or 502, False)
    return ("GEMINI_UPSTREAM_ERROR", 502, False)


class GeminiClient:
    """Server-side async wrapper over google-genai with retries, telemetry, and fallback."""

    def __init__(
        self,
        config: GeminiConfig,
        *,
        sdk_client: Any | None = None,
        usage_tracker: AIUsageTracker | None = None,
        sleep_fn: SleepFn | None = None,
    ) -> None:
        self.config = config
        self._sdk_client = sdk_client
        self.usage_tracker = usage_tracker or get_ai_usage_tracker()
        self._sleep_fn: SleepFn = sleep_fn or asyncio.sleep

    def _get_sdk_client(self) -> Any:
        if self._sdk_client is None:
            api_key = self.config.require_api_key()
            self._sdk_client = genai.Client(api_key=api_key)
        return self._sdk_client

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[ModelT],
        fallback_payload: dict[str, Any] | None = None,
        task_type: str = "structured_generation",
        model_override: str | None = None,
        prefer_reasoning: bool = False,
        correlation_id: str | None = None,
    ) -> tuple[ModelT, GeminiGenerationResult]:
        """Invoke Gemini with JSON schema validation, retry/timeout policy, and safe fallback."""
        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        resolved_model = self.config.resolve_model(
            model_override, prefer_reasoning=prefer_reasoning
        )
        active_mode = self.config.resolve_active_mode()

        if active_mode == "deterministic_fallback":
            return self._return_structured_fallback(
                request_id=request_id,
                task_type=task_type,
                response_schema=response_schema,
                fallback_payload=fallback_payload,
                attempts=1,
                started=started,
                reason="gemini_unconfigured_or_fallback_mode",
                correlation_id=correlation_id,
            )

        gen_config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.config.temperature,
            max_output_tokens=self.config.max_output_tokens,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        try:
            response, attempts = await self._call_with_retry(
                model=resolved_model,
                contents=user_prompt,
                config=gen_config,
            )
            raw_text = (getattr(response, "text", None) or "").strip()
            if not raw_text:
                raise AIServiceError(
                    message="Gemini returned an empty response.",
                    code="GEMINI_EMPTY_RESPONSE",
                    status_code=502,
                )
            raw_obj = json.loads(raw_text)
            validated = response_schema.model_validate(raw_obj)
            token_usage = _extract_token_usage(response)
            latency_ms = round((time.perf_counter() - started) * 1000, 2)

            self.usage_tracker.record(
                AIRequestLogEntry(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    status="success",
                    attempts=attempts,
                    latency_ms=latency_ms,
                    token_usage=token_usage,
                    correlation_id=correlation_id,
                )
            )
            return validated, GeminiGenerationResult(
                request_id=request_id,
                task_type=task_type,
                provider="google_gemini",
                model=resolved_model,
                raw_text=raw_text,
                parsed_json=raw_obj if isinstance(raw_obj, dict) else {"value": raw_obj},
                usage=token_usage.model_dump(),
                attempts=attempts,
                latency_ms=latency_ms,
            )
        except (json.JSONDecodeError, ValidationError) as exc:
            err_code = "INVALID_AI_SCHEMA"
            if (
                self.config.fallback_on_error
                and self.config.mode != "live"
                and fallback_payload is not None
            ):
                return self._return_structured_fallback(
                    request_id=request_id,
                    task_type=task_type,
                    response_schema=response_schema,
                    fallback_payload=fallback_payload,
                    attempts=1,
                    started=started,
                    reason=err_code,
                    correlation_id=correlation_id,
                )
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self.usage_tracker.record(
                AIRequestLogEntry(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    status="error",
                    attempts=1,
                    latency_ms=latency_ms,
                    token_usage=TokenUsageRecord(),
                    error_code=err_code,
                    correlation_id=correlation_id,
                )
            )
            raise AIServiceError(
                message=f"Gemini response failed strict schema validation: {exc}",
                code=err_code,
                status_code=502,
            ) from exc
        except AIServiceError as exc:
            if (
                self.config.fallback_on_error
                and self.config.mode != "live"
                and fallback_payload is not None
            ):
                return self._return_structured_fallback(
                    request_id=request_id,
                    task_type=task_type,
                    response_schema=response_schema,
                    fallback_payload=fallback_payload,
                    attempts=max(1, self.config.max_retries + 1),
                    started=started,
                    reason=exc.code,
                    correlation_id=correlation_id,
                )
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self.usage_tracker.record(
                AIRequestLogEntry(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    status="error",
                    attempts=max(1, self.config.max_retries + 1),
                    latency_ms=latency_ms,
                    token_usage=TokenUsageRecord(),
                    error_code=exc.code,
                    correlation_id=correlation_id,
                )
            )
            raise

    async def generate_function_call(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tools: list[types.Tool],
        allowed_function_names: list[str],
        fallback_tool_call: tuple[str, dict[str, Any]] | None = None,
        task_type: str = "shopper_function_call",
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[str, dict[str, Any], GeminiGenerationResult]:
        """Invoke Gemini function calling restricted strictly to allowed_function_names."""
        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        resolved_model = self.config.resolve_model(model_override)
        active_mode = self.config.resolve_active_mode()

        if active_mode == "deterministic_fallback":
            return self._return_tool_fallback(
                request_id=request_id,
                task_type=task_type,
                fallback_tool_call=fallback_tool_call,
                attempts=1,
                started=started,
                reason="gemini_unconfigured_or_fallback_mode",
                correlation_id=correlation_id,
            )

        gen_config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.config.temperature,
            max_output_tokens=self.config.max_output_tokens,
            tools=list(tools),
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode=types.FunctionCallingConfigMode.ANY,
                    allowed_function_names=list(allowed_function_names),
                )
            ),
        )

        try:
            response, attempts = await self._call_with_retry(
                model=resolved_model,
                contents=user_prompt,
                config=gen_config,
            )
            calls = getattr(response, "function_calls", None) or []
            if not calls:
                raise AIServiceError(
                    message="Gemini did not emit an allowlisted function call.",
                    code="GEMINI_MISSING_FUNCTION_CALL",
                    status_code=502,
                )
            first = calls[0]
            fn_name = str(getattr(first, "name", "") or "")
            raw_args = getattr(first, "args", None)
            fn_args = dict(raw_args) if isinstance(raw_args, dict) else {}

            token_usage = _extract_token_usage(response)
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self.usage_tracker.record(
                AIRequestLogEntry(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    status="success",
                    attempts=attempts,
                    latency_ms=latency_ms,
                    token_usage=token_usage,
                    correlation_id=correlation_id,
                )
            )
            return (
                fn_name,
                fn_args,
                GeminiGenerationResult(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    raw_text=json.dumps({"tool_name": fn_name, "arguments": fn_args}),
                    parsed_json={"tool_name": fn_name, "arguments": fn_args},
                    usage=token_usage.model_dump(),
                    attempts=attempts,
                    latency_ms=latency_ms,
                ),
            )
        except AIServiceError as exc:
            if (
                self.config.fallback_on_error
                and self.config.mode != "live"
                and fallback_tool_call is not None
            ):
                return self._return_tool_fallback(
                    request_id=request_id,
                    task_type=task_type,
                    fallback_tool_call=fallback_tool_call,
                    attempts=max(1, self.config.max_retries + 1),
                    started=started,
                    reason=exc.code,
                    correlation_id=correlation_id,
                )
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self.usage_tracker.record(
                AIRequestLogEntry(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    status="error",
                    attempts=max(1, self.config.max_retries + 1),
                    latency_ms=latency_ms,
                    token_usage=TokenUsageRecord(),
                    error_code=exc.code,
                    correlation_id=correlation_id,
                )
            )
            raise

    async def generate_next_tool_turn(
        self,
        *,
        system_prompt: str,
        contents: list[types.Content],
        tools: list[types.Tool],
        allowed_function_names: list[str],
        fallback_decision_fn: Callable[[], tuple[str | None, dict[str, Any], str]] | None = None,
        task_type: str = "shopper_runtime_turn",
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> ToolTurnDecision:
        """Execute one multi-turn Gemini reasoning step producing a tool call or completion."""
        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        resolved_model = self.config.resolve_model(model_override)
        active_mode = self.config.resolve_active_mode()

        if active_mode == "deterministic_fallback":
            return self._return_turn_fallback(
                request_id=request_id,
                task_type=task_type,
                fallback_decision_fn=fallback_decision_fn,
                attempts=1,
                started=started,
                reason="gemini_unconfigured_or_fallback_mode",
                correlation_id=correlation_id,
            )

        gen_config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.config.temperature,
            max_output_tokens=self.config.max_output_tokens,
            tools=list(tools),
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode=types.FunctionCallingConfigMode.AUTO,
                )
            ),
        )

        try:
            response, attempts = await self._call_with_retry_contents(
                model=resolved_model,
                contents=contents,
                config=gen_config,
            )
            calls = getattr(response, "function_calls", None) or []
            raw_text = (getattr(response, "text", None) or "").strip()
            token_usage = _extract_token_usage(response)
            latency_ms = round((time.perf_counter() - started) * 1000, 2)

            if calls:
                first = calls[0]
                fn_name = str(getattr(first, "name", "") or "")
                raw_args = getattr(first, "args", None)
                fn_args = dict(raw_args) if isinstance(raw_args, dict) else {}
                reasoning = raw_text or f"Model requested tool '{fn_name}'."
                completed = False
            else:
                fn_name = None
                fn_args = {}
                reasoning = raw_text or "Agent indicated shopping objective completed."
                completed = True

            self.usage_tracker.record(
                AIRequestLogEntry(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    status="success",
                    attempts=attempts,
                    latency_ms=latency_ms,
                    token_usage=token_usage,
                    correlation_id=correlation_id,
                )
            )
            return ToolTurnDecision(
                tool_name=fn_name,
                tool_arguments=fn_args,
                reasoning_text=reasoning,
                goal_completed=completed,
                provider="google_gemini",
                model=resolved_model,
                token_usage=token_usage,
                attempts=attempts,
                latency_ms=latency_ms,
            )
        except AIServiceError as exc:
            if (
                self.config.fallback_on_error
                and self.config.mode != "live"
                and fallback_decision_fn is not None
            ):
                return self._return_turn_fallback(
                    request_id=request_id,
                    task_type=task_type,
                    fallback_decision_fn=fallback_decision_fn,
                    attempts=max(1, self.config.max_retries + 1),
                    started=started,
                    reason=exc.code,
                    correlation_id=correlation_id,
                )
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self.usage_tracker.record(
                AIRequestLogEntry(
                    request_id=request_id,
                    task_type=task_type,
                    provider="google_gemini",
                    model=resolved_model,
                    status="error",
                    attempts=max(1, self.config.max_retries + 1),
                    latency_ms=latency_ms,
                    token_usage=TokenUsageRecord(),
                    error_code=exc.code,
                    correlation_id=correlation_id,
                )
            )
            raise

    async def _call_with_retry(
        self,
        *,
        model: str,
        contents: str,
        config: types.GenerateContentConfig,
    ) -> tuple[Any, int]:
        return await self._call_with_retry_contents(
            model=model,
            contents=contents,
            config=config,
        )

    async def _call_with_retry_contents(
        self,
        *,
        model: str,
        contents: Any,
        config: types.GenerateContentConfig,
    ) -> tuple[Any, int]:
        client = self._get_sdk_client()
        max_attempts = max(1, self.config.max_retries + 1)
        last_error: AIServiceError | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=model,
                        contents=contents,
                        config=config,
                    ),
                    timeout=self.config.timeout_seconds,
                )
                return response, attempt
            except Exception as exc:  # noqa: BLE001 - classified without leaking secrets
                err_code, status_code, retryable = _classify_api_error(exc)
                last_error = AIServiceError(
                    message=f"Gemini request failed with {err_code} ({type(exc).__name__}).",
                    code=err_code,
                    status_code=status_code,
                    details=[{"attempt": attempt, "max_attempts": max_attempts}],
                )
                if retryable and attempt < max_attempts:
                    delay = self.config.retry_backoff_seconds * (2 ** (attempt - 1))
                    await self._sleep_fn(delay)
                    continue
                raise last_error from exc

        assert last_error is not None  # pragma: no cover
        raise last_error  # pragma: no cover

    def _return_structured_fallback(
        self,
        *,
        request_id: str,
        task_type: str,
        response_schema: type[ModelT],
        fallback_payload: dict[str, Any] | None,
        attempts: int,
        started: float,
        reason: str,
        correlation_id: str | None,
    ) -> tuple[ModelT, GeminiGenerationResult]:
        if fallback_payload is None:
            raise AIServiceError(
                message="Deterministic fallback payload is required when Gemini is unavailable.",
                code="GEMINI_FALLBACK_MISSING",
                status_code=503,
            )
        try:
            validated = response_schema.model_validate(fallback_payload)
        except ValidationError as exc:
            raise AIServiceError(
                message=f"Fallback payload failed schema validation: {exc}",
                code="INVALID_AI_SCHEMA",
            ) from exc

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        self.usage_tracker.record(
            AIRequestLogEntry(
                request_id=request_id,
                task_type=task_type,
                provider="deterministic_fallback",
                model="deterministic-fallback-v1",
                status="fallback",
                attempts=attempts,
                latency_ms=latency_ms,
                token_usage=TokenUsageRecord(),
                error_code=reason,
                correlation_id=correlation_id,
            )
        )
        return validated, GeminiGenerationResult(
            request_id=request_id,
            task_type=task_type,
            provider="deterministic_fallback",
            model="deterministic-fallback-v1",
            raw_text=json.dumps(fallback_payload),
            parsed_json=fallback_payload,
            usage=TokenUsageRecord().model_dump(),
            attempts=attempts,
            latency_ms=latency_ms,
            fallback_reason=reason,
        )

    def _return_tool_fallback(
        self,
        *,
        request_id: str,
        task_type: str,
        fallback_tool_call: tuple[str, dict[str, Any]] | None,
        attempts: int,
        started: float,
        reason: str,
        correlation_id: str | None,
    ) -> tuple[str, dict[str, Any], GeminiGenerationResult]:
        if fallback_tool_call is None:
            raise AIServiceError(
                message="Deterministic fallback tool call required when Gemini is unavailable.",
                code="GEMINI_FALLBACK_MISSING",
                status_code=503,
            )
        fn_name, fn_args = fallback_tool_call
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        self.usage_tracker.record(
            AIRequestLogEntry(
                request_id=request_id,
                task_type=task_type,
                provider="deterministic_fallback",
                model="deterministic-fallback-v1",
                status="fallback",
                attempts=attempts,
                latency_ms=latency_ms,
                token_usage=TokenUsageRecord(),
                error_code=reason,
                correlation_id=correlation_id,
            )
        )
        return (
            fn_name,
            fn_args,
            GeminiGenerationResult(
                request_id=request_id,
                task_type=task_type,
                provider="deterministic_fallback",
                model="deterministic-fallback-v1",
                raw_text=json.dumps({"tool_name": fn_name, "arguments": fn_args}),
                parsed_json={"tool_name": fn_name, "arguments": fn_args},
                usage=TokenUsageRecord().model_dump(),
                attempts=attempts,
                latency_ms=latency_ms,
                fallback_reason=reason,
            ),
        )

    def _return_turn_fallback(
        self,
        *,
        request_id: str,
        task_type: str,
        fallback_decision_fn: Callable[[], tuple[str | None, dict[str, Any], str]] | None,
        attempts: int,
        started: float,
        reason: str,
        correlation_id: str | None,
    ) -> ToolTurnDecision:
        if fallback_decision_fn is None:
            raise AIServiceError(
                message="Deterministic turn policy required when Gemini is unavailable.",
                code="GEMINI_FALLBACK_MISSING",
                status_code=503,
            )
        fn_name, fn_args, reasoning = fallback_decision_fn()
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        self.usage_tracker.record(
            AIRequestLogEntry(
                request_id=request_id,
                task_type=task_type,
                provider="deterministic_fallback",
                model="stateful-policy-v1",
                status="fallback",
                attempts=attempts,
                latency_ms=latency_ms,
                token_usage=TokenUsageRecord(),
                error_code=reason,
                correlation_id=correlation_id,
            )
        )
        return ToolTurnDecision(
            tool_name=fn_name,
            tool_arguments=fn_args,
            reasoning_text=reasoning,
            goal_completed=fn_name is None,
            provider="deterministic_fallback",
            model="stateful-policy-v1",
            token_usage=TokenUsageRecord(),
            attempts=attempts,
            latency_ms=latency_ms,
            fallback_reason=reason,
        )
