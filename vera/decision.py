"""Deterministic proactive decision engine."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime

from vera.composer import compose_from_plan
from vera.eligibility import EligibilityEvaluator
from vera.llm.layer import LanguageComposer
from vera.planner import FactPlanner
from vera.policy import TRIGGER_POLICIES, TriggerPolicy, priority_score
from vera.resolver import ContextResolver, ResolvedContexts
from vera.schemas import Action
from vera.state import SQLiteState
from vera.validator import OutputValidator, body_hash


LOGGER = logging.getLogger("vera.decision")
@dataclass(frozen=True)
class Candidate:
    score: int
    expiry: float
    trigger_id: str
    policy: TriggerPolicy
    resolved: ResolvedContexts


def _expiry_sort_value(value: object) -> float:
    if not isinstance(value, str):
        return float("inf")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return float("inf")


class DecisionEngine:
    def __init__(
        self,
        state: SQLiteState,
        language_composer: LanguageComposer | None = None,
        max_llm_calls_per_tick: int = 2,
    ):
        self.state = state
        self.resolver = ContextResolver(state)
        self.eligibility = EligibilityEvaluator(state)
        self.planner = FactPlanner()
        self.validator = OutputValidator(state)
        self.language_composer = language_composer
        self.max_llm_calls_per_tick = max(0, min(2, max_llm_calls_per_tick))

    def decide(self, trigger_ids: list[str], now: datetime, cap: int = 20) -> list[Action]:
        candidates: list[Candidate] = []
        for trigger_id in sorted(set(trigger_ids)):
            resolved = self.resolver.resolve(trigger_id)
            trigger = resolved.trigger or {}
            policy = TRIGGER_POLICIES.get(str(trigger.get("kind")))
            if policy is None:
                LOGGER.info("silent trigger=%s reason=no_policy", trigger_id)
                continue
            eligibility = self.eligibility.evaluate(resolved, policy, now)
            if not eligibility.eligible:
                LOGGER.info("silent trigger=%s reasons=%s", trigger_id, eligibility.reason)
                continue
            candidates.append(Candidate(
                score=priority_score(policy, trigger, now),
                expiry=_expiry_sort_value(trigger.get("expires_at")),
                trigger_id=trigger_id,
                policy=policy,
                resolved=resolved,
            ))

        candidates.sort(key=lambda item: (-item.score, item.expiry, item.trigger_id))
        selected_recipients: set[str] = set()
        actions: list[Action] = []
        llm_attempts = 0
        llm_unavailable = False
        for candidate in candidates:
            if len(actions) >= min(cap, 20):
                break
            resolved = candidate.resolved
            recipient = resolved.recipient_id
            if not isinstance(recipient, str) or recipient in selected_recipients:
                continue
            plan = self.planner.build(resolved, candidate.policy, candidate.score)
            deterministic_message = compose_from_plan(plan)
            validation = self.validator.validate(resolved, plan, deterministic_message)
            if not validation.valid:
                LOGGER.info("silent trigger=%s validation=%s", candidate.trigger_id, validation.errors)
                continue
            message = deterministic_message
            if self.language_composer is not None:
                enabled = self.language_composer.provider_status == "enabled"
                if enabled and llm_unavailable:
                    LOGGER.info(
                        "composition_source=deterministic fallback_reason=provider_cooldown trigger=%s",
                        candidate.trigger_id,
                    )
                elif enabled and llm_attempts >= self.max_llm_calls_per_tick:
                    LOGGER.info(
                        "composition_source=deterministic fallback_reason=tick_budget trigger=%s",
                        candidate.trigger_id,
                    )
                else:
                    if enabled:
                        llm_attempts += 1
                    composition = self.language_composer.compose(
                        plan=plan,
                        resolved=resolved,
                        deterministic=deterministic_message,
                        validator=self.validator,
                    )
                    message = composition.message
                    if composition.fallback_reason in {
                        "rate_limit", "timeout", "provider_error"
                    }:
                        llm_unavailable = True
                    LOGGER.info(
                        "composition_source=%s fallback_reason=%s trigger=%s latency_ms=%.2f",
                        composition.composition_source,
                        composition.fallback_reason or "none",
                        candidate.trigger_id,
                        composition.latency_ms,
                    )
            validation = self.validator.validate(resolved, plan, message)
            if not validation.valid:
                LOGGER.info("silent trigger=%s validation=%s", candidate.trigger_id, validation.errors)
                continue

            trigger = resolved.trigger or {}
            merchant_id = str(trigger.get("merchant_id"))
            customer_id = trigger.get("customer_id") if trigger.get("scope") == "customer" else None
            seed = f"{candidate.trigger_id}|{recipient}|{now.isoformat()}"
            conversation_id = "conv_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]
            persisted = self.state.persist_validated_action(
                conversation_id=conversation_id,
                merchant_id=merchant_id,
                customer_id=customer_id,
                trigger_id=candidate.trigger_id,
                purpose=candidate.policy.objective,
                fact_plan=plan.to_dict(),
                body=message.body,
                outbound_role=plan.send_as,
                body_hash=body_hash(message.body),
                suppression_key=str(trigger.get("suppression_key")),
                recipient_id=recipient,
                created_at=now.isoformat(),
                expires_at=trigger.get("expires_at"),
            )
            if not persisted:
                LOGGER.info("silent trigger=%s reason=concurrent_suppression", candidate.trigger_id)
                continue
            selected_recipients.add(recipient)
            actions.append(Action(
                conversation_id=conversation_id,
                merchant_id=merchant_id,
                customer_id=customer_id,
                send_as=plan.send_as,
                trigger_id=candidate.trigger_id,
                template_name=message.template_name,
                template_params=list(message.template_params),
                body=message.body,
                cta=message.cta,
                suppression_key=str(trigger.get("suppression_key")),
                rationale=message.rationale,
            ))
        return actions
