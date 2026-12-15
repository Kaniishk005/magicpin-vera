# VERA merchant assistant

VERA is a stateful FastAPI service and static magicpin AI Challenge submission. Its deterministic pipeline resolves category, merchant, customer, and trigger contexts; checks eligibility, consent, contradictions, suppression, and priority; creates a source-tracked FactPlan; composes and validates one grounded message; and atomically persists conversation and anti-spam state in SQLite. Unknown or unsupported cases remain silent.

Canonical repository: https://github.com/Kaniishk005/magicpin-vera

Replies use a deterministic conversation engine for acceptance, decline, questions, objections, modifications, requests for time, auto-replies, hostility, off-topic requests, and opt-out. An optional Groq layer may rephrase first-touch messages from approved FactPlan data only. Groq never chooses whether to send or changes facts, recipient, CTA, consent, priority, or state. Any missing key, timeout, 429, provider error, malformed JSON, or validation failure immediately uses deterministic copy. The complete service works with `VERA_LLM_ENABLED=false`.

## HTTP API

`GET /v1/healthz`, `GET /v1/metadata`, `POST /v1/context`, `POST /v1/tick`, `POST /v1/reply`, and `POST /v1/teardown` implement the supplied challenge contract. Tick output is capped at 20 actions and repeated sends are suppressed.

## Setup and operation

```bash
python -m venv .venv
python -m pip install -r requirements.txt
export VERA_DB_PATH=/tmp/vera/state.sqlite3
export VERA_LLM_ENABLED=false
python -m uvicorn bot:app --host 0.0.0.0 --port 8080 --workers 1
```

Copy the names in `.env.example` into the deployment environment. Final team name, members, contact email, and submission timestamp must be supplied by the submitter. Optional Groq settings are `VERA_LLM_PROVIDER=groq`, `GROQ_API_KEY`, `VERA_LLM_MODEL=openai/gpt-oss-20b`, `VERA_LLM_TIMEOUT_SECONDS=3.5`, and `VERA_LLM_MAX_CALLS_PER_TICK=2`. Never place keys in repository files.

Render deployment is defined in `render.yaml`. It uses one Uvicorn worker, deterministic mode, `$PORT`, and `/tmp/vera/state.sqlite3`. Render's free service filesystem is ephemeral; attach a paid persistent disk at `/var/data` and change `VERA_DB_PATH` to `/var/data/state.sqlite3` if restart persistence is required.

## Static submission and tests

`bot.py` exposes both `app` and `compose(category, merchant, trigger, customer=None)`. Static composition calls the same DecisionEngine and always disables ambient LLM configuration for reproducibility.

```bash
python scripts/generate_submission.py
python -m pip install -r requirements-dev.txt
pytest -q
```

`submission.jsonl` contains 30 rows: 17 grounded sends and 13 explicit silences. Equal context versions are accepted as idempotent no-ops, while lower versions return 409 without mutation. Assumptions: one process owns the SQLite file; free-tier restarts may clear ephemeral state; and unsupported evidence is safer as silence. Additional authoritative booking, hours, inventory, offer-status, and per-purpose consent data would permit more safe actions.
