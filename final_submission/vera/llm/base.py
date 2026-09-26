"""Small provider protocol and failure types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class LLMProviderError(RuntimeError):
    """A provider failed without producing a usable completion."""


class LLMTimeoutError(LLMProviderError):
    """The provider exceeded the bounded composition timeout."""


class LLMRateLimitError(LLMProviderError):
    """The provider rejected the request because of rate limiting."""

    def __init__(self, message: str, *, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class LLMConfigurationError(LLMProviderError):
    """The provider rejected authentication or request configuration."""


@dataclass(frozen=True)
class ProviderResult:
    content: str
    raw: Any = None


class LLMProvider(Protocol):
    def compose(self, *, system_prompt: str, user_payload: dict[str, Any]) -> ProviderResult:
        """Return one structured completion or raise a typed provider error."""
