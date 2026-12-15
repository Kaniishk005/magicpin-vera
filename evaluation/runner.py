"""Reproducible VERA evaluation runner, separate from the official simulator."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import subprocess
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib import error as urlerror
from urllib import request as urlrequest


ROOT = Path(__file__).resolve().parents[1]
RUBRIC_VERSION = "vera-independent-composition-v1"
DIMENSIONS = (
    "specificity",
    "category_fit",
    "merchant_fit",
    "trigger_relevance",
    "engagement_compulsion",
)
NOT_MEASURED = "NOT MEASURED"


@dataclass(frozen=True)
class RunnerConfig:
    mode: str
    dataset: str
    base_url: str
    provider: str
    model: str
    dry_run: bool
    timeout: float
    retries: int
    backoff: float
    rate_limit_seconds: float
    max_llm_calls: int
    resume: bool
    now: str | None
    output_dir: Path


class EvaluationError(RuntimeError):
    pass


class BudgetExceeded(EvaluationError):
    pass


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def append_jsonl(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")


def dataset_manifest(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda item: item.as_posix()):
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def git_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(
        0,
        min(len(ordered) - 1, int(len(ordered) * fraction + 0.999999) - 1),
    )
    return ordered[index]


class ContextDataset:
    def __init__(self, selection: str):
        self.selection = selection
        if selection == "expanded":
            self.root = ROOT / "expanded"
            self.categories = self._directory_index("categories", "slug")
            self.merchants = self._directory_index("merchants", "merchant_id")
            self.customers = self._directory_index("customers", "customer_id")
            self.triggers = self._directory_index("triggers", "id")
            self.pairs = read_json(self.root / "test_pairs.json")["pairs"]
            self.files = list(self.root.rglob("*.json"))
        elif selection == "seed":
            self.root = ROOT / "dataset"
            self.categories = self._directory_index("categories", "slug")
            self.merchants = self._seed_index(
                "merchants_seed.json", "merchants", "merchant_id"
            )
            self.customers = self._seed_index(
                "customers_seed.json", "customers", "customer_id"
            )
            self.triggers = self._seed_index(
                "triggers_seed.json", "triggers", "id"
            )
            self.pairs = []
            self.files = list(self.root.rglob("*.json"))
        else:
            raise EvaluationError(f"unsupported dataset: {selection}")
        self.hash = dataset_manifest(self.files)

    def _directory_index(
        self, folder: str, key: str
    ) -> dict[str, dict[str, Any]]:
        values: dict[str, dict[str, Any]] = {}
        for path in (self.root / folder).glob("*.json"):
            item = read_json(path)
            values[str(item[key])] = item
        return values

    def _seed_index(
        self, name: str, container: str, key: str
    ) -> dict[str, dict[str, Any]]:
        values = read_json(self.root / name).get(container, [])
        return {str(item[key]): item for item in values}

    def canonical_context(
        self, pair: dict[str, Any]
    ) -> tuple[dict, dict, dict, dict | None]:
        trigger = self.triggers[pair["trigger_id"]]
        merchant = self.merchants[pair["merchant_id"]]
        category = self.categories[merchant["category_slug"]]
        customer = (
            self.customers.get(pair.get("customer_id"))
            if pair.get("customer_id")
            else None
        )
        return category, merchant, trigger, customer


def compact_context(
    category: dict,
    merchant: dict,
    trigger: dict,
    customer: dict | None,
) -> dict:
    """Return every context object available to compose for this case."""
    return {
        "category": category,
        "merchant": merchant,
        "trigger": trigger,
        "customer": customer,
    }


def decision_time(trigger: dict[str, Any]) -> datetime:
    expiry = trigger.get("expires_at")
    if isinstance(expiry, str):
        try:
            return datetime.fromisoformat(
                expiry.replace("Z", "+00:00")
            ) - timedelta(hours=1)
        except ValueError:
            pass
    return datetime(2026, 4, 26, tzinfo=timezone.utc)


def audit_silence(
    category: dict,
    merchant: dict,
    trigger: dict,
    customer: dict | None,
) -> dict[str, Any]:
    from vera.eligibility import EligibilityEvaluator
    from vera.policy import TRIGGER_POLICIES
    from vera.resolver import ContextResolver
    from vera.state import SQLiteState

    with tempfile.TemporaryDirectory(
        prefix="vera-silence-audit-"
    ) as directory:
        state = SQLiteState(Path(directory) / "state.sqlite3")
        delivered = "2026-04-26T00:00:00+00:00"
        state.upsert_context(
            scope="category",
            context_id=category["slug"],
            version=1,
            payload=category,
            delivered_at=delivered,
        )
        state.upsert_context(
            scope="merchant",
            context_id=merchant["merchant_id"],
            version=1,
            payload=merchant,
            delivered_at=delivered,
        )
        if customer is not None:
            state.upsert_context(
                scope="customer",
                context_id=customer["customer_id"],
                version=1,
                payload=customer,
                delivered_at=delivered,
            )
        state.upsert_context(
            scope="trigger",
            context_id=trigger["id"],
            version=1,
            payload=trigger,
            delivered_at=delivered,
        )
        resolved = ContextResolver(state).resolve(trigger["id"])
        policy = TRIGGER_POLICIES.get(str(trigger.get("kind")))
        if policy is None:
            return {"status": "justified", "reasons": ["unknown_kind"]}
        result = EligibilityEvaluator(state).evaluate(
            resolved, policy, decision_time(trigger)
        )
        return {
            "status": "justified" if not result.eligible else "unjustified",
            "reasons": list(result.reasons),
        }


def numeric_claims(body: str, context: dict[str, Any]) -> list[str]:
    serialized = json.dumps(context, ensure_ascii=False).casefold()
    unsupported: list[str] = []
    for claim in re.findall(r"(?<![\w])\d+(?:\.\d+)?%?", body):
        raw = claim.rstrip("%")
        if claim.casefold() in serialized or raw in serialized:
            continue
        try:
            number = float(raw)
        except ValueError:
            continue
        derived = (
            str(number / 100).rstrip("0").rstrip(".")
            if claim.endswith("%")
            else ""
        )
        if derived and derived in serialized:
            continue
        unsupported.append(claim)
    return sorted(set(unsupported))


class LLMJudge:
    ENDPOINTS = {
        "groq": "https://api.groq.com/openai/v1/chat/completions",
        "openai": "https://api.openai.com/v1/chat/completions",
        "openrouter": "https://openrouter.ai/api/v1/chat/completions",
        "deepseek": "https://api.deepseek.com/v1/chat/completions",
    }
    KEY_ENV = {
        "groq": "GROQ_API_KEY",
        "openai": "OPENAI_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
    }

    def __init__(self, config: RunnerConfig):
        self.config = config
        self.calls = 0
        self.provider_failures = 0
        self.last_call_at = 0.0
        self.key = os.getenv(self.KEY_ENV.get(config.provider, ""), "")
        if (
            not config.dry_run
            and config.provider != "ollama"
            and not self.key
        ):
            raise EvaluationError(
                "provider credential unavailable in "
                + self.KEY_ENV.get(config.provider, "environment")
            )

    def score(
        self, prompt: str
    ) -> tuple[dict[str, Any], dict[str, int | None]]:
        if self.config.dry_run:
            raise EvaluationError("dry-run does not produce LLM scores")
        if self.calls >= self.config.max_llm_calls:
            raise BudgetExceeded("maximum LLM-call budget reached")
        self.calls += 1
        elapsed = time.monotonic() - self.last_call_at
        if elapsed < self.config.rate_limit_seconds:
            time.sleep(self.config.rate_limit_seconds - elapsed)
        response = self._request_with_retries(prompt)
        self.last_call_at = time.monotonic()
        content = response["choices"][0]["message"]["content"]
        match = re.search(r"\{[\s\S]*\}", content)
        if not match:
            raise EvaluationError("provider response contained no JSON object")
        parsed = json.loads(match.group())
        for dimension in DIMENSIONS:
            value = parsed.get(dimension)
            if not isinstance(value, int) or not 0 <= value <= 10:
                raise EvaluationError(f"invalid score for {dimension}")
        usage = response.get("usage") or {}
        return parsed, {
            "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"),
        }

    def _request_with_retries(self, prompt: str) -> dict[str, Any]:
        endpoint = os.getenv(
            "VERA_EVAL_LLM_BASE_URL"
        ) or self.ENDPOINTS.get(self.config.provider)
        if self.config.provider == "ollama":
            endpoint = (
                endpoint
                or "http://127.0.0.1:11434/v1/chat/completions"
            )
        if not endpoint:
            raise EvaluationError(
                f"unsupported provider: {self.config.provider}"
            )
        payload = json.dumps(
            {
                "model": self.config.model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are an independent evaluator. Return strict "
                            "JSON only. Do not reward unsupported claims."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            }
        ).encode()
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        for attempt in range(self.config.retries + 1):
            try:
                request = urlrequest.Request(
                    endpoint,
                    data=payload,
                    headers=headers,
                    method="POST",
                )
                with urlrequest.urlopen(
                    request, timeout=self.config.timeout
                ) as response:
                    return json.loads(response.read().decode())
            except urlerror.HTTPError as exc:
                retryable = exc.code == 429 or 500 <= exc.code < 600
                if not retryable or attempt >= self.config.retries:
                    self.provider_failures += 1
                    raise EvaluationError(
                        f"provider HTTP {exc.code}"
                    ) from exc
                retry_after = exc.headers.get("Retry-After")
                delay = (
                    float(retry_after)
                    if retry_after and retry_after.isdigit()
                    else self.config.backoff * (2**attempt)
                )
                time.sleep(delay)
            except (urlerror.URLError, TimeoutError) as exc:
                if attempt >= self.config.retries:
                    self.provider_failures += 1
                    raise EvaluationError(
                        "provider network failure"
                    ) from exc
                time.sleep(self.config.backoff * (2**attempt))
        raise EvaluationError("provider retries exhausted")


def scoring_prompt(
    case_id: str,
    output: dict[str, Any],
    context: dict[str, Any],
) -> str:
    schema = {dimension: "integer 0-10" for dimension in DIMENSIONS}
    schema.update(
        {
            "evidence": (
                "object mapping each dimension to concrete context evidence"
            ),
            "unsupported_claims": "array of exact unsupported claims",
            "engagement_lever": "short string",
            "weak_language": "array",
            "missed_personalization": "array",
            "explanation": "short evidence-based explanation",
        }
    )
    return json.dumps(
        {
            "rubric_version": RUBRIC_VERSION,
            "case_id": case_id,
            "rules": {
                "specificity": "verifiable concrete facts from context",
                "category_fit": "voice and vocabulary fit",
                "merchant_fit": "personalization to this recipient",
                "trigger_relevance": "clear connection to why now",
                "engagement_compulsion": (
                    "credible low-friction reason to reply"
                ),
            },
            "output": output,
            "available_context": context,
            "required_response": schema,
        },
        ensure_ascii=False,
    )


def load_completed(path: Path) -> set[str]:
    if not path.exists():
        return set()
    completed: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("evaluation_status") in {
            "complete",
            "not_measured",
        }:
            completed.add(str(item.get("test_id")))
    return completed


def canonical_run(config: RunnerConfig) -> dict[str, Any]:
    if config.dataset != "expanded":
        raise EvaluationError(
            "canonical mode requires the expanded dataset"
        )
    from bot import compose

    dataset = ContextDataset(config.dataset)
    case_path = config.output_dir / "phase1_case_scores.jsonl"
    if not config.resume:
        case_path.parent.mkdir(parents=True, exist_ok=True)
        case_path.write_text("", encoding="utf-8")
    completed = load_completed(case_path) if config.resume else set()
    judge = LLMJudge(config)
    started = time.monotonic()
    latencies: list[float] = []
    attempted = successful = failed = 0
    send_count = silence_count = 0
    justified_silence = unjustified_silence = 0
    unsupported_total = invalid_schema = 0
    scores: list[int] = []
    dimension_values: dict[str, list[int]] = {
        item: [] for item in DIMENSIONS
    }
    categories: dict[str, list[int]] = {}

    for pair in dataset.pairs:
        test_id = pair["test_id"]
        if test_id in completed:
            continue
        attempted += 1
        category, merchant, trigger, customer = (
            dataset.canonical_context(pair)
        )
        began = time.perf_counter()
        output = compose(category, merchant, trigger, customer)
        latency_ms = (time.perf_counter() - began) * 1000
        latencies.append(latency_ms)
        decision = "SEND" if output.get("body") else "SILENCE"
        record: dict[str, Any] = {
            "test_id": test_id,
            "decision": decision,
            "category": category["slug"],
            "output": output,
            "composition_latency_ms": round(latency_ms, 3),
            "rubric_version": RUBRIC_VERSION,
            "provider": config.provider if not config.dry_run else None,
            "model": config.model if not config.dry_run else None,
        }
        expected_keys = {
            "body",
            "cta",
            "send_as",
            "suppression_key",
            "rationale",
        }
        schema_valid = set(output) == expected_keys
        record["schema_valid"] = schema_valid
        invalid_schema += int(not schema_valid)
        context = compact_context(
            category, merchant, trigger, customer
        )
        if decision == "SILENCE":
            silence_count += 1
            audit = audit_silence(
                category, merchant, trigger, customer
            )
            record["silence_audit"] = audit
            justified_silence += int(
                audit["status"] == "justified"
            )
            unjustified_silence += int(
                audit["status"] == "unjustified"
            )
            record["evaluation_status"] = "complete"
            successful += 1
        else:
            send_count += 1
            local_unsupported = numeric_claims(
                output["body"], context
            )
            record["local_unsupported_numeric_claims"] = (
                local_unsupported
            )
            unsupported_total += len(local_unsupported)
            record["available_relevant_facts"] = context
            if config.dry_run:
                record.update(
                    {
                        "evaluation_status": "not_measured",
                        "scores": None,
                        "total_score": None,
                        "reason": (
                            "LLM scoring blocked or dry-run selected"
                        ),
                    }
                )
                successful += 1
            else:
                try:
                    result, usage = judge.score(
                        scoring_prompt(test_id, output, context)
                    )
                    total = sum(
                        result[item] for item in DIMENSIONS
                    )
                    record.update(
                        {
                            "evaluation_status": "complete",
                            "scores": {
                                item: result[item]
                                for item in DIMENSIONS
                            },
                            "total_score": total,
                            "evidence": result.get("evidence"),
                            "unsupported_claims": result.get(
                                "unsupported_claims", []
                            ),
                            "engagement_lever": result.get(
                                "engagement_lever"
                            ),
                            "weak_language": result.get(
                                "weak_language", []
                            ),
                            "missed_personalization": result.get(
                                "missed_personalization", []
                            ),
                            "explanation": result.get("explanation"),
                            "usage": usage,
                        }
                    )
                    scores.append(total)
                    categories.setdefault(
                        category["slug"], []
                    ).append(total)
                    for item in DIMENSIONS:
                        dimension_values[item].append(result[item])
                    successful += 1
                except Exception as exc:
                    failed += 1
                    record.update(
                        {
                            "evaluation_status": "failed",
                            "scores": None,
                            "total_score": None,
                            "error": str(exc),
                        }
                    )
        append_jsonl(case_path, record)

    runtime = time.monotonic() - started
    scored = len(scores)
    summary: dict[str, Any] = {
        "mode": "canonical",
        "dry_run": config.dry_run,
        "attempted_cases": attempted,
        "successfully_evaluated_cases": successful,
        "failed_cases": failed,
        "provider_failures": judge.provider_failures,
        "provider": None if config.dry_run else config.provider,
        "model": None if config.dry_run else config.model,
        "rubric_version": RUBRIC_VERSION,
        "dataset": config.dataset,
        "dataset_hash": dataset.hash,
        "commit_sha": git_sha(),
        "runtime_seconds": round(runtime, 3),
        "llm_calls": judge.calls,
        "send_denominator": send_count,
        "silence_denominator": silence_count,
        "send_scores_measured": scored,
        "average_send_score": (
            round(statistics.mean(scores), 3)
            if scores
            else NOT_MEASURED
        ),
        "median_send_score": (
            round(statistics.median(scores), 3)
            if scores
            else NOT_MEASURED
        ),
        "minimum_send_score": min(scores)
        if scores
        else NOT_MEASURED,
        "maximum_send_score": max(scores)
        if scores
        else NOT_MEASURED,
        "per_dimension_averages": {
            item: (
                round(statistics.mean(values), 3)
                if values
                else NOT_MEASURED
            )
            for item, values in dimension_values.items()
        },
        "per_category_averages": (
            {
                item: round(statistics.mean(values), 3)
                for item, values in sorted(categories.items())
            }
            if categories
            else NOT_MEASURED
        ),
        "score_bands": {
            "below_30": (
                sum(value < 30 for value in scores)
                if scores
                else NOT_MEASURED
            ),
            "30_to_39": (
                sum(30 <= value <= 39 for value in scores)
                if scores
                else NOT_MEASURED
            ),
            "40_to_44": (
                sum(40 <= value <= 44 for value in scores)
                if scores
                else NOT_MEASURED
            ),
            "45_or_above": (
                sum(value >= 45 for value in scores)
                if scores
                else NOT_MEASURED
            ),
        },
        "justified_silence": justified_silence,
        "unjustified_silence": unjustified_silence,
        "unsupported_numeric_claims": unsupported_total,
        "invalid_output_schemas": invalid_schema,
        "evaluation_coverage": (
            f"{scored}/{send_count} SEND LLM-scored; "
            f"{justified_silence + unjustified_silence}/"
            f"{silence_count} SILENCE audited"
        ),
        "median_composition_latency_ms": (
            round(statistics.median(latencies), 3)
            if latencies
            else None
        ),
        "p95_composition_latency_ms": (
            round(percentile(latencies, 0.95), 3)
            if latencies
            else None
        ),
        "ten_weakest_cases": (
            weakest_cases(case_path, 10)
            if scores
            else NOT_MEASURED
        ),
    }
    write_json(config.output_dir / "phase1_baseline.json", summary)
    write_summary(
        config.output_dir / "phase1_summary.md", summary
    )
    return summary


def weakest_cases(
    path: Path, limit: int
) -> list[dict[str, Any]]:
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    scored = [
        row
        for row in rows
        if isinstance(row.get("total_score"), int)
    ]
    return [
        {
            "test_id": row["test_id"],
            "message": row["output"]["body"],
            "available_relevant_facts": row.get(
                "available_relevant_facts"
            ),
            "scores": row.get("scores"),
            "total_score": row.get("total_score"),
            "explanation": row.get("explanation"),
            "proposed_generalizable_improvement": row.get(
                "missed_personalization"
            ),
        }
        for row in sorted(
            scored, key=lambda item: item["total_score"]
        )[:limit]
    ]


def write_summary(path: Path, summary: dict[str, Any]) -> None:
    lines = [
        "# Phase 1 independent evaluation summary",
        "",
        f"- Rubric: {summary['rubric_version']}",
        f"- Dataset hash: {summary['dataset_hash']}",
        f"- Commit: {summary['commit_sha']}",
        (
            "- Provider/model: "
            f"{summary['provider'] or NOT_MEASURED} / "
            f"{summary['model'] or NOT_MEASURED}"
        ),
        f"- SEND denominator: {summary['send_denominator']}",
        f"- SILENCE denominator: {summary['silence_denominator']}",
        f"- Average SEND score: {summary['average_send_score']}",
        f"- Median SEND score: {summary['median_send_score']}",
        (
            "- Min/max SEND score: "
            f"{summary['minimum_send_score']} / "
            f"{summary['maximum_send_score']}"
        ),
        (
            "- Per-dimension averages: "
            + json.dumps(
                summary["per_dimension_averages"], sort_keys=True
            )
        ),
        (
            "- Per-category averages: "
            + json.dumps(
                summary["per_category_averages"], sort_keys=True
            )
        ),
        (
            "- Score bands: "
            + json.dumps(summary["score_bands"], sort_keys=True)
        ),
        (
            "- Justified/unjustified SILENCE: "
            f"{summary['justified_silence']} / "
            f"{summary['unjustified_silence']}"
        ),
        (
            "- Unsupported numeric claims: "
            f"{summary['unsupported_numeric_claims']}"
        ),
        f"- Invalid schemas: {summary['invalid_output_schemas']}",
        f"- Coverage: {summary['evaluation_coverage']}",
        (
            "- Median/p95 composition latency: "
            f"{summary['median_composition_latency_ms']} ms / "
            f"{summary['p95_composition_latency_ms']} ms"
        ),
        "",
        "## Ten weakest cases",
        "",
    ]
    if summary["ten_weakest_cases"] == NOT_MEASURED:
        lines.append(
            "NOT MEASURED — no genuine LLM scores were produced; "
            "no heuristic ranking is substituted."
        )
    else:
        for index, item in enumerate(
            summary["ten_weakest_cases"], 1
        ):
            lines.extend(
                [
                    (
                        f"### {index}. {item['test_id']} — "
                        f"{item['total_score']}/50"
                    ),
                    "",
                    item["message"],
                    "",
                    json.dumps(
                        item, ensure_ascii=False, indent=2
                    ),
                    "",
                ]
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class APIClient:
    def __init__(self, config: RunnerConfig):
        self.config = config
        self.requests = 0
        self.failures = 0

    def call(
        self,
        method: str,
        path: str,
        body: dict | None = None,
    ) -> tuple[int, dict, float]:
        payload = (
            json.dumps(body).encode()
            if body is not None
            else None
        )
        headers = {"Content-Type": "application/json"}
        for attempt in range(self.config.retries + 1):
            began = time.perf_counter()
            try:
                request = urlrequest.Request(
                    self.config.base_url.rstrip("/") + path,
                    data=payload,
                    headers=headers,
                    method=method,
                )
                self.requests += 1
                with urlrequest.urlopen(
                    request, timeout=self.config.timeout
                ) as response:
                    return (
                        response.status,
                        json.loads(response.read().decode()),
                        (time.perf_counter() - began) * 1000,
                    )
            except urlerror.HTTPError as exc:
                data = json.loads(exc.read().decode())
                return (
                    exc.code,
                    data,
                    (time.perf_counter() - began) * 1000,
                )
            except (urlerror.URLError, TimeoutError) as exc:
                if attempt >= self.config.retries:
                    self.failures += 1
                    raise EvaluationError(
                        f"API request failed: {path}"
                    ) from exc
                time.sleep(self.config.backoff * (2**attempt))
        raise EvaluationError("API retries exhausted")


def official_compat_run(config: RunnerConfig) -> dict[str, Any]:
    dataset = ContextDataset(config.dataset)
    if config.dry_run:
        result = {
            "mode": "official-compat",
            "dry_run": True,
            "dataset": config.dataset,
            "dataset_hash": dataset.hash,
            "base_url": config.base_url,
            "contexts_planned": {
                "category": len(dataset.categories),
                "merchant": len(dataset.merchants),
                "customer": 0,
                "trigger": len(dataset.triggers),
            },
            "ticks_planned": (len(dataset.triggers) + 4) // 5,
            "llm_scores": NOT_MEASURED,
        }
        write_json(
            config.output_dir / "official_simulator_phase1.json",
            result,
        )
        return result

    client = APIClient(config)
    contexts_pushed = failed_pushes = ticks_completed = actions = 0
    network_errors: list[str] = []
    client.call("POST", "/v1/teardown")
    health = client.call("GET", "/v1/healthz")
    metadata = client.call("GET", "/v1/metadata")
    delivered = (
        config.now or datetime.now(timezone.utc).isoformat()
    )
    for scope, values in (
        ("category", dataset.categories),
        ("merchant", dataset.merchants),
        ("trigger", dataset.triggers),
    ):
        for context_id, payload in values.items():
            status, response, _ = client.call(
                "POST",
                "/v1/context",
                {
                    "scope": scope,
                    "context_id": context_id,
                    "version": 1,
                    "payload": payload,
                    "delivered_at": delivered,
                },
            )
            if status == 200 and response.get("accepted"):
                contexts_pushed += 1
            else:
                failed_pushes += 1
    trigger_ids = list(dataset.triggers)
    now = (
        config.now or datetime.now(timezone.utc).isoformat()
    )
    ticks_attempted = 0
    for offset in range(0, len(trigger_ids), 5):
        ticks_attempted += 1
        try:
            status, response, _ = client.call(
                "POST",
                "/v1/tick",
                {
                    "now": now,
                    "available_triggers": trigger_ids[
                        offset : offset + 5
                    ],
                },
            )
            if status == 200:
                ticks_completed += 1
                actions += len(response.get("actions", []))
        except EvaluationError as exc:
            network_errors.append(str(exc))
    client.call("POST", "/v1/teardown")
    result = {
        "mode": "official-compat",
        "dry_run": False,
        "dataset": config.dataset,
        "dataset_hash": dataset.hash,
        "base_url": config.base_url,
        "health": health[1],
        "metadata": metadata[1],
        "contexts_pushed": contexts_pushed,
        "failed_context_pushes": failed_pushes,
        "ticks_attempted": ticks_attempted,
        "ticks_completed": ticks_completed,
        "actions_generated": actions,
        "genuine_llm_scores": 0,
        "fallback_scores": 0,
        "network_errors": network_errors,
        "provider_failures": 0,
        "note": (
            "API compatibility only; official LLM scoring remains "
            "separate"
        ),
    }
    write_json(
        config.output_dir / "official_simulator_phase1.json",
        result,
    )
    return result


def parse_args(
    argv: list[str] | None = None,
) -> RunnerConfig:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=("canonical", "official-compat"),
        default="canonical",
    )
    parser.add_argument(
        "--dataset",
        choices=("seed", "expanded"),
        default="expanded",
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv(
            "VERA_EVAL_BASE_URL", "http://127.0.0.1:8080"
        ),
    )
    parser.add_argument(
        "--provider",
        default=os.getenv("VERA_EVAL_PROVIDER", "groq"),
    )
    parser.add_argument(
        "--model",
        default=os.getenv(
            "VERA_EVAL_MODEL", "openai/gpt-oss-20b"
        ),
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.getenv("VERA_EVAL_TIMEOUT", "30")),
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=int(os.getenv("VERA_EVAL_RETRIES", "2")),
    )
    parser.add_argument(
        "--backoff",
        type=float,
        default=float(os.getenv("VERA_EVAL_BACKOFF", "1")),
    )
    parser.add_argument(
        "--rate-limit-seconds",
        type=float,
        default=float(
            os.getenv("VERA_EVAL_RATE_LIMIT_SECONDS", "0.5")
        ),
    )
    parser.add_argument(
        "--max-llm-calls",
        type=int,
        default=int(os.getenv("VERA_EVAL_MAX_LLM_CALLS", "30")),
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--now", default=os.getenv("VERA_EVAL_NOW")
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "evaluation" / "results",
    )
    args = parser.parse_args(argv)
    return RunnerConfig(
        mode=args.mode,
        dataset=args.dataset,
        base_url=args.base_url,
        provider=args.provider,
        model=args.model,
        dry_run=args.dry_run,
        timeout=args.timeout,
        retries=args.retries,
        backoff=args.backoff,
        rate_limit_seconds=args.rate_limit_seconds,
        max_llm_calls=args.max_llm_calls,
        resume=args.resume,
        now=args.now,
        output_dir=args.output_dir,
    )


def main(argv: list[str] | None = None) -> int:
    config = parse_args(argv)
    try:
        result = (
            canonical_run(config)
            if config.mode == "canonical"
            else official_compat_run(config)
        )
    except EvaluationError as exc:
        print(f"evaluation failed: {exc}")
        return 1
    print(
        json.dumps(
            result, ensure_ascii=False, indent=2, sort_keys=True
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
