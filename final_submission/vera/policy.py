"""Deterministic trigger policies and stable priority rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal


@dataclass(frozen=True)
class TriggerPolicy:
    kind: str
    objective: str
    scope: Literal["merchant", "customer"]
    cta: str = "binary_yes_no"
    required_fact_groups: tuple[tuple[str, ...], ...] = field(default_factory=tuple)
    consent_scopes: tuple[str, ...] = field(default_factory=tuple)
    digest_reference_keys: tuple[str, ...] = field(default_factory=tuple)
    placeholder_allowed: bool = False
    base_priority: int = 100
    forbidden_claims: tuple[str, ...] = field(default_factory=tuple)


def _policy(kind: str, objective: str, scope: Literal["merchant", "customer"] = "merchant", *, required: tuple[tuple[str, ...], ...] = (), consent: tuple[str, ...] = (), digest: tuple[str, ...] = (), placeholder_allowed: bool = False, priority: int = 100, cta: str = "binary_yes_no", forbidden: tuple[str, ...] = ()) -> TriggerPolicy:
    return TriggerPolicy(kind, objective, scope, cta, required, consent, digest, placeholder_allowed, priority, forbidden)


TRIGGER_POLICIES: dict[str, TriggerPolicy] = {
    "active_planning_intent": _policy("active_planning_intent", "continue the merchant's explicit planning request", required=(("intent_topic",), ("merchant_last_message",)), priority=450, cta="binary_yes_no", forbidden=("invented price", "invented package terms")),
    "appointment_tomorrow": _policy("appointment_tomorrow", "confirm a known appointment", "customer", required=(("appointment_time", "appointment_at", "slot.iso"),), consent=("appointment_reminders",), priority=370),
    "category_seasonal": _policy("category_seasonal", "turn a concrete seasonal signal into an operational action", required=(("season",), ("trends",)), priority=210),
    "cde_opportunity": _policy("cde_opportunity", "share a sourced professional education opportunity", required=(("credits",), ("fee",)), digest=("digest_item_id",), priority=230),
    "chronic_refill_due": _policy("chronic_refill_due", "ask whether a known refill should be prepared", "customer", required=(("molecule_list",), ("stock_runs_out_iso",)), consent=("refill_reminders",), priority=390, forbidden=("dose", "prescription change", "medical advice")),
    "competitor_opened": _policy("competitor_opened", "help the merchant respond to a verified local competitor", required=(("competitor_name",), ("distance_km", "their_offer", "opened_date")), priority=260, forbidden=("unverified competitor claim",)),
    "curious_ask_due": _policy("curious_ask_due", "ask one useful, low-friction business question", placeholder_allowed=True, priority=100, cta="open_ended"),
    "customer_lapsed_hard": _policy("customer_lapsed_hard", "offer a consented return path to a genuinely lapsed customer", "customer", required=(("days_since_last_visit",),), consent=("winback_offers",), priority=350),
    "customer_lapsed_soft": _policy("customer_lapsed_soft", "send a restrained consented re-engagement message", "customer", consent=("promotional_offers", "winback_offers"), placeholder_allowed=True, priority=325),
    "dormant_with_vera": _policy("dormant_with_vera", "restart a useful merchant conversation from known history", required=(("days_since_last_merchant_message",), ("last_topic",)), priority=120),
    "festival_upcoming": _policy("festival_upcoming", "plan an appropriately timed festival action", required=(("festival",), ("date",), ("days_until",), ("category_relevance",)), priority=100),
    "gbp_unverified": _policy("gbp_unverified", "help the merchant complete profile verification", required=(("verified",), ("verification_path",)), priority=275),
    "ipl_match_today": _policy("ipl_match_today", "make a grounded same-day match recommendation", required=(("match",), ("match_time_iso",), ("city",)), priority=260),
    "milestone_reached": _policy("milestone_reached", "help the merchant act on a real near-term milestone", required=(("metric",), ("value_now",), ("milestone_value",)), priority=130),
    "perf_dip": _policy("perf_dip", "surface a material performance decline and offer diagnosis", required=(("metric",), ("delta_pct",), ("window",), ("vs_baseline",)), priority=410),
    "perf_spike": _policy("perf_spike", "identify a grounded performance gain worth repeating", required=(("metric",), ("delta_pct",), ("window",)), priority=220),
    "recall_due": _policy("recall_due", "offer specific available slots for a consented service recall", "customer", required=(("service_due",), ("due_date",), ("available_slots",)), consent=("recall_reminders",), priority=380, cta="multi_choice_slot", forbidden=("diagnosis", "new treatment recommendation")),
    "regulation_change": _policy("regulation_change", "alert the merchant to a sourced compliance deadline", required=(("deadline_iso",),), digest=("top_item_id",), priority=490),
    "renewal_due": _policy("renewal_due", "give a factual subscription renewal reminder", required=(("days_remaining",), ("plan",), ("renewal_amount",)), priority=420),
    "research_digest": _policy("research_digest", "share one sourced, category-relevant research item", digest=("top_item_id",), priority=230),
    "review_theme_emerged": _policy("review_theme_emerged", "surface a repeated review theme and offer a response", required=(("theme",), ("occurrences_30d",), ("trend",)), priority=270),
    "seasonal_perf_dip": _policy("seasonal_perf_dip", "explain a grounded seasonal dip without alarmism", required=(("metric",), ("delta_pct",), ("window",), ("is_expected_seasonal",)), priority=180),
    "supply_alert": _policy("supply_alert", "share a sourced batch-level supply or recall alert", required=(("molecule",), ("affected_batches",), ("manufacturer",)), digest=("alert_id",), priority=510, forbidden=("medical advice", "unlisted batch")),
    "trial_followup": _policy("trial_followup", "offer a specific next session after a known trial", "customer", required=(("trial_date",), ("next_session_options",)), consent=("kids_program_updates", "program_updates"), priority=350, cta="multi_choice_slot"),
    "wedding_package_followup": _policy("wedding_package_followup", "continue a consented bridal planning sequence", "customer", required=(("wedding_date",), ("trial_completed",), ("next_step_window_open",)), consent=("bridal_package_followup",), priority=340),
    "winback_eligible": _policy("winback_eligible", "offer the merchant a grounded subscription win-back review", required=(("days_since_expiry",), ("perf_dip_pct",),), priority=290),
}


def value_at(payload: dict[str, Any], path: str) -> Any:
    value: Any = payload
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def has_value(payload: dict[str, Any], path: str) -> bool:
    value = value_at(payload, path)
    return value is not None and value != "" and value != [] and value != {}


def priority_score(policy: TriggerPolicy, trigger: dict[str, Any], now: datetime) -> int:
    """Rank eligible candidates; sort ties by expiry and trigger id in the engine."""
    payload = trigger.get("payload") or {}
    urgency = trigger.get("urgency")
    score = policy.base_priority + (urgency if isinstance(urgency, int) else 0) * 20
    score += sum(3 for group in policy.required_fact_groups if any(has_value(payload, p) for p in group))
    if policy.kind == "active_planning_intent":
        score += 50
    if policy.scope == "customer":
        score += 15
    expires = trigger.get("expires_at")
    if isinstance(expires, str):
        try:
            expiry = datetime.fromisoformat(expires.replace("Z", "+00:00"))
            seconds = (expiry - now).total_seconds()
            score += 20 if seconds <= 86400 else (10 if seconds <= 7 * 86400 else 0)
        except ValueError:
            pass
    return score
