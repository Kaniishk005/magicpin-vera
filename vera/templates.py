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
        if f("category_slug") == "restaurants":
            anchor = f" around your {f('active_offer')}" if f("active_offer") else ""
            return f"{owner}, for the {f('intent')}, I can build a starter outline{anchor}: ordering flow, delivery conditions and a corporate enquiry script, with any new prices left open. Want me to draft version one?"
        if f("category_slug") == "gyms":
            return f"{owner}, for the {f('intent')}, I can draft a starter outline covering age group, class capacity, schedule and parent communication, with fees and dates left open. Want me to prepare version one?"
        return f"{owner}, you asked about {f('intent')}. I can turn the details already shared into a first draft without inventing terms. Want me to draft version one?"
    if kind == "appointment_tomorrow":
        return f"Hi {customer}, this is a reminder for your appointment with {merchant} at {f('appointment_time')}. Can you confirm?"
    if kind == "category_seasonal":
        return f"{owner}, the {f('season')} signal shows {f('trends')}. Want a shelf checklist based on these trends?"
    if kind == "cde_opportunity":
        return f"{owner}, {f('digest_title')} offers {f('credits')} credits and is {f('fee')}. Source: {f('digest_source')}. Want the details?"
    if kind == "chronic_refill_due":
        if f("language_preference").lower().startswith("hi"):
            delivery = " Aapka delivery address saved hai." if f("delivery_address_saved") == "yes" else ""
            molecules = f("molecules").replace(", ", ", ", 1).rsplit(", ", 1)
            medicine_text = " aur ".join(molecules) if len(molecules) == 2 else molecules[0]
            return f"Namaste {customer}, {medicine_text} ka recorded refill {f('runout')} ke aas-paas due hai.{delivery} Kya {merchant} refill prepare karke dispatch confirm kare?"
        return f"Hi {customer}, your recorded refill for {f('molecules')} is due around {f('runout')}. Would you like {merchant} to prepare it?"
    if kind == "competitor_opened":
        detail = f" Their listed offer is {f('competitor_offer')}." if f("competitor_offer") else ""
        return f"{owner}, {f('competitor')} opened {f('distance')} away.{detail} Want a response plan based on your active offer?"
    if kind == "curious_ask_due":
        if f("category_slug") == "salons":
            return f"{owner}, which salon service are customers asking for most this week?"
        if f("category_slug") == "restaurants":
            return f"{owner}, which menu item or customer request are you hearing most this week?"
        return f"{owner}, what is the one customer question you are hearing most this week?"
    if kind == "customer_lapsed_hard":
        offer = f" {merchant} currently has {f('active_offer')}." if f("active_offer") else ""
        return f"Hi {customer}, it has been {f('days')} days since your last visit.{offer} Would you like to return for your {f('previous_focus')} goal?"
    if kind == "customer_lapsed_soft":
        return f"Hi {customer}, {merchant} would be glad to welcome you back. Would you like to see the current options?"
    if kind == "dormant_with_vera":
        delta = f("calls_delta").removeprefix("-")
        dip = f", and calls are down {delta} in the latest performance window" if delta else ""
        return f"{owner}, it has been {f('days')} days since we discussed {f('last_topic')}{dip}. Want a concrete recovery checklist using your current profile?"
    if kind == "festival_upcoming":
        return f"{owner}, {f('festival')} is on {f('festival_date')}, {f('days')} days away. Want a planning checklist?"
    if kind == "gbp_unverified":
        return f"{owner}, your profile is still unverified. The available route is {f('verification_path')}; the current estimate is a {f('uplift')} uplift after verification, not a guarantee. Want the verification steps?"
    if kind == "ipl_match_today":
        offer = f" Your current offer is {f('active_offer')}." if f("active_offer") else ""
        if f("is_weeknight") == "no" and "Tue-Thu" in f("active_offer"):
            return f"{owner}, {f('match')} starts at {f('match_time')} in {f('city')}. Your active BOGO is listed for Tue-Thu, so I won't extend it to this match. Want a no-discount match-day post?"
        return f"{owner}, {f('match')} is at {f('match_time')} in {f('city')}.{offer} Want a match-day post that keeps the current terms unchanged?"
    if kind == "milestone_reached":
        return f"{owner}, your {f('metric')} is at {f('value_now')}, close to {f('milestone')}. Want a review-request draft?"
    if kind == "perf_dip":
        direction = "fell" if f("delta").startswith("-") else "changed"
        magnitude = f("delta").removeprefix("-")
        return f"{owner}, {f('metric')} {direction} {magnitude} over {f('window')} from the recorded baseline of {f('baseline')}. Want a checklist to diagnose the {f('metric')} drop?"
    if kind == "perf_spike":
        driver = f"; {f('driver')} is the likely driver, not confirmed causation" if f("driver") else ""
        return f"{owner}, {f('metric')} rose {f('delta')} over {f('window')} from the recorded baseline of {f('baseline')}{driver}. Want a follow-up using that theme?"
    if kind == "recall_due":
        offer = f" The current offer is {f('active_offer')}." if f("active_offer") else ""
        if f("language_preference").lower().startswith("hi"):
            return f"Hi {customer}, aapki recorded {f('service')} {f('due_date')} ko due hai.{offer} Available evening slots: {f('slots')}. Kaunsa slot works?"
        return f"Hi {customer}, your recorded {f('service')} is due on {f('due_date')}.{offer} Available slots are {f('slots')}. Which slot works?"
    if kind == "regulation_change":
        deadline = "" if "effective" in f("digest_title").lower() else f" Compliance deadline: {f('deadline')}."
        return f"{owner}, {f('digest_title')}.{deadline} Source: {f('digest_source')}. Want an audit checklist?"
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
