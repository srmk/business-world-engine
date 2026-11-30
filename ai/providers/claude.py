"""Anthropic Claude API provider implementation (server-side only)."""

from typing import Any

import httpx

from ai.providers.base import AIProvider, AIProviderError, AIProviderResponse


class ClaudeAIProvider(AIProvider):
    """Calls Anthropic Messages API using an injected API key (never logged or exposed)."""

    def __init__(
        self,
        api_key: str | None,
        model: str = "claude-3-5-sonnet-latest",
        timeout_seconds: float = 30.0,
        endpoint_url: str = "https://api.anthropic.com/v1/messages",
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._model = model
        self._timeout = timeout_seconds
        self._endpoint_url = endpoint_url

    @property
    def provider_name(self) -> str:
        return "claude_anthropic"

    @property
    def model_name(self) -> str:
        return self._model

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 2000,
    ) -> AIProviderResponse:
        if not self._api_key:
            raise AIProviderError(
                "Anthropic API key is not configured. Use deterministic_fixture mode or "
                "configure ANTHROPIC_API_KEY on the server."
            )

        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }

        try:
            with httpx.Client(timeout=self._timeout) as client:
                response = client.post(self._endpoint_url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AIProviderError("AI provider request timed out.") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"AI provider transport failure: {type(exc).__name__}") from exc

        if response.status_code >= 400:
            raise AIProviderError(
                f"AI provider returned HTTP {response.status_code}."
            )

        try:
            body = response.json()
            content_blocks = body.get("content", [])
            text_parts = [
                str(block.get("text", ""))
                for block in content_blocks
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            raw_text = "\n".join(part for part in text_parts if part).strip()
            if not raw_text:
                raise AIProviderError("AI provider returned empty content.")
            usage = body.get("usage", {}) if isinstance(body.get("usage"), dict) else {}
            return AIProviderResponse(
                raw_text=raw_text,
                provider=self.provider_name,
                model_name=str(body.get("model") or self._model),
                usage=usage,
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise AIProviderError("AI provider returned malformed JSON envelope.") from exc
