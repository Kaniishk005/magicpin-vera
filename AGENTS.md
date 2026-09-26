# Engineering rules

## Priority

1. API correctness
2. Decision quality
3. Factual grounding
4. Suppression and anti-spam
5. Specificity
6. Category and merchant fit
7. Conversation continuity
8. Reliability
9. Simplicity

## Rules

- Deterministic logic decides whether to send.
- Deterministic logic selects factual claims.
- An LLM may later phrase approved claims.
- Never fabricate merchant, customer, trigger, or category facts.
- Silence is preferable to unsupported messaging.
- Never modify official challenge files, dataset, expanded data, examples, or the judge simulator.
- Always run relevant tests after meaningful changes.
- Optimize for the 24-hour deadline.
- Avoid unnecessary infrastructure.
- Use simulated request time for business decisions and wall time only for uptime, request timing, and logging.
- Preserve compatibility with the documented HTTP contract and record choices where official material conflicts.

