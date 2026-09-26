"""Validated optional language composition with a deterministic fallback."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

from vera.composer import ComposedMessage
from vera.llm.base import LLMProvider, LLMProviderError, LLMRateLimitError, LLMTimeoutError
from vera.llm.prompts import SYSTEM_PROMPT, approved_payload
from vera.planner import FactPlan
from vera.resolver import ResolvedContexts
from vera.validator import OutputValidator


LOGGER = logging.getLogger("vera.llm")


@dataclass(frozen=True)
class LanguageComposition:
    message: ComposedMessage
    composition_source: str
    fallback_reason: str | None = None
    latency_ms: float = 0.0


class LanguageComposer:
    def __init__(self, provider: LLMProvider, *, provider_status: str = "enabled"):
        self.provider = provider
        self.provider_status = provider_status

    def compose(
        self,
        *,
        plan: FactPlan,
        resolved: ResolvedContexts,
        deterministic: ComposedMessage,
        validator: OutputValidator,
    ) -> LanguageComposition:
        if self.provider_status in {"disabled", "no_key", "unsupported_provider"}:
            return LanguageComposition(
                deterministic,
                "deterministic",
                self.provider_status,
            )
        started = time.perf_counter()
        try:
            result = self.provider.compose(
                system_prompt=SYSTEM_PROMPT,
                user_payload=approved_payload(plan),
            )
            candidate = self._parse(result.content, plan, deterministic)
            validation = validator.validate(resolved, plan, candidate)
            extra_errors = self._extra_validation(candidate.body, plan)
            errors = tuple(dict.fromkeys((*validation.errors, *extra_errors)))
            if errors:
                return self._fallback(
                    deterministic,
                    "validation_failure",
                    started,
                    errors,
                )
            return LanguageComposition(
                candidate,
                "llm",
                None,
                (time.perf_counter() - started) * 1000,
            )
        except LLMTimeoutError:
            return self._fallback(deterministic, "timeout", started)
        except LLMRateLimitError:
            return self._fallback(deterministic, "rate_limit", started)
        except LLMProviderError:
            return self._fallback(deterministic, "provider_error", started)
        except (json.JSONDecodeError, TypeError, ValueError, KeyError):
            return self._fallback(deterministic, "invalid_json", started)

    @staticmethod
    def _parse(content: str, plan: FactPlan, deterministic: ComposedMessage) -> ComposedMessage:
        decoded: Any = json.loads(content)
        if not isinstance(decoded, dict):
            raise ValueError("structured output must be an object")
        body = decoded.get("body")
        cta = decoded.get("cta")
        rationale = decoded.get("rationale")
        if not all(isinstance(value, str) for value in (body, cta, rationale)):
            raise ValueError("body, cta, and rationale must be strings")
        if not body.strip() or cta != plan.cta:
            raise ValueError("missing body or wrong CTA")
        return ComposedMessage(
            body=body.strip(),
            cta=cta,
            template_name=deterministic.template_name,
            template_params=deterministic.template_params,
            rationale=f"{plan.rationale}; phrased by optional language layer",
        )

    @staticmethod
    def _extra_validation(body: str, plan: FactPlan) -> tuple[str, ...]:
        lower = body.casefold()
        errors: list[str] = []
        if re.search(r"https?://|www\.", lower):
            errors.append("unsupported_link")
        for phrase in (
            "booking confirmed", "booked", "payment made", "payment completed",
            "delivery completed", "reserved for you", "campaign launched",
            "account changed", "inventory reserved",
        ):
            if phrase in lower:
                errors.append("unsupported_execution_claim:" + phrase)
        if plan.source_citation and body.count(plan.source_citation) != 1:
            errors.append("source_citation_not_exactly_once")
        return tuple(errors)

    @staticmethod
    def _fallback(
        deterministic: ComposedMessage,
        reason: str,
        started: float,
        errors: tuple[str, ...] = (),
    ) -> LanguageComposition:
        suffix = f" errors={','.join(errors)}" if errors else ""
        LOGGER.info("composition_source=deterministic fallback_reason=%s%s", reason, suffix)
        return LanguageComposition(
            deterministic,
            "deterministic",
            reason,
            (time.perf_counter() - started) * 1000,
        )
