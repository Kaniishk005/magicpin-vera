# Magicpin VERA AI Challenge — December 2026 Phase 1 Report

Date: 15 December 2026 (IST)  
Branch: challenge/vera-dec2026  
Implementation checkpoint: e07a14cbae4b9512469fa5d9e7b6e1bd826ea6f8  
Mode: P0 contract fixes and reproducible baseline; no composition optimization  
Production actions: none; no push, merge, deployment, production writes, paid LLM calls, or new billable resources

## 1. Executive summary

Phase 1 fixed the written API contract violation for equal-version context replay and added a separate reproducible evaluation harness without modifying the official simulator or official datasets.

The context endpoint now behaves as required:

- new version: HTTP 200 and insertion;
- equal version: HTTP 200 idempotent no-op;
- higher version: HTTP 200 atomic replacement;
- lower version: HTTP 409 stale_version;
- equal replay preserves the original payload, delivered timestamp, stored timestamp, suppression state, conversations, and downstream action state.

The full regression suite now contains 97 tests and passes 97/97 in 75.82 seconds. Canonical generation was run twice and remained byte-identical to the September baseline: 30 rows, 30 unique IDs, valid schema, 17 SEND, 13 SILENCE, SHA-256 E06676B8924EEFF608D9FCEBFCF5550C8B43D194A03064B4C5C0F8FF30747EC2.

The independent evaluator processed all 30 canonical cases with full category, merchant, trigger, and customer context. It made zero LLM calls because no already-authorized non-billable provider was available. SEND scores, dimension averages, category averages, score bands, and weakest-case ranking are therefore correctly recorded as NOT MEASURED. It did independently audit all 13 SILENCE decisions: 13 justified, 0 unjustified. It found zero unsupported numeric claims and zero invalid schemas.

The unchanged official full_evaluation path was executed through an external, non-billable instrumentation wrapper against an isolated local backend with a fixed simulated clock. It pushed 45 contexts, attempted and completed 5 ticks, generated 10 actions, encountered 10 intentionally blocked provider calls, produced 10 fallback scores, produced zero genuine LLM scores, and still exited 0. This is not a successful composition evaluation.

Local startup reached health in 3.037 seconds. Thirty warm local health requests had a 17.35 ms median, 27.30 ms p95, 34.46 ms maximum, and zero failures. Combined with the Phase 0 public cold latency of 27.53 seconds and warm public latency of 0.35 seconds, the dominant public cold-start cause is Render free-tier idle suspension/container wake, not the health handler or an external LLM dependency.

Contract readiness is GO. Evaluation readiness is PARTIAL because deterministic infrastructure is ready but live LLM scoring is blocked. Submission readiness remains NO-GO until the fixed commit is deployed to a non-suspending, persistent endpoint, public cold health is below 5 seconds, and metadata is refreshed.

## 2. Before/after P0 status

| P0 item | Before Phase 1 | After Phase 1 | Status |
|---|---|---|---|
| Repository identity | Supplied magicpin-veracheck URL returned 404 | Active README and submission README document https://github.com/Kaniishk005/magicpin-vera; origin already pointed there | RESOLVED in artifacts |
| Equal-version idempotency | Equal version returned 409 | Equal version returns 200, accepted true, stable acknowledgement, no mutation | RESOLVED locally |
| Trustworthy evaluation | Official default/all did not score composition; fallback could masquerade as score | Independent runner, strict rubric, dry-run, structured output, provider/fallback separation, fixed-time official wrapper | RESOLVED for deterministic infrastructure |
| Public cold start | 27.53 seconds against a 5-second judge timeout | Root cause isolated; no production/infrastructure change permitted in Phase 1 | OPEN P0 |
| Live LLM baseline | Unverified | No authorized non-billable provider found; zero calls made; metrics explicitly NOT MEASURED | BLOCKED |
| Production contract version | September deployment still runs prior commit | Fixed locally only; no deployment permitted | OPEN P0 before submission |

The obsolete repository URL remains only in reports/DEC2026_PHASE_0_AUDIT.md as historical evidence. It appears in no active submission artifact.

## 3. Changed files

Implementation checkpoint e07a14c contains 19 files:

| File | Purpose |
|---|---|
| README.md | Correct repository identity and equal-version behavior |
| final_submission/README.md | Same active submission documentation |
| vera/state.py | Transactional idempotency and persisted stored_at |
| vera/app.py | Stable acknowledgement timestamp from persistence result |
| final_submission/vera/state.py | Submission bundle synchronized |
| final_submission/vera/app.py | Submission bundle synchronized |
| tests/test_context_versions.py | Contract, restart, race, scope, schema, timestamp, and side-effect regressions |
| tests/test_evaluation_runner.py | Dataset, configuration, dry-run, resume, claim, and artifact tests |
| evaluation/runner.py | Independent canonical and API compatibility evaluator |
| evaluation/official_wrapper.py | Non-billable instrumentation for unchanged official full_evaluation |
| evaluation/start_local.py | Isolated local backend launcher |
| evaluation/README.md | Safe usage and environment configuration |
| evaluation/__init__.py | Package marker |
| evaluation/results/phase1_baseline.json | Structured dry-run baseline |
| evaluation/results/phase1_case_scores.jsonl | Per-case full-context records |
| evaluation/results/phase1_summary.md | Human-readable independent summary |
| evaluation/results/official_simulator_phase1.json | Instrumented official full_evaluation evidence |
| evaluation/results/compat/official_simulator_phase1.json | Independent API compatibility evidence |
| reports/DEC2026_PHASE_0_AUDIT.md | Preserved historical audit evidence |

No official challenge documentation, official dataset, generator, canonical pairs, or judge_simulator.py was modified.

## 4. Context idempotency implementation

The SQLite contexts identity remains the composite primary key (scope, context_id).

Implementation references:

- vera/state.py:15 defines the richer ContextWriteResult.
- vera/state.py:106 persists stored_at for new databases.
- vera/state.py:228–237 migrates older databases and backfills stored_at from delivered_at.
- vera/state.py:240 implements transactional upsert under BEGIN IMMEDIATE.
- vera/app.py:140 returns the persistence-owned acknowledgement timestamp.

Transactional behavior:

1. BEGIN IMMEDIATE serializes competing writers.
2. The current version and stored_at are read under the write transaction.
3. Existing version greater than incoming: rollback and stale rejection.
4. Existing version equal to incoming: commit the read-only transaction and return accepted/replayed without executing INSERT or UPDATE.
5. Missing or lower stored version: atomic INSERT ... ON CONFLICT UPDATE with the new payload, delivered_at, and stored_at.
6. All exceptions roll back.

Equal replay intentionally ignores a different replay payload and delivered_at. The response repeats the stable ack_id and original stored_at. It cannot create a second row because of the composite primary key and it cannot reset related state because no derived table is touched.

Existing databases are compatible. The migration adds a nullable stored_at column, backfills existing rows from delivered_at, and all new writes populate it. New databases create stored_at as NOT NULL.

## 5. New regression tests

tests/test_context_versions.py now directly verifies:

1. First insertion for all four scopes.
2. Identical equal-version replay.
3. Equal version with a different payload.
4. Higher-version replacement.
5. Lower-version rejection.
6. Persistence and stored_at across restart.
7. Concurrent equal-version requests: one write, all accepted, one record.
8. Concurrent higher/lower out-of-order requests: highest version wins.
9. Scope isolation with the same context_id.
10. Equal trigger replay does not duplicate downstream actions or alter derived table counts.
11. Correct success and stale response schemas.
12. Original stored_at and delivered_at remain unchanged on replay.

The old test that asserted equal-version 409 was updated only for the official written requirement and documents why. Unrelated tests were not removed or weakened.

tests/test_evaluation_runner.py adds seven evaluator checks:

- environment/CLI configuration;
- expanded dataset counts and hash;
- seed dataset counts;
- canonical rejection for seed-only selection;
- numeric-claim grounding;
- resumable status loading;
- complete 30-case dry-run artifact generation with no heuristic-score substitution.

## 6. Complete test results

Isolated compatible environment:

- Python 3.13.12
- FastAPI 0.115.14
- Starlette 0.46.2
- Pydantic 2.11.7
- Uvicorn 0.35.0
- HTTPX 0.28.1
- pytest 8.4.2

| Metric | Result |
|---|---:|
| Tests collected | 97 |
| Passed | 97 |
| Failed | 0 |
| Skipped | 0 |
| Warnings | 1 |
| Runtime | 75.82 seconds |

The warning is a Starlette deprecation notice for the AnyIO BlockingPortal alias. It is environmental and does not affect application behavior.

pytest temporary files were redirected to the approved audit workspace because the host default pytest temp directory returned WinError 5. No test was changed to work around this host permission issue.

Additional checks:

- git diff --check: clean before checkpoint.
- Secret-pattern scan: no tracked or untracked key-like values found.
- .env is ignored and was not read; only .env.example is tracked.
- Root/final_submission comparison: 26 runtime/config/submission files compared, zero differences.
- Obsolete repository URL: zero occurrences in active artifacts.
- Generated caches were removed before commit.
- No existing dependency or vulnerability scanner is configured; dependency confidence is based on the isolated install, import/compile checks, and the complete regression suite.

## 7. Canonical determinism evidence

Two complete generations:

| Run | Rows | Unique IDs | SEND | SILENCE | Schema | SHA-256 |
|---|---:|---:|---:|---:|---|---|
| 1 | 30 | 30 | 17 | 13 | Valid | E06676B8924EEFF608D9FCEBFCF5550C8B43D194A03064B4C5C0F8FF30747EC2 |
| 2 | 30 | 30 | 17 | 13 | Valid | E06676B8924EEFF608D9FCEBFCF5550C8B43D194A03064B4C5C0F8FF30747EC2 |

The hash is identical to the Phase 0 and September baseline. The idempotency correction did not change composition behavior, customer flow, adaptive state, multi-turn handling, opt-out, suppression, teardown, or canonical distribution.

## 8. LLM provider configuration status

No supported provider credential name was present in the process environment. Credential values were not inspected. The ignored .env file was not read.

The runner supports environment-configured Groq, OpenAI, OpenRouter, DeepSeek, and an OpenAI-compatible Ollama endpoint. It supports:

- provider/model selection;
- custom base URL;
- request timeout;
- bounded retry with exponential backoff;
- Retry-After handling for 429;
- rate limiting;
- maximum LLM-call budget;
- resumable case JSONL;
- input/output token capture when the provider supplies usage;
- strict response validation;
- provider failures recorded as incomplete, never as scores.

Because no explicitly authorized non-billable configuration was established, Phase 1 made zero LLM calls. Live scoring status: BLOCKED.

## 9. Actual judge baseline scores

Independent canonical SEND scores:

- attempted SEND cases: 17;
- genuinely scored SEND cases: 0;
- provider failures: 0 because dry-run bypassed the provider;
- average/median/minimum/maximum: NOT MEASURED;
- score bands: NOT MEASURED.

Official full_evaluation:

- contexts accepted: 45;
- failed context pushes: 0;
- ticks attempted: 5;
- ticks completed: 5;
- actions generated: 10;
- genuine LLM scores: 0;
- provider calls deliberately blocked: 10;
- provider failures: 10;
- heuristic fallback scores: 10;
- network errors: 0;
- official logical result/exit code: True / 0;
- successful composition evaluation: false.

The official terminal printed an average fallback value of 26/50. It is not an LLM score, is not accepted as a baseline, and is reported only as evidence that heuristic fallback can be mistaken for genuine evaluation.

## 10. Per-dimension and per-category analysis

| Metric | Result |
|---|---|
| Specificity average | NOT MEASURED |
| Category fit average | NOT MEASURED |
| Merchant fit average | NOT MEASURED |
| Trigger relevance average | NOT MEASURED |
| Engagement compulsion average | NOT MEASURED |
| Per-category averages | NOT MEASURED |
| Below 30 | NOT MEASURED |
| 30–39 | NOT MEASURED |
| 40–44 | NOT MEASURED |
| 45 or above | NOT MEASURED |

The independent rubric uses trigger relevance as the fourth dimension, matching the challenge brief. It remains separate from the official simulator field named decision_quality.

## 11. Ten weakest canonical cases

NOT MEASURED.

No genuine LLM score exists, so Phase 1 does not fabricate a weakest-case ranking from official heuristic fallbacks, message length, local rules, or subjective estimates. The evaluator is ready to produce the required ranked list once a provider is explicitly authorized.

## 12. SILENCE decision audit

Denominator: 13 canonical SILENCE decisions.

| Case | Category | Deterministic evidence |
|---|---|---|
| T03 | salons | Placeholder; appointment fact absent; explicit consent absent |
| T04 | salons | Placeholder; appointment fact absent; explicit consent absent |
| T08 | dentists | Placeholder; refill molecule/stock-out facts absent; explicit consent absent |
| T10 | restaurants | Placeholder; competitor identity/evidence absent |
| T14 | dentists | Customer state conflicts with hard-lapse trigger |
| T15 | pharmacies | Customer state conflicts with hard-lapse trigger |
| T17 | restaurants | Placeholder; dormancy history facts absent |
| T18 | salons | Festival too early and recorded festival date already passed at decision time |
| T19 | gyms | Placeholder; festival facts absent; category not relevant |
| T23 | restaurants | Placeholder; milestone metric/value facts absent |
| T25 | salons | Placeholder; performance facts absent and direction conflicts |
| T27 | pharmacies | Placeholder; performance facts absent and direction conflicts |
| T29 | gyms | Placeholder; recall service/date/slot facts absent; explicit consent absent |

Results:

- justified SILENCE: 13;
- unjustified SILENCE: 0;
- missing cases: 0;
- artificial engagement scores assigned to SILENCE: 0.

## 13. Official simulator results and limitations

The official judge file and dataset are unchanged. evaluation/official_wrapper.py imports and instruments it externally.

The wrapper:

- explicitly selects full_evaluation;
- fixes datetime.utcnow at 2026-04-26T10:00:00 for reproducibility;
- uses the original seed loader, scenario, HTTP client behavior, scoring parser, and fallback;
- blocks provider requests;
- counts context pushes, ticks, actions, provider failures, fallbacks, and exit status;
- clears isolated backend state after the run.

Observed limitations:

1. It loads 5 categories, 10 merchants, 15 customers, and 25 triggers from seed data, not expanded data.
2. full_evaluation never pushes customers.
3. Only SEND actions receive scoring attempts; SILENCE has no denominator or quality assessment.
4. No adaptive context update or conversation replay is performed.
5. A provider failure becomes a heuristic fallback score.
6. Ten provider failures and zero genuine scores still produced exit code 0.
7. The original real-time clock would make the deadline-day dataset expired; the wrapper fixed time externally.
8. The official fourth output field is decision_quality while the composition rubric specifies trigger relevance.

The independent runner keeps its outputs and rubric separate from official compatibility evidence.

## 14. Cold-start root cause and deployment recommendation

### Local benchmark

| Measurement | Result |
|---|---:|
| Process start to first healthy response | 3,036.71 ms |
| Warm health median, 30 requests | 17.35 ms |
| Warm health p95 | 27.30 ms |
| Warm health maximum | 34.46 ms |
| Health failures | 0 |

### Public evidence from Phase 0

| Measurement | Result |
|---|---:|
| First public health after idle | 27.53 seconds |
| Warm public health | 0.35 seconds |
| Official health timeout | 5 seconds |

Application startup performs Python import, FastAPI assembly, SQLite initialization/migration, deterministic provider setup, and no external LLM request. GET /v1/healthz reads process uptime and local SQLite counts only. Its warm local p95 is far below 500 ms.

The approximately 24.5-second gap between local startup and public cold response, followed by a fast warm response, attributes the submission risk primarily to hosting-level idle suspension/container wake. SQLite/import initialization contributes about 3 seconds locally but is not the dominant 27.5-second public delay.

Smallest reliable deployment change:

1. Deploy this checkpoint to an always-on, non-suspending HTTPS service already approved for use.
2. Use one process and persistent storage for the challenge window.
3. Keep health independent of external LLMs.
4. Verify at least five post-idle/cold health probes below 5 seconds.
5. Observe the endpoint for at least the full simulated challenge duration with zero failures.

A periodic keep-alive is not treated as an uptime guarantee. No resource was purchased and no infrastructure was changed in Phase 1.

## 15. Remaining P0/P1 gaps

### P0

1. Production still runs the September commit; the idempotency fix is not deployed.
2. Free Render cold start exceeds the judge timeout.
3. /tmp SQLite is ephemeral across restart; challenge-time persistence is not operationally guaranteed.
4. Public metadata still reports the September submission timestamp/version.
5. Genuine independent and official LLM scoring remains blocked pending explicit provider authorization.

### P1 after P0 closure

1. Run a bounded genuine LLM baseline with rubric version, token usage, model ID, and zero fallbacks.
2. Produce the required ten weakest SEND ranking from genuine scores.
3. Optimize only evidence-backed general patterns: category voice, merchant language, date/service presentation, CTA friction, and missed personalization.
4. Re-run all contract, canonical, customer, adaptive, conversation, opt-out, suppression, and teardown regressions after each composition change.
5. Pin dependencies for reproducible deployment after confirming the target host Python version.

## 16. Local commit SHA

Primary implementation checkpoint:

e07a14cbae4b9512469fa5d9e7b6e1bd826ea6f8

Commit message:

fix: enforce context idempotency and add reproducible evaluation harness

This is a local commit on challenge/vera-dec2026. It was not pushed, merged, or deployed.

This report is written after that implementation checkpoint so it can cite the immutable SHA. A separate local documentation-only commit may contain this report.

## 17. Phase 2 recommended optimization sequence

1. Resolve deployment availability and persistence first; verify the fixed code at a private/staging endpoint without production judge data.
2. Obtain explicit authorization for one bounded evaluation provider/model and set a hard 17-call canonical budget.
3. Run the independent canonical evaluator; reject the run if any provider, parse, missing-case, or fallback count is non-zero.
4. Review genuine per-dimension and per-category results and the ten weakest cases.
5. Group weaknesses into generalizable patterns rather than case-specific fixes.
6. Improve deterministic formatters and templates for the highest-evidence pattern first.
7. Preserve FactPlan grounding, consent, suppression, deterministic fallback, and SEND/SILENCE policy.
8. Run the full 97-test suite, double canonical hash comparison, independent scoring, and official compatibility after each optimization batch.
9. Refresh final_submission from the root, metadata, deployment evidence, and final report.

## 18. Readiness verdicts

### Contract readiness: GO

The written context-version contract is implemented transactionally and covered for insertion, equality, replacement, stale rejection, restart, races, scope isolation, response schemas, timestamps, and downstream side effects. All 97 tests pass and canonical output is unchanged.

### Evaluation readiness: PARTIAL / LIVE SCORING BLOCKED

The independent deterministic infrastructure, official instrumentation, datasets, resume support, structured artifacts, strict rubric, rate/budget controls, and dry-run tests are ready. Genuine score metrics and weakest-case analysis remain NOT MEASURED until an explicitly authorized provider is available.

### Submission readiness: NO-GO

Do not submit the current public deployment. It has not received this commit, its cold start exceeds the judge timeout, its state path is ephemeral, and its metadata is stale. Submission readiness becomes GO only after the fixed checkpoint is deployed to reliable persistent infrastructure and post-idle health, contract smoke tests, metadata, and final deterministic regressions pass.

Phase 1 is complete. Do not proceed to Phase 2 automatically.
