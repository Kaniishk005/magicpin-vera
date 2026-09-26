# Minimal high-scoring architecture

## Decision

Build one small FastAPI service with SQLite state and a deterministic policy engine. Use an LLM only to phrase a pre-approved fact plan, then validate the result; use deterministic templates whenever the LLM is slow, unavailable, or the fact plan is sparse.

This shape directly serves the scoring criteria: deterministic logic decides whether sending is safe, the category and merchant data determine what can be said, and the language layer makes the approved facts readable and category-correct.

## Design principles

1. Never compose before all required contexts are present and current.
2. Treat trigger payloads as the reason to send, not as a topic suggestion to embellish.
3. Silence beats a fabricated or low-value message.
4. Preserve every fact used in a conversation so a later reply stays grounded even if context is updated.
5. Make the fast path deterministic and local; LLM failure must never make an endpoint unavailable.

## Components

| Module | Responsibility |
|---|---|
| app.py | FastAPI endpoints, request timeout budget, health and metadata |
| schemas.py | Pydantic request/response validation and action models |
| state.py | SQLite stores for versioned contexts, conversations, suppression, outbound hashes, and simulated time |
| resolver.py | Resolves trigger to merchant, category, optional customer, and matching category digest item |
| eligibility.py | Expiry, relationship consistency, consent, required-fact, session, and suppression checks |
| policy.py | Trigger-family objective, required facts, sender, CTA shape, and priority |
| planner.py | Produces a compact fact plan that contains only approved claims and an explicit objective |
| composer.py | Deterministic templates plus an optional LLM structured-output composer |
| validator.py | Checks sender, CTA, taboo language, required source, active offer, factual tokens, length, and repetition |
| replies.py | Reply intent classifier and finite-state conversation transitions |
| teardown.py | Wipes synthetic test data |

## Decision pipeline

~~~text
context push
  -> versioned atomic store
tick(now, active trigger ids)
  -> resolve four contexts
  -> eligibility and consent checks
  -> priority and cap of 20
  -> fact-plan construction
  -> compose body
  -> grounding / voice / duplicate validation
  -> record action, suppression, conversation state
  -> actions[]
~~~

### Context storage

Use a contexts table keyed by scope and context_id with integer version, JSON payload, and delivered_at. Replace the JSON in one transaction only when the version is newer. Store a reverse lookup only as a derived query; merchant IDs and category slugs must always be resolved from the latest payload.

SQLite with WAL mode is sufficient for the ten-requests-per-second envelope and avoids in-memory state loss. A threading lock around write transactions is simpler than introducing a queue or a second service.

### Eligibility policy

For every active trigger, reject before composition if any condition below applies:

- trigger is missing, expired relative to tick.now, or already suppressed;
- merchant or its category context is absent;
- customer scope lacks a matching CustomerContext;
- trigger merchant/customer IDs conflict with the loaded context;
- the message needs a detail absent from the payload, such as an appointment time or recall slot;
- the customer has not consented to a message of that class;
- recipient opted out, the relevant conversation is ended, or the same recipient has a current wait;
- the trigger is a low-urgency, far-future, or placeholder-only event with no independently grounded value;
- an equivalent message body or purpose has already been sent in the current conversation or cooldown.

This policy deliberately sends T03, T04, T08, T10, T14, T15, T17, T18, T19, T23, T25, T27, and T29 as zero actions under the current dataset. Keep this policy data-driven: check fields and conflicts, never test IDs.

### Prioritization

Score only eligible triggers. Suggested ordering:

1. urgency 5 safety/compliance event;
2. urgency 4 deadline, explicit merchant intent, severe performance, renewal, regulation;
3. customer appointment, recall, refill, or well-supported lapse;
4. concrete merchant opportunity;
5. low-urgency curiosity, milestone, or seasonal information.

Break ties by earliest expiry, recipient’s lack of an active conversation, number of grounded facts, then stable trigger ID. Limit sends per recipient to one new conversation per tick even though the written cap is global. This is an engineering anti-spam rule.

### Suppression

Store:

| Key | Record | Expiry |
|---|---|---|
| trigger suppression_key | recipient, sent_at, trigger ID, fact-plan hash | at trigger expiry or a category-specific cooldown |
| recipient opt-out | merchant/customer recipient | end of test |
| conversation | purpose, recipient, state, turns, original plan | end of test |
| body hash | conversation, normalized body | end of conversation |
| wait | recipient and conversation, resume_at simulated time | resume time |

Use the supplied suppression_key as the primary deduplication key. Add recipient and conversation constraints so two competing triggers do not create spam. A hard “stop,” “not interested,” or hostile opt-out ends the conversation and suppresses further sends to that recipient. Detect canned auto-replies by phrase patterns and exact normalized repeats; first response waits, while three identical copies in a conversation end politely. To accommodate the local simulator’s changing conversation IDs, also count exact repeats per recipient during a short window.

## Fact plans and grounding

A FactPlan is the important boundary between logic and prose:

~~~json
{
  "kind": "recall_due",
  "recipient": "customer",
  "send_as": "merchant_on_behalf",
  "objective": "offer one of the supplied recall slots",
  "claims": [
    {"text": "6-month cleaning recall due 2026-11-12", "source": "trigger.payload"},
    {"text": "Wed 5 Nov, 6pm", "source": "trigger.payload.available_slots[0]"},
    {"text": "Dental Cleaning @ ₹299", "source": "merchant.active_offers"}
  ],
  "cta_kind": "multi_choice_slot",
  "source_citation": null,
  "forbidden_claims": ["medical benefit", "complimentary fluoride", "elapsed months"]
}
~~~

The planner should resolve digest IDs before it composes: research, regulation, and CDE triggers must find a category digest item with that ID. If no match is found, reject the action rather than guessing from the title.

Validation rules:

- sender must be vera for merchant scope and merchant_on_behalf for customer scope;
- any named offer must be active in the merchant context;
- research, CDE, regulation, and supply messages must include their supplied source when the digest has one;
- exact numbers, dates, names, competitors, and prices must be selected facts, not generated values;
- category taboos and unsafe medical/legal claims must be absent;
- rationale must name the actual trigger signal and objective;
- body must be non-empty, concise, and non-identical to a prior body in its conversation;
- first-touch actions receive a template name and template params derived from the same plan.

A practical first implementation is strict allow-list validation for numbers, dates, proper names, offer titles, and citations. If validation fails twice, send the deterministic template only when it needs no missing fact; otherwise return no action.

## Composer

### Deterministic baseline

Implement a small template family for:

- compliance/research/CDE: source + factual finding + offer to provide one artifact;
- performance: supplied metric and window + one grounded diagnosis or next step;
- explicit planning intent: “here is a starter outline” plus one missing operational input;
- customer recall/appointment/trial/refill: identity + real date/slot + one booking or confirmation CTA;
- curiosity/milestone: one question or factual celebration plus a simple artifact.

Templates use category salutation/register and language preference but never fabricate bilingual content for a language unsupported by the team’s templates. English is the contract default; Hindi-English is appropriate when the customer preference or merchant language supports it.

### Optional LLM composition

Send the LLM only the FactPlan, relevant voice fields, and these instructions:

- use every mandatory claim and no unprovided fact;
- use exactly one CTA;
- return JSON with body, cta, and rationale;
- do not expose internal signal names;
- obey taboos and sender surface;
- do not quote case studies.

Use temperature 0 and a short timeout, such as six seconds, inside the 30-second API budget. The output can improve fluency and category voice; it never decides eligibility, priority, recipients, active offers, source citations, or factual content.

### LLM failure fallback

If the request errors, times out, produces invalid JSON, fails validation, or consumes its per-request budget:

1. render the deterministic template from the same FactPlan;
2. validate it;
3. send only if valid; otherwise return an empty action list or end/wait reply as appropriate.

No background composition is useful for a missed tick because late actions are discarded.

## Reply and conversation design

Conversation state captures original trigger kind, recipient, approved fact plan, turn count, inbound normalized messages, auto-reply signatures, and sent body hashes.

| Inbound classification | Response |
|---|---|
| STOP, not interested, abuse with an opt-out | end; record recipient suppression |
| first likely canned auto-reply | wait for a bounded interval |
| repeated canned auto-reply | end after the repeat threshold |
| explicit commitment: yes, go ahead, let’s do it | send the promised artifact or next concrete step immediately; never resume qualification |
| asks for a factual detail | answer only from original plan or latest compatible context |
| asks for more time | wait with a bounded wait_seconds |
| off-topic request | politely state scope and return to the conversation objective, or end if it is no longer useful |
| unclear response | one short clarification tied to the existing CTA, never a generic new pitch |

Store the recipient’s reply timestamp to mark the 24-hour session window. When a reply is received during the session, follow-up bodies can be free-form. Initial actions use template fields.

## FastAPI endpoint behavior

- /v1/context performs schema and size validation, then versioned store update.
- /v1/tick resolves only available trigger IDs and returns before the deadline. It can return zero actions.
- /v1/reply uses the stored conversation plan; unknown conversations should return a safe end rather than invent a context.
- /v1/healthz is local-only and never waits on an LLM.
- /v1/metadata is static configuration.
- /v1/teardown clears all state and returns 200 if the organizer invokes it.

## Proposed project structure

~~~text
bot.py
vera/
  app.py
  schemas.py
  state.py
  clock.py
  resolver.py
  eligibility.py
  policy.py
  planner.py
  composer.py
  validator.py
  replies.py
  templates.py
tests/
  test_context_versions.py
  test_tick_policy.py
  test_grounding.py
  test_replies.py
  test_api.py
docs/
~~~

Keep it in one deployable process. Do not add a frontend, retrieval system, embeddings, a vector database, multiple queues, an agent framework, or microservices: none improve the present scoring problem enough to justify their operational risk.

## Risks this architecture addresses

- Adaptive context injection: context replacement is atomic and all resolution is late-bound.
- Hallucination: facts are selected before prose and validated afterwards.
- Spam: trigger suppression, per-recipient limits, cooldowns, opt-out, and explicit silence policy.
- Conversation replay: one finite-state handler covers auto-reply, intent, refusal, and curveball cases.
- LLM reliability: templates are a complete fallback, not a placeholder.
- 30-second limits: no remote service is needed to decide whether to send.

