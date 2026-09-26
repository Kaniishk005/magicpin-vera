"""Deterministic, grounded first-touch templates."""

from __future__ import annotations

from vera.planner import FactPlan


def render(plan: FactPlan) -> str:
    f = plan.get
    owner = f("owner_name", f("merchant_name", "there"))
    customer = f("customer_name", "there")
    merchant = f("merchant_name", "the merchant")
    kind = plan.kind

    if kind == "active_planning_intent":
        return f"{owner}, you asked about {f('intent')}. I can draft a practical outline using your existing details. Which audience and constraints should I use?"
    if kind == "appointment_tomorrow":
        return f"Hi {customer}, this is a reminder for your appointment with {merchant} at {f('appointment_time')}. Can you confirm?"
    if kind == "category_seasonal":
        return f"{owner}, the {f('season')} signal shows {f('trends')}. Want a shelf checklist based on these trends?"
    if kind == "cde_opportunity":
        return f"{owner}, {f('digest_title')} offers {f('credits')} credits and is {f('fee')}. Source: {f('digest_source')}. Want the details?"
    if kind == "chronic_refill_due":
        return f"Hi {customer}, your recorded refill for {f('molecules')} is due around {f('runout')}. Would you like {merchant} to prepare it?"
    if kind == "competitor_opened":
        detail = f" Their listed offer is {f('competitor_offer')}." if f("competitor_offer") else ""
        return f"{owner}, {f('competitor')} opened {f('distance')} away.{detail} Want a response plan based on your active offer?"
    if kind == "curious_ask_due":
        if f("ask_template"):
            return f"{owner}, what service is customers asking for most this week?"
        return f"{owner}, what is the one customer question you are hearing most this week?"
    if kind == "customer_lapsed_hard":
        offer = f" {merchant} currently has {f('active_offer')}." if f("active_offer") else ""
        return f"Hi {customer}, it has been {f('days')} days since your last visit.{offer} Would you like to return for your {f('previous_focus')} goal?"
    if kind == "customer_lapsed_soft":
        return f"Hi {customer}, {merchant} would be glad to welcome you back. Would you like to see the current options?"
    if kind == "dormant_with_vera":
        return f"{owner}, it has been {f('days')} days since we discussed {f('last_topic')}. Would you like to pick that up?"
    if kind == "festival_upcoming":
        return f"{owner}, {f('festival')} is on {f('festival_date')}, {f('days')} days away. Want a planning checklist?"
    if kind == "gbp_unverified":
        return f"{owner}, your profile is still unverified. The available route is {f('verification_path')}, with an estimated {f('uplift')} uplift after verification. Want the steps?"
    if kind == "ipl_match_today":
        offer = f" Your current offer is {f('active_offer')}." if f("active_offer") else ""
        return f"{owner}, {f('match')} is at {f('match_time')} in {f('city')}.{offer} Want a match-day post that keeps the current terms unchanged?"
    if kind == "milestone_reached":
        return f"{owner}, your {f('metric')} is at {f('value_now')}, close to {f('milestone')}. Want a review-request draft?"
    if kind == "perf_dip":
        return f"{owner}, {f('metric')} changed {f('delta')} over {f('window')} against a baseline of {f('baseline')}. Want a diagnostic checklist?"
    if kind == "perf_spike":
        driver = f" The likely driver is {f('driver')}." if f("driver") else ""
        return f"{owner}, {f('metric')} changed {f('delta')} over {f('window')} against a baseline of {f('baseline')}.{driver} Want a repeat plan?"
    if kind == "recall_due":
        offer = f" The current offer is {f('active_offer')}." if f("active_offer") else ""
        return f"Hi {customer}, your recorded {f('service')} is due on {f('due_date')}.{offer} Available slots are {f('slots')}. Which slot works?"
    if kind == "regulation_change":
        return f"{owner}, {f('digest_title')} with a deadline of {f('deadline')}. Source: {f('digest_source')}. Want an audit checklist?"
    if kind == "renewal_due":
        return f"{owner}, your {f('plan')} plan has {f('days')} days remaining and the recorded renewal amount is {f('amount')}. Want the renewal steps?"
    if kind == "research_digest":
        return f"{owner}, worth a look: {f('digest_title')}. Source: {f('digest_source')}. Want the key takeaway?"
    if kind == "review_theme_emerged":
        return f"{owner}, {f('occurrences')} recent reviews mention {f('theme')}, and the trend is {f('trend')}. Want a response draft?"
    if kind == "seasonal_perf_dip":
        return f"{owner}, {f('metric')} changed {f('delta')} over {f('window')}; the recorded seasonal note is {f('season_note')}. Want a low-spend recovery plan?"
    if kind == "supply_alert":
        return f"{owner}, alert for {f('molecule')} from {f('manufacturer')}, affecting batches {f('batches')}. Source: {f('digest_source')}. Want a batch-check checklist?"
    if kind == "trial_followup":
        return f"Hi {customer}, following the trial on {f('trial_date')}, the next available session is {f('slots')}. Would you like that slot?"
    if kind == "wedding_package_followup":
        return f"Hi {customer}, after your trial on {f('trial_date')}, the recorded next step is {f('next_step')} for the wedding on {f('wedding_date')}. Would you like to continue?"
    if kind == "winback_eligible":
        offer = f" Your current active offer is {f('active_offer')}." if f("active_offer") else ""
        return f"{owner}, it has been {f('days')} days since expiry and performance changed {f('delta')}.{offer} Want a recovery review?"
    raise KeyError(f"No template for {kind}")


TEMPLATE_REGISTRY = {kind: f"vera_{kind}_v1" for kind in (
    "active_planning_intent appointment_tomorrow category_seasonal cde_opportunity chronic_refill_due competitor_opened curious_ask_due customer_lapsed_hard customer_lapsed_soft dormant_with_vera festival_upcoming gbp_unverified ipl_match_today milestone_reached perf_dip perf_spike recall_due regulation_change renewal_due research_digest review_theme_emerged seasonal_perf_dip supply_alert trial_followup wedding_package_followup winback_eligible"
).split()}
