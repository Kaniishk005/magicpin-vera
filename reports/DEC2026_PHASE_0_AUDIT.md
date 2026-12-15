# Magicpin VERA AI Challenge — December 2026 Phase 0 Audit

Audit date: 15 December 2026 (IST)  
Mode: Audit only; no implementation, official challenge, scoring, test, push, merge, or deployment changes  
Audited repository: C:\Users\KANISHK TIWARI\Downloads\magicpin-ai-challenge  
Audit branch: challenge/vera-dec2026  
Verdict: NO-GO for immediate submission until the P0 items in section 10 are resolved and reverified

## 1. Executive summary

The September implementation is a strong reusable baseline. The complete test suite reproduced at 84/84 passing; the official generator reproduced the expected 5 categories, 50 merchants, 200 customers, 100 triggers, and 30 test pairs; and the canonical submission reproduced exactly at 30 rows with 17 SEND and 13 SILENCE decisions. Two independent canonical generations and the tracked submission were byte-identical. No unsupported numeric claims were found in SEND bodies.

The new December ZIP is not a revised challenge. It is byte-for-byte identical to the earlier ZIP, and all 16 supplied documentation, judge, dataset, generator, category, and example files match the repository copies by SHA-256. There are no new, modified, removed, or evaluation-only file changes to absorb.

The backend is locally functional and well covered: context replacement, stale-version rejection, persistence, suppression, template output, customer sends, multi-turn replies, opt-out, auto-reply handling, action limits, and teardown all passed either live HTTP probes, the reproduced suite, or both. One contract defect remains: an equal-version context replay receives 409, whereas the official brief requires an idempotent no-op for the same (scope, context_id, version).

Three immediate submission risks exist:

1. The repository URL supplied for this audit, https://github.com/Kaniishk005/magicpin-veracheck, returns 404. The actual Git remote and live repository are https://github.com/Kaniishk005/magicpin-vera.
2. The deployed free Render service required 27.53 seconds for a cold health request, but the official simulator gives GET /v1/healthz only 5 seconds. The warmed response was 0.35 seconds.
3. The official simulator is unsuitable as the sole acceptance harness. Its default all scenario performs no tick and no LLM scoring; full_evaluation omits customer context and conversation replay; its clock makes nearly the entire seed trigger set expired on the December deadline; and multiple semantic failures still produce exit code 0.

No paid LLM request was made. Coverage was not run because no coverage tool is configured in the project environment.

## 2. Repository status

### Git evidence

| Item | Result |
|---|---|
| Actual root | C:\Users\KANISHK TIWARI\Downloads\magicpin-ai-challenge |
| Initial branch | main |
| Audit branch | challenge/vera-dec2026, created only after verifying a clean tree |
| Commit | 15352c43f9f412196a703b80d8e50640e82d75c0 |
| Commit date | 2026-09-26T17:42:46+05:30 |
| Commit subject | Build VERA AI challenge decision engine |
| Remote | origin https://github.com/Kaniishk005/magicpin-vera |
| Initial working tree | Clean: 456 tracked files independently compared with the index; 0 modified, 0 missing, 0 untracked |
| Current audit-only change | This report |

The normal Git status command was transiently unavailable during the first inspection, so cleanliness was independently established by filtered worktree-to-index hashes and an untracked-file scan before the branch was created. Git status subsequently recovered and reported the audit branch with no pre-existing changes.

### Project structure and entry points

| Area | Path and role |
|---|---|
| ASGI entry point | bot.py exposes app and the offline compose function |
| API assembly | vera/app.py; five required endpoints plus optional teardown |
| State/database | vera/state.py; SQLite with WAL, contexts, conversations, turns, suppression, outbound hashes, fact snapshots, and runtime state |
| Decision pipeline | vera/resolver.py → eligibility.py/policy.py → planner.py → composer.py/templates.py → validator.py → decision.py |
| Conversation pipeline | vera/replies.py and vera/reply_validator.py |
| Optional LLM layer | vera/llm; HTTP provider, prompt boundary, output validation, deterministic fallback |
| Canonical generator | scripts/generate_submission.py |
| Official data | dataset seed files and generator; expanded contains generated contexts and test pairs |
| Tests | 9 test modules, 84 collected tests |
| Documentation | docs/REQUIREMENTS.md, ARCHITECTURE.md, DECISION_ENGINE.md, CONVERSATION_ENGINE.md, LLM_LAYER.md, TEST_STRATEGY.md |
| Deployment | render.yaml; one free Singapore instance, one Uvicorn worker, SQLite at /tmp/vera/state.sqlite3 |
| Submission bundle | final_submission; 26 compared code/config/submission files are byte-identical to the root versions |

Dependencies are broad ranges rather than a lock:

- fastapi >=0.115,<1
- pydantic >=2.7,<3
- uvicorn >=0.30,<1
- httpx >=0.27,<1 for development
- pytest >=8,<10 for development

The checked-in local .venv points to a removed Python 3.11 Windows Store interpreter, and the local .deps tree has Windows access-denied failures. The audit therefore used a clean external dependency target under the audit workspace. Neither local artifact is tracked.

## 3. Old vs new challenge comparison

### Package result

Both archives have SHA-256:

F1546A22D854A9D09D3F87A75A81E99C2427FC1F021898A38B7AF9470202148F

Archives compared:

- C:\Users\KANISHK TIWARI\Downloads\magicpin-ai-challenge.zip
- C:\Users\KANISHK TIWARI\Downloads\magicpin-ai-challenge (1).zip

The new archive was extracted without overwrite to:

C:\Users\KANISHK TIWARI\Documents\Codex\2026-09-25\c-users-kanishk-tiwari-downloads-magicpin\work\dec2026_reference

### File-by-file classification

| Supplied artifact | Classification | SHA-256 |
|---|---|---|
| challenge-brief.md | Unchanged | 2755D8248B7B4FA830A62C5B47822BAA914609FC9031C1A04C022DC77FAA11E4 |
| challenge-testing-brief.md | Unchanged | 5B1FF83668C71193F5A8CBB98016FB366618053345724F6507C9A9D788000E0B |
| engagement-design.md | Unchanged | 920D82122B4E7156ABEBBB1E1354005B33E2250852B93F739170D9D81A9C876D |
| engagement-research.md | Unchanged | D0484E524BD8EF32DD69ADA0BE0C88ED13BA6C2D87DEE3BC7322CBFE8B26C54B |
| judge_simulator.py | Unchanged | 1F315329F9D845B364E2DAA919C3B2B7049F8A8E864315A822DAEFB0F772B868 |
| dataset/customers_seed.json | Unchanged | AAFDC7723D6E82CF5EEE3D5F136051EFBC8C54408D278BC6E28D6157912EF12E |
| dataset/merchants_seed.json | Unchanged | 1AF93506D5060E8A22F5A6261EFF1EFAAE2F056C59D778132E0CC69F837C79AF |
| dataset/generate_dataset.py | Unchanged | 828C9E0AD16D1B2C673355D662FFDC1423F9F0F3BB045B5CC3E6B5B4E969883B |
| dataset/triggers_seed.json | Unchanged | EF8128BA29335D6EF97170855C231C8979A184D796E83E821472867878D2BE85 |
| category: dentists | Unchanged | 0C99D768896642E90EC8F2EFBBD521DD311DF65FC657713EFB6961EA2200FF47 |
| category: gyms | Unchanged | B0FECCDB9F1A970D3FDCAD1EDD1D1ADF425226B51E523E07DE95E19A562C12B4 |
| category: salons | Unchanged | 9BE652BC194E8B5BA99FEFD60BA24483C9053AD77D0E3B8CD77DF2091A8F358C |
| category: pharmacies | Unchanged | 8D0BD575E41F5DBB3C6346E3AF25016BA50495B210B0120D36A9F5798BB6CB2F |
| category: restaurants | Unchanged | 875E3216046A36AAFBDC5C9DCD0020132EB3F3E117122ABEF2E4981B09B4E563 |
| examples/api-call-examples.md | Unchanged | C8153DD0EE7183B82D77CDA0E0D6551032B6878C0B9743EC8856ABB367B70CB9 |
| examples/case-studies.md | Unchanged | F6ADE28A85DD638457D2D95E64FD491879A66F2BE7B747D637F74EDDC8AEF5DE |

Classification totals:

- Unchanged: 16
- New requirement: 0
- Modified requirement: 0
- Removed requirement: 0
- Evaluation-only change: 0

### Requirement traceability matrix

| Requirement/source | Existing implementation | Audit finding |
|---|---|---|
| Four context dimensions; testing brief sections 2–3 | vera/schemas.py, app.py, state.py, resolver.py | Implemented and live-tested |
| Idempotency and higher-version atomic replacement; testing brief lines 47–58 and checklist line 499 | vera/state.py:219–245; vera/app.py:135–163 | Higher/lower versions correct; equal-version replay violates required no-op behavior |
| Stateful periodic decision; testing brief section 2.2 | vera/clock.py, eligibility.py, decision.py:55–169 | Implemented; simulated request time is honored |
| First outbound must be an approved template; challenge brief lines 216–217 | vera/composer.py, templates.py, validator.py:43–46 | Implemented; template name and parameters reproduced |
| Grounded facts/no fabrication; challenge brief and scoring rules | vera/planner.py, validator.py, llm/prompts.py, llm/layer.py | Deterministic outputs grounded; canonical numeric-claim audit passed |
| Customer-facing capability; challenge brief line 325 | vera/resolver.py:72–83, policy.py, replies.py | Implemented and live-tested |
| Multi-turn, auto-reply, action transition, graceful exit; challenge brief lines 334–337 and 432–434 | vera/replies.py, state.py, reply_validator.py | Covered by suite; wait and STOP/end live-tested |
| 500 KB context limit and maximum 20 actions; testing brief lines 332–333 | vera/config.py:99, app.py:65–97, decision.py:55/82 | Covered by tests |
| Optional teardown and deletion; testing brief line 489 | vera/app.py:185–189, teardown.py | Live-tested; state cleared |
| Deployment and identity | render.yaml, vera/config.py | Live, but cold-start and stale submission metadata require attention |

## 4. Baseline test results

The repository environment was not trusted because .venv was broken and .deps was inaccessible. Dependencies were installed in an isolated audit directory using Python 3.13. Resolved versions were:

- FastAPI 0.168.0
- Starlette 1.10.0
- Pydantic 2.14.4
- Uvicorn 0.57.0
- HTTPX 0.29.0
- pytest 9.2.0

| Metric | Reproduced result |
|---|---|
| Collected | 84 |
| Passed | 84 |
| Failed | 0 |
| Skipped | 0 |
| Warnings | 2 |
| pytest-reported execution time | 81.52 seconds |
| End-to-end command wall time | 94.33 seconds |
| Coverage | Not executed; pytest-cov/coverage is not configured or installed |

Warnings:

1. Starlette TestClient reported that its HTTPX integration path is deprecated and recommends httpx2.
2. pytest could not create .pytest_cache in the repository because Windows returned access denied.

Historical comparison: the 84-pass baseline is reproduced exactly; no regression was found.

## 5. Dataset comparison

The official December generator was executed from an isolated copy under:

C:\Users\KANISHK TIWARI\Documents\Codex\2026-09-25\c-users-kanishk-tiwari-downloads-magicpin\work\dec2026_generated

| Object | Expected | Generated | Result |
|---|---:|---:|---|
| Categories | 5 | 5 | PASS |
| Merchants | 50 | 50 | PASS |
| Customers | 200 | 200 | PASS |
| Triggers | 100 | 100 | PASS |
| Canonical test pairs | 30 | 30 | PASS |
| Unique canonical IDs | 30 | 30 | PASS |

All 356 generated JSON files were compared with the repository expanded dataset. Differences: none.

Deterministic dataset manifest hash:

3b20248068876dcb92f9ade6f55e7076efccd382d44572c378be7973b10669c7

The isolated generation and repository expanded dataset produced the same manifest. No official file or repository dataset was modified.

## 6. Canonical submission validation

The existing generator was run twice into separate audit directories. Both runs and the tracked submission were byte-identical.

| Check | Result |
|---|---|
| Rows | 30 exactly |
| Unique test IDs | 30 |
| Schema | Exact fields: test_id, body, cta, send_as, suppression_key, rationale |
| SEND | 17 |
| SILENCE | 13 |
| SEND bodies non-empty | Yes |
| Repeated runs identical | Yes |
| Matches tracked submission.jsonl | Yes |
| Unsupported numeric claims | None found |

Canonical SHA-256:

E06676B8924EEFF608D9FCEBFCF5550C8B43D194A03064B4C5C0F8FF30747EC2

Historical comparison: the 30-row and 17/13 baseline is reproduced exactly.

The numeric-claim review cross-checked each SEND body against its category, merchant, customer, and trigger graph. The suite additionally exercises invented claims, prompt injection, and output-validation fallbacks.

## 7. API compliance matrix

The documented startup path, python -m uvicorn bot:app, was used with an isolated SQLite database and LLM disabled. The service was exercised over real HTTP on localhost and then stopped. Test state was cleared.

| Requirement | Evidence/result | Status |
|---|---|---|
| POST /v1/context | Four scopes accepted with HTTP 200 | PASS |
| POST /v1/tick | HTTP 200; one grounded recall action | PASS |
| POST /v1/reply | HTTP 200; send, wait, and end behaviors observed | PASS |
| GET /v1/healthz | HTTP 200; counts became 1/1/1/1 | PASS |
| GET /v1/metadata | HTTP 200; schema valid | PASS |
| Same-version idempotency | state.py:241 rejects current version >= incoming; test_context_versions.py:69–84 expects 409 | FAIL — contract mismatch |
| Stale-version rejection | Live v2 then v1 returned 409 and current_version 2 | PASS |
| Atomic replacement | Live v1 then v2 returned 200; suite verifies payload replacement/concurrency | PASS |
| Persistence | SQLite restart and concurrent-write tests pass | PASS |
| Deduplication/suppression | Repeating the same trigger one simulated minute later returned zero actions | PASS |
| Template parameters | Live action returned vera_recall_due_v1 with five parameters | PASS |
| WhatsApp session rule | First touch always uses a template; synchronous replies are free-form after inbound. No independent 24-hour boundary probe exists | PARTIAL |
| Customer-facing message | merchant_on_behalf action targeted c_001_priya_for_m001 | PASS |
| Maximum 20 actions | decision.py caps at min(cap,20); adversarial cap test passes | PASS |
| Request latency | Local max observed about 1.3 seconds for tick, 0.93 seconds for context, 0.72 seconds for reply | PASS locally |
| Opt-out | STOP produced action=end and disabled future proactive messaging | PASS |
| Auto-reply detection | Conversation and simulator-fallback tests pass | PASS by suite |
| Conversation defer | Maybe later produced wait_seconds=7200 | PASS |
| Conversation termination | STOP produced end with explicit opt-out rationale | PASS |
| Teardown/state deletion | Live teardown succeeded; suite verifies cleared contexts and derived state | PASS |
| 500 KB payload cap | Boundary tests pass | PASS by suite |

Representative live customer action:

- send_as: merchant_on_behalf
- template: vera_recall_due_v1
- CTA: multi_choice_slot
- suppression key: recall:c_001_priya_for_m001:6mo
- grounded slots: Wed 5 Nov, 6pm or Thu 6 Nov, 5pm
- grounded response: selected Thu 6 Nov, 5pm while explicitly stating that no booking had yet been made

Unexecuted API checks:

- No write request was sent to the public deployment, by design.
- No live 24-hour time-boundary replay was executed; the contract behavior was assessed from templates, synchronous reply flow, and tests.

## 8. Judge simulator limitations

The old and new judge simulators are byte-identical. The official file was preserved unchanged and no paid LLM call was made.

### Providers and scoring

Supported providers:

- OpenAI, default gpt-4o-mini
- Anthropic, default claude-3-5-sonnet-20241022
- Gemini, default gemini-1.5-flash
- DeepSeek, default deepseek-chat
- Groq, default llama-3.1-70b-versatile
- Ollama, default llama3
- OpenRouter, default anthropic/claude-3-haiku

The scorer exposes five 0–10 dimensions:

1. Specificity
2. Category fit
3. Merchant fit
4. Trigger relevance in the prompt, stored as decision_quality
5. Engagement compulsion

The prompt describes fabrication and internal-jargon penalties, and ScoreResult has penalty fields, but the requested JSON does not include them and _parse_response never assigns them. Therefore penalties are never applied.

### Dataset behavior

DatasetLoader reads only:

- 5 category JSON files
- merchants_seed.json: 10 merchants
- customers_seed.json: 15 customers
- triggers_seed.json: 25 triggers

It does not load expanded contexts. This is internally consistent with its path but materially smaller than the generated 50/200/100 dataset.

### Scenario comparison

| Scenario | What it actually does | LLM calls/cost | Coverage gaps |
|---|---|---|---|
| phase2_short | Warmup; pushes first 3 seed triggers; one tick; scores returned actions | 0 to number of returned actions, at most 3 | No customer pushes; no replay; no silence score; returns success when there are no actions |
| all, the default | Warmup; synthetic auto-reply, intent, and hostile reply checks | Zero scoring calls | No tick, no composition scoring, no customer role, no full evaluation |
| full_evaluation | Warmup; pushes all 10 seed merchants and 25 seed triggers; five-trigger tick batches; scores returned actions | 0–25 sequential calls in theory | Pushes no customers; no reply/replay/adaptive phase; only scores SEND actions |

### Reliability defects

1. Time-dependent expiry: BotClient uses datetime.utcnow for ticks. On 15 December 2026, 24 of 25 seed triggers had expiry timestamps before that date and the remaining trigger expires at 2026-12-15T00:00:00Z. A deadline-day run can therefore produce no actions through correct expiry handling. The result is not reproducible and cannot measure message quality.
2. Default scenario does not score: TEST_SCENARIO is all, but all never calls tick or _score_and_display.
3. Customer coverage absent: warmup pushes no customers, full_evaluation pushes no customers, and BotClient.reply hardcodes customer_id null and from_role merchant.
4. Adaptive/replay coverage absent: there is no mid-test context replacement and no replay of an existing conversation after context change.
5. SILENCE is not evaluated: only returned actions are scored; incorrect silence and correct restraint both receive no dimension score.
6. Auto-reply sequence is invalid: each of four simulated auto-replies uses a different conversation ID, so it cannot measure repeated text in one conversation. It still returns True if the bot never ends.
7. Weak semantic exits: intent and hostile scenarios print failures but return True. phase2_short returns True for zero actions. full_evaluation continues after tick failures and always returns True after warmup. Main therefore often exits 0 despite failed behavior.
8. LLM failures are masked: provider/parse errors fall back to heuristic scores instead of failing the run.
9. HTTP errors are blurred: non-401 HTTP error bodies can be returned as successful data with no error marker.
10. Penalties are inert as described above.
11. No retry/backoff/rate control: scoring is sequential, each hosted call has a 45-second timeout, and full_evaluation can make up to 25 calls. A rate-limited run may take many minutes and silently fall back.
12. Secret handling: instructions encourage pasting an API key into the Python file. A separate environment-configured runner is safer.

### Required independent harness

Preserve judge_simulator.py unchanged. Create a separate Phase 1 runner that:

- reads URL/provider/model/key from environment variables;
- fixes the simulated clock to a documented instant before trigger expiry;
- calls teardown before and after each scenario;
- pushes all required category, merchant, customer, and trigger contexts;
- evaluates SEND and SILENCE;
- replays same-conversation auto-replies;
- tests version replacement and adaptive decisions;
- fails with non-zero exit status on any contract or semantic failure;
- logs provider/model, request count, fallback count, latency, and estimated token/cost metadata without logging keys;
- supports a deterministic no-LLM contract mode and an explicitly opted-in paid scoring mode.

## 9. Deployment status

Read-only checks on 15 December 2026:

| Check | Result |
|---|---|
| Public health | HTTP 200; status ok; zero contexts |
| Cold health latency | 27.53 seconds |
| Warm health latency | 0.35 seconds |
| Public metadata | HTTP 200 |
| Team | Kanishk Tiwari |
| Model | deterministic-foundation |
| Version | 1.0.0 |
| submitted_at | 2026-09-26T12:19:27+00:00 |
| Actual GitHub repository | https://github.com/Kaniishk005/magicpin-vera → HTTP 200 |
| Supplied GitHub repository | https://github.com/Kaniishk005/magicpin-veracheck → HTTP 404 |

The official simulator allows healthz only 5 seconds (judge_simulator.py:412–416). A sleeping free Render instance therefore fails warmup even though it becomes healthy later. The service must be kept warm for the evaluation slot or moved to an instance without sleep.

render.yaml stores SQLite under /tmp. That is adequate only while a single instance remains alive. A restart or redeploy loses state. The challenge instructs the bot not to restart during a test, but the hosting plan must also make that operationally credible.

Public metadata is valid but still identifies the September submission date. It should be refreshed for the December submission.

## 10. P0/P1/P2/P3 gap analysis

### P0 — submission blockers and contract violations

| Finding | Evidence and requirement | Proposed fix | Benefit / risk / effort | Acceptance criteria |
|---|---|---|---|---|
| Wrong repository URL in submission context | Supplied magicpin-veracheck URL returns 404; origin magicpin-vera returns 200 | Use the actual repository URL in every submission field and checklist | Prevents inaccessible-source rejection; negligible regression risk; 5 minutes | Submitted URL resolves anonymously to the intended commit |
| Cold start exceeds official health timeout | Public cold health 27.53s; judge_simulator.py:412–416 allows 5s | Use a non-sleeping deployment or documented pre-warm/keep-warm plan for the entire slot | Prevents warmup failure; infrastructure-only risk; 15–60 minutes depending on hosting | Five cold/independent health probes all complete under 5s; service remains available for 60 minutes |
| Equal-version context replay is not idempotent | Official testing brief lines 47–58 and checklist line 499 require same-version no-op; state.py:241–245 returns rejected for equal version; test_context_versions.py:69–84 cements 409 | Distinguish equal from lower version: return accepted/no-op for equal version without mutating payload; retain 409 only for lower version; update tests to official behavior | Contract compliance; low state-machine risk; 1–2 hours | Reposting identical version returns 200, does not mutate stored payload, and repeated calls are stable; lower version remains 409 |
| Official simulator cannot validate deadline-day behavior | Default all performs no scoring; current UTC expires almost all seed triggers; semantic failures often exit 0 | Preserve official file; add separate environment-configured runner with fixed simulated time and strict exits | Makes pre-submission evidence meaningful; no production regression risk; 2–4 hours | Runner produces non-zero on injected failures and scores at least one valid SEND plus one valid SILENCE/customer/replay case |

### P1 — likely challenge-score improvements

| Finding | Evidence and requirement | Proposed fix | Benefit / risk / effort | Acceptance criteria |
|---|---|---|---|---|
| Deterministic English templates underuse merchant language and voice | Scoring prompt checks category voice and language; templates.py is predominantly fixed English; deployment has LLM disabled | Add deterministic, grounded language/voice variants selected only from explicit merchant/category context; keep validator/fallback | Better category/merchant fit; medium copy-regression risk; 4–8 hours | Golden tests cover English/Hinglish/category tone without introducing unsupported claims |
| Message presentation is mechanically formatted | Live customer body exposes ISO date 2026-11-12 and a generic service token converted to “6 month cleaning” | Localize dates/service labels and concise CTA phrasing using deterministic formatters | Better specificity and replyability; low factual risk; 2–4 hours | Canonical review confirms all dates/amounts remain source-backed and human-readable |
| No independent LLM quality baseline | Paid scoring intentionally not run; official default all has zero score calls | Run the independent harness with an approved provider/model after contract fixes, recording raw dimension evidence and fallbacks | Reveals real copy weaknesses; model variance/cost risk; 1–2 hours plus review | Every SEND sample has stored dimension scores, reasons, model ID, and zero silent fallbacks |
| December deployment identity is stale | Public submitted_at is September 26, 2026 | Refresh version/submitted_at and verify metadata before submission | Correct submission identity; negligible risk; 15 minutes | Metadata reflects the December build and intended version |

### P2 — reliability and conversation improvements

| Finding | Evidence and requirement | Proposed fix | Benefit / risk / effort | Acceptance criteria |
|---|---|---|---|---|
| Dependency resolution is not reproducible | Broad ranges resolved to late-2026 versions; existing .venv broken; no lock | Produce a reviewed lock/constraints file and clean environment bootstrap | Repeatable build; low dependency-upgrade risk; 1–2 hours | Fresh environment installs exact versions and passes 84+ tests |
| SQLite is ephemeral in production | render.yaml uses /tmp/vera/state.sqlite3 | Use persistent disk or a managed persistent store if hosting can restart during evaluation | Protects state; deployment/config risk; 1–3 hours | Restart test preserves pushed context, or hosting guarantee explicitly removes restart risk |
| Coverage is unknown | No pytest-cov/coverage configured | Add coverage tooling in development only and establish a baseline | Highlights untested branches; no runtime risk; 1 hour | CI reports branch/line coverage and fails on collection/test errors |
| Test warnings/local artifacts reduce signal | Starlette deprecation warning, pytest cache access denied, broken ignored .venv/.deps | Rebuild local env; align TestClient dependency path; use writable cache | Cleaner verification; low risk; 1–2 hours | Full suite passes with no environment/cache warning |
| Root/final_submission duplication can drift | 26 compared files match now, but two source trees are maintained | Generate the bundle from the root and verify hashes in CI | Prevents packaging drift; low packaging risk; 1–2 hours | Bundle generation is one command and CI reports zero unexpected differences |
| Explicit 24-hour session boundary is not independently tested | First touch templates and reply flow exist, but no 24-hour boundary test | Add simulated-time tests for inbound reply at <24h and >24h | Clarifies WhatsApp compliance; low risk; 1–2 hours | Free-form only follows qualifying inbound session; new outbound after expiry requires template |

### P3 — optional enhancements

| Finding | Evidence and requirement | Proposed fix | Benefit / risk / effort | Acceptance criteria |
|---|---|---|---|---|
| Optional LLM path is disabled in deployment | render.yaml sets VERA_LLM_ENABLED=false | Enable only after deterministic validator, latency, key, quota, and fallback drills pass | Potential copy variety; higher latency/cost risk; 4–8 hours | Provider failure/rate-limit tests preserve deterministic output and endpoint budget |
| Judge observability is minimal | Official simulator prints terminal output only | Add audit-side JSON results/timeline without modifying official judge | Easier analysis; no production risk; 2–3 hours | One artifact records scenario, request, decision, latency, score, and failure reason |
| Broader conversation copy review | Existing behavior is functionally strong but quality scoring was not run | Human review across category, language, customer, hostility, and uncertainty cases | Polishes engagement; copy-regression risk; 2–4 hours | Approved rubric and golden conversations cover each category and reply intent |

## 11. Recommended implementation sequence

1. Correct the repository URL in submission materials immediately.
2. Remove the deployment cold-start risk and verify five independent health probes under the judge’s 5-second timeout.
3. Fix same-version context idempotency and adjust/add tests to match the official contract.
4. Build the separate strict runner without modifying the official simulator; fix simulated time, customer loading, adaptive replay, SILENCE checks, strict exits, and environment-based secrets.
5. Rerun the complete 84-test suite, canonical generation twice, dataset generation, and live local API matrix.
6. Refresh December metadata and verify the packaged final_submission remains identical to root runtime files.
7. Run deterministic judge scenarios first. Only then, with explicit key/quota approval, run a bounded LLM scoring sample and review category/language/message-quality gaps.
8. Implement only evidence-backed P1 copy/localization changes, retaining deterministic grounding and regression tests.
9. Pin dependencies, clean environment warnings, and decide whether production persistence requires persistent storage.
10. Perform final public read-only health/metadata checks and a fresh-deployment cold-start check before submission.

## 12. Phase 0 GO/NO-GO verdict

NO-GO for immediate submission.

The implementation itself is reusable and healthy: tests, dataset, canonical output, local API behavior, state management, customer flow, and teardown all reproduce successfully. No architecture rewrite is warranted.

Submission should proceed only after these measurable gates are green:

- the submitted repository URL resolves to magicpin-vera;
- cold health checks reliably complete within 5 seconds;
- equal-version context replay is a 200 no-op while lower versions remain 409;
- a strict independent runner validates at least SEND, SILENCE, customer, same-conversation auto-reply, adaptive context, replay, teardown, and non-zero failure exits using a fixed simulated clock;
- December metadata and packaged source hashes are verified;
- the full suite, dataset manifest, and canonical SHA remain unchanged except for intentionally approved Phase 1 changes.

Phase 0 is complete. No feature implementation, paid LLM request, production mutation, push, merge, or deployment was performed.
