# December 2026 Phase 2 final acceptance

## 1. Executive summary

Local code and static artifacts are accepted. Full regression: **129 passed, 0 failed, 1 dependency deprecation warning**. Canonical output: **30 unique rows, 17 SEND, 13 SILENCE**, unchanged distribution. Genuine LLM scoring and a reliable final public deployment remain unresolved. This report records a local checkpoint, not a remote submission.

## 2. Time-boxed work completed

Inspected provider configuration without printing values; audited all canonical SEND messages; improved selected templates and rationale; tested 20 unseen context variants plus two version cases; replayed ten conversation scenarios; regenerated the static artifact; ran the independent dry-run and the instrumented official simulator; benchmarked local API behavior; synchronized and validated the submission bundle.

## 3. Genuine evaluation status

`GROQ_API_KEY` and `VERA_LLM_API_KEY` in the existing ignored environment configuration are empty. No authorized functional provider was established, so no provider connectivity/scoring request was made. **0/17 SEND messages received genuine LLM scores.** Average, median, per-dimension, per-category, weakest-by-score ranking and improvement percentage are **NOT MEASURED**. The official simulator made ten blocked provider attempts and printed ten heuristic fallback scores; its displayed 26/50 is not accepted as a judge result. See [Phase 2 dry-run summary](../evaluation/results/phase2/phase2_summary.md) and [instrumented simulator evidence](../evaluation/results/phase2/official_simulator_phase2.json).

## 4. Qualitatively weakest baseline messages

T01/T02 asked the merchant to supply constraints instead of advancing explicit planning intent. T07 ignored a Hindi preference and showed a raw ISO timestamp. T11/T12 were generic curiosity asks. T16 had a vague re-entry. T20 framed a supplied estimate too confidently. T21 presented a Tue–Thu offer in a Saturday match context. T24/T26 used mechanical metric phrasing. T28 ignored a Hindi-English preference; T30 repeated a deadline. These are source-grounded qualitative findings, not numeric scores.

## 5. Composition changes

`vera/planner.py`, `vera/templates.py` and `vera/policy.py` now select a matching active planning offer, preserve customer language preference and a supplied delivery flag, humanize selected dates, add a grounded dormant-call signal, and explain evidence, engagement and CTA in rationale. Planning CTAs are binary. Curiosity asks use category vocabulary. The IPL copy does not extend a weekday offer to a weekend match. Unsupported pricing, clinical claims and external-action claims remain absent. Changes are copied byte-for-byte into `final_submission/vera`.

## 6. Before/after canonical evidence

The source of truth is the Phase 1 artifact in Git at `c0f076e:submission.jsonl` and the [final artifact](../submission.jsonl). Body changes occurred in **12 of 17 SEND cases**; T05, T06, T09, T13 and T22 retain their prior bodies. Rationale changed for all SEND cases to include source paths and CTA reasoning; all 13 SILENCE rows retain their decision. No numerical quality change is asserted.

| ID | Previous output → updated output (abridged) | Context evidence and reason | Regression risk |
|---|---|---|---|
| T01 | “Which audience and constraints?” → “draft version one?” | Corporate thali intent and active ₹149 weekday thali; advances planning without inventing bulk pricing | Offer matching could select a loosely related title |
| T02 | Generic outline/qualification → bounded age, capacity, schedule outline | Kids yoga request; no camp fee/date inferred | Proposed outline topics are suggestions, not facts |
| T07 | English/raw ISO → respectful Hinglish/28 Apr | Customer `language_pref=hi`, named molecules, supplied refill date/address flag | Hindi register needs native review |
| T11 | Generic service ask → salon service ask | Salon category and curious trigger | Still intentionally low specificity |
| T12 | Generic question → menu/customer request | Restaurant category and curious trigger | Still intentionally low specificity |
| T16 | “pick that up?” → calls-down recovery checklist | 38-day dormancy, prior subscription topic, merchant calls delta −30% | Calls window is described generically |
| T20 | Estimated uplift → explicit “not a guarantee” | Trigger’s 30% estimate and verification path | Estimate itself is unverified externally |
| T21 | Raw ISO/match-day offer ambiguity → local time/no weekday extension | Match time and `is_weeknight=false`; active offer says Tue–Thu | Fixed offer-day string detection is narrow |
| T24 | “changed -50%” → “fell 50%” and diagnosis | Trigger calls delta, 7d window, baseline 12 | Baseline semantics supplied by trigger |
| T26 | “changed 15%” → “rose 15%”, likely driver qualified | Calls delta, baseline 18, `kids_yoga_post` | Causality remains uncertain |
| T28 | English/raw due date → Hinglish/12 Nov | Customer `hi-en mix`, supplied due date, offer and slots | Hindi register needs native review |
| T30 | Duplicate date → single sourced deadline | Digest title contains effective date; DCI circular source | If a future title says “effective” but omits date, deadline may be hidden |

The exact previous and final bodies are machine-readable in the two JSONL artifacts. Every final SEND has one question, the correct sender/recipient, supported numbers and dates, and no unsupported promise found by the independent audit. Category fit is strongest where category facts are concrete; low-stakes curious asks remain sparse by design. English is present in all canonical merchant language lists; customer Hindi/Hinglish is addressed in the two relevant canonical messages.

## 7. Adaptive context results

`tests/test_phase2_adaptability.py`: **22 passed**. Twenty independent unseen variants cover new planning topics/offers, updated performance and drivers, new curiosity events, customer name and language injection, missing optional driver, inactive/unrelated offers, unrelated and newly referenced digest items, conflicts, missing required facts, removed consent, wrong customer linkage, revised estimates and match offers. Two additional tests prove successive versions select the latest facts and stale versions cannot replace them. Synthetic trigger IDs are new and are not keyed to canonical test IDs.

## 8. Multi-turn replay results

`tests/test_phase2_replays.py`: **10 passed**. Interested merchant, offer/slot modification, sourced clarification, action request, wait, rejection, three-auto-reply termination, opt-out, repeated off-topic question and exact inbound replay were exercised. All requests completed under the 30-second test bound; no booking or external completion was fabricated. The existing conversation suite also passed.

## 9. Complete regression and API results

Full suite: **129 passed in 42.37 seconds**, 0 failed, 0 skipped, one Starlette/HTTPX deprecation warning. Existing tests cover all five required routes and teardown; idempotent 200 context replay, stale 409, atomic newer replacement, 20-action cap, empty `{"actions":[]}`, persistence, suppression, payload limit and no external LLM dependency in health. Official local compatibility: 45 contexts accepted, 5/5 ticks, 10 actions, zero network errors, 0 genuine LLM scores. The simulator’s success exit does not establish composition quality.

## 10. Latency and reliability

Local process start to healthy HTTP: **1,882 ms**. Thirty warm HTTP health requests: p50 **7.03 ms**, p95 **9.75 ms**, zero errors. In-process 50 health requests: p50 6.12 ms/p95 9.14 ms. Thirty context pushes: p50 14.84 ms/p95 22.04 ms. One action tick: 53.36 ms; 30 empty ticks: p50 5.32 ms/p95 6.73 ms; one reply: 32.30 ms. Forty concurrent health requests across 20 workers completed in 118.11 ms with zero errors. Independent 30-case composition median 93.41 ms/p95 116.86 ms. These are local measurements, not hosted latency. Previous public cold health was 27.53 s versus the official 5 s timeout; no post-deployment measurement exists.

## 11. Submission artifacts

Root: [bot.py](../bot.py), [submission.jsonl](../submission.jsonl), [README.md](../README.md), [requirements.txt](../requirements.txt), [render.yaml](../render.yaml). One-page official README and runtime bundle: [final_submission](../final_submission/README.md). Optional `conversation_handlers.py` was omitted because the HTTP `/v1/reply` route already provides verified stateful replay; no standalone `ConversationState` adapter was needed for the required URL contract. The bundle imports with Python 3.12 and declared dependencies, and all 29 tracked bundle files match their root counterparts except its deliberately shorter README.

## 12. Deployment preparation and user actions

The manifest starts one Uvicorn worker on `$PORT`, uses `/v1/healthz`, and defaults to deterministic mode. Current `render.yaml` specifies a free plan and `/tmp/vera/state.sqlite3`; it cannot establish cold-start or restart-persistence acceptance. No supported tunnel CLI or authorized always-on host was found locally. The submitter must select an authorized non-suspending HTTPS instance with persistent storage, set `VERA_DB_PATH` to its mounted disk, configure the final team metadata without secrets in Git, deploy the final commit, and verify five post-idle health checks below five seconds plus a full local-to-public contract replay. A purchase or deployment needs separate authorization; neither occurred here. The official [challenge page](https://partners.magicpin.com/vera/ai-challenge/index.html) requests one public bot base URL and the five live endpoints.

## 13. Local commit

The checkpoint commit is created after this report is staged with message `feat: finalize context-grounded VERA challenge submission`. Its exact SHA is reported in the final handoff and `git log -1`; embedding a commit’s own SHA in its contents would change that SHA.

## 14. Remaining risks

No genuine evaluator result; no provider credential or approved billing route. Public free-host cold start and ephemeral SQLite remain P0 deployment risks. The two Hinglish customer messages and conditional offer matching should be reviewed by a native operator before production use. The ignored local `.env` remains outside Git. A broad dependency range was freshly installed and passed tests, but exact dependency locking is not part of this time-box. The host approached its disk limit during validation; only temporary Phase 2 cache/test files were removed, while declared dependency targets remain outside the bundle.

## 15. GO/NO-GO verdicts

| Gate | Verdict | Basis |
|---|---|---|
| Code | **GO** | 129/129 tests, deterministic eligibility and replay, local API latency under contract |
| Evaluation | **NO-GO for score claims** | 0 genuine scores; all numerical LLM quality scores NOT MEASURED |
| Artifacts | **GO** | 30 valid unique rows, 17/13 distribution, clean import, bundle synchronized, one-page README |
| Deployment | **NO-GO** | Final commit not public; previous cold health >5 s and `/tmp` state ephemeral |
