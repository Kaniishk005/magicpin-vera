# Deterministic Decision Engine

## Purpose

`POST /v1/tick` uses a deterministic, fail-closed pipeline. No external model chooses recipients, claims, offers, or timing. Every outbound claim is selected from the latest stored category, merchant, customer, trigger, or referenced digest context.

The pipeline is:

1. Resolve the trigger and its merchant, category, optional customer, and referenced digest item.
2. Reject broken relationships and unsupported trigger kinds.
3. Apply trigger-family eligibility, consent, contradiction, expiry, opt-out, suppression, and active-conversation checks.
4. Rank eligible candidates with a stable priority formula.
5. Select at most one action per recipient and at most 20 actions per tick.
6. Build a fact plan that records each selected value and source path.
7. Render a deterministic first-touch template.
8. Validate grounding, source attribution, offer status, forbidden language, numeric support, CTA shape, and body repetition.
9. Atomically persist the conversation, fact-plan snapshot, body hash, and suppression record only after validation succeeds.

Any failed step produces silence for that candidate and writes no outbound state.

## Resolution and provenance

The resolver always reads the latest accepted context version from SQLite. It verifies:

- the trigger payload ID matches the requested context ID;
- the referenced merchant exists and its payload ID matches;
- the merchant category exists and matches `category_slug`;
- a trigger-level category, when present, agrees with the merchant category;
- customer triggers reference an existing customer belonging to the same merchant;
- the trigger scope matches the registered policy;
- required `top_item_id`, `digest_item_id`, or `alert_id` values resolve in the latest category digest.

The planner stores facts as `name`, rendered `value`, original `raw_value`, and `source_path`. Digest-based policies also store and render the exact source citation. Only merchant offers whose status is `active` may enter a plan.

## Policy matrix

| Trigger kind | Required evidence | Additional gate | Priority family |
|---|---|---|---|
| `supply_alert` | molecule, batches, manufacturer, digest alert | cited digest item | critical |
| `regulation_change` | deadline, digest item | cited digest item | critical |
| `active_planning_intent` | intent topic, merchant message | no placeholder | explicit intent |
| `renewal_due` | days, plan, amount | no placeholder | operational |
| `perf_dip` | metric, negative delta, window, baseline | direction consistent | operational |
| `chronic_refill_due` | molecules, run-out date | `refill_reminders` consent | customer immediate |
| `recall_due` | service, due date, available slots | `recall_reminders` consent | customer immediate |
| `appointment_tomorrow` | appointment time | `appointment_reminders` consent | customer immediate |
| `customer_lapsed_hard` | elapsed days and matching hard-lapse state | `winback_offers` consent | customer re-engagement |
| `trial_followup` | trial date and session option | program-update consent | customer re-engagement |
| `wedding_package_followup` | wedding date, trial date, next step | bridal-follow-up consent | customer re-engagement |
| `customer_lapsed_soft` | matching soft-lapse state | promotional or win-back consent | customer re-engagement |
| `winback_eligible` | expiry age and negative performance delta | direction consistent | merchant recovery |
| `gbp_unverified` | false verification state and path | merchant identity also unverified | merchant recovery |
| `review_theme_emerged` | theme, count, trend | concrete facts | merchant recovery |
| `competitor_opened` | competitor and at least one concrete detail | no placeholder | merchant recovery |
| `ipl_match_today` | match, time, city | concrete same-day signal | timely opportunity |
| `cde_opportunity` | credits, fee, digest item | cited digest item | sourced opportunity |
| `research_digest` | digest reference | cited digest item | sourced opportunity |
| `perf_spike` | metric, positive delta, window | direction consistent | sourced opportunity |
| `category_seasonal` | season and trends | no placeholder | sourced opportunity |
| `seasonal_perf_dip` | metric, negative delta, window, seasonal flag | direction consistent | informational |
| `milestone_reached` | metric, current value, target | no placeholder | informational |
| `dormant_with_vera` | inactivity age and previous topic | no placeholder | low priority |
| `festival_upcoming` | event, date, time-to-event, category relevance | category match; low-urgency events over 90 days away are deferred | low priority |
| `curious_ask_due` | none beyond valid merchant graph | a low-risk placeholder may become one grounded question | low priority |

Placeholder status is not a universal rejection. A placeholder is allowed only when the policy can still produce a useful message from verified context. This applies to a restrained `curious_ask_due` and to a soft-lapse trigger whose customer state and consent independently establish eligibility. Event reminders, refill alerts, performance claims, competitor claims, and milestones require their concrete trigger facts.

## Consent and contradictions

Customer sends require an `opted_in_at` value and a purpose-specific scope. Generic promotional consent cannot authorize an appointment, refill, recall, trial, or bridal message. A durable recipient opt-out always blocks a send.

The engine rejects hard/soft lapse triggers that conflict with the latest customer lifecycle state. It rejects dips with non-negative deltas, spikes with non-positive deltas, merchant win-back signals with non-negative performance changes, and unverified-profile triggers when the merchant is already verified. Festival triggers must list the merchant category as relevant.

## Priority and deterministic ties

Eligible candidates receive:

`base family priority + urgency × 20 + required evidence × 3 + intent/customer/expiry bonuses`

The family base values put safety and deadlines first, then explicit merchant intent, operational issues, customer immediacy, recovery opportunities, sourced insights, and low-priority prompts. The engine sorts by descending score, ascending expiry, then ascending trigger ID. This makes ties independent of input and file order.

The first selected candidate claims its recipient for that tick. Customer IDs and merchant IDs are separate recipients. The engine stops at 20 actions.

## Suppression and state lifecycle

Eligibility checks the trigger suppression key, recipient opt-out, previous body hashes, and live `active` or `waiting` conversations. Expiry comparisons use `TickRequest.now`, including suppression expiry; wall-clock time is not used for business decisions.

An ended conversation also creates a seven-day purpose cooldown for the same recipient and objective. The cooldown uses simulated time and blocks a newly worded message from bypassing duplicate-body protection.

Persistence happens in one `BEGIN IMMEDIATE` transaction. The transaction rechecks live conversation, suppression, and body-hash state before it inserts anything, preventing concurrent ticks from creating duplicate actions. It then inserts the active conversation, fact-plan snapshot, suppression record, and outbound body hash together. A failed or rejected candidate creates none of these rows.

The Phase 4 deterministic conversation engine now continues known conversations from this persisted snapshot. Unknown conversations still end safely, and tick behavior remains independent of reply composition. See `docs/CONVERSATION_ENGINE.md`.

## Output validation

Every rendered action must have:

- a non-empty body of at most 1,000 characters;
- exactly one question and a policy-matching CTA;
- a deterministic first-touch template name and non-empty parameters;
- a rationale naming the trigger kind;
- the exact source citation for digest-backed messages;
- no category taboo or policy-forbidden phrase;
- no inactive offer title;
- no number absent from the fact plan;
- no previously sent body hash for the same recipient.

Validation is the last step before the atomic commit. The public response is built from the same validated plan and message that are persisted.

## Regression coverage

The canonical regression loads each of the 30 official test pairs through the HTTP context contract and verifies the approved 17-send/13-silence split. Adversarial coverage verifies expired and unknown triggers, missing or mismatched relationships, opt-out, active and expired suppression, repeated ticks, inactive offers, missing digest items, performance contradictions, customer placeholders and consent, multiple triggers for one recipient, the 20-action cap, deterministic ties, mixed simulated-time expiry, active conversations, and absence of state writes for rejected candidates.
