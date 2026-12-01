import json
from tempfile import TemporaryDirectory
from pathlib import Path

import pytest

from incident_evidence import export_bundle, validate_bundle

ROOT = Path(__file__).resolve().parents[1]


def sample_record():
    return json.loads((ROOT / "examples" / "run_record.json").read_text(encoding="utf-8"))


@pytest.fixture
def workspace_tmp_path():
    """Use a writable task-local temp directory instead of the OS temp root."""
    with TemporaryDirectory(prefix="cyber003-test-", dir=ROOT) as directory:
        yield Path(directory)


def test_example_bundle_validates_and_carries_run_fields(workspace_tmp_path):
    artefact = ROOT / "examples" / "artefacts" / "toy-run.jsonl"
    manifest = export_bundle(sample_record(), {"logs/toy-run.jsonl": artefact}, workspace_tmp_path / "bundle")
    result = validate_bundle(manifest.parent)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert result == {"valid": True, "scenario_id": "CYBER-001", "run_id": "demo-run-001", "artefact_count": 1}
    assert data["events"] and data["detections"] and data["response_actions"]
    assert len(data["artefacts"][0]["sha256"]) == 64


def test_tampered_artefact_fails_integrity_check(workspace_tmp_path):
    manifest = export_bundle(sample_record(), {"log.jsonl": ROOT / "examples" / "artefacts" / "toy-run.jsonl"}, workspace_tmp_path / "bundle")
    (manifest.parent / "log.jsonl").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="integrity check failed"):
        validate_bundle(manifest.parent)


@pytest.mark.parametrize("record", [
    {**sample_record(), "run_configuration": {"api_token": "abc"}},
    {**sample_record(), "events": [{"email": "analyst@example.test"}]},
])
def test_sensitive_content_is_rejected(workspace_tmp_path, record):
    with pytest.raises(ValueError, match="sensitive-looking|possible personal data"):
        export_bundle(record, {}, workspace_tmp_path / "bundle")


def test_path_traversal_rejected_and_output_cleaned(workspace_tmp_path):
    output = workspace_tmp_path / "bundle"
    with pytest.raises(ValueError, match="unsafe artefact path"):
        export_bundle(sample_record(), {"../escape.txt": ROOT / "examples" / "artefacts" / "toy-run.jsonl"}, output)
    assert not output.exists()


def test_missing_artefact_fails_validation(workspace_tmp_path):
    manifest = export_bundle(sample_record(), {"log.jsonl": ROOT / "examples" / "artefacts" / "toy-run.jsonl"}, workspace_tmp_path / "bundle")
    (manifest.parent / "log.jsonl").unlink()
    with pytest.raises(ValueError, match="missing or out-of-bundle"):
        validate_bundle(manifest.parent)
