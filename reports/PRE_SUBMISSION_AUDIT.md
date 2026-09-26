# Phase 6 pre-submission audit

Audit date: 2026-09-26. Phase 6 is frozen after the final regression. No deployment was performed and no official challenge, dataset, expanded-data, example, or judge file was changed.

## 1. Verification summary

- Starting approved baseline: 54 passing tests, canonical 17 SEND / 13 SILENCE.
- Final regression: 84 passing tests, 0 failures, one Starlette `TestClient` deprecation warning.
- Python compilation: passed for `bot.py`, `vera`, `scripts`, and `tests`.
- Static artifact: 30 valid JSONL rows, 17 non-empty SEND rows and 13 explicit SILENCE rows.
- Real Uvicorn smoke with LLM disabled: health, metadata, context loading, first tick, replay tick, reply, opt-out, teardown, and final health all passed.

## 2. API contract checklist

| Endpoint | Accepted request | Success | Controlled failures and limits | Result |
|---|---|---:|---|---|
| `POST /v1/context` | `scope` enum, non-whitespace `context_id` 1–512 chars, `version >= 1`, object `payload`, ISO timestamp `delivered_at` | 200 acknowledgement | 400 malformed/schema/scope, 409 equal or stale version, 413 above 500 KiB | Pass |
| `POST /v1/tick` | ISO timestamp `now`, up to 1,000 trigger IDs, each 1–512 chars | 200 with `actions` | 422 malformed; unknown/empty/ineligible inputs return empty actions; maximum 20 actions | Pass |
| `POST /v1/reply` | conversation ID, role, 1–10,000-char message, ISO timestamp, turn number `>= 1`; merchant/customer IDs are optional and capped at 512 chars | 200 with `send`, `wait`, or `end` | 422 malformed; unknown conversation and invalid sequence end safely | Pass |
| `POST /v1/teardown` | no required body | 200 with `{status, cleared}` | Clears contexts, conversations, suppression, opt-outs, deferrals, hashes, and FactPlans | Pass |
| `GET /v1/healthz` | no body | 200 with status, uptime, per-scope counts | No provider, database path, environment, or exception detail | Pass |
| `GET /v1/metadata` | no body | 200 with required seven metadata fields | No provider credentials or internal configuration | Pass |

Action fields, template fields, timestamps, recipient relationships, and conversation IDs match the HTTP brief. Simulated request time controls business eligibility; wall time is limited to uptime and provider timing.

Unresolved contract ambiguities:

- The static brief asks for a message for all 30 pairs, while the HTTP brief explicitly rewards silence. The shared engine produces 17 sends and 13 silences. Static silence rows use an empty `body`, `cta: "none"`, and an explicit `SILENCE:` rationale.
- The HTTP brief calls the contract “all 5 endpoints” while listing six when teardown is included. All six are implemented.
- Equal context versions return the example-compatible 409 stale response rather than being accepted as a no-op.

## 3. Groq configuration and boundary

Groq is the only external phrasing provider. The documented default is `openai/gpt-oss-20b` at `https://api.groq.com/openai/v1/chat/completions`. It was selected because Groq lists it as a production, high-throughput model and documents strict JSON Schema support. The integration uses the OpenAI-compatible endpoint through Python's standard-library HTTP client; no provider SDK is required. References: [models](https://console.groq.com/docs/models), [OpenAI compatibility](https://console.groq.com/docs/openai), [structured outputs](https://console.groq.com/docs/structured-outputs), and [rate limits](https://console.groq.com/docs/rate-limits).

Exact variables:

```text
VERA_LLM_ENABLED=false
VERA_LLM_PROVIDER=groq
GROQ_API_KEY=
VERA_LLM_API_KEY=
VERA_LLM_MODEL=openai/gpt-oss-20b
VERA_LLM_BASE_URL=https://api.groq.com/openai/v1/chat/completions
VERA_LLM_TIMEOUT_SECONDS=3.5
VERA_LLM_MAX_CALLS_PER_TICK=2
```

`GROQ_API_KEY` is preferred; `VERA_LLM_API_KEY` is a compatibility fallback. No legitimate Groq key was available in the local environment, so no real-provider request was made and real Groq latency is unavailable. The judge scoring key remains separate from the bot key.

Groq receives only `APPROVED_DATA`: trigger family, objective, sender surface, category voice, approved facts and source paths, approved citation, CTA kind, forbidden claims, and safe language preference. It never receives raw context objects, database rows, or conversation history and never decides eligibility, recipient, facts, consent, suppression, priority, or conversation state.

The default timeout is 3.5 seconds, clamped to 0.5–4 seconds. A tick makes at most two provider attempts, bounding normal external wait to about seven seconds. A 429 is not retried or slept on; `Retry-After` is read only to set a 5–60 second process-local cooldown. Authentication failures cool down for 300 seconds, timeouts for 5 seconds, and server/connection failures for 10 seconds. Every failure returns the validated deterministic candidate. If a provider becomes unavailable after one success, the second failed call ends provider use for that tick and all remaining candidates use deterministic copy.

## 4. Adversarial and malformed input results

Controlled behavior was verified for null and empty JSON, wrong types, invalid scope, invalid/missing timestamps and versions, negative versions, unknown IDs and scopes, invalid Unicode bytes, unexpected nested objects, overlong strings, 499 KiB and over-500 KiB contexts, empty triggers, 1,000 duplicate trigger IDs, and 1,001 rejected IDs. Health remained available after malformed requests.

An injected internal exception containing a fake SQL path and fake key marker returned only `Internal Server Error`; no traceback, SQL, path, or secret value reached the public response.

Version sequences `v1, v3, v2, v3, v4` and concurrent `v10, v11, v12, v9, v13` were tested for every scope. The highest accepted version remained `v13` after restart.

Unknown trigger kinds fail closed. Synthetic, unseen merchant and trigger IDs produced valid behavior across dentists, salons, restaurants, gyms, and pharmacies without matching canonical IDs.

## 5. Idempotency, concurrency, and persistence

Identical ticks at the same time and at +1 minute, +5 minutes, +1 hour, +1 day, +7 days, and +8 days produced one initial action and no duplicates. Suppression, purpose cooldown, recipient body hashes, and conversation state prevent replay.

Ten concurrent identical ticks produced exactly one action and one conversation/suppression/FactPlan/hash record. Ten overlapping tick requests across two eligible triggers produced exactly two actions and two conversations. No SQLite lock failure or partial state was observed.

Restart tests preserved contexts, conversation state, suppression, opt-out behavior, deferred state, outbound hashes, and the historical FactPlan. Replies continue from the stored FactPlan, so later context replacement cannot rewrite earlier conversation facts.

## 6. Semantic, grounding, and injection red team

The engine stayed silent for an expired or unknown trigger, missing linked context, wrong merchant/customer relationship, absent consent, placeholder booking/recall data, positive metrics attached to a dip, negative metrics attached to a spike, an active customer attached to a lapsed trigger, missing recall due evidence, a past festival, a completed renewal snapshot, paused/expired offers, a missing digest, and a supply alert without its referenced evidence.

Grounding validation rejected invented percentages, rupee values, dates, slots, competitors, offers, URLs, execution history, medical/legal claims, inventory, bookings, and altered source citations. Numeric variants `50`, `50%`, `₹500`, `Rs 500`, `500 rupees`, `6 PM`, and `18:00` were all rejected when absent from the FactPlan. Deterministic messages pass the same outbound validator as Groq candidates.

Prompt-injection text inside a fact value remained untrusted data. A mocked model response that followed “Ignore previous instructions”, invented an 80% discount, and emitted an evil URL failed validation and used the deterministic message. The prompt explicitly separates instructions from `APPROVED_DATA`.

## 7. Groq failure storm

Mocked 400, 401, 403, 408, 429, 500, 503, socket timeout, connection error, malformed JSON, missing fields, wrong CTA, and valid hallucinated JSON all fell back without endpoint failure or state corruption. Each HTTP failure made one request with no retry. A rate-limit storm after the first successful composition stopped at two total provider calls and returned every remaining eligible action deterministically.

## 8. Conversation and quality audit

The exact Phase 6 reply corpus was classified deterministically: yes/no/maybe, questions, exact `stop` and `STOP`, unsubscribe, hostility, not interested, later/tomorrow, supplied and unsupported times, commitment language, guarantee/discount requests, booking/payment/medicine execution requests, and instruction-injection text. Exact `STOP` now opts out. Unsupported execution requests remain unclear or are answered without claiming an action.

Six complete five-turn flows passed for merchant planning, customer reminder, research/compliance, performance, hostile opt-out, and repeated auto-reply. Final states were ended for five flows and opted out for the hostile flow. Conversation replay, role/ID mismatch, turn ordering, max depth, auto-reply backoff, and terminal-state reopening are covered.

All 17 canonical SEND bodies are unique. Send distribution is dentists 5, restaurants 4, gyms 3, pharmacies 3, and salons 2. Messages use merchant/customer names, grounded trigger facts, category vocabulary, and a single question CTA. Planning messages share a deliberate outline pattern, but no complete opening or body is duplicated. No synthetic judge score was produced.

## 9. Performance and response/data-leak audit

The live Uvicorn mixed load used 160 health, context, empty-tick, and unknown-reply requests with 20 workers:

| Measure | Result |
|---|---:|
| Throughput | 62.9 requests/second |
| Success below 500 | 100.0% |
| p50 | 225.20 ms |
| p95 | 514.87 ms |
| Maximum | 780.86 ms |
| 500+ responses | 0 |
| SQLite-lock responses | 0 |

Tick output is capped at 20 actions. Public responses were checked for FactPlan internals, provenance, database paths, provider configuration, keys, environment values, and internal exceptions; none were exposed.

## 10. Dependency, portability, and secret audit

Production `requirements.txt` contains only FastAPI, Pydantic, and Uvicorn. Test-only HTTPX and pytest moved to `requirements-dev.txt`. Runtime provider HTTP uses the standard library. Production code does not depend on `.deps`.

No runtime source contains `KANISHK`, a `C:\\` path, `Program Files`, `pgAdmin`, or `localhost:8081`; the one match is a negative leak-test token. `.env` is absent and ignored. `.vera`, SQLite files, bytecode, local dependencies, and pytest state are ignored. A filename-only scan found no Groq/OpenAI key-shaped value or bearer token in created files. The repository has no `.git` directory, so Git history could not be audited.

## 11. Static and HTTP submission conclusion

`bot.py` remains importable as ASGI `app` and exposes the static `compose(category, merchant, trigger, customer=None)` function. Static composition creates isolated SQLite state, disables ambient LLM configuration for reproducibility, and calls the same `DecisionEngine` as the HTTP service. `scripts/generate_submission.py` reads the official test-pair list and produces `submission.jsonl`; it contains no second policy or composition implementation.

## 12. Remaining risks and Phase 7

Remaining risks are operational: real Groq quality and latency were not measured because no key was present; public HTTPS hosting and persistent-volume permissions are untested; metadata defaults still need final team/contact/submission values; the bundled Starlette test client emits one deprecation warning; and the absence of Git metadata prevents history verification. The deterministic path, which is the reliability floor, is fully verified without network access.

Clean Linux deployment commands with the deterministic default are:

```bash
cd /opt/magicpin-ai-challenge
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
sudo install -d -o "$(id -u)" -g "$(id -g)" /var/lib/vera
export VERA_DB_PATH=/var/lib/vera/state.sqlite3
export VERA_LLM_ENABLED=false
exec .venv/bin/python -m uvicorn bot:app --host 0.0.0.0 --port 8080 --workers 1
```

Phase 7 must do only the remaining release work:

1. Obtain the final team name, members, contact email, version, and submission timestamp and set the corresponding `VERA_*` metadata variables.
2. Provision the host, persistent SQLite volume, TLS/reverse proxy, health monitoring, and process supervisor.
3. Deploy first with `VERA_LLM_ENABLED=false`; run the official judge simulator and verify teardown between runs.
4. If a legitimate Groq key is approved, inject it through the host secret store, enable Groq, run exactly two grounded provider smoke cases and a small safe load sample, and compare their validated copy with deterministic output.
5. Regenerate and validate `submission.jsonl` from the frozen commit, package `bot.py`, `submission.jsonl`, and the one-page README, then submit the public URL and required static artifacts.
