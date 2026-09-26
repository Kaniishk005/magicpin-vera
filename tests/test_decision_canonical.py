from __future__ import annotations

from tests.helpers import EXPANDED, just_before_expiry, load_trigger_graph, read_json


EXPECTED_SENDS = {"T01", "T02", "T05", "T06", "T07", "T09", "T11", "T12", "T13", "T16", "T20", "T21", "T22", "T24", "T26", "T28", "T30"}
PAIRS = read_json(EXPANDED / "test_pairs.json")["pairs"]


def test_all_canonical_decisions(client):
    observed_sends: set[str] = set()
    for pair in PAIRS:
        client.post("/v1/teardown")
        trigger = load_trigger_graph(client, pair["trigger_id"])
        response = client.post("/v1/tick", json={
            "now": just_before_expiry(trigger),
            "available_triggers": [pair["trigger_id"]],
        })
        assert response.status_code == 200, pair["test_id"]
        actions = response.json()["actions"]
        if actions:
            observed_sends.add(pair["test_id"])
            action = actions[0]
            assert action["trigger_id"] == pair["trigger_id"], pair["test_id"]
            assert action["merchant_id"] == pair["merchant_id"], pair["test_id"]
            assert action.get("customer_id") == pair["customer_id"], pair["test_id"]
            assert action["template_name"] and action["template_params"], pair["test_id"]
            assert action["body"].count("?") == 1, pair["test_id"]
            assert action["rationale"], pair["test_id"]
    assert observed_sends == EXPECTED_SENDS
