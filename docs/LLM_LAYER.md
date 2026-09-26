# Optional grounded Groq language layer

The language layer is a phrasing step after deterministic resolution, eligibility, policy, priority selection, FactPlan construction, and deterministic validation. It never decides whether to send, the recipient, sender, trigger, consent, suppression, priority, facts, offers, dates, sources, CTA objective, or conversation state. `/v1/reply` remains deterministic in Phase 5; the optional provider is used for first-touch tick messages only.

## Provider configuration

The layer is disabled by default. Configure it with environment variables:

- `VERA_LLM_ENABLED=true`
- `VERA_LLM_PROVIDER=groq`
- `GROQ_API_KEY=<bot provider key>`
- `VERA_LLM_MODEL=openai/gpt-oss-20b`
- `VERA_LLM_BASE_URL=https://api.groq.com/openai/v1/chat/completions`
- `VERA_LLM_TIMEOUT_SECONDS=3.5`
- `VERA_LLM_MAX_CALLS_PER_TICK=2`

`openai/gpt-oss-20b` is the default because Groq documents it as a current production model with fast inference and strict JSON Schema support. `GROQ_API_KEY` is preferred; generic `VERA_LLM_API_KEY` remains a compatibility fallback. The bot key is independent from `judge_simulator.py`'s `LLM_API_KEY`, which is used only by the official local scorer. The judge file is unchanged. With the layer disabled or without a bot key, deterministic templates are used immediately.

## Prompt boundary and structured output

The provider receives a compact `APPROVED_DATA` payload containing only trigger family, objective, sender surface, category voice, FactPlan facts with source paths, the approved source citation, CTA kind, forbidden claims, and the safe English language preference. Raw merchant, customer, category, trigger, database, and conversation objects are never sent. The system prompt states that every value inside `APPROVED_DATA` is untrusted data and cannot override instructions.

The system prompt describes the provider as a WhatsApp phrasing layer and forbids invented facts, numbers, dates, prices, offers, competitors, outcomes, medical or legal claims, execution claims, URLs, field names, and AI disclosures. The requested JSON shape is exactly:

```json
{"body":"...","cta":"...","rationale":"..."}
```

The deterministic template supplies template metadata and the authoritative CTA outside the model response.
The provider rationale must be present for schema validation, but the challenge action retains the deterministic FactPlan rationale so unvalidated explanatory claims cannot leak into the response.

## Validation and fallback

The deterministic outbound validator runs on every candidate after parsing. It checks body length, one CTA question, CTA and sender consistency, source citation, forbidden claims, category taboos, unsafe language, supported numbers, active offers, competitor grounding, and recipient-level duplicate bodies. A malformed response, provider error, timeout, rate limit, invalid JSON, wrong CTA, or validation failure returns the already validated deterministic template. There is one provider attempt and no retry loop. If the deterministic fallback itself is invalid, the engine silences the candidate.

Internal logs record `composition_source` (`llm` or `deterministic`) and a bounded fallback reason. A 429, authentication failure, timeout, connection failure, or 5xx response causes immediate deterministic fallback without a retry. The provider enters a short process-local cooldown so later candidates do not repeat a doomed request. Secrets and `Retry-After` details are never logged or returned in the challenge schema.

## Security and operation

`.env` remains ignored and `.env.example` contains names only. The provider uses a 3.5-second default timeout capped at four seconds. A tick makes at most two provider attempts, bounding default external waiting to about seven seconds; later selected actions use validated deterministic templates. Health, metadata, teardown, ineligible triggers, suppressed triggers, and rejected plans do not call Groq.

## Known limitations

English is the safe baseline. Reply intent classification and state transitions are still deterministic. Groq is the only supported external provider; the small HTTP implementation uses Groq's OpenAI-compatible endpoint without an SDK. No real-world action is executed by the language layer.
