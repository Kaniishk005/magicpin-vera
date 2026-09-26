# Final submission report

Report date: 2026-09-26. Phase 7 local release preparation is complete. Public deployment remains blocked by missing authenticated hosting and Git-provider access.

## 1. Public deployment URL

Not available. No deployment was claimed or simulated.

## 2. Deployment platform

Render native Python web service, Singapore region, selected for its FastAPI support, managed public HTTPS, `$PORT` support, health checks, and Blueprint configuration. `render.yaml` is ready. Render deployment requires a connected Git repository and authenticated Render account; neither is available in this environment.

Render's free web service has an ephemeral filesystem and may restart or spin down. A paid persistent disk can be mounted at `/var/data`, with `VERA_DB_PATH=/var/data/state.sqlite3`. The prepared free baseline uses `/tmp/vera/state.sqlite3` and is suitable only when restart persistence is not required during the judge window.

## 3. Production configuration excluding secrets

```text
runtime=python 3.12
region=singapore
plan=free
workers=1
VERA_DB_PATH=/tmp/vera/state.sqlite3
VERA_LLM_ENABLED=false
VERA_LLM_PROVIDER=groq
VERA_LLM_MODEL=openai/gpt-oss-20b
VERA_LLM_TIMEOUT_SECONDS=3.5
VERA_LLM_MAX_CALLS_PER_TICK=2
VERA_MODEL=deterministic-foundation
VERA_APPROACH=stateful FastAPI with deterministic decision pipeline
VERA_VERSION=1.0.0
```

Startup command:

```text
python -m uvicorn bot:app --host 0.0.0.0 --port $PORT --workers 1
```

The following values must be supplied without invention: `VERA_TEAM_NAME`, `VERA_TEAM_MEMBERS`, `VERA_CONTACT_EMAIL`, and `VERA_SUBMITTED_AT`.

## 4. Groq decision

Disabled for the deployment baseline. No legitimate `GROQ_API_KEY` was present, so no real-provider smoke was possible. Deterministic operation requires no bot or judge key and remains the final recommendation until two real grounded Groq checks demonstrate reliable latency and better validated copy.

## 5. Endpoint smoke results

Public results are unavailable because no public service exists. The packaged `final_submission` service passed the exact local protocol through the unmodified judge simulator's `BotClient`:

| Check | Result |
|---|---|
| Health | 200, valid JSON |
| Metadata | 200, valid schema; identity fields still placeholders |
| Category, merchant, trigger context | Accepted |
| Eligible tick | One valid action with conversation, CTA, sender, and template |
| Repeated tick | Empty actions |
| Acceptance reply | Grounded starter outline; no requalification |
| Exact `STOP` | `end` |
| Tick after opt-out | Empty actions |
| Teardown | Cleared |
| Final health | 200 with zero contexts |

## 6. Endpoint latencies

These are local packaged-service results, not public measurements:

| Operation | Latency |
|---|---:|
| Health | 53.41 ms |
| Metadata | 10.51 ms |
| Category context | 87.36 ms |
| Merchant context | 111.97 ms |
| Trigger context | 85.34 ms |
| First tick | 2,655.42 ms |
| Repeated tick | 1,519.81 ms |
| Acceptance reply | 548.11 ms |
| STOP reply | 324.20 ms |
| Tick after opt-out | 378.63 ms |
| Final health | 254.50 ms |

All remained within the official client timeouts. Phase 6's 160-request live local load remained 62.9 requests/second with 225.20 ms p50, 514.87 ms p95, zero 500s, and zero lock responses.

## 7. Judge result and score

The unmodified official judge was launched. It stopped before protocol execution because its separate `LLM_API_KEY` is blank. No score was produced or invented. Full LLM-based judge score unavailable because judge-side `LLM_API_KEY` was not provided.

The HTTP protocol was then exercised using the official `BotClient` against the packaged service and passed. A remote run remains impossible without the public URL.

## 8. Replay results

Official LLM replay scoring was not executed because the judge key is unavailable. Deterministic replay, repeated tick, acceptance, opt-out, and teardown protocol checks passed locally. The existing automated suite covers six five-turn conversations and deterministic conversation replay.

## 9. Final test count

84 passed, 0 failed. Python compilation passed. One non-blocking Starlette `TestClient` deprecation warning remains.

## 10. Canonical result

17 SEND / 13 SILENCE.

## 11. Static artifact verification

`submission.jsonl` was generated from the shared DecisionEngine with ambient Groq disabled. It has 30 valid JSONL rows, unique IDs `T01` through `T30`, and 17 non-empty bodies. `bot.py` imports cleanly and exposes both ASGI `app` and static `compose(...)`.

## 12. Secret audit

No key-shaped Groq/OpenAI value, bearer token value, `.env` value, private deployment URL, or developer-machine absolute path was found in submission artifacts. The provider source contains the expected runtime `Authorization: Bearer <environment key>` header construction but no credential. `.env` is absent and ignored.

## 13. Unresolved non-blocking issues

- Render free storage is ephemeral and free services can spin down after inactivity.
- Metadata still uses placeholder defaults until the four manual values are supplied.
- Groq quality and latency are unmeasured.
- Judge-side LLM scoring and replay results are unavailable without a judge key.
- The bundled Starlette test client emits one deprecation warning.

## 14. Exact files to submit

Static challenge artifacts:

```text
bot.py
submission.jsonl
README.md
```

Because `bot.py` imports `vera`, deployment or executable source submission must also include:

```text
vera/**/*.py
requirements.txt
.python-version
render.yaml
.env.example
```

The ready bundle is `final_submission/`, and a ZIP copy is available as `magicpin-vera-final-submission.zip` in the Codex outputs directory.

## 15. Submission portal values

```text
Public bot URL: BLOCKED — use the final https://<service>.onrender.com URL
Health URL: <public bot URL>/v1/healthz
Team name: user must supply
Team members: user must supply
Contact email: user must supply
Version: 1.0.0
Approach: stateful FastAPI with deterministic decision pipeline
Groq: disabled
Canonical output: 17 SEND / 13 SILENCE
```

## 16. Remaining manual action

1. Supply the actual team name, comma-separated member names, contact email, and UTC submission timestamp.
2. Create or choose a GitHub/GitLab/Bitbucket repository and push the full repository source, including `vera/` and `render.yaml`.
3. In Render, create a Blueprint from that repository. Enter the four prompted metadata variables. Keep `VERA_LLM_ENABLED=false`.
4. Deploy and record the resulting `https://...onrender.com` URL.
5. Run health, metadata, context, tick, repeated tick, reply, STOP, teardown, and final health against that URL. Record public latencies.
6. Run `judge_simulator.py` against the public URL if a legitimate judge scoring key is available; otherwise record the documented key absence.
7. Update the unchecked boxes in `FINAL_SUBMISSION_CHECKLIST.md` and paste the public URL into the challenge form.

## Deployment blocker

Submission is not ready for the HTTP track until a public HTTPS URL exists. Creating it requires an authenticated Render account plus a connected Git repository, neither of which is available to this session. Static artifacts are ready.
