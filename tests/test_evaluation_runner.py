from __future__ import annotations

import json

import pytest

from evaluation.runner import (
    ContextDataset,
    EvaluationError,
    NOT_MEASURED,
    canonical_run,
    load_completed,
    numeric_claims,
    parse_args,
)


def test_environment_and_cli_configuration(monkeypatch, tmp_path):
    monkeypatch.setenv("VERA_EVAL_PROVIDER", "openai")
    monkeypatch.setenv("VERA_EVAL_MODEL", "model-from-env")
    config = parse_args(
        [
            "--mode",
            "canonical",
            "--dataset",
            "expanded",
            "--dry-run",
            "--output-dir",
            str(tmp_path),
        ]
    )
    assert config.provider == "openai"
    assert config.model == "model-from-env"
    assert config.dry_run is True


def test_expanded_dataset_counts_and_hash():
    dataset = ContextDataset("expanded")
    assert len(dataset.categories) == 5
    assert len(dataset.merchants) == 50
    assert len(dataset.customers) == 200
    assert len(dataset.triggers) == 100
    assert len(dataset.pairs) == 30
    assert len(dataset.hash) == 64


def test_seed_dataset_counts():
    dataset = ContextDataset("seed")
    assert len(dataset.categories) == 5
    assert len(dataset.merchants) == 10
    assert len(dataset.customers) == 15
    assert len(dataset.triggers) == 25


def test_seed_dataset_cannot_run_canonical(tmp_path):
    config = parse_args(
        [
            "--mode",
            "canonical",
            "--dataset",
            "seed",
            "--dry-run",
            "--output-dir",
            str(tmp_path),
        ]
    )
    with pytest.raises(EvaluationError):
        canonical_run(config)


def test_numeric_claims_only_flags_unsupported_values():
    context = {"price": 299, "ctr": 0.25}
    assert numeric_claims(
        "Offer is 299 and CTR is 25%.", context
    ) == []
    assert numeric_claims("Offer is 999.", context) == ["999"]


def test_resume_reader_accepts_measured_and_not_measured(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "test_id": "T01",
                        "evaluation_status": "complete",
                    }
                ),
                json.dumps(
                    {
                        "test_id": "T02",
                        "evaluation_status": "not_measured",
                    }
                ),
                json.dumps(
                    {
                        "test_id": "T03",
                        "evaluation_status": "failed",
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )
    assert load_completed(path) == {"T01", "T02"}


def test_canonical_dry_run_writes_required_artifacts(tmp_path):
    config = parse_args(
        [
            "--mode",
            "canonical",
            "--dataset",
            "expanded",
            "--dry-run",
            "--output-dir",
            str(tmp_path),
        ]
    )
    summary = canonical_run(config)
    assert summary["send_denominator"] == 17
    assert summary["silence_denominator"] == 13
    assert summary["average_send_score"] == NOT_MEASURED
    assert summary["send_scores_measured"] == 0
    assert (tmp_path / "phase1_baseline.json").is_file()
    assert (tmp_path / "phase1_case_scores.jsonl").is_file()
    assert (tmp_path / "phase1_summary.md").is_file()
    rows = (
        tmp_path / "phase1_case_scores.jsonl"
    ).read_text(encoding="utf-8").splitlines()
    assert len(rows) == 30
    assert all(
        "heuristic" not in line.casefold() for line in rows
    )
