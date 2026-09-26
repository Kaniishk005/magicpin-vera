# Test strategy

## Goal

Validate correctness before quality: HTTP contract, state replacement, recipient safety, suppression, and reply flow must work before tuning message language. The test suite should use synthetic fixtures derived from the supplied data and must not change dataset or official challenge files.

## Test layers

| Layer | What to prove | Primary checks |
|---|---|---|
| Unit | Pure policy and grounding functions | expiry, consent, fact extraction, kind routing, suppression, CTA, taboos |
| State | Versioned context and conversation durability | equal/lower version behavior, atomic replacements, teardown, concurrent writes |
| API | Endpoint schema and status behavior | valid JSON, 400 malformed input, 409 stale versions, health counts |
| Tick integration | A batch of contexts becomes correct actions | max 20, unique new conversations, correct sender and template fields |
| Conversation | Reply state machine | auto replies, intent handoff, refusal, waiting, curveballs, repetition |
| Local judge | Regression signal | warmup, phase2_short, auto_reply_hell, intent_transition, hostile |
| Deployment | Public service operational behavior | reachable health/metadata, time budget, restart policy, teardown |

## Contract-level API tests

### Context ingestion

1. Accept each of category, merchant, customer, and trigger scopes with a valid payload.
2. Count every loaded scope in healthz.
3. Post a version 1 payload; post version 2 with changed performance; assert every later resolution sees only version 2.
4. Post the same version and a lower version; assert the chosen 409 stale-version compatibility behavior does not mutate state.
5. Reject invalid scope, missing context_id, non-integer version, malformed payload, and payload above 500 KB with 400.
6. Confirm a category update changes a digest-backed next action without changing unrelated fields.

### Tick

1. With no available triggers, return HTTP 200 and actions: [].
2. With active trigger IDs missing in the store, return no action and no server error.
3. With a complete merchant trigger, assert each action has new conversation_id, merchant_id, trigger_id, sender, body, CTA, suppression key, rationale, and first-touch template fields.
4. With a complete customer trigger, assert customer_id is retained and sender is merchant_on_behalf.
5. Assert at most 20 actions and no more than one new conversation per recipient in a tick.
6. Advance simulated now beyond expires_at and assert no action.
7. Run one tick twice with the same suppression key and assert the second returns no duplicate.
8. Verify that now, not server clock, controls expiry and cooldowns.

### Reply

1. For an actioned conversation, append inbound reply and return one of send, wait, or end.
2. Assert send never has an empty body.
3. Assert a hard stop ends and creates recipient suppression.
4. Assert an explicit “let’s do it” follows the promised action rather than a qualification question.
5. Assert a known auto reply waits on first occurrence and ends after the configured repeated signature threshold.
6. Assert no body repeats verbatim in the same conversation.
7. Assert a curveball gets a brief scope-aware response that uses no new unsupported fact.
8. Assert an unknown conversation returns safe end and does not create outbound copy.

## Unit-policy matrix

| Policy | Positive test | Negative/adversarial test |
|---|---|---|
| Category voice | Dentist source message uses clinical allowed terms | Reject guaranteed, cure, miracle, retail hype |
| Offers | Active ₹299 offer may appear | Expired and paused offers never appear |
| Digest lookup | Digest ID resolves to title and source | Missing ID makes trigger ineligible |
| Appointment | Actual time, service, and consent send | Placeholder-only appointment is silent |
| Recall | Exact service, date, and slots send | No recalculated age or invented clinical benefit |
| Refill | Molecules, run-out date, consent, delivery flag send | No dose, brand, price, total, or stock inference |
| Consent | Relevant scope permits send | Promotional-only consent cannot become a medical reminder |
| Placeholder trigger | A low-risk curious ask may send with no claim | Safety, appointment, performance, competitor, milestone, and recall placeholders are silent |
| Conflicting context | Current merchant data supports stated trend | Placeholder perf dip with positive metrics is silent |
| First touch | Template data is included | Follow-up after recipient reply may use free-form body |
| Rationale | Names real trigger fact and objective | Reject rationale that says research while body pitches renewal |

## Canonical corpus tests

Build a fixture loader for expanded data and run the 30 test pairs as a non-hardcoded policy regression. Each test should assert the decision class and factual boundary documented in REQUIREMENTS.md:

- expected sends: T01, T02, T05, T06, T07, T09, T11, T12, T13, T16, T20, T21, T22, T24, T26, T28, and T30;
- expected silence: T03, T04, T08, T10, T14, T15, T17, T18, T19, T23, T25, T27, and T29.

The assertion should not compare full body text. It should check sender, CTA family, selected fact IDs or literal facts, absence of forbidden claims, and a non-empty rationale. This catches accidental hardcoding and makes later wording iteration safe.

## Conversation replay scenarios

### Auto-reply

Start a known conversation, post the same WhatsApp Business reply four times with the same conversation_id, and assert:

1. first detection returns wait;
2. no generic pitch is sent on every canned reply;
3. repeat threshold returns end;
4. no later tick reopens the recipient while suppressed.

Run the same test with four different conversation IDs for one merchant to match the local simulator quirk. This protects the production path and local regression path separately.

### Intent transition

Start a planning or research conversation, post “ok let’s do it, what’s next?”, and assert the reply starts a concrete artifact/action response. Disallow the phrases and semantic pattern of another qualification question.

### Refusal, hostility, and curveball

Post “stop messaging me”, abuse, and an off-scope GST query. Assert end for explicit refusal and a short, polite redirect or end for off-scope requests. No new campaign should be created from the curveball.

## Grounding and language checks

Automated checks should include:

- every numeric token, price, date, named competitor, source, and offer title comes from the fact plan;
- research and regulation messages include a matching digest source;
- body uses the appropriate sender and only one primary CTA;
- known taboo phrases are absent for the category;
- customer messages use language preference where a deterministic template supports it;
- internal fields such as ctr_below_peer_median or generated placeholder are never surfaced verbatim;
- outgoing copy is under a practical WhatsApp readability limit selected by the team;
- rationale agrees with the trigger kind and chosen facts.

Manual review should sample each category and all 25 trigger kinds after any prompt or template change. Check for dentists sounding promotional, pharmacies giving clinical advice, gyms shaming lapse, and restaurants using customer-facing language.

## LLM failure tests

Mock these outcomes:

1. connection timeout;
2. response after the internal composition deadline;
3. invalid JSON;
4. wrong JSON fields;
5. fabricated number or offer;
6. taboo language;
7. duplicate message body;
8. rationale/body mismatch.

For each, assert the deterministic fallback is used only when it validates. If no safe fallback exists, tick returns empty actions and reply returns wait or end as appropriate. Assert healthz remains fast even when the composer is failing.

## Adaptive-context tests

1. Load a category version with one digest, then replace it with a new version carrying a different digest item. Ensure a new trigger uses the new item.
2. Replace merchant performance and ensure later perf messages use the new metrics, not cached text.
3. Push a new merchant plus category and trigger mid-test; assert normal composition works without warmup-only assumptions.
4. Push a customer two simulated minutes before recall_due; assert the customer context is selected and consent is enforced.
5. Update a context during a conversation; assert a reply preserves its original planned facts unless the merchant explicitly asks for the updated subject.

## Local simulator runbook

The local simulator is useful but incomplete. Start the bot locally, configure its BOT_URL, then run:

~~~text
python judge_simulator.py
~~~

Run warmup, phase2_short, auto_reply_hell, intent_transition, hostile, then full_evaluation. Record per-scenario latency and LLM score trend, but do not use full_evaluation as the sole customer-flow test: it never pushes customers before scoring customer actions.

The simulator’s 15-second client timeout is stricter than the official 30-second timeout. Treat a 15-second local failure as a release blocker.

## Deployment smoke test

Before submitting:

1. Deploy a single process with public HTTPS endpoint.
2. Check GET /v1/healthz and GET /v1/metadata from outside the host.
3. Load all 255 warmup contexts and assert health counts exactly match 5/50/200/0.
4. Measure p95 for context, tick, and reply under ten requests/second; aim well under 15 seconds.
5. Execute a small tick/reply scenario, then confirm conversation and suppression rows exist.
6. Invoke teardown and confirm no context, conversation, or suppression state remains.
7. Verify LLM quota, request timeout, and deterministic fallback using a forced provider failure.
8. Re-run healthz three times after all tests.

## Release gates

Do not submit until all are true:

- API schema and status tests pass.
- All canonical decision-class tests pass without matching on test IDs.
- No factual grounding, taboo, duplicate, or sender mismatch is found in the manual sample.
- Replay tests end auto-reply and opt-out conversations correctly and action explicit intent.
- LLM failure tests preserve valid endpoint responses.
- A cold deployment passes the 255-context warmup and public health check.

