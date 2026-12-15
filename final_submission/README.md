# VERA merchant assistant

Repository: https://github.com/Kaniishk005/magicpin-vera. The official submission requires a public base URL; this bundle has not been deployed from the final commit.

VERA joins four versioned contexts: category supplies voice, digest and domain boundaries; merchant supplies identity, performance, offers and history; trigger supplies the reason to act now; optional customer supplies recipient, consent, language and relationship. A deterministic engine checks eligibility, contradictions, consent, priority and suppression before constructing source-tracked facts. It composes one grounded CTA and validates numbers, offers, citations and recipient. When evidence is insufficient, it remains silent. SQLite holds contexts and conversation state; equal context versions are no-ops, newer versions replace atomically, and repeated sends are suppressed.

`bot.py` exports `compose(category, merchant, trigger, customer=None)` and the FastAPI `app`. The HTTP contract is `POST /v1/context`, `/v1/tick`, `/v1/reply`, and `GET /v1/healthz`, `/v1/metadata`; `/v1/teardown` clears challenge state. `submission.jsonl` is generated from `compose` and has 30 unique rows (17 sends, 13 silences). Replies use saved facts to handle interest, questions, modifications, waiting, rejection, auto-replies and opt-out without claiming external execution.

Tradeoffs: deterministic copy and a single SQLite worker favor reliability and auditability over unconstrained prose. An optional provider can phrase approved facts, but the service runs with `VERA_LLM_ENABLED=false`; no provider score was measured. More authoritative booking availability, inventory, offer terms, campaign history and per-purpose consent would enable more specific safe actions.

Start with Python 3.12+:

```bash
python -m pip install -r requirements.txt
export VERA_DB_PATH=/var/data/state.sqlite3
export VERA_LLM_ENABLED=false
python -m uvicorn bot:app --host 0.0.0.0 --port "${PORT:-8080}" --workers 1
```

On Windows, set the variables with your shell's syntax. Copy variable names from `.env.example`; set team identity and submission timestamp in the deployment environment, never in the repository. `render.yaml` defines startup, `$PORT` and `/v1/healthz`, but its free plan and `/tmp` database do not ensure availability or restart persistence. Before submission, use an authorized non-suspending instance with a persistent disk, change `VERA_DB_PATH` to the disk mount, deploy the final commit, and verify cold health under the judge's five-second timeout. No hosting purchase or deployment is included in this bundle.
