"""Non-billable instrumentation wrapper for the unchanged official simulator."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import judge_simulator as official


class FixedDateTime(datetime):
    fixed_now = datetime(2026, 4, 26, 10, 0, 0)

    @classmethod
    def utcnow(cls):
        return cls.fixed_now


class BlockedProvider(official.LLMProvider):
    """Proves official scoring flow without making a provider request."""

    def __init__(self, counters: dict[str, Any]):
        self.counters = counters

    def complete(self, prompt: str, system: str = None) -> str:
        self.counters["provider_failures"] += 1
        raise RuntimeError("provider calls disabled for Phase 1")

    def name(self) -> str:
        return "BLOCKED (no billable calls authorized)"


class InstrumentedClient(official.BotClient):
    def __init__(self, base_url: str, counters: dict[str, Any]):
        super().__init__(base_url)
        self.counters = counters

    def push_context(self, scope, cid, version, payload):
        data, error, latency = super().push_context(
            scope, cid, version, payload
        )
        if error or not data or not data.get("accepted"):
            self.counters["failed_context_pushes"] += 1
        else:
            self.counters["contexts_pushed"] += 1
        return data, error, latency

    def tick(self, triggers):
        self.counters["ticks_attempted"] += 1
        data, error, latency = super().tick(triggers)
        if error:
            self.counters["network_errors"].append(error)
        else:
            self.counters["ticks_completed"] += 1
            self.counters["actions_generated"] += len(
                (data or {}).get("actions", [])
            )
        return data, error, latency


def run(base_url: str, output: Path) -> tuple[int, dict[str, Any]]:
    counters: dict[str, Any] = {
        "scenario": "full_evaluation",
        "base_url": base_url,
        "contexts_pushed": 0,
        "failed_context_pushes": 0,
        "ticks_attempted": 0,
        "ticks_completed": 0,
        "actions_generated": 0,
        "genuine_llm_scores": 0,
        "fallback_scores": 0,
        "provider_failures": 0,
        "network_errors": [],
        "provider_status": "BLOCKED",
        "model": "NOT MEASURED",
    }
    original_datetime = official.datetime
    original_fallback = official.LLMScorer._fallback_score

    def counted_fallback(self, action):
        counters["fallback_scores"] += 1
        return original_fallback(self, action)

    official.datetime = FixedDateTime
    official.LLMScorer._fallback_score = counted_fallback
    judge = official.JudgeSimulator(BlockedProvider(counters))
    judge.client = InstrumentedClient(base_url, counters)
    try:
        logical_success = judge.run("full_evaluation")
        exit_code = 0 if logical_success else 1
    except Exception as exc:
        logical_success = False
        exit_code = 1
        counters["network_errors"].append(str(exc))
    finally:
        official.datetime = original_datetime
        official.LLMScorer._fallback_score = original_fallback
        try:
            judge.client._request("POST", "/v1/teardown")
        except Exception:
            pass
    counters["official_logical_success"] = logical_success
    counters["exit_code"] = exit_code
    counters["successful_composition_evaluation"] = (
        counters["genuine_llm_scores"] > 0
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(counters, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return exit_code, counters


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:8080"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=(
            Path(__file__).resolve().parent
            / "results"
            / "official_simulator_phase1.json"
        ),
    )
    args = parser.parse_args(argv)
    exit_code, counters = run(args.base_url, args.output)
    print(json.dumps(counters, indent=2, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
