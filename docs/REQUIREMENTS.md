# VERA challenge requirements and reverse engineering

This document separates the written challenge contract from behavior in the supplied local simulator and from implementation recommendations. The distinction matters because the main brief describes a static submission artifact, while the testing brief describes a stateful HTTP service.

## Evidence legend

- **Contract** — explicitly required or stated in challenge-brief.md, challenge-testing-brief.md, or api-call-examples.md.
- **Observed locally** — behavior in judge_simulator.py only. It is useful for local testing but is not proof of the production harness.
- **Engineering inference** — a conservative design choice made to satisfy the contract and avoid foreseeable penalties.

## What is being built

**Contract.** Vera composes WhatsApp engagement for merchants and, where a CustomerContext is supplied, messages sent from the merchant to that customer. Each send is grounded in:

1. a category context,
2. a merchant context,
3. one active trigger, and
4. an optional customer context.

The quality rubric is five equally weighted dimensions: specificity, category fit, merchant fit, trigger relevance, and engagement compulsion. The goal is a message that explains why it is useful now and gives one low-friction next step. Generic promotion, fabricated details, wrong voice, repetition, and spam are expressly penalized.

The expanded data has 5 categories, 50 merchants, 200 customers, 100 triggers, and 30 canonical tuples in expanded/test_pairs.json. There are 70 merchant-scoped triggers and 30 customer-scoped triggers.

## Submission and test-surface ambiguity

**Contract conflict to resolve with the organizers.**

| Source | Required artifact or behavior |
|---|---|
| challenge-brief.md §7 | bot.py with compose(...), submission.jsonl with 30 static rows, a one-page README, and optional conversation_handlers.py |
| challenge-testing-brief.md §2 | a public, stateful HTTP service with five endpoints |

The testing brief calls itself the complete technical contract and says the local simulator tests the endpoint service. Build the HTTP service as the source of truth, then add a thin compose adapter and produce JSONL only if the submission portal still asks for it. This is an engineering recommendation, not a stated reconciliation by the organizers.

## HTTP API contract

### POST /v1/context

**Contract request**

~~~json
{
  "scope": "category|merchant|customer|trigger",
  "context_id": "string",
  "version": 1,
  "payload": {},
  "delivered_at": "ISO-8601 timestamp"
}
~~~

The service stores context by scope and context_id. A higher version atomically replaces the previous payload and is used immediately in later decisions. Context must remain available for the test window.

**Contract responses**

~~~json
{"accepted": true, "ack_id": "string", "stored_at": "ISO-8601 timestamp"}
~~~

Malformed input receives HTTP 400 with an explanatory reason. The testing brief says pushes are idempotent by context_id and version, while api-call-examples.md and the supplied skeleton return a stale-version response for an equal version as well as a lower version:

~~~json
{"accepted": false, "reason": "stale_version", "current_version": 5}
~~~

**Engineering inference.** Return 409 for any incoming version less than or equal to the stored version and never overwrite it. That matches the concrete example and skeleton, remains safe under retries, and is easy to change if organizers confirm that equal versions must return a successful no-op.

### POST /v1/tick

**Contract request**

~~~json
{
  "now": "ISO-8601 simulated timestamp",
  "available_triggers": ["trigger_context_id"]
}
~~~

available_triggers is a hint: the bot may act on any subset or return none. Simulated time advances in five-minute ticks by default. The service should use this supplied time for expiry, cadence, and wait decisions.

**Contract response**

~~~json
{
  "actions": [
    {
      "conversation_id": "unique-new-id",
      "merchant_id": "merchant id",
      "customer_id": null,
      "send_as": "vera|merchant_on_behalf",
      "trigger_id": "trigger id",
      "template_name": "first-touch template name",
      "template_params": ["parameter values"],
      "body": "WhatsApp body",
      "cta": "CTA kind",
      "suppression_key": "trigger key",
      "rationale": "short, factual rationale"
    }
  ]
}
~~~

Use a new conversation_id only when starting a conversation. Continuing one through tick is invalid; use /v1/reply. Empty actions is expressly valid and restraint is rewarded. The cap is 20 actions per tick. For a first outbound outside the 24-hour session, include an approved-template-shaped template_name and template_params; free-form body is allowed after a reply within that session.

### POST /v1/reply

**Contract request**

~~~json
{
  "conversation_id": "existing conversation",
  "merchant_id": "merchant id or null",
  "customer_id": "customer id or null",
  "from_role": "merchant|customer",
  "message": "inbound text",
  "received_at": "ISO-8601 timestamp",
  "turn_number": 2
}
~~~

**Contract response.** Exactly one next move is returned synchronously:

~~~json
{"action": "send", "body": "non-empty text", "cta": "CTA kind", "rationale": "why"}
{"action": "wait", "wait_seconds": 1800, "rationale": "why"}
{"action": "end", "rationale": "why"}
~~~

The reply must arrive within 30 seconds. The judge can take the conversation to five turns, stop sooner on end, and will test auto replies, an explicit commitment after qualification, and a hostile or off-topic reply.

### GET /v1/healthz and GET /v1/metadata

**Contract.** Healthz returns HTTP 200 with status, uptime_seconds, and context counts by scope. It is polled every 60 seconds; three consecutive non-200 responses disqualify the bot for that slot. Metadata returns team identity, model, approach, contact email, version, and submitted_at.

The technical brief enumerates five endpoints but also states that a POST /v1/teardown may be sent at the end of a test. Implement teardown defensively: wipe in-memory and SQLite state and return 200. Its input and response schema are not specified.

## Lifecycle, time, limits, and failure behavior

**Contract lifecycle**

1. In warmup, the judge probes healthz and metadata, then pushes 5 categories, 50 merchants, and 200 customers. It expects those 255 contexts in healthz. Triggers arrive after warmup.
2. During a 60-simulated-minute window, the judge pushes updates, calls tick every five minutes, receives zero or more actions, then replies as the recipient for each action.
3. Between ticks, it posts category version updates with new digests, merchant performance updates, new triggers, and five customer-plus-recall sequences. New data must replace stale data in later messages.
4. The top 10 Phase-2 bots receive three five-turn replays: repeated WhatsApp auto-reply, intent transition, and hostile/off-topic handling.

| Limit or condition | Contract behavior |
|---|---|
| Request rate | Up to 10 judge requests/second |
| Per-call timeout | 30 seconds |
| Context payload cap | 500 KB |
| Tick cap | 20 actions |
| Health check | Three failures: offline; stated operational penalty is -10 |
| Tick/reply timeout | Tick skips actions; reply becomes bot_silent; -1 each |
| Malformed response | That action scores zero and has a -2 operational penalty |
| Empty send body | Malformed, -2 |
| Same body in one conversation | Anti-repetition flag, -2 each |
| No useful send | Return empty actions; silence is allowed |

**Engineering inference.** Do not use server wall-clock time to decide whether a trigger expired. Parse tick.now and reply.received_at, retain the latest simulated time, and make expiry and cooldown comparisons against it. Wall-clock time is only appropriate for uptime_seconds and request deadlines.

## Required persistent state

**Contract**

- Latest context payload and version for every (scope, context_id).
- Conversations in flight and their ordered turns.
- Recipient and trigger relationships needed to resolve tick actions.
- Previous outbound bodies, because verbatim repetition is penalized.

**Engineering inference**

- Suppression records by trigger suppression_key and recipient.
- Recipient opt-out and active-conversation records.
- The latest simulated timestamp plus deferred-until time for wait responses.
- Fact snapshots used to compose each action, so replies retain their original purpose after later context updates.

The test does not require persistence across a process restart, but SQLite is a small, safer implementation choice. All synthetic context must be wiped on teardown and must not be sent to non-LLM external APIs.

## Data model

### CategoryContext

All five category documents share these important fields:

| Area | Fields and use |
|---|---|
| Identity | slug, display_name |
| Voice | tone, register, code_mix, vocab_allowed, vocab_taboo, salutation_examples, tone_examples |
| Commercial | offer_catalog entries with id, title, value, audience, type |
| Benchmarks | peer_stats with category-specific metrics such as CTR, retention, repeat rate, churn, delivery share, and trial conversion |
| Knowledge | digest items: id, kind, title, source, summary plus optional actionable, trial_n, patient_segment, date, credits |
| Reusable content | patient_content_library entries with id, title, channel, body, length_seconds |
| Timing | seasonal_beats and trend_signals |

The five voices are: dentists are respectful clinical peers; salons warm practical experts; restaurants busy fellow operators; gyms energetic coaches; pharmacies precise neighborhood pharmacists. Every category has an explicit taboo list that must constrain outbound copy.

### MerchantContext

| Area | Fields |
|---|---|
| Identity | merchant_id; name, owner_first_name, city, locality, place_id, verified, languages, established_year |
| Subscription | status, plan, days_remaining, days_since_expiry, renewed_at |
| Performance | window_days, views, calls, directions, leads, ctr, and 7-day percentage deltas |
| Offers | id, title, status, started, ended; only active offers are safe to promote |
| Conversation | timestamped history of sender, body, engagement |
| Customer aggregate | totals, lapsed counts, retention, active members, chronic-Rx count, delivery and repeat measures, and category-specific conversion measures |
| Signals and reviews | derived signals plus review themes, quotes, occurrences, and sentiment |

### CustomerContext

Customer identity contains name, redacted phone, language preference, age band, and sometimes senior_citizen. Relationship contains first and last visit, visit count, services, lifetime value, and optional clinical, favorite-dish, or chronic-condition data. Preferences include channel, opt-in flag, slots, delivery address, training/health/wedding/stylist cues. Consent provides opted_in_at and scope. State values represented are new, active, lapsed_soft, lapsed_hard, and churned.

**Engineering inference.** A customer-scoped send must require a populated CustomerContext whose merchant_id matches the trigger and a consent scope that plausibly permits the message. When a generated case carries only promotional_offers consent for an appointment, recall, or refill event, silence is safer than treating the generic consent as medical or appointment consent.

### TriggerContext

Every trigger includes id, merchant_id, customer_id when applicable, scope, kind, source, urgency, suppression_key, expires_at, and a kind-specific payload. Trigger payloads are intentionally heterogeneous. A payload with placeholder: true and metric_or_topic names the family but does not supply a factual event.

### Action, conversation, and reply

An action starts a new conversation and includes the recipient IDs, sender identity, triggering fact, body, CTA, suppression key, rationale, and template details for first touch. A conversation is its ordered outbound and inbound turns plus state such as purpose, recipient, auto-reply count, opt-out, and body hashes. A reply is one inbound turn and produces send, wait, or end.

## Complete trigger taxonomy

The table reflects all 25 kinds represented in expanded/triggers. “Silent” means zero action is often the correct outcome when the stated factual prerequisites are absent, stale, inconsistent, suppressed, or not consented.

| Kind | Scope and purpose | Required facts | Send strategy; silent condition | CTA, sender, suppression |
|---|---|---|---|---|
| active_planning_intent | Merchant wants an initiative designed | explicit request and topic; existing offer/capability if named | Continue the work immediately; do not ask another qualifying question. Do not invent tiers, customers, venues, price, or capacity. | Draft or ask for the one missing operational fact; vera; intent topic key |
| appointment_tomorrow | Customer booking reminder | actual appointment time, service, customer consent | Send only when time and service are present and reminder consent fits. Placeholder-only variants are silent. | Confirm/change booking; merchant_on_behalf; appointment key |
| category_seasonal | Merchant seasonal operational opportunity | actual trend deltas and category context | Give a focused stock, content, or service recommendation using the supplied deltas; never imply inventory. | Ask to draft checklist; vera; season key |
| cde_opportunity | Merchant professional education event | matching digest item, source, date/credits/fee | Send a concise professional opportunity when not expired. | Want agenda or reminder; vera; event-date key |
| chronic_refill_due | Customer medicine refill | molecule list, due date, delivery capability, consent | Send precise refill reminder only with appropriate consent and facts. Never infer dose, brand, price, stock, or clinical advice. | Confirm delivery; merchant_on_behalf; customer-period key |
| competitor_opened | Merchant nearby competition | name, distance, offer/opening detail | Position a grounded differentiation or visibility action. Placeholder variants are silent. | Review response plan; vera; merchant-competitor key |
| curious_ask_due | Merchant engagement cadence | question theme and a permissible helpful artifact | A low-stakes operator question can send at low frequency even with sparse data. Do not claim a guessed service is in demand. | Open question; vera; weekly ask key |
| customer_lapsed_hard | Customer reactivation | prior goal/relationship, opt-in, current viable offer | Use no-shame recovery language and a real offer. | Single return invitation; merchant_on_behalf; customer winback key |
| customer_lapsed_soft | Customer light re-engagement | lapse evidence, relationship and consent | Send a gentle relevant reminder only when context supports the event; contradictory active/churned state is silent. | Booking or check-in; merchant_on_behalf; customer-lapse key |
| dormant_with_vera | Merchant has not engaged | days dormant and optionally prior topic | A fresh, concrete value hook can restart a conversation. A placeholder with no new value should be silent. | One easy next step; vera; dormant-period key |
| festival_upcoming | Merchant seasonal planning | festival, relevant category, date close enough to plan | Send only when category-relevant and within a sensible planning window. Diwali 188 days away is silent. | Draft campaign; vera; merchant-festival key |
| gbp_unverified | Merchant profile verification | unverified state, supported verification path | Explain the concrete route and any estimate explicitly as an estimate. | Start verification; vera; merchant verification key |
| ipl_match_today | Restaurant event response | match, city, time, weekday/weekend and category digest | Make an operator recommendation. The dataset supports that Saturday IPL underperforms weeknights, but not the case-study’s unsourced -12% figure. | Draft the supported promotion or hold; vera; merchant-date key |
| milestone_reached | Merchant progress or imminent milestone | metric and current/target values | Celebrate with a concrete follow-up such as a grounded review-response or post plan. Placeholder-only variants are silent. | Draft milestone content; vera; metric-target key |
| perf_dip | Merchant performance decline | metric, delta, window, baseline and relevant merchant data | Diagnose only supplied signals and propose one remedial action. A placeholder contradicting positive performance is silent. | See or draft a plan; vera; metric-period key |
| perf_spike | Merchant performance improvement | metric, delta, baseline and likely driver | Acknowledge the verified gain and extend the likely driver where supported. Weak placeholder spikes are silent. | Replicate the driver; vera; metric-period key |
| recall_due | Customer service recall | service, last date/due date, slots, consent | Send a warm, non-clinical reminder with actual choices. Use dates exactly; do not derive elapsed time from local clock. | Slot selection; merchant_on_behalf; customer-service-cycle key |
| regulation_change | Merchant compliance event | matching digest item, source, deadline and summary | Lead with deadline and credible source; offer a checklist. Do not give legal or medical certification. | Review checklist; vera; regulation key |
| renewal_due | Merchant subscription renewal | plan, remaining days, amount | Give a factual, practical renewal nudge. Do not promise benefits not in context. | Renew or see plan; vera; merchant-period key |
| research_digest | Merchant knowledge value | matching category digest and merchant-relevant signal | Cite source and tie one finding to the merchant. Suppress weekly duplicates. | Want abstract or draft; vera; category-week key |
| review_theme_emerged | Merchant recurring customer feedback | theme, count, trend, quote | Surface a constructive operational fix; avoid exposing customer identity. | Draft response or fix plan; vera; merchant-theme-period key |
| seasonal_perf_dip | Merchant normal seasonal decline | decline plus explicit expected-season flag and category seasonality | Reframe only where seasonal evidence exists; suggest retention over unsupported acquisition claims. | Draft retention action; vera; merchant-season key |
| supply_alert | Merchant pharmacy supply/compliance alert | alert id, molecule, batches, manufacturer and category source | Treat as urgent, exact, and bounded. Never add safety claims, affected customer counts, or workflows absent from context. | Draft notification workflow; vera; alert key |
| trial_followup | Customer after trial | trial date, next real slot, consent | Confirm the appropriate next step without pressuring. | Confirm slot; merchant_on_behalf; customer-trial key |
| wedding_package_followup | Salon customer bridal continuity | wedding date, trial, program/offer and consent | Tie timing to the supplied wedding window, but verify a promoted package is active. | Hold a slot; merchant_on_behalf; customer-wedding key |
| winback_eligible | Merchant subscription/customer base recovery | lapse interval, performance decline, lapsed count | Offer a focused recovery plan grounded in those metrics. | Review plan; vera; merchant winback key |

## Canonical 30-pair analysis

The canonical list should guide policies, never be hardcoded. The planned outcome below is an engineering recommendation based only on the supplied data. “Do not invent” includes all detailed case-study flourishes that are absent from the actual tuple.

| Test | Strong signal and objective | Recommended outcome and grounding boundary |
|---|---|---|
| T01 | Mylari owner explicitly asks what a corporate thali package would look like. | Send as vera and fulfill the planning handoff. Use his explicit request, restaurant voice, locality, and existing ₹149 thali only. Do not invent tier prices, office names, delivery radius, order volume, or freebies. |
| T02 | Zen Yoga asks for a kids-yoga summer-camp design. | Send as vera and provide a bounded starter outline or ask for capacity/pricing. Use boutique/active-planning signals and categories; do not claim camp dates, fees, instructors, or bookings. |
| T03 | Appointment-tomorrow is only a placeholder; Aditya has promotional consent, no appointment facts. | Silent. No date, service, slot, or appointment consent supports a reminder. |
| T04 | Same placeholder appointment with Riya and promotional-only consent. | Silent for the same reason. |
| T05 | Apollo has exact summer demand shifts: ORS +40, sunscreen +38, antifungal +45, cold/cough -60. | Send as vera with a concise stocking/display checklist, marked as trend guidance. Do not claim Apollo has stock or invent prices. |
| T06 | Dr. Meera has the IDA digital-impressions digest item, 2 credits, free for members. | Send professional peer-toned invitation with source and factual event details. CTA: receive agenda/reminder. Do not claim eligibility beyond supplied fee text. |
| T07 | Mr. Sharma has refill consent, named molecules, 28-Apr run-out, saved delivery address, and senior offer. | Send merchant_on_behalf in respectful Hindi/Hinglish. CTA: confirm dispatch. Do not invent dose, brands, total, savings, stock, or delivery time. |
| T08 | Chronic-refill trigger is placeholder-only for a new dental customer with promotional consent. | Silent. |
| T09 | Smile Studio opened 1.3 km away with Cleaning @ ₹199; Meera has Cleaning @ ₹299 and weak CTR. | Send a calm, clinical competitive-response prompt as vera. Use exact competitor facts and her active offer; do not claim quality differences or results. |
| T10 | Competitor trigger is placeholder-only. | Silent. |
| T11 | Studio11 has a real weekly curious-ask trigger and strong engagement. | Send as vera: ask which service is most requested and offer a real low-work artifact such as draft copy. No demand claim is needed. |
| T12 | Mylari has a placeholder curious-ask event but is engaged and high volume. | A single low-frequency operator question can send as vera; do not assert a service trend. Suppress for the weekly key. |
| T13 | Rashmi lapsed after a 5-month membership, weight-loss focus, evening preference, winback consent; 3 free trials active. | Send merchant_on_behalf, warm and no-shame, with one invitation tied to the real trial offer. Do not invent a HIIT class, date, or schedule. |
| T14 | Customer-lapsed-soft conflicts with Reynash’s churned state; no service detail, offer, or reminder consent. | Silent. |
| T15 | Customer-lapsed-soft conflicts with active state; no viable offer or event detail. | Silent. |
| T16 | Glamour is dormant 38 days and prior topic was subscription expiry, with performance decline. | Send one restrained, concrete re-entry as vera. Mention only the 38-day gap and supported decline; do not invent an expiry date or discount. |
| T17 | Dormancy trigger is placeholder-only with no added value. | Silent. |
| T18 | Diwali is 188 days away and urgency is 1. | Silent. This is an explicit anti-spam timing test. |
| T19 | Festival trigger is placeholder-only for a gym. | Silent. |
| T20 | Sunrise GBP is unverified; postcard/phone is named and 30% is an estimate. | Send as vera with clear verification path. CTA: start verification. Phrase uplift as the trigger’s estimate, not a guarantee. |
| T21 | DC vs MI is today, 7:30 pm Saturday; active BOGO applies Tue–Thu; category digest says Saturday IPL underperforms weeknights. | Send a thoughtful restaurant-operator recommendation, potentially advising against an unsupported match-night campaign. Do not cite -12%, delivery-only performance, Swiggy, or Instagram because those are case-study additions. |
| T22 | Mylari is 145 reviews, five short of 150. | Send a simple milestone plan as vera, with 145 and 150. Do not promise review collection outcomes or incentives. |
| T23 | Milestone is placeholder-only. | Silent. |
| T24 | Bharat’s calls are down 50% in 7 days, from a baseline of 12; weak GBP and performance signals add context. | Send as vera with one grounded diagnostic action. Keep the message on the calls dip; do not promise restored calls or invent offer data. |
| T25 | Placeholder perf_dip conflicts with positive weekly calls and views. | Silent. |
| T26 | Zen calls rose 15% in 7 days from 18; likely driver is kids-yoga post. | Send as vera: acknowledge the observed lift and offer to repeat/extend that verified content. Do not claim causality as certain. |
| T27 | Placeholder perf_spike has no actual spike metrics. | Silent. |
| T28 | Priya’s 6-month cleaning recall provides date, two evening slots, consent, Hindi-English preference, and ₹299 active cleaning. | Send merchant_on_behalf with exact supplied dates and slots. Do not compute “months since last visit” against server time or add complimentary fluoride absent from the data. |
| T29 | Recall trigger is placeholder-only, with general promotional consent. | Silent. |
| T30 | DCI radiograph item is in the dental digest and deadline is 2026-12-15. | Send as vera, source-cited and clinical. CTA: get a compliance checklist. Use only the current digest item’s stated summary; avoid legal assurances. |

## Scoring strategy and anti-patterns

**Contract.** Strong messages use verifiable numbers, dates, sources, active offers, local context, correct language, and one engagement lever. Useful levers include curiosity, social proof when supplied, loss aversion, reciprocal assistance, effort externalization, and a single binary commitment. Research and compliance messages need their actual source citation. A rationale must agree with the resulting action.

Avoid generic discount copy, multiple competing CTAs, promotional hype in clinical categories, long introductions, unsupported statistics, new competitor names, fabricated clinical/legal claims, stale context, repeated message bodies, and re-introducing Vera after the first turn.

**Observed locally.** judge_simulator.py scores body, CTA, sender identity, category tone, merchant identity/performance/signals/active offers, trigger payload, and only the customer identity. Its system prompt uses “decision quality” for the main brief’s trigger-relevance dimension. It applies two explicit local LLM penalties: fabrication (-2) and internal jargon exposed to the merchant (-1).

## Local simulator versus stated judge

| Observation in judge_simulator.py | Consequence |
|---|---|
| Its tick and reply client timeouts are 15 seconds, while the written judge allows 30. | Target sub-second deterministic work and test under 15 seconds locally. |
| Warmup pushes all categories but only the first five merchants; it does not push customers. | It cannot prove the official 255-context warmup behavior. |
| Full evaluation pushes merchants and triggers but no customers, yet can score customer actions using its own dataset. | Do not treat a customer failure in full_evaluation as a contract failure; write direct customer-context tests. |
| Auto-reply scenario uses a different conversation_id on each of four identical replies. | Detect repeated canned text per recipient as a defensive fallback, while using per-conversation detection for the official replay. |
| Short phase only scores tick actions and does not play replies. | Run its replay scenarios separately. |
| The local scorer gives a compressed context to its LLM. | It is a regression aid, not the complete factual-grounding oracle. |

## Remaining organizer questions

1. Is the final submission an HTTP URL, static bot.py plus JSONL, or both?
2. Does an equal context version receive a successful idempotent acknowledgement or 409 stale_version?
3. Are template_name and template_params required on every action or only first outbound messages?
4. What exact schema should POST /v1/teardown accept and return?
5. Should wait defer the same trigger automatically, or is the bot expected to enforce deferred state itself?
6. Does the production judge intentionally include placeholder canonical triggers to reward silence, or are they generator artifacts that will be enriched at runtime?
7. Which customer-consent scope permits appointment, recall, refill, and winback messages when the generated profile has only promotional_offers?

