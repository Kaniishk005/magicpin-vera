from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.helpers import just_before_expiry, load_trigger_graph
from vera.state import SQLiteState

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


def test_equal_version_is_idempotent_and_preserves_original(client, context_body):
    """The written contract requires an equal version to be a 200 no-op."""
    original = context_body(
        "category",
        "dentists",
        version=1,
        payload={"title": "original"},
    )
    duplicate = context_body(
        "category",
        "dentists",
        version=1,
        payload={"title": "changed"},
    )
    first = client.post("/v1/context", json=original)
    stored_before = client.app.state.store.get_context("category", "dentists")

    response = client.post("/v1/context", json=duplicate)

    assert response.status_code == 200
    assert response.json() == {
        "accepted": True,
        "ack_id": "ack_dentists_v1",
        "stored_at": first.json()["stored_at"],
    }
    stored = client.app.state.store.get_context("category", "dentists")
    assert stored is not None and stored_before is not None
    assert stored.payload == {"title": "original"}
    assert stored.delivered_at == stored_before.delivered_at
    assert stored.stored_at == stored_before.stored_at


def test_identical_equal_version_replay_has_stable_ack(client, context_body):
    body = context_body(
        "merchant", "m_equal", version=7, payload={"views": 42}
    )
    first = client.post("/v1/context", json=body)
    replay = client.post("/v1/context", json=body)

    assert first.status_code == replay.status_code == 200
    assert replay.json() == first.json()
    assert client.app.state.store.context_counts()["merchant"] == 1


def test_context_persists_across_restart_with_stored_timestamp(
    tmp_path: Path,
):
    path = tmp_path / "restart.sqlite3"
    first = SQLiteState(path)
    result = first.upsert_context(
        scope="merchant",
        context_id="m_restart",
        version=3,
        payload={"views": 10},
        delivered_at="2026-12-15T01:00:00+00:00",
        stored_at="2026-12-15T01:00:01+00:00",
    )

    restarted = SQLiteState(path)
    stored = restarted.get_context("merchant", "m_restart")

    assert result.accepted is True
    assert stored is not None
    assert stored.version == 3
    assert stored.payload == {"views": 10}
    assert stored.stored_at == "2026-12-15T01:00:01+00:00"


def test_concurrent_equal_versions_create_one_unchanged_record(
    tmp_path: Path,
):
    store = SQLiteState(tmp_path / "equal.sqlite3")

    def write(index: int):
        return store.upsert_context(
            scope="trigger",
            context_id="trg_equal",
            version=4,
            payload={"writer": index},
            delivered_at=f"2026-12-15T01:00:{index:02d}+00:00",
            stored_at=f"2026-12-15T01:01:{index:02d}+00:00",
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(write, range(8)))

    stored = store.get_context("trigger", "trg_equal")
    assert stored is not None
    assert stored.version == 4
    assert sum(not result.replayed for result in results) == 1
    assert store.context_counts()["trigger"] == 1
    assert all(result.accepted for result in results)
    assert all(result.stored_at == stored.stored_at for result in results)


def test_concurrent_out_of_order_versions_keep_highest(tmp_path: Path):
    store = SQLiteState(tmp_path / "versions.sqlite3")

    def write(version: int):
        return store.upsert_context(
            scope="merchant",
            context_id="m_race",
            version=version,
            payload={"version": version},
            delivered_at=f"2026-12-15T01:{version:02d}:00+00:00",
        )

    versions = [3, 1, 5, 2, 5, 4, 6, 1]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(write, versions))

    stored = store.get_context("merchant", "m_race")
    assert stored is not None
    assert stored.version == 6
    assert stored.payload == {"version": 6}
    assert store.context_counts()["merchant"] == 1
    assert any(not result.accepted for result in results)


def test_scope_and_context_id_form_the_identity(client, context_body):
    for scope in ("category", "merchant", "customer", "trigger"):
        response = client.post(
            "/v1/context",
            json=context_body(
                scope,
                "shared_id",
                version=1,
                payload={"scope": scope},
            ),
        )
        assert response.status_code == 200

    assert client.get("/v1/healthz").json()["contexts_loaded"] == {
        "category": 1,
        "merchant": 1,
        "customer": 1,
        "trigger": 1,
    }
    for scope in ("category", "merchant", "customer", "trigger"):
        stored = client.app.state.store.get_context(scope, "shared_id")
        assert stored is not None
        assert stored.payload == {"scope": scope}


def test_equal_trigger_replay_does_not_duplicate_downstream_action(client):
    trigger = load_trigger_graph(client, "trg_001_research_digest_dentists")
    now = just_before_expiry(trigger)

    first_tick = client.post(
        "/v1/tick",
        json={"now": now, "available_triggers": [trigger["id"]]},
    )
    assert first_tick.status_code == 200
    assert len(first_tick.json()["actions"]) == 1
    counts_before = client.app.state.store.table_counts()

    replay = client.post(
        "/v1/context",
        json={
            "scope": "trigger",
            "context_id": trigger["id"],
            "version": 1,
            "payload": {**trigger, "payload": {"changed": "ignored"}},
            "delivered_at": "2026-12-15T01:00:00Z",
        },
    )
    second_tick = client.post(
        "/v1/tick",
        json={"now": now, "available_triggers": [trigger["id"]]},
    )

    assert replay.status_code == 200
    assert second_tick.status_code == 200
    assert second_tick.json()["actions"] == []
    assert client.app.state.store.table_counts() == counts_before
    stored = client.app.state.store.get_context("trigger", trigger["id"])
    assert stored is not None
    assert stored.payload == trigger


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
