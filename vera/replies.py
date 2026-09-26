"""Deterministic reply classification and conversation state transitions."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any

from vera.clock import as_utc
from vera.reply_validator import ReplyValidator
from vera.schemas import ReplyRequest, ReplyResponse
from vera.state import SQLiteState, StoredConversation
from vera.validator import body_hash


class ReplyIntent(str, Enum):
    STOP = "STOP"
    DECLINE = "DECLINE"
    ACCEPT = "ACCEPT"
    QUESTION = "QUESTION"
    OBJECTION = "OBJECTION"
    MODIFY = "MODIFY"
    MORE_TIME = "MORE_TIME"
    AUTO_REPLY = "AUTO_REPLY"
    HOSTILE = "HOSTILE"
    OFF_TOPIC = "OFF_TOPIC"
    UNCLEAR = "UNCLEAR"


@dataclass(frozen=True)
class ClassifiedReply:
    intent: ReplyIntent
    normalized: str
    auto_reply_signature: str | None = None


def normalize_reply(text: str) -> str:
    normalized = text.casefold().replace("’", "'")
    normalized = re.sub(r"[^\w\s?'₹+@.-]", " ", normalized)
    normalized = re.sub(r"(\d)\s+(am|pm)\b", r"\1\2", normalized)
    return " ".join(normalized.split())


def _contains(text: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in text for phrase in phrases)


class ReplyClassifier:
    STOP_PHRASES = (
        "stop messaging", "stop sending", "don't message", "do not message",
        "don't contact", "do not contact", "never message", "unsubscribe",
        "opt out", "remove me",
    )
    AUTO_PHRASES = (
        "thank you for contacting", "thanks for contacting",
        "we have received your message", "we've received your message",
        "our business hours are", "our office hours are",
        "we'll get back to you", "we will get back to you",
        "our team will respond", "automated response", "automatic reply",
        "this is an auto reply", "away message",
    )
    HOSTILE_PHRASES = (
        "useless", "bothering me", "this is spam", "you are spam",
        "annoying", "idiot", "stupid", "shut up", "hate this",
    )
    DECLINE_PHRASES = (
        "no thanks", "not interested", "i'll pass", "i will pass",
        "leave it", "don't need it", "do not need it",
    )
    TIME_PHRASES = (
        "later", "give me some time", "give me time", "tomorrow",
        "give me an hour",
        "will check", "check later", "not now", "after some time",
        "in an hour", "few minutes", "busy now",
    )
    OBJECTION_PHRASES = (
        "too expensive", "costly", "already tried", "won't work",
        "will not work", "how will this help", "why would this help",
        "what's the benefit", "what is the benefit",
    )
    ACCEPT_PHRASES = (
        "go ahead", "let's do it", "lets do it", "do it", "sounds good",
        "yes please", "please proceed", "proceed", "what's next",
        "what is next", "send it", "share it", "confirm",
    )
    OFF_TOPIC_PHRASES = (
        "file my gst", "gst return", "income tax", "weather forecast",
        "write code", "build a website", "personal loan", "book a flight",
    )
    MODIFY_PHRASES = (
        "make it shorter", "shorter", "instead", "focus on", "use the first",
        "use the second", "first slot", "second slot", "checklist instead",
        "not 6pm", "not 7pm",
    )

    def classify(
        self,
        message: str,
        *,
        cta: str = "",
        trigger_kind: str = "",
        conversation_state: str = "active",
        objective: str = "",
    ) -> ClassifiedReply:
        text = normalize_reply(message)
        if text == "stop" or _contains(text, self.STOP_PHRASES):
            return ClassifiedReply(ReplyIntent.STOP, text)
        if _contains(text, self.AUTO_PHRASES):
            signature = hashlib.sha256(text.encode("utf-8")).hexdigest()
            return ClassifiedReply(ReplyIntent.AUTO_REPLY, text, signature)
        if _contains(text, self.HOSTILE_PHRASES):
            return ClassifiedReply(ReplyIntent.HOSTILE, text)
        if _contains(text, self.TIME_PHRASES):
            return ClassifiedReply(ReplyIntent.MORE_TIME, text)
        if text in {"no", "nope", "nah"} or _contains(text, self.DECLINE_PHRASES):
            return ClassifiedReply(ReplyIntent.DECLINE, text)
        if _contains(text, self.OBJECTION_PHRASES):
            return ClassifiedReply(ReplyIntent.OBJECTION, text)
        if _contains(text, self.ACCEPT_PHRASES) or text in {"yes", "okay", "ok", "sure"}:
            return ClassifiedReply(ReplyIntent.ACCEPT, text)
        if conversation_state == "waiting" and text in {"ready", "ready now", "okay now"}:
            return ClassifiedReply(ReplyIntent.ACCEPT, text)
        if _contains(text, self.OFF_TOPIC_PHRASES):
            return ClassifiedReply(ReplyIntent.OFF_TOPIC, text)
        if _contains(text, self.MODIFY_PHRASES) or (
            bool(trigger_kind) and "checklist instead" in text
        ):
            return ClassifiedReply(ReplyIntent.MODIFY, text)
        if cta == "multi_choice_slot" and (
            re.search(r"\b\d{1,2}(?::\d{2})?(?:am|pm)\b", text)
            or text in {"first", "second", "1", "2"}
        ):
            return ClassifiedReply(ReplyIntent.MODIFY, text)
        if "?" in text or re.match(
            r"^(what|when|where|which|who|why|how|can|could|do|does|is|are|will)\b",
            text,
        ):
            return ClassifiedReply(ReplyIntent.QUESTION, text)
        if objective and normalize_reply(objective) in text:
            return ClassifiedReply(ReplyIntent.QUESTION, text)
        return ClassifiedReply(ReplyIntent.UNCLEAR, text)


def unknown_conversation_response() -> ReplyResponse:
    return ReplyResponse(
        action="end",
        rationale="Unknown conversation; ending safely without inventing context",
    )


def _fact(plan: dict[str, Any], name: str, default: str = "") -> str:
    for fact in plan.get("facts") or []:
        if isinstance(fact, dict) and fact.get("name") == name:
            return str(fact.get("value", default))
    return default


def _raw_fact(plan: dict[str, Any], name: str) -> Any:
    for fact in plan.get("facts") or []:
        if isinstance(fact, dict) and fact.get("name") == name:
            return fact.get("raw_value")
    return None


def _useful_facts(plan: dict[str, Any], limit: int = 2) -> list[tuple[str, str]]:
    excluded = {"owner_name", "merchant_name", "customer_name"}
    values: list[tuple[str, str]] = []
    for fact in plan.get("facts") or []:
        if not isinstance(fact, dict) or fact.get("name") in excluded:
            continue
        value = str(fact.get("value", "")).strip()
        if value:
            values.append((str(fact.get("name", "detail")).replace("_", " "), value))
        if len(values) >= limit:
            break
    return values


def _wait_seconds(text: str) -> int:
    if "tomorrow" in text:
        return 86400
    hours = re.search(r"\b(\d{1,2})\s*hours?\b", text)
    if hours:
        return min(86400, max(300, int(hours.group(1)) * 3600))
    minutes = re.search(r"\b(\d{1,3})\s*minutes?\b", text)
    if minutes:
        return min(86400, max(300, int(minutes.group(1)) * 60))
    if "hour" in text:
        return 3600
    if "few minutes" in text:
        return 1800
    return 7200


class ReplyEngine:
    MAX_INBOUND_TURN = 5

    def __init__(self, state: SQLiteState):
        self.state = state
        self.classifier = ReplyClassifier()
        self.validator = ReplyValidator(state)

    def handle(self, request: ReplyRequest, observed_at: datetime) -> ReplyResponse:
        observed_at = as_utc(observed_at)
        conversation = self.state.get_conversation(request.conversation_id)
        if conversation is None:
            classified = self.classifier.classify(request.message)
            recipient = request.customer_id or request.merchant_id
            if classified.intent is ReplyIntent.AUTO_REPLY and recipient and classified.auto_reply_signature:
                count = self.state.increment_auto_reply_signature(
                    recipient_id=recipient,
                    conversation_id=request.conversation_id,
                    signature=classified.auto_reply_signature,
                    observed_at=observed_at,
                )
                if count >= 3:
                    return ReplyResponse(
                        action="end",
                        rationale="AUTO_REPLY: repeated recipient-level signature across unknown conversation IDs; ending",
                    )
                return ReplyResponse(
                    action="wait",
                    wait_seconds=3600 if count == 1 else 86400,
                    rationale="AUTO_REPLY: defensive recipient-level detection for simulator-style conversation IDs",
                )
            return unknown_conversation_response()

        cached = self.state.get_turn(
            request.conversation_id, request.from_role, request.turn_number
        )
        if cached is not None:
            if normalize_reply(cached.message) == normalize_reply(request.message) and cached.response:
                return ReplyResponse.model_validate(cached.response)
            return ReplyResponse(
                action="end",
                rationale="Malformed replay: turn number already contains different content; state unchanged",
            )

        expected_role = "customer" if conversation.customer_id else "merchant"
        if request.from_role != expected_role:
            return ReplyResponse(
                action="end",
                rationale="Reply role conflicts with the stored recipient; state unchanged",
            )
        if request.merchant_id is not None and request.merchant_id != conversation.merchant_id:
            return ReplyResponse(
                action="end",
                rationale="Reply merchant does not match the conversation; state unchanged",
            )
        if request.customer_id is not None and request.customer_id != conversation.customer_id:
            return ReplyResponse(
                action="end",
                rationale="Reply customer does not match the conversation; state unchanged",
            )
        if request.turn_number != self.state.expected_inbound_turn(request.conversation_id):
            return ReplyResponse(
                action="end",
                rationale="Malformed turn sequence; state unchanged",
            )
        received_at = as_utc(request.received_at)
        try:
            previous_time = as_utc(
                datetime.fromisoformat(conversation.updated_at.replace("Z", "+00:00"))
            )
            if received_at < previous_time:
                return ReplyResponse(
                    action="end",
                    rationale="Reply timestamp predates conversation state; state unchanged",
                )
        except ValueError:
            return ReplyResponse(
                action="end",
                rationale="Stored conversation timestamp is invalid; ending safely",
            )

        plan = conversation.fact_plan or {}
        classified = self.classifier.classify(
            request.message,
            cta=str(plan.get("cta", "")),
            trigger_kind=str(plan.get("kind", "")),
            conversation_state=conversation.state,
            objective=str(plan.get("objective", "")),
        )
        recipient = conversation.customer_id or conversation.merchant_id
        if recipient is None:
            return ReplyResponse(
                action="end",
                rationale="Conversation has no stored recipient; ending safely",
            )

        if classified.intent is ReplyIntent.STOP:
            response = ReplyResponse(
                action="end",
                rationale="STOP: explicit opt-out honored; conversation and future proactive messaging disabled",
            )
            self._persist(
                conversation, request, classified, response, "opted_out",
                recipient, observed_at, opt_out_reason="explicit stop request",
            )
            return response

        if conversation.state in {"ended", "opted_out"}:
            response = ReplyResponse(
                action="end",
                rationale="ENDED_CONVERSATION: terminal conversations cannot be reopened",
            )
            self._persist(
                conversation, request, classified, response,
                conversation.state, recipient, observed_at,
            )
            return response

        if classified.intent is ReplyIntent.AUTO_REPLY and classified.auto_reply_signature:
            global_count = self.state.increment_auto_reply_signature(
                recipient_id=recipient,
                conversation_id=request.conversation_id,
                signature=classified.auto_reply_signature,
                observed_at=observed_at,
            )
            conversation_count = self.state.count_turn_classification(
                request.conversation_id, ReplyIntent.AUTO_REPLY.value
            ) + 1
            count = max(global_count, conversation_count)
            if count >= 3:
                response = ReplyResponse(
                    action="end",
                    rationale="AUTO_REPLY: identical automated response repeated beyond threshold; closing",
                )
                state = "ended"
                resume_at = None
            else:
                wait = 3600 if count == 1 else 86400
                response = ReplyResponse(
                    action="wait",
                    wait_seconds=wait,
                    rationale="AUTO_REPLY: automated response detected; waiting without sending another pitch",
                )
                state = "waiting"
                resume_at = observed_at + timedelta(seconds=wait)
            self._persist(
                conversation, request, classified, response, state, recipient,
                observed_at, resume_at=resume_at,
            )
            return response

        if not plan:
            response = ReplyResponse(
                action="end",
                rationale=f"{classified.intent.value}: conversation has no historical FactPlan; ending safely",
            )
            self._persist(
                conversation, request, classified, response, "ended",
                recipient, observed_at,
            )
            return response

        if request.turn_number >= self.MAX_INBOUND_TURN:
            response = ReplyResponse(
                action="end",
                rationale=f"{classified.intent.value}: maximum conversation depth reached",
            )
            self._persist(
                conversation, request, classified, response, "ended",
                recipient, observed_at,
            )
            return response

        response, state, resume_at = self._transition(
            conversation, classified, observed_at
        )
        self._persist(
            conversation, request, classified, response, state, recipient,
            observed_at, resume_at=resume_at,
        )
        return response

    def _transition(
        self,
        conversation: StoredConversation,
        classified: ClassifiedReply,
        observed_at: datetime,
    ) -> tuple[ReplyResponse, str, datetime | None]:
        intent = classified.intent
        plan = conversation.fact_plan or {}
        if intent is ReplyIntent.DECLINE:
            return ReplyResponse(
                action="end",
                rationale="DECLINE: recipient declined this objective; ending without pressure",
            ), "ended", None
        if intent is ReplyIntent.HOSTILE:
            return ReplyResponse(
                action="end",
                rationale="HOSTILE: ending politely without another pitch",
            ), "ended", None
        if intent is ReplyIntent.MORE_TIME:
            wait = _wait_seconds(classified.normalized)
            return ReplyResponse(
                action="wait",
                wait_seconds=wait,
                rationale="MORE_TIME: recipient requested space; deferring with simulated time",
            ), "waiting", observed_at + timedelta(seconds=wait)
        if intent is ReplyIntent.ACCEPT:
            if conversation.state == "committed":
                return ReplyResponse(
                    action="end",
                    rationale="ACCEPT: concrete next step was already supplied; avoiding repetition",
                ), "ended", None
            return self._accept(plan, classified.normalized)
        if intent is ReplyIntent.QUESTION:
            return self._answer_question(plan, classified.normalized), "active", None
        if intent is ReplyIntent.OBJECTION:
            response = self._answer_objection(plan, classified.normalized)
            return response, "active" if response.action == "send" else "ended", None
        if intent is ReplyIntent.MODIFY:
            response, committed = self._modify(plan, classified.normalized)
            return response, "committed" if committed else "active", None
        if intent is ReplyIntent.OFF_TOPIC:
            prior = self.state.count_turn_classification(
                conversation.conversation_id, ReplyIntent.OFF_TOPIC.value
            )
            if prior:
                return ReplyResponse(
                    action="end",
                    rationale="OFF_TOPIC: scope was already clarified once; ending",
                ), "ended", None
            objective = str(plan.get("objective", "the current request"))
            return ReplyResponse(
                action="send",
                body=f"I can't help with that topic here. I can only continue with {objective}.",
                cta="none",
                rationale="OFF_TOPIC: stated the saved conversation scope without inventing an answer",
            ), "active", None

        prior = self.state.count_turn_classification(
            conversation.conversation_id, ReplyIntent.UNCLEAR.value
        )
        if prior:
            return ReplyResponse(
                action="end",
                rationale="UNCLEAR: one CTA-specific clarification was already attempted",
            ), "ended", None
        if plan.get("cta") == "multi_choice_slot" and _fact(plan, "slots"):
            body = f"I have {_fact(plan, 'slots')}. Which supplied option do you mean?"
        else:
            objective = str(plan.get("objective", "this next step"))
            body = f"Would you like me to continue with {objective}, or should I leave it here?"
        return ReplyResponse(
            action="send",
            body=body,
            cta=str(plan.get("cta") or "binary_yes_no"),
            rationale="UNCLEAR: asking the one allowed CTA-specific clarification",
        ), "active", None

    def _accept(
        self, plan: dict[str, Any], normalized: str
    ) -> tuple[ReplyResponse, str, datetime | None]:
        if plan.get("cta") == "multi_choice_slot":
            selected = self._select_slot(plan, normalized)
            if selected:
                merchant = _fact(plan, "merchant_name", "the merchant")
                return ReplyResponse(
                    action="send",
                    body=f"You chose {selected}. No booking has been made; {merchant} still needs to confirm it.",
                    cta="none",
                    rationale="ACCEPT: acknowledged only the supplied slot without claiming a booking",
                ), "committed", None
            slots = _fact(plan, "slots")
            return ReplyResponse(
                action="send",
                body=f"The supplied options are {slots}. Which one should I use?",
                cta="multi_choice_slot",
                rationale="ACCEPT: intent is clear, but a supplied slot still needs selection",
            ), "active", None

        kind = str(plan.get("kind", ""))
        body = self._concrete_next_step(plan, kind)
        return ReplyResponse(
            action="send",
            body=body,
            cta="none",
            rationale="ACCEPT: explicit commitment advanced to a grounded concrete next step",
        ), "committed", None

    def _concrete_next_step(self, plan: dict[str, Any], kind: str) -> str:
        if kind == "active_planning_intent":
            return f"Starter outline for {_fact(plan, 'intent')}: define the audience, scope, delivery details, and review point. Pricing and terms remain open because they are not in the saved facts."
        if kind == "regulation_change":
            return f"Checklist: review {_fact(plan, 'digest_title')}; record the {_fact(plan, 'deadline')} deadline; keep {_fact(plan, 'digest_source')} with your notes."
        if kind == "research_digest":
            return f"Saved takeaway: {_fact(plan, 'digest_title')}. Source: {_fact(plan, 'digest_source')}."
        if kind == "cde_opportunity":
            return f"Next-step note: {_fact(plan, 'digest_title')}; {_fact(plan, 'credits')} credits; {_fact(plan, 'fee')}. Source: {_fact(plan, 'digest_source')}. Registration has not been completed."
        if kind == "supply_alert":
            return f"Batch-check list: {_fact(plan, 'molecule')} from {_fact(plan, 'manufacturer')}; check batches {_fact(plan, 'batches')}. Source: {_fact(plan, 'digest_source')}."
        if kind in {"perf_dip", "perf_spike", "seasonal_perf_dip"}:
            parts = [
                f"review {_fact(plan, 'metric')} over {_fact(plan, 'window')}",
                f"verify the {_fact(plan, 'delta')} change",
            ]
            if _fact(plan, "baseline"):
                parts.append(f"compare the {_fact(plan, 'baseline')} baseline")
            if _fact(plan, "driver"):
                parts.append(f"check {_fact(plan, 'driver')}")
            return "Starter checklist: " + "; ".join(parts) + "."
        if kind == "renewal_due":
            return f"Next step: review the {_fact(plan, 'plan')} renewal for {_fact(plan, 'amount')} with {_fact(plan, 'days')} days remaining. No payment has been made."
        if kind == "gbp_unverified":
            return f"Verification checklist: use {_fact(plan, 'verification_path')}; complete the available verification prompt; then confirm the profile status. No account change has been made."
        if kind == "competitor_opened":
            offer = f" Keep your active offer, {_fact(plan, 'active_offer')}, unchanged." if _fact(plan, "active_offer") else ""
            return f"Response outline: compare your listing with {_fact(plan, 'competitor')} at {_fact(plan, 'distance')}; focus on a verified difference.{offer}"
        if kind == "category_seasonal":
            return f"Starter checklist for {_fact(plan, 'season')}: review {_fact(plan, 'trends')}; choose the most relevant item; verify stock before publishing anything."
        if kind == "festival_upcoming":
            return f"Campaign starter: plan around {_fact(plan, 'festival')} on {_fact(plan, 'festival_date')}; keep the offer and budget open until they are confirmed."
        if kind == "ipl_match_today":
            return f"Match-day starter: {_fact(plan, 'match')} at {_fact(plan, 'match_time')} in {_fact(plan, 'city')}. Keep any promotion within the current offer terms."
        if kind == "milestone_reached":
            return f"Review-request starter: thank recent customers and invite an honest review. The saved progress is {_fact(plan, 'value_now')} toward {_fact(plan, 'milestone')}."
        if kind == "review_theme_emerged":
            return f"Response starter: acknowledge {_fact(plan, 'theme')}, note that it appeared {_fact(plan, 'occurrences')} times, and state the next service check without promising an outcome."
        if kind == "dormant_with_vera":
            return f"Restart note: resume {_fact(plan, 'last_topic')} from the saved conversation and confirm what has changed since then."
        if kind == "winback_eligible":
            return f"Recovery starter: review the {_fact(plan, 'delta')} change since expiry and decide whether the current active offer, {_fact(plan, 'active_offer')}, fits. No subscription change has been made."
        if kind == "curious_ask_due":
            return "Starter: capture the exact service customers request most this week, then use that answer as the only claim in a draft."
        if kind == "chronic_refill_due":
            return f"Interest noted for {_fact(plan, 'molecules')}. {_fact(plan, 'merchant_name')} still needs to confirm availability and preparation; no medicine or delivery has been reserved."
        if kind in {"customer_lapsed_hard", "customer_lapsed_soft", "wedding_package_followup"}:
            return f"Interest noted. {_fact(plan, 'merchant_name')} can confirm the next step; no booking or charge has been made."
        facts = _useful_facts(plan)
        if facts:
            return "Grounded next step: " + "; ".join(f"{name}: {value}" for name, value in facts) + "."
        return "I have recorded your interest, but I do not have enough verified detail to claim that an external action was completed."

    def _answer_question(
        self, plan: dict[str, Any], text: str
    ) -> ReplyResponse:
        aliases = (
            (("source",), ("digest_source",)),
            (("deadline",), ("deadline",)),
            (("slot", "time", "when", "date"), ("slots", "match_time", "due_date", "runout", "festival_date", "deadline", "trial_date")),
            (("price", "cost", "fee", "amount"), ("active_offer", "amount", "fee", "competitor_offer")),
            (("offer",), ("active_offer", "competitor_offer")),
            (("competitor",), ("competitor", "distance", "competitor_offer")),
            (("credit",), ("credits",)),
        )
        for terms, names in aliases:
            if any(term in text for term in terms):
                for name in names:
                    value = _fact(plan, name)
                    if value:
                        return ReplyResponse(
                            action="send",
                            body=f"The saved {name.replace('_', ' ')} is {value}.",
                            cta="none",
                            rationale="QUESTION: answered only from the historical FactPlan",
                        )
        for fact in plan.get("facts") or []:
            if not isinstance(fact, dict):
                continue
            name = str(fact.get("name", "")).replace("_", " ")
            if name and name in text and fact.get("value"):
                return ReplyResponse(
                    action="send",
                    body=f"The saved {name} is {fact['value']}.",
                    cta="none",
                    rationale="QUESTION: answered only from the historical FactPlan",
                )
        return ReplyResponse(
            action="send",
            body="I don't have that detail in the saved conversation, so I won't guess.",
            cta="none",
            rationale="QUESTION: requested fact is unavailable; declined to hallucinate",
        )

    def _answer_objection(
        self, plan: dict[str, Any], text: str
    ) -> ReplyResponse:
        if "already tried" in text or "won't work" in text or "will not work" in text:
            return ReplyResponse(
                action="end",
                rationale="OBJECTION: prior negative experience has no grounded rebuttal; ending without pressure",
            )
        if "expensive" in text or "costly" in text:
            price = _fact(plan, "active_offer") or _fact(plan, "amount") or _fact(plan, "fee")
            if not price:
                return ReplyResponse(
                    action="end",
                    rationale="OBJECTION: no verified price or ROI fact is available; ending rather than inventing one",
                )
            return ReplyResponse(
                action="send",
                body=f"The only verified price detail I have is {price}. I don't have a verified ROI or discount to add.",
                cta="none",
                rationale="OBJECTION: answered with the only grounded price and no invented ROI",
            )
        facts = _useful_facts(plan)
        if facts:
            basis = "; ".join(f"{name}: {value}" for name, value in facts)
            return ReplyResponse(
                action="send",
                body=f"The saved basis is {basis}. I can't promise an outcome. Want the bounded next step?",
                cta=str(plan.get("cta") or "binary_yes_no"),
                rationale="OBJECTION: used saved evidence and explicitly avoided an outcome claim",
            )
        return ReplyResponse(
            action="end",
            rationale="OBJECTION: no grounded useful answer is available",
        )

    def _modify(
        self, plan: dict[str, Any], text: str
    ) -> tuple[ReplyResponse, bool]:
        if plan.get("cta") == "multi_choice_slot":
            selected = self._select_slot(plan, text)
            if selected:
                merchant = _fact(plan, "merchant_name", "the merchant")
                return ReplyResponse(
                    action="send",
                    body=f"You chose {selected}. No booking has been made; {merchant} still needs to confirm it.",
                    cta="none",
                    rationale="MODIFY: selected only a slot present in the historical FactPlan",
                ), True
            return ReplyResponse(
                action="send",
                body=f"I only have {_fact(plan, 'slots')} in the saved options. Which of those works?",
                cta="multi_choice_slot",
                rationale="MODIFY: requested slot was unavailable; no new slot was invented",
            ), False
        if "shorter" in text:
            facts = _useful_facts(plan)
            body = "Short version: " + "; ".join(
                f"{name}: {value}" for name, value in facts
            ) + "."
            return ReplyResponse(
                action="send", body=body, cta="none",
                rationale="MODIFY: shortened the saved facts without adding claims",
            ), False
        if "checklist instead" in text:
            return ReplyResponse(
                action="send",
                body=self._concrete_next_step(plan, str(plan.get("kind", ""))),
                cta="none",
                rationale="MODIFY: switched to a grounded checklist using the historical FactPlan",
            ), True
        if "focus on calls" in text and _fact(plan, "metric").casefold() == "calls":
            return ReplyResponse(
                action="send",
                body=self._concrete_next_step(plan, str(plan.get("kind", ""))),
                cta="none",
                rationale="MODIFY: requested focus exists in the historical FactPlan",
            ), True
        return ReplyResponse(
            action="send",
            body="That requested change is not in the saved facts, so I won't invent it.",
            cta="none",
            rationale="MODIFY: rejected an unsupported modification",
        ), False

    def _select_slot(self, plan: dict[str, Any], text: str) -> str | None:
        options = _raw_fact(plan, "slots")
        if not isinstance(options, list):
            return None
        labels = [
            str(item.get("label") or item.get("iso"))
            for item in options if isinstance(item, dict) and (item.get("label") or item.get("iso"))
        ]
        if not labels:
            return None
        if text in {"first", "1"} or "first slot" in text or "use the first" in text:
            return labels[0]
        if len(labels) > 1 and (text in {"second", "2"} or "second slot" in text or "use the second" in text):
            return labels[1]
        for label in labels:
            normalized_label = normalize_reply(label)
            if normalized_label in text or text in normalized_label:
                return label
            for clock_time in re.findall(r"\b\d{1,2}(?::\d{2})?(?:am|pm)\b", normalized_label):
                if clock_time in text:
                    return label
        return None

    def _persist(
        self,
        conversation: StoredConversation,
        request: ReplyRequest,
        classified: ClassifiedReply,
        response: ReplyResponse,
        state: str,
        recipient: str,
        observed_at: datetime,
        *,
        resume_at: datetime | None = None,
        opt_out_reason: str | None = None,
    ) -> None:
        validation = self.validator.validate(
            conversation, response, classified.intent.value
        )
        if not validation.valid:
            response.action = "end"
            response.body = None
            response.cta = None
            response.wait_seconds = None
            response.rationale = (
                f"{classified.intent.value}: reply validation failed safely: "
                + ", ".join(validation.errors)
            )
            state = "ended"
            resume_at = None
        outbound_hash = body_hash(response.body) if response.action == "send" and response.body else None
        self.state.persist_reply_exchange(
            conversation_id=conversation.conversation_id,
            inbound_role=request.from_role,
            inbound_message=request.message,
            turn_number=request.turn_number,
            received_at=as_utc(request.received_at).isoformat(),
            classification=classified.intent.value,
            resulting_state=state,
            response=response.model_dump(exclude_none=True),
            recipient_id=recipient,
            outbound_role=str((conversation.fact_plan or {}).get("send_as") or "vera"),
            outbound_body=response.body if response.action == "send" else None,
            outbound_body_hash=outbound_hash,
            auto_reply_signature=classified.auto_reply_signature,
            resume_at=resume_at.isoformat() if resume_at else None,
            opt_out_reason=opt_out_reason,
        )
