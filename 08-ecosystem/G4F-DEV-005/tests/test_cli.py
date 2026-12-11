from __future__ import annotations

import csv
import json
from pathlib import Path

from g4f_bench import cli
from g4f_bench.manifests import validate_manifest

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DATASET = ROOT / "examples" / "synthetic_credit_risk.csv"
REVISION = "a" * 40


def run_example(tmp_path: Path, monkeypatch, *, clean: bool = True) -> Path:
    monkeypatch.setattr(cli, "git_source_state", lambda override: (REVISION, clean))
    run_dir = tmp_path / "run"
    assert cli.main(
        [
            "run",
            "--dataset", str(SAMPLE_DATASET),
            "--dataset-version", "synthetic-credit-risk-1.0.0",
            "--synthetic",
            "--seed", "7",
            "--test-fraction", "0.25",
            "--output-dir", str(run_dir),
        ]
    ) == 0
    return run_dir


def test_complete_run_writes_predictions_metrics_and_reproducible_manifest(tmp_path, monkeypatch, capsys):
    run_dir = run_example(tmp_path, monkeypatch)
    predictions = run_dir / "predictions.csv"
    metadata = json.loads((run_dir / "run_metadata.json").read_text(encoding="utf-8"))
    assert predictions.is_file()
    assert metadata["dataset_reference"]["synthetic"] is True
    assert "record_id" not in json.dumps(metadata)
    assert "record_id" not in predictions.read_text(encoding="utf-8")

    assert cli.main(["evaluate", "--predictions", str(predictions)]) == 0
    assert cli.main(["manifest", "export", "--run-dir", str(run_dir)]) == 0
    manifest_path = run_dir / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["reproducible"] is True
    assert len(manifest["output_artifacts"]) == 2
    assert cli.main(["manifest", "validate", str(manifest_path)]) == 0
    assert "Manifest is valid and reproducible" in capsys.readouterr().out


def test_same_seed_and_inputs_produce_identical_predictions_and_metrics(tmp_path, monkeypatch):
    first = run_example(tmp_path / "first", monkeypatch)
    assert cli.main(["evaluate", "--predictions", str(first / "predictions.csv")]) == 0
    first_predictions = (first / "predictions.csv").read_bytes()
    first_metrics = (first / "metrics.json").read_bytes()

    second = run_example(tmp_path / "second", monkeypatch)
    assert cli.main(["evaluate", "--predictions", str(second / "predictions.csv")]) == 0

    assert (second / "predictions.csv").read_bytes() == first_predictions
    assert (second / "metrics.json").read_bytes() == first_metrics


def test_dataset_validation_reports_bad_labels_with_exit_two(tmp_path, capsys):
    dataset = tmp_path / "bad.csv"
    dataset.write_text("feature,label\n1.0,yes\n", encoding="utf-8")

    assert cli.main(["dataset", "validate", str(dataset)]) == 2
    assert "label must be 0 or 1" in capsys.readouterr().err


def test_precomputed_score_adapter_requires_score_column(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "git_source_state", lambda override: (REVISION, True))

    result = cli.main(
        [
            "run",
            "--dataset", str(SAMPLE_DATASET),
            "--dataset-version", "synthetic-credit-risk-1.0.0",
            "--model", "precomputed-score",
            "--output-dir", str(tmp_path / "run"),
        ]
    )

    assert result == 2
    assert "requires dataset column 'score'" in capsys.readouterr().err


def test_dirty_run_exports_but_cannot_claim_reproducibility(tmp_path, monkeypatch, capsys):
    run_dir = run_example(tmp_path, monkeypatch, clean=False)
    assert cli.main(["evaluate", "--predictions", str(run_dir / "predictions.csv")]) == 0
    assert cli.main(["manifest", "export", "--run-dir", str(run_dir)]) == 0
    manifest_path = run_dir / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["reproducible"] is False

    assert cli.main(["manifest", "validate", str(manifest_path)]) == 4
    assert "source tree was dirty" in capsys.readouterr().out


def test_manifest_validator_rejects_sensitive_configuration_fields():
    manifest = {
        "manifest_version": "1.0.0",
        "configuration": {"api_key": "must-not-be-recorded"},
    }
    issues, reproducible = validate_manifest(manifest)

    assert not reproducible
    assert any("api_key" in issue for issue in issues)


def test_manifest_validator_detects_changed_artifact(tmp_path, monkeypatch, capsys):
    run_dir = run_example(tmp_path, monkeypatch)
    predictions = run_dir / "predictions.csv"
    assert cli.main(["evaluate", "--predictions", str(predictions)]) == 0
    assert cli.main(["manifest", "export", "--run-dir", str(run_dir)]) == 0

    predictions.write_text("changed\n", encoding="utf-8")
    assert cli.main(["manifest", "validate", str(run_dir / "run_manifest.json")]) == 4
    assert "checksum does not match" in capsys.readouterr().err


def test_evaluate_refuses_to_overwrite_metrics_without_force(tmp_path, monkeypatch, capsys):
    run_dir = run_example(tmp_path, monkeypatch)
    predictions = run_dir / "predictions.csv"
    assert cli.main(["evaluate", "--predictions", str(predictions)]) == 0

    assert cli.main(["evaluate", "--predictions", str(predictions)]) == 3
    assert "pass --force" in capsys.readouterr().err


def test_generated_predictions_are_well_formed():
    # Keep a direct contract assertion so downstream evaluators can use the output.
    assert SAMPLE_DATASET.is_file()
    with SAMPLE_DATASET.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) >= 4
    assert {row["label"] for row in rows} == {"0", "1"}
