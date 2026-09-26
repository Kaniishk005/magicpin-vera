from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from tests.helpers import EXPANDED, find_context, just_before_expiry, load_trigger_graph, read_json
from vera.app import create_app
from vera.config import Settings
from vera.state import SQLiteState
from vera.validator import body_hash


def test_malformed_requests_are_controlled_and_health_survives(client):
    malformed = [
        ("/v1/context", b"null", 400),
        ("/v1/context", b"{}", 400),
        ("/v1/context", b'{"scope":"\xff"}', 400),
        ("/v1/tick", b"null", 422),
        ("/v1/tick", b"{}", 422),
        ("/v1/reply", b"null", 422),
        ("/v1/reply", b"{}", 422),
    ]
    for endpoint, content, expected in malformed:
        response = client.post(
            endpoint,
            content=content,
            headers={"content-type": "application/json"},
        )
        assert response.status_code == expected
        assert client.get("/v1/healthz").status_code == 200

    too_long = client.post("/v1/reply", json={
        "conversation_id": "x",
        "from_role": "merchant",
        "message": "x" * 10_001,
        "received_at": "2026-04-26T10:00:00Z",
        "turn_number": 2,
    })
    assert too_long.status_code == 422

    nested = client.post("/v1/context", json={
        "scope": "category",
        "context_id": "nested",
        "version": 1,
        "payload": {"nested": {"unexpected": [1, {"ok": True}]}},
        "delivered_at": "2026-04-26T10:00:00Z",
    })
    assert nested.status_code == 200

    under_limit = client.post("/v1/context", json={
        "scope": "category",
        "context_id": "under-limit",
        "version": 1,
        "payload": {"blob": "x" * (499 * 1024)},
        "delivered_at": "2026-04-26T10:00:00Z",
    })
    assert under_limit.status_code == 200

    duplicate_ids = client.post("/v1/tick", json={
        "now": "2026-04-26T10:00:00Z",
        "available_triggers": ["unknown"] * 1000,
    })
    assert duplicate_ids.status_code == 200
    assert duplicate_ids.json() == {"actions": []}
    too_many_ids = client.post("/v1/tick", json={
        "now": "2026-04-26T10:00:00Z",
        "available_triggers": ["unknown"] * 1001,
    })
    assert too_many_ids.status_code == 422
    assert client.get("/v1/healthz").status_code == 200


def test_context_version_torture_is_atomic_and_persistent(tmp_path):
    path = tmp_path / "versions.sqlite3"
    state = SQLiteState(path)
    scopes = ("category", "merchant", "customer", "trigger")
    for scope in scopes:
        for version in (1, 3, 2, 3, 4):
            state.upsert_context(
                scope=scope,
                context_id=f"{scope}-id",
                version=version,
                payload={"version": version},
                delivered_at="2026-04-26T10:00:00Z",
            )
        assert state.get_context(scope, f"{scope}-id").version == 4

    def write(scope: str, version: int):
        return state.upsert_context(
            scope=scope,
            context_id=f"{scope}-id",
            version=version,
            payload={"version": version},
            delivered_at="2026-04-26T10:00:00Z",
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [
            pool.submit(write, scope, version)
            for scope in scopes
            for version in (10, 11, 12, 9, 13)
        ]
        for future in futures:
            future.result()

    restarted = SQLiteState(path)
    for scope in scopes:
        stored = restarted.get_context(scope, f"{scope}-id")
        assert stored.version == 13
        assert stored.payload == {"version": 13}


def test_identical_and_overlapping_concurrent_ticks_are_atomic(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "ticks.sqlite3"))
    with TestClient(app) as client:
        trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
        request = {"now": just_before_expiry(trigger), "available_triggers": [trigger["id"]]}
        with ThreadPoolExecutor(max_workers=10) as pool:
            responses = list(pool.map(lambda _: client.post("/v1/tick", json=request), range(10)))
        assert all(response.status_code == 200 for response in responses)
        assert sum(len(response.json()["actions"]) for response in responses) == 1
        counts = app.state.store.table_counts()
        assert counts["conversations"] == 1
        assert counts["suppression_records"] == 1
        assert counts["fact_plan_snapshots"] == 1
        assert counts["outbound_body_hashes"] == 1

        client.post("/v1/teardown")
        first = load_trigger_graph(client, "trg_013_corporate_thali_planning")
        second = load_trigger_graph(client, "trg_016_kids_yoga_program_drafting")
        now = min(
            datetime.fromisoformat(first["expires_at"].replace("Z", "+00:00")),
            datetime.fromisoformat(second["expires_at"].replace("Z", "+00:00")),
        ) - timedelta(hours=1)
        bodies = [
            {"now": now.isoformat(), "available_triggers": [first["id"], second["id"]]},
            {"now": now.isoformat(), "available_triggers": [second["id"]]},
        ] * 5
        with ThreadPoolExecutor(max_workers=10) as pool:
            responses = list(pool.map(lambda body: client.post("/v1/tick", json=body), bodies))
        assert all(response.status_code == 200 for response in responses)
        assert sum(len(response.json()["actions"]) for response in responses) == 2
        assert app.state.store.table_counts()["conversations"] == 2


def test_restart_preserves_context_conversation_factplan_deferral_and_hashes(tmp_path):
    path = tmp_path / "restart.sqlite3"
    settings = Settings(database_path=path)
    with TestClient(create_app(settings)) as client:
        trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
        now = just_before_expiry(trigger)
        action = client.post("/v1/tick", json={"now": now, "available_triggers": [trigger["id"]]}).json()["actions"][0]
        received = (datetime.fromisoformat(now) + timedelta(minutes=1)).isoformat()
        response = client.post("/v1/reply", json={
            "conversation_id": action["conversation_id"],
            "merchant_id": action["merchant_id"],
            "from_role": "merchant",
            "message": "give me an hour",
            "received_at": received,
            "turn_number": 2,
        })
        assert response.json()["action"] == "wait"

    with TestClient(create_app(settings)) as restarted:
        conversation = restarted.app.state.store.get_conversation(action["conversation_id"])
        assert conversation is not None
        assert conversation.state == "waiting"
        assert conversation.fact_plan["trigger_id"] == trigger["id"]
        assert restarted.app.state.store.is_deferred(
            action["merchant_id"], datetime.fromisoformat(received) + timedelta(minutes=30)
        )
        assert restarted.app.state.store.body_seen_for_recipient(
            action["merchant_id"], body_hash(action["body"])
        )
        repeated = restarted.post("/v1/tick", json={"now": received, "available_triggers": [trigger["id"]]})
        assert repeated.status_code == 200
        assert repeated.json() == {"actions": []}


def test_tick_replay_across_simulated_time_never_duplicates(client):
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    start = datetime.fromisoformat(just_before_expiry(trigger))
    offsets = (0, 0, 1, 5, 60, 1440, 10080, 11520)
    action_counts = []
    for minutes in offsets:
        response = client.post("/v1/tick", json={
            "now": (start + timedelta(minutes=minutes)).isoformat(),
            "available_triggers": [trigger["id"]],
        })
        assert response.status_code == 200
        action_counts.append(len(response.json()["actions"]))
    assert action_counts == [1, 0, 0, 0, 0, 0, 0, 0]
    assert client.app.state.store.table_counts()["conversations"] == 1


def test_public_responses_do_not_leak_internal_state_or_secrets(client):
    responses = [
        client.get("/v1/healthz"),
        client.get("/v1/metadata"),
        client.post("/v1/context", json={}),
        client.post("/v1/tick", json={}),
        client.post("/v1/reply", json={}),
    ]
    forbidden = ("sqlite", "source_path", "approved_data", "groq_api_key", "authorization", "traceback", "kanishk", "pgadmin")
    for response in responses:
        text = response.text.casefold()
        assert all(token not in text for token in forbidden)


def test_internal_failure_returns_opaque_500(tmp_path, monkeypatch):
    app = create_app(Settings(database_path=tmp_path / "opaque.sqlite3"))

    def fail(**kwargs):
        raise RuntimeError(r"SQL failed at C:\private\state.sqlite3 with gsk_secret")

    monkeypatch.setattr(app.state.store, "upsert_context", fail)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.post("/v1/context", json={
            "scope": "category",
            "context_id": "opaque",
            "version": 1,
            "payload": {},
            "delivered_at": "2026-04-26T10:00:00Z",
        })
        assert response.status_code == 500
        assert response.text == "Internal Server Error"
        assert all(
            token not in response.text.casefold()
            for token in ("sql", "private", "sqlite", "gsk_", "traceback")
        )


def _start_conversation(client: TestClient, trigger_id: str):
    client.post("/v1/teardown")
    trigger = load_trigger_graph(client, trigger_id)
    now = datetime.fromisoformat(just_before_expiry(trigger))
    action = client.post("/v1/tick", json={
        "now": now.isoformat(),
        "available_triggers": [trigger_id],
    }).json()["actions"][0]
    return action, now


def _run_five_turns(client: TestClient, trigger_id: str, messages: list[str]):
    action, now = _start_conversation(client, trigger_id)
    outputs = []
    for turn, message in enumerate(messages, start=2):
        response = client.post("/v1/reply", json={
            "conversation_id": action["conversation_id"],
            "merchant_id": action["merchant_id"],
            "customer_id": action.get("customer_id"),
            "from_role": "customer" if action.get("customer_id") else "merchant",
            "message": message,
            "received_at": (now + timedelta(minutes=turn)).isoformat(),
            "turn_number": turn,
        })
        assert response.status_code == 200
        outputs.append(response.json())
    assert outputs[-1]["action"] == "end"
    return outputs, client.app.state.store.get_conversation(action["conversation_id"])


def test_six_five_turn_conversation_families_remain_grounded(client):
    flows = [
        ("trg_013_corporate_thali_planning", ["what is the source?", "make it shorter", "maybe", "yes"]),
        ("trg_003_recall_due_priya", ["when?", "not 6pm, use 7pm", "maybe", "use the second slot"]),
        ("trg_002_compliance_dci_radiograph", ["what is the source?", "send the checklist instead", "what is the deadline?", "yes"]),
        ("trg_004_perf_dip_bharat", ["what is the metric?", "how will this help?", "make it shorter", "yes"]),
        ("trg_013_corporate_thali_planning", ["this is useless", "yes", "stop messaging me", "yes"]),
        ("trg_022_cde_webinar_dentists", [
            "Thank you for contacting the clinic! Our team will respond shortly.",
            "Thank you for contacting the clinic! Our team will respond shortly.",
            "Thank you for contacting the clinic! Our team will respond shortly.",
            "Thank you for contacting the clinic! Our team will respond shortly.",
        ]),
    ]
    final_states = []
    for trigger_id, messages in flows:
        outputs, conversation = _run_five_turns(client, trigger_id, messages)
        assert all(output["action"] in {"send", "wait", "end"} for output in outputs)
        final_states.append(conversation.state)
    assert final_states == ["ended", "ended", "ended", "ended", "opted_out", "ended"]


def test_mixed_ten_requests_per_second_style_load_has_no_500s(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "load.sqlite3"))
    with TestClient(app) as client:
        def request(index: int):
            operation = index % 4
            if operation == 0:
                return client.get("/v1/healthz")
            if operation == 1:
                return client.post("/v1/context", json={
                    "scope": "category",
                    "context_id": f"load-{index}",
                    "version": 1,
                    "payload": {"id": index},
                    "delivered_at": "2026-04-26T10:00:00Z",
                })
            if operation == 2:
                return client.post("/v1/tick", json={
                    "now": "2026-04-26T10:00:00Z",
                    "available_triggers": [],
                })
            return client.post("/v1/reply", json={
                "conversation_id": f"unknown-{index}",
                "merchant_id": f"merchant-{index}",
                "from_role": "merchant",
                "message": "hello",
                "received_at": "2026-04-26T10:00:00Z",
                "turn_number": 2,
            })

        with ThreadPoolExecutor(max_workers=10) as pool:
            responses = list(pool.map(request, range(40)))
        assert all(response.status_code < 500 for response in responses)
        assert client.get("/v1/healthz").status_code == 200


def test_bot_module_remains_importable():
    import bot

    assert bot.app is not None


def test_static_compose_uses_shared_engine_for_send_and_silence():
    from bot import compose

    def contexts(trigger_id: str):
        trigger = find_context("trigger", trigger_id)
        merchant = find_context("merchant", trigger["merchant_id"])
        category = read_json(EXPANDED / "categories" / f"{merchant['category_slug']}.json")
        customer = (
            find_context("customer", trigger["customer_id"])
            if trigger.get("customer_id")
            else None
        )
        return category, merchant, trigger, customer

    sent = compose(*contexts("trg_013_corporate_thali_planning"))
    silent = compose(*contexts("trg_076_appointment_tomorrow_m_019_karim_salon_lu"))
    assert sent["body"] and sent["send_as"] == "vera"
    assert silent["body"] == "" and silent["rationale"].startswith("SILENCE:")
