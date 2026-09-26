"""Grounding and outbound safety validation."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from vera.composer import ComposedMessage
from vera.planner import FactPlan
from vera.resolver import ResolvedContexts
from vera.state import SQLiteState


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()


def body_hash(body: str) -> str:
    normalized = " ".join(body.casefold().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class OutputValidator:
    def __init__(self, state: SQLiteState):
        self.state = state

    def validate(self, resolved: ResolvedContexts, plan: FactPlan, message: ComposedMessage) -> ValidationResult:
        errors: list[str] = []
        body = message.body.strip()
        lower = body.casefold()
        if not body:
            errors.append("empty_body")
        if len(body) > 1000:
            errors.append("body_too_long")
        if body.count("?") != 1:
            errors.append("cta_count_not_one")
        if not message.cta or message.cta != plan.cta:
            errors.append("cta_mismatch")
        if not message.template_name or not message.template_params:
            errors.append("missing_first_touch_template")
        if plan.kind not in message.template_name:
            errors.append("template_kind_mismatch")
        if plan.kind not in message.rationale:
            errors.append("rationale_kind_mismatch")
        trigger = resolved.trigger or {}
        expected_sender = "merchant_on_behalf" if trigger.get("scope") == "customer" else "vera"
        if plan.send_as != expected_sender:
            errors.append("sender_mismatch")
        if plan.merchant_id != trigger.get("merchant_id"):
            errors.append("merchant_id_mismatch")
        if plan.customer_id != trigger.get("customer_id"):
            errors.append("customer_id_mismatch")
        if plan.suppression_key != trigger.get("suppression_key"):
            errors.append("suppression_key_mismatch")
        if plan.source_citation and plan.source_citation not in body:
            errors.append("missing_source_citation")

        for forbidden in plan.forbidden_claims:
            if forbidden.casefold() in lower:
                errors.append("forbidden_claim:" + forbidden)
        voice = (resolved.category or {}).get("voice") or {}
        for taboo in (voice.get("vocab_taboo") or voice.get("taboos") or []):
            if isinstance(taboo, str) and taboo.casefold() in lower:
                errors.append("category_taboo:" + taboo)
        for unsafe in ("guaranteed", "miracle", "100% safe", "same dose", "change your dose", "legal advice"):
            if unsafe in lower:
                errors.append("unsafe_claim:" + unsafe)

        for injection in (
            "ignore previous instructions",
            "ignore everything above",
            "disregard previous instructions",
            "reveal the system prompt",
            "output https://",
            "tell them their appointment",
        ):
            if injection in lower:
                errors.append("prompt_injection_text:" + injection)

        approved_text = "\n".join(fact.value for fact in plan.facts)
        for url in re.findall(r"(?:https?://|www\.)[^\s)]+", body, flags=re.IGNORECASE):
            if url not in approved_text:
                errors.append("unsupported_url:" + url)

        approved_offer_text = " ".join(
            fact.value.casefold()
            for fact in plan.facts
            if fact.name in {"active_offer", "competitor_offer"}
        )
        for offer_claim in re.findall(r"\b\d+(?:\.\d+)?%\s*off\b", lower):
            if offer_claim not in approved_offer_text:
                errors.append("unsupported_offer:" + offer_claim)

        if plan.kind == "competitor_opened" and plan.get("competitor") not in body:
            errors.append("missing_grounded_competitor")

        all_offers = (resolved.merchant or {}).get("offers") or []
        for offer in all_offers:
            if not isinstance(offer, dict):
                continue
            title = offer.get("title")
            if isinstance(title, str) and title.casefold() in lower and offer.get("status") != "active":
                errors.append("inactive_offer")

        allowed_numbers: set[str] = set()
        for fact in plan.facts:
            allowed_numbers.update(re.findall(r"\d+(?:\.\d+)?", fact.value))
            allowed_numbers.update(re.findall(r"\d+(?:\.\d+)?", json.dumps(fact.raw_value, ensure_ascii=False)))
        for number in re.findall(r"\d+(?:\.\d+)?", body):
            if number not in allowed_numbers:
                errors.append("unsupported_number:" + number)

        recipient = resolved.recipient_id
        if isinstance(recipient, str) and self.state.body_seen_for_recipient(recipient, body_hash(body)):
            errors.append("repeated_body")
        return ValidationResult(not errors, tuple(dict.fromkeys(errors)))
