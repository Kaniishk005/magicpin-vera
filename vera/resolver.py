"""Resolve latest related contexts for a trigger and verify relationships."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from vera.policy import TRIGGER_POLICIES
from vera.state import SQLiteState


@dataclass(frozen=True)
class ResolutionIssue:
    code: str
    message: str


@dataclass(frozen=True)
class ResolvedContexts:
    category: dict[str, Any] | None
    merchant: dict[str, Any] | None
    trigger: dict[str, Any] | None
    customer: dict[str, Any] | None = None
    digest_item: dict[str, Any] | None = None
    issues: tuple[ResolutionIssue, ...] = ()

    @property
    def valid(self) -> bool:
        return self.trigger is not None and not self.issues

    @property
    def recipient_id(self) -> str | None:
        if not self.trigger:
            return None
        return self.trigger.get("customer_id") if self.trigger.get("scope") == "customer" else self.trigger.get("merchant_id")


class ContextResolver:
    def __init__(self, state: SQLiteState):
        self.state = state

    def resolve(self, trigger_id: str) -> ResolvedContexts:
        stored = self.state.get_context("trigger", trigger_id)
        if stored is None:
            return ResolvedContexts(None, None, None, issues=(ResolutionIssue("missing_trigger", f"Trigger {trigger_id} is not loaded"),))
        trigger = stored.payload
        issues: list[ResolutionIssue] = []
        if trigger.get("id") != trigger_id:
            issues.append(ResolutionIssue("trigger_id_mismatch", "Trigger payload id does not match context id"))

        merchant_id = trigger.get("merchant_id")
        merchant_record = self.state.get_context("merchant", merchant_id) if isinstance(merchant_id, str) else None
        merchant = merchant_record.payload if merchant_record else None
        if merchant is None:
            issues.append(ResolutionIssue("missing_merchant", "Referenced merchant is not loaded"))
        elif merchant.get("merchant_id") != merchant_id:
            issues.append(ResolutionIssue("merchant_id_mismatch", "Merchant payload id does not match trigger"))

        category = None
        if merchant:
            slug = merchant.get("category_slug")
            category_record = self.state.get_context("category", slug) if isinstance(slug, str) else None
            category = category_record.payload if category_record else None
            if category is None:
                issues.append(ResolutionIssue("missing_category", "Merchant category is not loaded"))
            elif category.get("slug") != slug:
                issues.append(ResolutionIssue("category_mismatch", "Category payload does not match merchant category"))
            payload_category = (trigger.get("payload") or {}).get("category")
            if payload_category is not None and payload_category != slug:
                issues.append(ResolutionIssue("trigger_category_mismatch", "Trigger category conflicts with merchant category"))

        customer = None
        if trigger.get("scope") == "customer":
            customer_id = trigger.get("customer_id")
            customer_record = self.state.get_context("customer", customer_id) if isinstance(customer_id, str) else None
            customer = customer_record.payload if customer_record else None
            if customer is None:
                issues.append(ResolutionIssue("missing_customer", "Referenced customer is not loaded"))
            else:
                if customer.get("customer_id") != customer_id:
                    issues.append(ResolutionIssue("customer_id_mismatch", "Customer payload id does not match trigger"))
                if customer.get("merchant_id") != merchant_id:
                    issues.append(ResolutionIssue("customer_merchant_mismatch", "Customer belongs to another merchant"))

        policy = TRIGGER_POLICIES.get(str(trigger.get("kind")))
        if policy is None:
            issues.append(ResolutionIssue("unknown_kind", "No policy exists for this trigger kind"))
        elif trigger.get("scope") != policy.scope:
            issues.append(ResolutionIssue("scope_mismatch", "Trigger scope conflicts with policy"))

        digest_item = None
        if policy and policy.digest_reference_keys and category:
            payload = trigger.get("payload") or {}
            reference = next((payload.get(k) for k in policy.digest_reference_keys if payload.get(k)), None)
            if reference is None:
                issues.append(ResolutionIssue("missing_digest_reference", "Trigger lacks its required digest reference"))
            else:
                digest_item = next((item for item in category.get("digest") or [] if isinstance(item, dict) and item.get("id") == reference), None)
                if digest_item is None:
                    issues.append(ResolutionIssue("missing_digest_item", "Referenced digest item is absent from the latest category context"))

        return ResolvedContexts(category, merchant, trigger, customer, digest_item, tuple(issues))
