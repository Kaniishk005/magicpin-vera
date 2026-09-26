"""One lightweight OpenAI-compatible provider with deterministic configuration."""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from vera.config import Settings
from vera.llm.base import (
    LLMProvider,
    LLMConfigurationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    ProviderResult,
)


@dataclass(frozen=True)
class DisabledProvider:
    reason: str = "disabled"

    def compose(self, *, system_prompt: str, user_payload: dict[str, Any]) -> ProviderResult:
        raise LLMProviderError(self.reason)


class HttpLLMProvider:
    STRICT_JSON_MODELS = {
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
    }

    def __init__(self, *, api_key: str, model: str, base_url: str, timeout_seconds: float):
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._cooldown_until = 0.0
        self._cooldown_lock = threading.Lock()

    def _set_cooldown(self, seconds: float) -> None:
        with self._cooldown_lock:
            self._cooldown_until = max(self._cooldown_until, time.monotonic() + seconds)

    def _ensure_available(self) -> None:
        with self._cooldown_lock:
            if time.monotonic() < self._cooldown_until:
                raise LLMProviderError("provider cooldown active")

    def compose(self, *, system_prompt: str, user_payload: dict[str, Any]) -> ProviderResult:
        self._ensure_available()
        response_format: dict[str, Any]
        if self._model in self.STRICT_JSON_MODELS:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "vera_message",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "body": {"type": "string"},
                            "cta": {"type": "string"},
                            "rationale": {"type": "string"},
                        },
                        "required": ["body", "cta", "rationale"],
                        "additionalProperties": False,
                    },
                },
            }
        else:
            response_format = {"type": "json_object"}
        payload = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            "response_format": response_format,
        }
        request = urllib.request.Request(
            self._base_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_seconds) as response:
                raw = response.read().decode("utf-8")
        except (socket.timeout, TimeoutError) as exc:
            self._set_cooldown(5.0)
            raise LLMTimeoutError("provider timeout") from exc
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                self._set_cooldown(300.0)
                raise LLMConfigurationError(f"provider authentication error {exc.code}") from exc
            if exc.code == 408:
                self._set_cooldown(5.0)
                raise LLMTimeoutError("provider request timeout") from exc
            if exc.code == 429:
                retry_after = None
                try:
                    retry_after = float(exc.headers.get("Retry-After", ""))
                except (TypeError, ValueError):
                    pass
                cooldown = min(60.0, max(5.0, retry_after or 15.0))
                self._set_cooldown(cooldown)
                raise LLMRateLimitError(
                    "provider rate limit", retry_after=retry_after
                ) from exc
            if 500 <= exc.code <= 599:
                self._set_cooldown(10.0)
            raise LLMProviderError(f"provider HTTP error {exc.code}") from exc
        except urllib.error.URLError as exc:
            self._set_cooldown(10.0)
            raise LLMProviderError("provider connection error") from exc

        try:
            decoded = json.loads(raw)
            content = decoded["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise LLMProviderError("provider response shape invalid") from exc
        if not isinstance(content, str):
            raise LLMProviderError("provider content is not text")
        return ProviderResult(content=content, raw=decoded)


def build_provider(settings: Settings) -> tuple[LLMProvider, str]:
    if not settings.llm_enabled:
        return DisabledProvider("disabled"), "disabled"
    if settings.llm_provider != "groq":
        return DisabledProvider("unsupported_provider"), "unsupported_provider"
    if not settings.llm_api_key:
        return DisabledProvider("no_key"), "no_key"
    return (
        HttpLLMProvider(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            base_url=settings.llm_base_url,
            timeout_seconds=settings.llm_timeout_seconds,
        ),
        "enabled",
    )
