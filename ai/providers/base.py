"""Provider abstraction so AI vendors can change without rewriting domain logic."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class AIProviderError(RuntimeError):
    """Raised when an AI provider fails, times out, or is unconfigured."""


@dataclass(frozen=True)
class AIProviderResponse:
    """Raw structured response returned by an AI provider."""

    raw_text: str
    provider: str
    model_name: str
    usage: dict[str, Any] = field(default_factory=dict)


class AIProvider(ABC):
    """Abstract gateway for structured LLM or deterministic fixture generation."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the provider implementation."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Model identifier used for generation."""

    @abstractmethod
    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 2000,
    ) -> AIProviderResponse:
        """Generate structured JSON text from prompts."""
