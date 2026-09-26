from __future__ import annotations

import pytest


@pytest.mark.parametrize(
    ("scope", "context_id"),
    [
        ("category", "dentists"),
        ("merchant", "m_001"),
        ("customer", "c_001"),
        ("trigger", "trg_001"),
    ],
)
def test_each_context_scope_can_be_stored(
    client, context_body, scope, context_id
):
    response = client.post(
        "/v1/context", json=context_body(scope, context_id)
    )

    assert response.status_code == 200
    assert response.json()["accepted"] is True
    assert set(response.json()) == {"accepted", "ack_id", "stored_at"}
    stored = client.app.state.store.get_context(scope, context_id)
    assert stored is not None
    assert stored.version == 1


def test_newer_version_atomically_replaces_older(client, context_body):
    first = context_body(
        "merchant", "m_001", version=1, payload={"views": 100}
    )
    second = context_body(
        "merchant", "m_001", version=2, payload={"views": 200}
    )

    assert client.post("/v1/context", json=first).status_code == 200
    assert client.post("/v1/context", json=second).status_code == 200

    stored = client.app.state.store.get_context("merchant", "m_001")
    assert stored is not None
    assert stored.version == 2
    assert stored.payload == {"views": 200}


def test_lower_version_returns_409_and_never_mutates(client, context_body):
    newer = context_body(
        "merchant", "m_001", version=2, payload={"views": 200}
    )
    stale = context_body(
        "merchant", "m_001", version=1, payload={"views": 1}
    )
    client.post("/v1/context", json=newer)

    response = client.post("/v1/context", json=stale)

    assert response.status_code == 409
    assert response.json() == {
        "accepted": False,
        "reason": "stale_version",
        "current_version": 2,
    }
    stored = client.app.state.store.get_context("merchant", "m_001")
    assert stored is not None
    assert stored.payload == {"views": 200}


def test_equal_version_uses_documented_409_compatibility(client, context_body):
    original = context_body(
        "category", "dentists", version=1, payload={"title": "original"}
    )
    duplicate = context_body(
        "category", "dentists", version=1, payload={"title": "changed"}
    )
    client.post("/v1/context", json=original)

    response = client.post("/v1/context", json=duplicate)

    assert response.status_code == 409
    assert response.json()["current_version"] == 1
    stored = client.app.state.store.get_context("category", "dentists")
    assert stored is not None
    assert stored.payload == {"title": "original"}


def test_health_counts_all_context_scopes(client, context_body):
    for scope, context_id in [
        ("category", "dentists"),
        ("merchant", "m_001"),
        ("customer", "c_001"),
        ("trigger", "trg_001"),
    ]:
        client.post("/v1/context", json=context_body(scope, context_id))

    counts = client.get("/v1/healthz").json()["contexts_loaded"]
    assert counts == {
        "category": 1,
        "merchant": 1,
        "customer": 1,
        "trigger": 1,
    }
