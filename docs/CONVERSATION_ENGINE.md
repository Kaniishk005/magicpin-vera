# Deterministic Conversation Engine

## Scope

`POST /v1/reply` continues conversations created by the deterministic tick engine. It uses the persisted conversation and historical FactPlan; it does not call an external model and does not claim to execute bookings, payments, deliveries, registrations, campaigns, or account changes.

The reply pipeline is:

1. Resolve the conversation and check recipient identity, role, turn sequence, and timestamp.
2. Return a cached response for an exact duplicate inbound request.
3. Classify the normalized message with explicit phrase precedence.
4. Apply the finite-state transition and CTA-specific handler.
5. Build a short reply from the historical FactPlan.
6. Validate grounding, numbers, safety, taboos, repetition, and objective consistency.
7. Atomically store the inbound turn, outbound response when present, body hash, resulting state, deferral, or opt-out.

Unknown conversations end safely. The only defensive exception is a recognized auto-reply signature, which is counted by recipient so the supplied simulator's changing conversation IDs do not cause repeated pitches.

## Intent taxonomy

The classifier supports:

| Intent | Representative high-precision signals |
|---|---|
| `STOP` | stop messaging, unsubscribe, opt out, never contact me |
| `DECLINE` | no thanks, not interested, I'll pass |
| `ACCEPT` | yes, go ahead, let's do it, sounds good, what's next |
| `QUESTION` | explicit question mark or factual question prefix |
| `OBJECTION` | too expensive, already tried, how will this help |
| `MODIFY` | shorter, use the second slot, focus on calls, checklist instead |
| `MORE_TIME` | later, tomorrow, give me an hour, busy now |
| `AUTO_REPLY` | thank you for contacting, business hours, our team will respond |
| `HOSTILE` | useless, spam, bothering me, abusive phrases |
| `OFF_TOPIC` | GST filing, tax, weather, unrelated coding or travel requests |
| `UNCLEAR` | anything that cannot be classified with high confidence |

Normalization applies Unicode apostrophe normalization, case folding, punctuation reduction, time-token normalization, and whitespace collapse. Explicit STOP wins over hostility. Auto-reply patterns are evaluated before generic positive words. Objections are evaluated before acceptance so phrases such as “yes, but this is too expensive” do not become false commitments.

## State machine

The database uses these states:

- `active`: the OPEN state created by a proactive action;
- `waiting`: the recipient asked for time or an automated response was detected;
- `committed`: explicit intent advanced to a concrete grounded next step;
- `ended`: the objective is closed;
- `opted_out`: a hard stop was recorded and future proactive messages are blocked.

Core transitions are:

| Current state | Intent | Result |
|---|---|---|
| active/waiting | STOP | opted_out + end |
| active/waiting | DECLINE | ended + end |
| active/waiting | MORE_TIME | waiting + wait |
| active/waiting | ACCEPT | committed + concrete send, or active when slot choice is still missing |
| active/waiting | QUESTION | grounded answer + active |
| active/waiting | MODIFY | grounded revision; committed only when the requested next step is complete |
| any nonterminal state | HOSTILE | ended + end |
| ended | any non-STOP input | remain ended + end |
| any stored state | STOP | opted_out + end |

An ended conversation cannot be reopened. A committed conversation does not repeat the same next step on another acceptance. At inbound turn five, the conversation ends unless a STOP must first be honored as an opt-out.

## CTA-specific handlers

`multi_choice_slot` accepts only labels or times present in the historical `slots` fact. “First” and “second” map to supplied list positions. An unsupported time produces the saved options and never creates a slot. Selecting a valid option records conversational intent while explicitly stating that the merchant must still confirm and that no booking occurred.

Binary and open-ended acceptance routes by trigger family:

- planning intent returns a bounded outline while leaving unsupported pricing and terms open;
- regulation, supply, and performance triggers return grounded checklists;
- research and CDE return the saved title, source, credits, or fee;
- renewal and verification return factual next steps and disclaim external execution;
- seasonal, festival, IPL, milestone, review, competitor, dormancy, and win-back replies use only their saved facts;
- customer replies acknowledge interest without claiming a booking, charge, medicine reservation, or delivery.

QUESTION selects a fact only when the requested source, date, slot, price, offer, competitor, or credit exists in the snapshot. Unknown factual questions receive a direct “I won't guess” response. MODIFY supports supplied slots, shorter variants, compatible checklist requests, and a calls focus only when `metric=calls` is saved. Unsupported modifications are declined without invented data.

OBJECTION uses a saved price or evidence when available, explicitly avoids ROI or outcome promises, and otherwise ends. DECLINE and HOSTILE never trigger a new pitch. OFF_TOPIC states the saved scope once and ends on repetition. UNCLEAR allows one CTA-specific clarification and then ends.

## Auto-reply behavior

Auto-reply text is normalized and hashed. Counts are stored per conversation through classified turns and defensively per recipient/signature in a 24-hour simulated-time window.

- first identical auto-reply: wait 3,600 seconds;
- second: wait 86,400 seconds;
- third: end.

No marketing body is sent in response to an auto-reply. Recipient-level counting also handles the local simulator's `conv_auto_1`, `conv_auto_2`, and similar changing IDs.

## Opt-out and waiting

A hard STOP atomically records the inbound turn, moves the conversation to `opted_out`, clears any deferral, and inserts a durable recipient opt-out. The Phase 3 eligibility engine checks this record, so later triggers for that recipient remain silent.

MORE_TIME produces bounded waits: explicit minutes or hours are clamped between 300 and 86,400 seconds, “tomorrow” uses 86,400, “an hour” uses 3,600, and an unspecific “later” uses 7,200. `resume_at` is calculated from `received_at` through the simulated clock and persisted in `deferred_state`.

## Grounding and validation

Conversation replies use the immutable FactPlan stored when the proactive action was created. Later merchant or category context updates do not rewrite historical claims. The reply validator checks:

- non-empty send body and length;
- numbers, dates, and prices against fact values and raw values;
- category taboo and unsafe clinical/legal phrases;
- unsupported execution claims and links;
- verbatim outbound repetition within the conversation;
- rationale agreement with the classified intent.

A failed send validation becomes a safe end and stores no outbound body. Every successful outbound response receives a body hash.

## History, retries, and malformed turns

The initial proactive message is turn one. Each known inbound reply and optional outbound response is stored with role, turn number, timestamp, classification, resulting state, body hash, auto-reply signature, and serialized response. An exact replay of the same role and turn returns the stored response without adding another turn. Different content under an existing turn number, a skipped turn, a wrong recipient/role, or a timestamp preceding stored state returns a safe end without mutating the conversation.

## Replay behavior and limitations

The deterministic replay behavior is:

- auto-reply hell: wait, wait, end;
- intent transition: explicit commitment immediately produces the saved objective's concrete next step without generic qualification;
- hostile: end without a pitch; hostile text containing STOP also opts out;
- off-topic: state the scope once without answering the unrelated question.

Known limitations are intentional for this phase. Classification is phrase-based, supported modifications are bounded, replies are English-first, and the engine cannot execute real-world actions. An optional language layer may later phrase an already validated reply plan, but deterministic state transitions and fact selection must remain authoritative.
