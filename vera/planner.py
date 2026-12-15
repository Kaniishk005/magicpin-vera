"""Build the exact grounded fact plan allowed for a proactive message."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Callable

from vera.policy import TriggerPolicy
from vera.resolver import ResolvedContexts


@dataclass(frozen=True)
class Fact:
    name: str
    value: str
    source_path: str
    raw_value: Any
    fact_type: str
    required: bool


@dataclass(frozen=True)
class FactPlan:
    trigger_id: str
    kind: str
    merchant_id: str
    customer_id: str | None
    recipient_type: str
    objective: str
    send_as: str
    cta: str
    suppression_key: str
    priority: int
    expires_at: str
    template_name: str
    facts: tuple[Fact, ...]
    claims: tuple[str, ...]
    rationale_inputs: tuple[str, ...]
    forbidden_claims: tuple[str, ...]
    category_voice: dict[str, Any]
    source_citation: str | None
    rationale: str

    def get(self, name: str, default: str = "") -> str:
        return next((fact.value for fact in self.facts if fact.name == name), default)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def humanize(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(humanize(item) for item in value)
    return str(value).replace("_", " ")


def calendar_date(value: Any) -> str:
    """Render an ISO date as concise reader-facing text without changing it."""
    text = str(value)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return humanize(value)
    return f"{parsed.day} {parsed.strftime('%b %Y')}"


def calendar_datetime(value: Any) -> str:
    """Render an ISO timestamp while preserving its supplied local clock time."""
    text = str(value)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return humanize(value)
    clock = parsed.strftime("%I:%M %p").lstrip("0")
    return f"{clock} on {parsed.day} {parsed.strftime('%b %Y')}"


def percent(value: Any) -> str:
    return f"{float(value) * 100:g}%"


def labels(value: Any) -> str:
    if not isinstance(value, list):
        return humanize(value)
    return " or ".join(str(item.get("label") or item.get("iso")) for item in value if isinstance(item, dict))


def trends(value: Any) -> str:
    if not isinstance(value, list):
        return humanize(value)
    rendered = []
    for item in value:
        text = humanize(item)
        if any(ch.isdigit() for ch in str(item)):
            text += "%"
        rendered.append(text)
    return ", ".join(rendered)


PAYLOAD_FACTS: dict[str, tuple[tuple[str, str, Callable[[Any], str]], ...]] = {
    "active_planning_intent": (("intent", "intent_topic", humanize), ("last_message", "merchant_last_message", humanize)),
    "appointment_tomorrow": (("appointment_time", "appointment_time", humanize),),
    "category_seasonal": (("season", "season", humanize), ("trends", "trends", trends)),
    "cde_opportunity": (("credits", "credits", humanize), ("fee", "fee", humanize)),
    "chronic_refill_due": (("molecules", "molecule_list", humanize), ("runout", "stock_runs_out_iso", calendar_date), ("delivery_address_saved", "delivery_address_saved", humanize)),
    "competitor_opened": (("competitor", "competitor_name", humanize), ("distance", "distance_km", lambda v: f"{v} km"), ("competitor_offer", "their_offer", humanize), ("opened_date", "opened_date", humanize)),
    "curious_ask_due": (("ask_template", "ask_template", humanize),),
    "customer_lapsed_hard": (("days", "days_since_last_visit", humanize), ("previous_focus", "previous_focus", humanize), ("membership_months", "previous_membership_months", humanize)),
    "dormant_with_vera": (("days", "days_since_last_merchant_message", humanize), ("last_topic", "last_topic", humanize)),
    "festival_upcoming": (("festival", "festival", humanize), ("festival_date", "date", humanize), ("days", "days_until", humanize)),
    "gbp_unverified": (("verification_path", "verification_path", humanize), ("uplift", "estimated_uplift_pct", percent)),
    "ipl_match_today": (("match", "match", humanize), ("venue", "venue", humanize), ("city", "city", humanize), ("match_time", "match_time_iso", calendar_datetime), ("is_weeknight", "is_weeknight", humanize)),
    "milestone_reached": (("metric", "metric", humanize), ("value_now", "value_now", humanize), ("milestone", "milestone_value", humanize)),
    "perf_dip": (("metric", "metric", humanize), ("delta", "delta_pct", percent), ("window", "window", humanize), ("baseline", "vs_baseline", humanize)),
    "perf_spike": (("metric", "metric", humanize), ("delta", "delta_pct", percent), ("window", "window", humanize), ("baseline", "vs_baseline", humanize), ("driver", "likely_driver", humanize)),
    "recall_due": (("service", "service_due", humanize), ("due_date", "due_date", calendar_date), ("slots", "available_slots", labels)),
    "regulation_change": (("deadline", "deadline_iso", calendar_date),),
    "renewal_due": (("days", "days_remaining", humanize), ("plan", "plan", humanize), ("amount", "renewal_amount", lambda v: f"₹{v}")),
    "review_theme_emerged": (("theme", "theme", humanize), ("occurrences", "occurrences_30d", humanize), ("trend", "trend", humanize), ("quote", "common_quote", humanize)),
    "seasonal_perf_dip": (("metric", "metric", humanize), ("delta", "delta_pct", percent), ("window", "window", humanize), ("season_note", "season_note", humanize)),
    "supply_alert": (("molecule", "molecule", humanize), ("batches", "affected_batches", humanize), ("manufacturer", "manufacturer", humanize)),
    "trial_followup": (("trial_date", "trial_date", humanize), ("slots", "next_session_options", labels)),
    "wedding_package_followup": (("wedding_date", "wedding_date", humanize), ("trial_date", "trial_completed", humanize), ("next_step", "next_step_window_open", humanize)),
    "winback_eligible": (("days", "days_since_expiry", humanize), ("delta", "perf_dip_pct", percent), ("lapsed_added", "lapsed_customers_added_since_expiry", humanize)),
}


def _choose_active_offer(resolved: ResolvedContexts, kind: str) -> dict[str, Any] | None:
    offers = [offer for offer in (resolved.merchant or {}).get("offers") or [] if isinstance(offer, dict) and offer.get("status") == "active"]
    if not offers:
        return None
    if kind == "recall_due":
        service = humanize(((resolved.trigger or {}).get("payload") or {}).get("service_due", "")).lower()
        for offer in offers:
            words = set(service.split()) - {"month", "6", "due"}
            if any(word in str(offer.get("title", "")).lower() for word in words):
                return offer
    if kind == "active_planning_intent":
        intent_words = set(humanize(((resolved.trigger or {}).get("payload") or {}).get("intent_topic", "")).lower().split())
        for offer in offers:
            title_words = set(humanize(offer.get("title", "")).lower().split())
            if intent_words & title_words:
                return offer
    if kind in {"customer_lapsed_hard", "ipl_match_today", "competitor_opened", "winback_eligible"}:
        return offers[0]
    return None


ENGAGEMENT_APPROACH = {
    "active_planning_intent": "effort externalization",
    "curious_ask_due": "one low-friction category question",
    "dormant_with_vera": "loss-aware re-entry without pressure",
    "gbp_unverified": "uncertainty-aware next step",
    "ipl_match_today": "loss avoidance without changing offer terms",
    "milestone_reached": "progress framing",
    "perf_dip": "diagnostic next step",
    "perf_spike": "repeat a likely driver without claiming causality",
    "chronic_refill_due": "single confirmation request",
    "recall_due": "choice from supplied slots",
}


class FactPlanner:
    def build(self, resolved: ResolvedContexts, policy: TriggerPolicy, priority: int) -> FactPlan:
        trigger = resolved.trigger or {}
        payload = trigger.get("payload") or {}
        merchant = resolved.merchant or {}
        customer = resolved.customer or {}
        facts: list[Fact] = []

        def add(name: str, value: Any, source: str, transform: Callable[[Any], str] = humanize) -> None:
            if value is not None and value != "" and value != []:
                facts.append(Fact(name, transform(value), source, value, source.split(".", 1)[0], True))

        identity = merchant.get("identity") or {}
        add("category_slug", merchant.get("category_slug"), "merchant.category_slug")
        if customer:
            add("merchant_name", identity.get("name"), "merchant.identity.name")
            add("customer_name", (customer.get("identity") or {}).get("name"), "customer.identity.name")
            add("language_preference", (customer.get("identity") or {}).get("language_pref"), "customer.identity.language_pref")
        else:
            add("owner_name", identity.get("owner_first_name") or identity.get("name"), "merchant.identity.owner_first_name")

        for name, key, transform in PAYLOAD_FACTS.get(policy.kind, ()):
            add(name, payload.get(key), f"trigger.payload.{key}", transform)
        if policy.kind == "appointment_tomorrow" and not any(f.name == "appointment_time" for f in facts):
            if payload.get("appointment_at"):
                add("appointment_time", payload.get("appointment_at"), "trigger.payload.appointment_at")
            elif isinstance(payload.get("slot"), dict):
                add("appointment_time", payload["slot"].get("label") or payload["slot"].get("iso"), "trigger.payload.slot")

        source_citation = None
        if resolved.digest_item:
            item = resolved.digest_item
            digest_path = f"category.digest[id={item.get('id')}]"
            add("digest_title", item.get("title"), digest_path + ".title")
            add("digest_source", item.get("source"), digest_path + ".source")
            source_citation = str(item.get("source")) if item.get("source") else None

        offer = _choose_active_offer(resolved, policy.kind)
        if offer:
            add("active_offer", offer.get("title"), f"merchant.offers[id={offer.get('id')}][status=active].title")

        if policy.kind == "dormant_with_vera":
            calls_delta = (((merchant.get("performance") or {}).get("delta_7d") or {}).get("calls_pct"))
            if isinstance(calls_delta, (int, float)) and calls_delta < 0:
                add("calls_delta", calls_delta, "merchant.performance.delta_7d.calls_pct", percent)

        claims = tuple(f"{fact.name}={fact.value}" for fact in facts)
        engagement = ENGAGEMENT_APPROACH.get(policy.kind, "one grounded next step")
        evidence = ", ".join(
            f"{fact.name}={fact.value} ({fact.source_path})" for fact in facts
        )
        return FactPlan(
            trigger_id=str(trigger.get("id", "")), kind=policy.kind,
            merchant_id=str(trigger.get("merchant_id", "")),
            customer_id=trigger.get("customer_id"),
            recipient_type=policy.scope,
            objective=policy.objective,
            send_as="merchant_on_behalf" if policy.scope == "customer" else "vera",
            cta=policy.cta,
            suppression_key=str(trigger.get("suppression_key", "")),
            priority=priority,
            expires_at=str(trigger.get("expires_at", "")),
            template_name=f"vera_{policy.kind}_v1",
            facts=tuple(facts), claims=claims,
            rationale_inputs=claims,
            forbidden_claims=policy.forbidden_claims,
            category_voice=(resolved.category or {}).get("voice") or {},
            source_citation=source_citation,
            rationale=(
                f"SEND {policy.kind}: {policy.objective}. Evidence: {evidence}. "
                f"Engagement: {engagement}. CTA: {policy.cta} keeps one appropriate next step."
            ),
        )
