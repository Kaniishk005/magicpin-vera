"""ASGI entry point and static-brief compatibility wrapper for VERA."""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vera.app import create_app
from vera.config import Settings
from vera.state import SQLiteState

app = create_app()


def _decision_time(trigger: dict) -> datetime:
    expiry = trigger.get("expires_at")
    if isinstance(expiry, str):
        try:
            return datetime.fromisoformat(expiry.replace("Z", "+00:00")) - timedelta(hours=1)
        except ValueError:
            pass
    return datetime(2026, 4, 26, tzinfo=timezone.utc)


def compose(
    category: dict,
    merchant: dict,
    trigger: dict,
    customer: dict | None = None,
) -> dict:
    """Run the same DecisionEngine for the older static submission contract."""
    with tempfile.TemporaryDirectory(prefix="vera-static-") as directory:
        # Static artifacts must be reproducible regardless of ambient provider
        # credentials on the machine that imports this module.
        settings = Settings(
            database_path=Path(directory) / "state.sqlite3",
            llm_enabled=False,
        )
        state = SQLiteState(settings.database_path)
        static_app = create_app(settings=settings, state=state)
        delivered_at = "2026-04-26T00:00:00+00:00"
        category_id = str(category.get("slug") or category.get("id") or "category")
        merchant_id = str(merchant.get("merchant_id") or trigger.get("merchant_id") or "merchant")
        trigger_id = str(trigger.get("id") or "trigger")
        state.upsert_context(scope="category", context_id=category_id, version=1, payload=category, delivered_at=delivered_at)
        state.upsert_context(scope="merchant", context_id=merchant_id, version=1, payload=merchant, delivered_at=delivered_at)
        if customer is not None:
            customer_id = str(customer.get("customer_id") or trigger.get("customer_id") or "customer")
            state.upsert_context(scope="customer", context_id=customer_id, version=1, payload=customer, delivered_at=delivered_at)
        state.upsert_context(scope="trigger", context_id=trigger_id, version=1, payload=trigger, delivered_at=delivered_at)
        actions = static_app.state.decision_engine.decide(
            [trigger_id], _decision_time(trigger), cap=1
        )
        if not actions:
            return {
                "body": "",
                "cta": "none",
                "send_as": "merchant_on_behalf" if trigger.get("scope") == "customer" else "vera",
                "suppression_key": str(trigger.get("suppression_key", "")),
                "rationale": "SILENCE: deterministic eligibility or policy rejected this trigger",
            }
        action = actions[0]
        return {
            "body": action.body,
            "cta": action.cta,
            "send_as": action.send_as,
            "suppression_key": action.suppression_key,
            "rationale": action.rationale,
        }
