"""Validation boundary for deterministic conversation replies."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from vera.schemas import ReplyResponse
from vera.state import SQLiteState, StoredConversation
from vera.validator import body_hash


@dataclass(frozen=True)
class ReplyValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()


class ReplyValidator:
    def __init__(self, state: SQLiteState):
        self.state = state

    def validate(
        self,
        conversation: StoredConversation,
        response: ReplyResponse,
        intent: str,
    ) -> ReplyValidationResult:
        if response.action != "send":
            return ReplyValidationResult(True)

        errors: list[str] = []
        body = (response.body or "").strip()
        lower = body.casefold()
        plan = conversation.fact_plan or {}
        if not body:
            errors.append("empty_body")
        if len(body) > 1000:
            errors.append("body_too_long")
        if intent.casefold() not in response.rationale.casefold():
            errors.append("rationale_intent_mismatch")
        if self.state.body_seen_in_conversation(
            conversation.conversation_id, body_hash(body)
        ):
            errors.append("repeated_body")

        allowed_numbers: set[str] = set()
        for fact in plan.get("facts") or []:
            if not isinstance(fact, dict):
                continue
            allowed_numbers.update(
                re.findall(r"\d+(?:\.\d+)?", str(fact.get("value", "")))
            )
            allowed_numbers.update(
                re.findall(
                    r"\d+(?:\.\d+)?",
                    json.dumps(fact.get("raw_value"), ensure_ascii=False),
                )
            )
        for number in re.findall(r"\d+(?:\.\d+)?", body):
            if number not in allowed_numbers:
                errors.append("unsupported_number:" + number)

        voice = plan.get("category_voice") or {}
        for taboo in voice.get("vocab_taboo") or voice.get("taboos") or []:
            if isinstance(taboo, str) and taboo.casefold() in lower:
                errors.append("category_taboo:" + taboo)
        for unsafe in (
            "guaranteed",
            "miracle",
            "100% safe",
            "same dose",
            "change your dose",
            "legal advice",
        ):
            if unsafe in lower:
                errors.append("unsafe_claim:" + unsafe)
        for unsupported_execution in (
            "has been booked",
            "payment completed",
            "is now live",
            "delivery is confirmed",
            "has been reserved",
            "registration is complete",
        ):
            if unsupported_execution in lower:
                errors.append("unsupported_execution_claim")
        if "http://" in lower or "https://" in lower:
            errors.append("unsupported_link")

        return ReplyValidationResult(not errors, tuple(dict.fromkeys(errors)))
