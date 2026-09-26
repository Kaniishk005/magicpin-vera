"""Fail-closed deterministic eligibility checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from vera.policy import TriggerPolicy, has_value
from vera.resolver import ResolvedContexts
from vera.state import SQLiteState


@dataclass(frozen=True)
class EligibilityResult:
    eligible: bool
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def reason(self) -> str:
        return "; ".join(self.reasons)


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class EligibilityEvaluator:
    def __init__(self, state: SQLiteState):
        self.state = state

    def evaluate(self, resolved: ResolvedContexts, policy: TriggerPolicy, now: datetime) -> EligibilityResult:
        reasons: list[str] = [issue.code for issue in resolved.issues]
        trigger = resolved.trigger or {}
        payload = trigger.get("payload") or {}
        recipient_id = resolved.recipient_id

        expiry = _parse_time(trigger.get("expires_at"))
        if expiry is None:
            reasons.append("invalid_expiry")
        elif expiry <= now:
            reasons.append("expired_trigger")
        if not isinstance(trigger.get("suppression_key"), str) or not trigger.get("suppression_key"):
            reasons.append("missing_suppression_key")
        if not isinstance(recipient_id, str) or not recipient_id:
            reasons.append("missing_recipient")

        if payload.get("placeholder") is True and not policy.placeholder_allowed:
            reasons.append("unsupported_placeholder")
        for group in policy.required_fact_groups:
            if not any(has_value(payload, path) for path in group):
                reasons.append("missing_required_fact:" + "|".join(group))
        if policy.digest_reference_keys and resolved.digest_item is None:
            reasons.append("missing_grounded_digest")

        if policy.scope == "customer":
            customer = resolved.customer or {}
            consent = customer.get("consent") or {}
            scopes = consent.get("scope") or consent.get("scopes") or []
            if not consent.get("opted_in_at") or not any(scope in scopes for scope in policy.consent_scopes):
                reasons.append("missing_explicit_consent")

        kind = policy.kind
        merchant = resolved.merchant or {}
        customer = resolved.customer or {}
        if kind == "customer_lapsed_hard" and customer.get("state") != "lapsed_hard":
            reasons.append("customer_state_conflict")
        if kind == "customer_lapsed_soft" and customer.get("state") != "lapsed_soft":
            reasons.append("customer_state_conflict")
        if kind in {"perf_dip", "seasonal_perf_dip"}:
            delta = payload.get("delta_pct")
            if not isinstance(delta, (int, float)) or delta >= 0:
                reasons.append("performance_direction_conflict")
            metric = payload.get("metric")
            current = ((merchant.get("performance") or {}).get("delta_7d") or {}).get(f"{metric}_pct")
            if isinstance(current, (int, float)) and current >= 0:
                reasons.append("current_performance_conflict")
        if kind == "perf_spike":
            delta = payload.get("delta_pct")
            if not isinstance(delta, (int, float)) or delta <= 0:
                reasons.append("performance_direction_conflict")
            metric = payload.get("metric")
            current = ((merchant.get("performance") or {}).get("delta_7d") or {}).get(f"{metric}_pct")
            if isinstance(current, (int, float)) and current <= 0:
                reasons.append("current_performance_conflict")
        if kind == "winback_eligible" and isinstance(payload.get("perf_dip_pct"), (int, float)) and payload["perf_dip_pct"] >= 0:
            reasons.append("performance_direction_conflict")
        if kind == "gbp_unverified":
            if payload.get("verified") is not False or (merchant.get("identity") or {}).get("verified") is True:
                reasons.append("verification_state_conflict")
        if kind == "festival_upcoming":
            relevance = payload.get("category_relevance") or []
            if merchant.get("category_slug") not in relevance:
                reasons.append("category_not_relevant")
            days = payload.get("days_until")
            if isinstance(days, (int, float)) and days > 90 and (trigger.get("urgency") or 0) <= 2:
                reasons.append("too_early_to_message")
            festival_at = _parse_time(payload.get("date"))
            if festival_at is not None and festival_at.date() < now.date():
                reasons.append("festival_already_passed")
        if kind == "renewal_due":
            trigger_days = payload.get("days_remaining")
            current_days = (merchant.get("subscription") or {}).get("days_remaining")
            if (
                isinstance(trigger_days, (int, float))
                and isinstance(current_days, (int, float))
                and current_days > trigger_days + 7
            ):
                reasons.append("renewal_state_conflict")

        offer_reference = payload.get("offer_id") or payload.get("merchant_offer_id")
        if offer_reference:
            offer = next((item for item in merchant.get("offers") or [] if isinstance(item, dict) and item.get("id") == offer_reference), None)
            if offer is None or offer.get("status") != "active":
                reasons.append("offer_status_conflict")

        if isinstance(recipient_id, str):
            if self.state.is_opted_out(recipient_id):
                reasons.append("recipient_opted_out")
            suppression_key = trigger.get("suppression_key")
            if isinstance(suppression_key, str) and self.state.is_suppressed(suppression_key, recipient_id, now):
                reasons.append("active_suppression")
            if self.state.has_active_conversation(recipient_id):
                reasons.append("active_conversation")
            if self.state.is_deferred(recipient_id, now):
                reasons.append("recipient_deferred")
            if self.state.has_recent_purpose(recipient_id, policy.objective, now):
                reasons.append("purpose_cooldown")

        return EligibilityResult(not reasons, tuple(dict.fromkeys(reasons)))
