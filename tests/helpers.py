from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPANDED = ROOT / "expanded"


def read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def find_context(scope: str, context_id: str) -> dict[str, Any]:
    folder = {"merchant": "merchants", "customer": "customers", "trigger": "triggers"}[scope]
    for path in (EXPANDED / folder).glob("*.json"):
        payload = read_json(path)
        key = {"merchant": "merchant_id", "customer": "customer_id", "trigger": "id"}[scope]
        if payload.get(key) == context_id:
            return payload
    raise KeyError((scope, context_id))


def push(client, scope: str, context_id: str, payload: dict[str, Any], version: int = 1) -> None:
    response = client.post("/v1/context", json={
        "scope": scope,
        "context_id": context_id,
        "version": version,
        "payload": payload,
        "delivered_at": "2026-04-26T09:45:00Z",
    })
    assert response.status_code == 200, response.text


def load_trigger_graph(client, trigger_id: str, *, trigger: dict[str, Any] | None = None, merchant: dict[str, Any] | None = None, customer: dict[str, Any] | None = None, category: dict[str, Any] | None = None) -> dict[str, Any]:
    trigger = trigger or find_context("trigger", trigger_id)
    merchant = merchant or find_context("merchant", trigger["merchant_id"])
    category = category or read_json(EXPANDED / "categories" / f"{merchant['category_slug']}.json")
    push(client, "category", category["slug"], category)
    push(client, "merchant", merchant["merchant_id"], merchant)
    if trigger.get("scope") == "customer":
        customer = customer or find_context("customer", trigger["customer_id"])
        push(client, "customer", customer["customer_id"], customer)
    push(client, "trigger", trigger_id, trigger)
    return trigger


def just_before_expiry(trigger: dict[str, Any]) -> str:
    expiry = datetime.fromisoformat(trigger["expires_at"].replace("Z", "+00:00"))
    return (expiry - timedelta(hours=1)).isoformat()
