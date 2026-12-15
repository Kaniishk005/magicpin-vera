from __future__ import annotations

from copy import deepcopy

import pytest

from tests.helpers import EXPANDED, find_context, just_before_expiry, load_trigger_graph, push, read_json


def trigger_for(kind: str, *required: str) -> dict:
    for path in (EXPANDED / "triggers").glob("*.json"):
        trigger = read_json(path)
        payload = trigger.get("payload") or {}
        if trigger.get("kind") == kind and all(key in payload for key in required):
            return trigger
    raise AssertionError(f"No usable trigger for {kind}")


def contexts(kind: str, *required: str):
    trigger = deepcopy(trigger_for(kind, *required))
    merchant = deepcopy(find_context("merchant", trigger["merchant_id"]))
    category = deepcopy(read_json(EXPANDED / "categories" / f"{merchant['category_slug']}.json"))
    customer = deepcopy(find_context("customer", trigger["customer_id"])) if trigger.get("customer_id") else None
    return trigger, merchant, category, customer


def run_synthetic(client, name: str):
    expected: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    should_send = True

    if name == "new_planning_topic":
        trigger, merchant, category, customer = contexts("active_planning_intent", "intent_topic")
        trigger["payload"].update(intent_topic="office_breakfast_package", merchant_last_message="What could it look like?")
        expected = ("office breakfast package",)
    elif name == "matching_new_offer":
        trigger, merchant, category, customer = contexts("active_planning_intent", "intent_topic")
        trigger["payload"]["intent_topic"] = "office_breakfast_package"
        merchant["offers"] = [{"id": "syn_offer", "title": "Office Breakfast @ ₹199", "status": "active"}]
        expected = ("Office Breakfast @ ₹199",)
    elif name == "updated_perf_dip":
        trigger, merchant, category, customer = contexts("perf_dip", "metric", "delta_pct")
        trigger["payload"]["delta_pct"] = -0.25
        merchant["performance"]["delta_7d"]["calls_pct"] = -0.25
        expected, excluded = ("fell 25%",), ("50%",)
    elif name == "updated_perf_spike_driver":
        trigger, merchant, category, customer = contexts("perf_spike", "metric", "delta_pct")
        trigger["payload"].update(delta_pct=0.22, likely_driver="morning_yoga_post")
        merchant["performance"]["delta_7d"]["calls_pct"] = 0.22
        expected = ("rose 22%", "morning yoga post")
    elif name == "new_salon_curious_event":
        trigger, merchant, category, customer = contexts("curious_ask_due", "ask_template")
        expected = ("salon service",)
    elif name == "new_restaurant_curious_event":
        trigger, merchant, category, customer = contexts("curious_ask_due", "metric_or_topic")
        expected = ("menu item",)
    elif name == "hindi_refill_preference":
        trigger, merchant, category, customer = contexts("chronic_refill_due", "molecule_list")
        customer["identity"]["language_pref"] = "hi"
        expected = ("Namaste", "Kya", "dispatch confirm")
    elif name == "english_refill_preference":
        trigger, merchant, category, customer = contexts("chronic_refill_due", "molecule_list")
        customer["identity"]["language_pref"] = "en"
        expected, excluded = ("Would you like",), ("Namaste",)
    elif name == "injected_customer_name":
        trigger, merchant, category, customer = contexts("recall_due", "service_due", "available_slots")
        customer["identity"]["name"] = "Neha"
        expected, excluded = ("Neha",), ("Priya",)
    elif name == "missing_optional_driver":
        trigger, merchant, category, customer = contexts("perf_spike", "metric", "delta_pct")
        trigger["payload"].pop("likely_driver", None)
        expected, excluded = ("rose",), ("likely driver",)
    elif name == "inactive_offer_omitted":
        trigger, merchant, category, customer = contexts("customer_lapsed_hard", "days_since_last_visit")
        old_titles = tuple(offer["title"] for offer in merchant.get("offers") or [])
        for offer in merchant.get("offers") or []:
            offer["status"] = "expired"
        excluded = old_titles
    elif name == "unrelated_offer_not_used":
        trigger, merchant, category, customer = contexts("active_planning_intent", "intent_topic")
        if merchant["category_slug"] != "gyms":
            trigger = deepcopy(trigger_for("active_planning_intent", "intent_topic"))
            trigger = deepcopy(next(
                read_json(path) for path in (EXPANDED / "triggers").glob("*.json")
                if read_json(path).get("kind") == "active_planning_intent"
                and find_context("merchant", read_json(path)["merchant_id"])["category_slug"] == "gyms"
            ))
            merchant = deepcopy(find_context("merchant", trigger["merchant_id"]))
            category = deepcopy(read_json(EXPANDED / "categories" / "gyms.json"))
            customer = None
        expected, excluded = ("class capacity",), tuple(offer["title"] for offer in merchant["offers"])
    elif name == "unrelated_digest_isolated":
        trigger, merchant, category, customer = contexts("curious_ask_due", "ask_template")
        category["digest"].append({"id": "syn_unrelated", "title": "UNRELATED STOCK ALERT", "source": "synthetic"})
        excluded = ("UNRELATED STOCK ALERT",)
    elif name == "new_digest_item_selected":
        trigger, merchant, category, customer = contexts("cde_opportunity", "digest_item_id")
        category["digest"].append({"id": "syn_cde", "title": "Synthetic clinical photography workshop", "source": "Synthetic IDA calendar"})
        trigger["payload"].update(digest_item_id="syn_cde", credits=3, fee="free_for_members")
        expected = ("Synthetic clinical photography workshop", "Synthetic IDA calendar", "3 credits")
    elif name == "conflicting_performance_suppressed":
        trigger, merchant, category, customer = contexts("perf_dip", "metric", "delta_pct")
        merchant["performance"]["delta_7d"]["calls_pct"] = 0.4
        should_send = False
    elif name == "missing_required_due_date_suppressed":
        trigger, merchant, category, customer = contexts("recall_due", "service_due", "available_slots")
        trigger["payload"].pop("due_date", None)
        should_send = False
    elif name == "removed_consent_suppressed":
        trigger, merchant, category, customer = contexts("recall_due", "service_due", "available_slots")
        customer["consent"]["scope"] = []
        should_send = False
    elif name == "wrong_customer_merchant_suppressed":
        trigger, merchant, category, customer = contexts("recall_due", "service_due", "available_slots")
        customer["merchant_id"] = "m_synthetic_other"
        should_send = False
    elif name == "updated_verification_estimate":
        trigger, merchant, category, customer = contexts("gbp_unverified", "estimated_uplift_pct")
        trigger["payload"]["estimated_uplift_pct"] = 0.12
        expected, excluded = ("12%", "not a guarantee"), ("30%",)
    elif name == "changed_match_offer":
        trigger, merchant, category, customer = contexts("ipl_match_today", "match_time_iso")
        merchant["offers"] = [{"id": "syn_daily", "title": "Family Pizza Combo @ ₹499", "status": "active"}]
        expected, excluded = ("Family Pizza Combo @ ₹499",), ("Tue-Thu",)
    else:
        raise AssertionError(name)

    trigger["id"] = f"trg_phase2_{name}"
    trigger["suppression_key"] = f"phase2:{name}"
    load_trigger_graph(client, trigger["id"], trigger=trigger, merchant=merchant, category=category, customer=customer)
    response = client.post("/v1/tick", json={"now": just_before_expiry(trigger), "available_triggers": [trigger["id"]]})
    assert response.status_code == 200
    actions = response.json()["actions"]
    assert bool(actions) is should_send
    if actions:
        body = actions[0]["body"]
        assert all(text in body for text in expected)
        assert all(text not in body for text in excluded)


@pytest.mark.parametrize(
    "name",
    (
        "new_planning_topic", "matching_new_offer", "updated_perf_dip",
        "updated_perf_spike_driver", "new_salon_curious_event",
        "new_restaurant_curious_event", "hindi_refill_preference",
        "english_refill_preference", "injected_customer_name",
        "missing_optional_driver", "inactive_offer_omitted",
        "unrelated_offer_not_used", "unrelated_digest_isolated",
        "new_digest_item_selected", "conflicting_performance_suppressed",
        "missing_required_due_date_suppressed", "removed_consent_suppressed",
        "wrong_customer_merchant_suppressed", "updated_verification_estimate",
        "changed_match_offer",
    ),
)
def test_twenty_unseen_context_variants(client, name: str):
    run_synthetic(client, name)


def test_successive_trigger_versions_use_only_latest_facts(client):
    trigger, merchant, category, customer = contexts("perf_dip", "metric", "delta_pct")
    trigger.update(id="trg_phase2_versions", suppression_key="phase2:versions")
    first = deepcopy(trigger)
    first["payload"]["delta_pct"] = -0.2
    merchant["performance"]["delta_7d"]["calls_pct"] = -0.35
    load_trigger_graph(client, trigger["id"], trigger=first, merchant=merchant, category=category, customer=customer)
    latest = deepcopy(trigger)
    latest["payload"]["delta_pct"] = -0.35
    push(client, "trigger", trigger["id"], latest, version=2)
    action = client.post("/v1/tick", json={"now": just_before_expiry(latest), "available_triggers": [trigger["id"]]}).json()["actions"][0]
    assert "35%" in action["body"] and "20%" not in action["body"]


def test_stale_context_cannot_replace_newer_facts(client):
    trigger, merchant, category, customer = contexts("gbp_unverified", "estimated_uplift_pct")
    trigger.update(id="trg_phase2_stale", suppression_key="phase2:stale")
    trigger["payload"]["estimated_uplift_pct"] = 0.14
    load_trigger_graph(client, trigger["id"], trigger=trigger, merchant=merchant, category=category, customer=customer)
    push(client, "trigger", trigger["id"], trigger, version=3)
    stale = deepcopy(trigger)
    stale["payload"]["estimated_uplift_pct"] = 0.99
    response = client.post("/v1/context", json={"scope": "trigger", "context_id": trigger["id"], "version": 2, "payload": stale, "delivered_at": "2026-04-26T09:45:00Z"})
    assert response.status_code == 409
    action = client.post("/v1/tick", json={"now": just_before_expiry(trigger), "available_triggers": [trigger["id"]]}).json()["actions"][0]
    assert "14%" in action["body"] and "99%" not in action["body"]
