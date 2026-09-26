from __future__ import annotations


def test_malformed_context_returns_400(client):
    response = client.post(
        "/v1/context",
        json={
            "scope": "category",
            "context_id": "dentists",
            "version": "invalid",
            "payload": {},
            "delivered_at": "not-a-date",
        },
    )

    assert response.status_code == 400
    assert response.json()["accepted"] is False
    assert response.json()["reason"] == "malformed_request"


def test_invalid_scope_returns_400(client, context_body):
    response = client.post(
        "/v1/context",
        json=context_body("invalid", "bad"),
    )

    assert response.status_code == 400
    assert response.json()["reason"] == "malformed_request"


def test_empty_context_id_returns_400(client, context_body):
    response = client.post(
        "/v1/context",
        json=context_body("category", ""),
    )

    assert response.status_code == 400


def test_context_payload_larger_than_500kb_is_rejected(client, context_body):
    response = client.post(
        "/v1/context",
        json=context_body(
            "category",
            "too-large",
            payload={"blob": "x" * (501 * 1024)},
        ),
    )

    assert response.status_code == 413
    assert response.json()["reason"] == "payload_too_large"


def test_tick_with_no_triggers_returns_empty_actions(client):
    response = client.post(
        "/v1/tick",
        json={
            "now": "2026-04-26T10:30:00Z",
            "available_triggers": [],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"actions": []}


def test_tick_with_unknown_trigger_does_not_crash(client):
    response = client.post(
        "/v1/tick",
        json={
            "now": "2026-04-26T10:35:00Z",
            "available_triggers": ["trg_missing"],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"actions": []}
    latest = client.app.state.clock.latest()
    assert latest is not None
    assert latest.isoformat() == "2026-04-26T10:35:00+00:00"


def test_unknown_conversation_reply_safely_ends(client):
    response = client.post(
        "/v1/reply",
        json={
            "conversation_id": "conv_missing",
            "merchant_id": "m_001",
            "customer_id": None,
            "from_role": "merchant",
            "message": "Hello?",
            "received_at": "2026-04-26T10:42:00Z",
            "turn_number": 2,
        },
    )

    assert response.status_code == 200
    assert set(response.json()) == {"action", "rationale"}
    assert response.json()["action"] == "end"
    assert "Unknown conversation" in response.json()["rationale"]


def test_known_conversation_reply_is_recorded_and_safely_ends(client):
    client.app.state.store.create_conversation(
        conversation_id="conv_known",
        merchant_id="m_001",
        trigger_id="trg_001",
        created_at="2026-04-26T10:30:00+00:00",
    )

    response = client.post(
        "/v1/reply",
        json={
            "conversation_id": "conv_known",
            "merchant_id": "m_001",
            "customer_id": None,
            "from_role": "merchant",
            "message": "Yes",
            "received_at": "2026-04-26T10:42:00Z",
            "turn_number": 2,
        },
    )

    assert response.status_code == 200
    assert response.json()["action"] == "end"
    assert client.app.state.store.table_counts()["conversation_turns"] == 1


def test_teardown_clears_all_contexts(client, context_body):
    client.post(
        "/v1/context", json=context_body("category", "dentists")
    )
    assert (
        client.get("/v1/healthz").json()["contexts_loaded"]["category"] == 1
    )

    response = client.post("/v1/teardown")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "cleared": True}
    assert client.get("/v1/healthz").json()["contexts_loaded"] == {
        "category": 0,
        "merchant": 0,
        "customer": 0,
        "trigger": 0,
    }
