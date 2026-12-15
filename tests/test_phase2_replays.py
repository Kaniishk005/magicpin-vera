from __future__ import annotations

from datetime import datetime, timedelta
from time import perf_counter

import pytest

from tests.helpers import just_before_expiry, load_trigger_graph


AUTO_REPLY = "Thank you for contacting the clinic! Our team will respond shortly."


def start(client, trigger_id: str):
    trigger = load_trigger_graph(client, trigger_id)
    now = just_before_expiry(trigger)
    action = client.post(
        "/v1/tick", json={"now": now, "available_triggers": [trigger_id]}
    ).json()["actions"][0]
    return trigger, action, datetime.fromisoformat(now.replace("Z", "+00:00"))


def reply(client, action: dict, message: str, turn: int, when: datetime):
    started = perf_counter()
    response = client.post("/v1/reply", json={
        "conversation_id": action["conversation_id"],
        "merchant_id": action["merchant_id"],
        "customer_id": action.get("customer_id"),
        "from_role": "customer" if action.get("customer_id") else "merchant",
        "message": message,
        "received_at": when.isoformat(),
        "turn_number": turn,
    })
    assert perf_counter() - started < 30
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    "scenario",
    (
        "interested_merchant", "offer_modification", "clarification_question",
        "merchant_requests_action", "merchant_wants_to_wait", "hard_rejection",
        "auto_reply", "opt_out", "unexpected_question", "repeated_incoming",
    ),
)
def test_representative_three_to_five_turn_replays(client, scenario: str):
    if scenario == "offer_modification":
        _, action, when = start(client, "trg_003_recall_due_priya")
        result = reply(client, action, "use the second slot", 2, when + timedelta(minutes=1))
        assert result["action"] == "send"
        assert "Thu 6 Nov, 5pm" in result["body"]
        assert "No booking has been made" in result["body"]
    elif scenario == "clarification_question":
        _, action, when = start(client, "trg_002_compliance_dci_radiograph")
        result = reply(client, action, "what is the source?", 2, when + timedelta(minutes=1))
        assert result["action"] == "send"
        assert "Dental Council of India circular 2026-11-04" in result["body"]
    elif scenario == "auto_reply":
        _, action, when = start(client, "trg_022_cde_webinar_dentists")
        results = [
            reply(client, action, AUTO_REPLY, turn, when + timedelta(minutes=turn - 1))
            for turn in (2, 3, 4)
        ]
        assert [item["action"] for item in results] == ["wait", "wait", "end"]
        assert results[-1].get("body", "") == ""
    elif scenario == "unexpected_question":
        _, action, when = start(client, "trg_013_corporate_thali_planning")
        first = reply(client, action, "can you file my GST return?", 2, when + timedelta(minutes=1))
        second = reply(client, action, "can you file my GST return too?", 3, when + timedelta(minutes=2))
        assert first["action"] == "send" and "can't help" in first["body"].casefold()
        assert second["action"] == "end"
        assert first["body"] != second.get("body", "")
    elif scenario == "repeated_incoming":
        _, action, when = start(client, "trg_002_compliance_dci_radiograph")
        first = reply(client, action, "what is the source?", 2, when + timedelta(minutes=1))
        replay = reply(client, action, "what is the source?", 2, when + timedelta(minutes=1))
        assert replay == first
        with client.app.state.store.connection() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM conversation_turns WHERE conversation_id = ? AND role = 'merchant'",
                (action["conversation_id"],),
            ).fetchone()[0]
        assert count == 1
    else:
        trigger, action, when = start(client, "trg_013_corporate_thali_planning")
        message = {
            "interested_merchant": "yes",
            "merchant_requests_action": "do it",
            "merchant_wants_to_wait": "give me an hour",
            "hard_rejection": "no thanks",
            "opt_out": "stop messaging me",
        }[scenario]
        result = reply(client, action, message, 2, when + timedelta(minutes=1))
        if scenario in {"interested_merchant", "merchant_requests_action"}:
            assert result["action"] == "send"
            assert "starter outline" in result["body"].casefold()
            assert not any(claim in result["body"].casefold() for claim in ("booked", "published", "completed"))
        elif scenario == "merchant_wants_to_wait":
            assert result["action"] == "wait" and result["wait_seconds"] == 3600
        else:
            assert result["action"] == "end" and result.get("body", "") == ""
        if scenario == "opt_out":
            assert client.app.state.store.is_opted_out(trigger["merchant_id"])
