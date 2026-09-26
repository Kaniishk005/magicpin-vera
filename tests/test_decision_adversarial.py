from __future__ import annotations

from copy import deepcopy

from tests.helpers import EXPANDED, find_context, just_before_expiry, load_trigger_graph, push, read_json
from vera.policy import TRIGGER_POLICIES


def test_policy_registry_covers_all_trigger_kinds():
    assert set(TRIGGER_POLICIES) == {
        "active_planning_intent", "appointment_tomorrow", "category_seasonal",
        "cde_opportunity", "chronic_refill_due", "competitor_opened",
        "curious_ask_due", "customer_lapsed_hard", "customer_lapsed_soft",
        "dormant_with_vera", "festival_upcoming", "gbp_unverified",
        "ipl_match_today", "milestone_reached", "perf_dip", "perf_spike",
        "recall_due", "regulation_change", "renewal_due", "research_digest",
        "review_theme_emerged", "seasonal_perf_dip", "supply_alert",
        "trial_followup", "wedding_package_followup", "winback_eligible",
    }


def tick(client, now: str, ids: list[str]):
    response = client.post("/v1/tick", json={"now": now, "available_triggers": ids})
    assert response.status_code == 200
    return response.json()["actions"]


def reset(client) -> None:
    assert client.post("/v1/teardown").status_code == 200


def test_adversarial_decision_matrix(client):
    # Expired, unknown, and missing related contexts fail closed.
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    assert tick(client, trigger["expires_at"], [trigger["id"]]) == []
    reset(client)
    assert tick(client, "2026-04-26T10:00:00Z", ["trg_unknown"]) == []
    reset(client)
    trigger = find_context("trigger", "trg_013_corporate_thali_planning")
    push(client, "trigger", trigger["id"], trigger)
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []

    reset(client)
    merchant = find_context("merchant", trigger["merchant_id"])
    push(client, "merchant", merchant["merchant_id"], merchant)
    push(client, "trigger", trigger["id"], trigger)
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []

    reset(client)
    customer_trigger = find_context("trigger", "trg_003_recall_due_priya")
    customer_merchant = find_context("merchant", customer_trigger["merchant_id"])
    category = read_json(EXPANDED / "categories" / f"{customer_merchant['category_slug']}.json")
    push(client, "category", category["slug"], category)
    push(client, "merchant", customer_merchant["merchant_id"], customer_merchant)
    push(client, "trigger", customer_trigger["id"], customer_trigger)
    assert tick(client, just_before_expiry(customer_trigger), [customer_trigger["id"]]) == []

    # A customer linked to a different merchant is rejected.
    reset(client)
    trigger = find_context("trigger", "trg_003_recall_due_priya")
    customer = deepcopy(find_context("customer", trigger["customer_id"]))
    customer["merchant_id"] = "m_wrong"
    load_trigger_graph(client, trigger["id"], customer=customer)
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []

    # Explicit opt-out and live suppression both win over an otherwise eligible send.
    reset(client)
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    client.app.state.store.opt_out(trigger["merchant_id"], "2026-04-26T09:00:00Z")
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []
    reset(client)
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    client.app.state.store.add_suppression(
        suppression_key=trigger["suppression_key"], recipient_id=trigger["merchant_id"],
        trigger_id=trigger["id"], created_at="2026-04-26T09:00:00Z", expires_at=trigger["expires_at"],
    )
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []

    # An expired suppression uses simulated tick time and no longer blocks.
    reset(client)
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    client.app.state.store.add_suppression(
        suppression_key=trigger["suppression_key"], recipient_id=trigger["merchant_id"],
        trigger_id=trigger["id"], created_at="2026-04-20T09:00:00Z", expires_at="2026-04-25T00:00:00Z",
    )
    assert len(tick(client, "2026-04-26T10:00:00Z", [trigger["id"]])) == 1

    # Repeated ticks cannot send twice, and failed candidates write no outbound state.
    reset(client)
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    now = just_before_expiry(trigger)
    assert len(tick(client, now, [trigger["id"]])) == 1
    assert tick(client, now, [trigger["id"]]) == []

    reset(client)
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    first = tick(client, "2026-04-26T10:00:00Z", [trigger["id"]])[0]
    reply = client.post("/v1/reply", json={
        "conversation_id": first["conversation_id"], "merchant_id": trigger["merchant_id"],
        "customer_id": None, "from_role": "merchant", "message": "No thanks",
        "received_at": "2026-04-26T10:05:00Z", "turn_number": 2,
    })
    assert reply.json()["action"] == "end"
    second = deepcopy(trigger)
    second.update(id="trg_second_planning", suppression_key="planning:second", expires_at="2026-05-10T00:00:00Z")
    second["payload"]["intent_topic"] = "another grounded plan"
    push(client, "trigger", second["id"], second)
    assert tick(client, "2026-04-27T10:00:00Z", [second["id"]]) == []

    reset(client)
    placeholder = load_trigger_graph(client, "trg_056_competitor_opened_m_006_southindiancaf")
    assert tick(client, just_before_expiry(placeholder), [placeholder["id"]]) == []
    counts = client.app.state.store.table_counts()
    assert counts["conversations"] == counts["suppression_records"] == counts["outbound_body_hashes"] == 0

    # Inactive offers are never selected into outbound copy.
    reset(client)
    trigger = find_context("trigger", "trg_015_winback_rashmi")
    for status in ("paused", "expired"):
        merchant = deepcopy(find_context("merchant", trigger["merchant_id"]))
        inactive_titles = [offer["title"] for offer in merchant["offers"]]
        for offer in merchant["offers"]:
            offer["status"] = status
        load_trigger_graph(client, trigger["id"], merchant=merchant)
        actions = tick(client, just_before_expiry(trigger), [trigger["id"]])
        assert len(actions) == 1
        assert all(title not in actions[0]["body"] for title in inactive_titles)
        reset(client)

    # Missing digest references and contradictory performance are silent.
    reset(client)
    trigger = find_context("trigger", "trg_002_compliance_dci_radiograph")
    merchant = find_context("merchant", trigger["merchant_id"])
    category = deepcopy(read_json(EXPANDED / "categories" / f"{merchant['category_slug']}.json"))
    category["digest"] = [item for item in category["digest"] if item["id"] != trigger["payload"]["top_item_id"]]
    load_trigger_graph(client, trigger["id"], category=category)
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []
    reset(client)
    trigger = deepcopy(find_context("trigger", "trg_004_perf_dip_bharat"))
    merchant = deepcopy(find_context("merchant", trigger["merchant_id"]))
    merchant["performance"]["delta_7d"]["calls_pct"] = 0.5
    load_trigger_graph(client, trigger["id"], trigger=trigger, merchant=merchant)
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []

    for placeholder_id in (
        "trg_031_perf_dip_m_023_sushma_salon_p",
        "trg_076_appointment_tomorrow_m_019_karim_salon_lu",
        "trg_056_competitor_opened_m_006_southindiancaf",
    ):
        reset(client)
        placeholder = load_trigger_graph(client, placeholder_id)
        assert tick(client, just_before_expiry(placeholder), [placeholder_id]) == []

    # Customer placeholders and absent consent cannot produce reminders.
    reset(client)
    trigger = load_trigger_graph(client, "trg_066_recall_due_m_008_zenyoga_gym_ch")
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []
    reset(client)
    trigger = find_context("trigger", "trg_003_recall_due_priya")
    customer = deepcopy(find_context("customer", trigger["customer_id"]))
    customer["consent"]["scope"] = []
    load_trigger_graph(client, trigger["id"], customer=customer)
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []

    # One recipient gets only the highest-priority action in a tick.
    reset(client)
    planning = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    milestone = find_context("trigger", "trg_012_milestone_mylari")
    push(client, "trigger", milestone["id"], milestone)
    actions = tick(client, "2026-04-27T00:00:00Z", [milestone["id"], planning["id"]])
    assert [action["trigger_id"] for action in actions] == [planning["id"]]

    # A pre-existing live conversation suppresses a new proactive send.
    reset(client)
    trigger = load_trigger_graph(client, "trg_013_corporate_thali_planning")
    client.app.state.store.create_conversation(
        conversation_id="conv_existing", merchant_id=trigger["merchant_id"], trigger_id="old",
        created_at="2026-04-26T09:00:00Z",
    )
    assert tick(client, just_before_expiry(trigger), [trigger["id"]]) == []


def test_action_cap_and_deterministic_ties(client):
    category = read_json(EXPANDED / "categories" / "restaurants.json")
    push(client, "category", category["slug"], category)
    base_merchant = find_context("merchant", "m_006_southindiancafe_restaurant_bangalore")
    base_trigger = find_context("trigger", "trg_096_curious_ask_due_m_006_southindiancaf")
    ids: list[str] = []
    for index in range(25):
        merchant = deepcopy(base_merchant)
        merchant_id = f"m_bulk_{index:02d}"
        merchant["merchant_id"] = merchant_id
        merchant["identity"]["name"] = f"Merchant {index:02d}"
        merchant["identity"]["owner_first_name"] = f"Owner {index:02d}"
        push(client, "merchant", merchant_id, merchant)
        trigger = deepcopy(base_trigger)
        trigger_id = f"trg_bulk_{index:02d}"
        trigger["id"] = trigger_id
        trigger["merchant_id"] = merchant_id
        trigger["suppression_key"] = f"curious:{merchant_id}"
        trigger["expires_at"] = "2026-05-03T00:00:00Z"
        push(client, "trigger", trigger_id, trigger)
        ids.append(trigger_id)
    actions = tick(client, "2026-04-26T10:00:00Z", list(reversed(ids)))
    assert len(actions) == 20
    assert [action["trigger_id"] for action in actions] == sorted(ids)[:20]


def test_mixed_live_and_expired_triggers_use_simulated_time(client):
    category = read_json(EXPANDED / "categories" / "restaurants.json")
    push(client, "category", category["slug"], category)
    base_merchant = find_context("merchant", "m_006_southindiancafe_restaurant_bangalore")
    base_trigger = find_context("trigger", "trg_096_curious_ask_due_m_006_southindiancaf")
    trigger_ids = []
    for label, expiry in (("expired", "2026-04-26T09:59:59Z"), ("live", "2026-04-26T10:00:01Z")):
        merchant = deepcopy(base_merchant)
        merchant_id = f"m_{label}"
        merchant["merchant_id"] = merchant_id
        push(client, "merchant", merchant_id, merchant)
        trigger = deepcopy(base_trigger)
        trigger_id = f"trg_{label}"
        trigger.update(id=trigger_id, merchant_id=merchant_id, suppression_key=f"curious:{label}", expires_at=expiry)
        push(client, "trigger", trigger_id, trigger)
        trigger_ids.append(trigger_id)
    actions = tick(client, "2026-04-26T10:00:00Z", trigger_ids)
    assert [action["trigger_id"] for action in actions] == ["trg_live"]


def test_semantic_contradictions_fail_closed(client):
    # A negative spike cannot be reframed as a gain.
    spike = deepcopy(find_context("trigger", "trg_024_perf_spike_zen"))
    spike_merchant = deepcopy(find_context("merchant", spike["merchant_id"]))
    spike["payload"]["delta_pct"] = -0.2
    spike_merchant["performance"]["delta_7d"]["calls_pct"] = -0.2
    load_trigger_graph(client, spike["id"], trigger=spike, merchant=spike_merchant)
    assert tick(client, just_before_expiry(spike), [spike["id"]]) == []

    # A lapsed trigger cannot target a currently active customer.
    reset(client)
    lapsed = find_context("trigger", "trg_015_winback_rashmi")
    active_customer = deepcopy(find_context("customer", lapsed["customer_id"]))
    active_customer["state"] = "active"
    load_trigger_graph(client, lapsed["id"], customer=active_customer)
    assert tick(client, just_before_expiry(lapsed), [lapsed["id"]]) == []

    # Recall and appointment messages need the underlying due/booking evidence.
    reset(client)
    recall = deepcopy(find_context("trigger", "trg_003_recall_due_priya"))
    recall["payload"].pop("due_date")
    load_trigger_graph(client, recall["id"], trigger=recall)
    assert tick(client, just_before_expiry(recall), [recall["id"]]) == []
    reset(client)
    appointment = load_trigger_graph(client, "trg_076_appointment_tomorrow_m_019_karim_salon_lu")
    assert tick(client, just_before_expiry(appointment), [appointment["id"]]) == []

    # A festival whose event date passed is stale even if its trigger expiry did not.
    reset(client)
    festival = deepcopy(find_context("trigger", "trg_006_festival_diwali"))
    festival["payload"].update(date="2026-04-25", days_until=-1)
    festival["expires_at"] = "2026-05-01T00:00:00Z"
    load_trigger_graph(client, festival["id"], trigger=festival)
    assert tick(client, "2026-04-26T10:00:00Z", [festival["id"]]) == []

    # A newer subscription snapshot wins over a stale renewal trigger.
    reset(client)
    renewal = find_context("trigger", "trg_005_renewal_due_bharat")
    renewed_merchant = deepcopy(find_context("merchant", renewal["merchant_id"]))
    renewed_merchant["subscription"].update(days_remaining=365, renewed_at="2026-04-26")
    load_trigger_graph(client, renewal["id"], merchant=renewed_merchant)
    assert tick(client, just_before_expiry(renewal), [renewal["id"]]) == []

    # A supply alert without its referenced digest evidence is silent.
    reset(client)
    supply = find_context("trigger", "trg_018_supply_atorvastatin_recall")
    supply_merchant = find_context("merchant", supply["merchant_id"])
    supply_category = deepcopy(read_json(EXPANDED / "categories" / f"{supply_merchant['category_slug']}.json"))
    supply_category["digest"] = [
        item for item in supply_category["digest"]
        if item.get("id") != supply["payload"]["alert_id"]
    ]
    load_trigger_graph(client, supply["id"], category=supply_category)
    assert tick(client, just_before_expiry(supply), [supply["id"]]) == []


def test_unseen_ids_generalize_across_categories_and_unknown_kind_is_silent(client):
    merchant_ids = (
        "m_001_drmeera_dentist_delhi",
        "m_003_studio11_salon_hyderabad",
        "m_006_southindiancafe_restaurant_bangalore",
        "m_008_zenyoga_gym_chennai",
        "m_009_apollo_pharmacy_jaipur",
    )
    base_trigger = find_context("trigger", "trg_096_curious_ask_due_m_006_southindiancaf")
    unseen_ids: list[str] = []
    for index, merchant_id in enumerate(merchant_ids):
        merchant = deepcopy(find_context("merchant", merchant_id))
        category = read_json(EXPANDED / "categories" / f"{merchant['category_slug']}.json")
        unseen_merchant_id = f"m_unseen_{merchant['category_slug']}"
        merchant["merchant_id"] = unseen_merchant_id
        trigger = deepcopy(base_trigger)
        trigger_id = f"trg_unseen_{merchant['category_slug']}"
        trigger.update(
            id=trigger_id,
            merchant_id=unseen_merchant_id,
            suppression_key=f"curious:unseen:{index}",
            expires_at="2026-05-03T00:00:00Z",
        )
        push(client, "category", category["slug"], category)
        push(client, "merchant", unseen_merchant_id, merchant)
        push(client, "trigger", trigger_id, trigger)
        unseen_ids.append(trigger_id)
    assert len(tick(client, "2026-04-26T10:00:00Z", unseen_ids)) == 5

    reset(client)
    merchant = find_context("merchant", merchant_ids[0])
    category = read_json(EXPANDED / "categories" / f"{merchant['category_slug']}.json")
    unknown = deepcopy(base_trigger)
    unknown.update(id="trg_unknown_kind", merchant_id=merchant_ids[0], kind="unrecognized_event")
    push(client, "category", category["slug"], category)
    push(client, "merchant", merchant_ids[0], merchant)
    push(client, "trigger", unknown["id"], unknown)
    assert tick(client, "2026-04-26T10:00:00Z", [unknown["id"]]) == []
