from __future__ import annotations

import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from manifest_validator import SCHEMA, main, validate_manifest

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "examples" / "sample_manifest.json"


def sample() -> dict:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def test_schema_is_valid_and_sample_is_reproducible() -> None:
    Draft202012Validator.check_schema(SCHEMA)
    assert validate_manifest(sample()) == []


def test_missing_seed_is_reported_clearly() -> None:
    manifest = sample()
    del manifest["seed"]

    issues = validate_manifest(manifest)

    assert any("'seed' is a required property" in issue for issue in issues)


def test_cli_reports_missing_metadata(tmp_path: Path, capsys) -> None:
    manifest = sample()
    del manifest["benchmark_version"]
    path = tmp_path / "incomplete.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")

    exit_code = main([str(path)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Manifest is not reproducible" in captured.err
    assert "benchmark_version" in captured.err


def test_missing_environment_details_are_reported() -> None:
    manifest = sample()
    del manifest["environment"]["python_version"]

    issues = validate_manifest(manifest)

    assert any("'python_version' is a required property" in issue for issue in issues)


def test_dirty_working_tree_cannot_be_marked_reproducible() -> None:
    manifest = sample()
    manifest["working_tree_clean"] = False

    issues = validate_manifest(manifest)

    assert any("True was expected" in issue for issue in issues)


def test_invalid_artifact_digest_is_rejected() -> None:
    manifest = sample()
    manifest["output_artifacts"][0]["sha256"] = "not-a-digest"

    issues = validate_manifest(manifest)

    assert any("output_artifacts" in issue and "does not match" in issue for issue in issues)


def test_secret_fields_are_rejected_at_any_depth() -> None:
    manifest = sample()
    manifest["configuration"]["nested"] = {"api_key": "do-not-store"}

    issues = validate_manifest(manifest)

    assert any("api_key" in issue for issue in issues)


def test_uppercase_api_token_field_is_rejected() -> None:
    manifest = sample()
    manifest["configuration"]["API_TOKEN"] = "do-not-store"

    issues = validate_manifest(manifest)

    assert any("API_TOKEN" in issue for issue in issues)


def test_raw_input_fields_are_rejected() -> None:
    manifest = sample()
    manifest["configuration"]["raw_input_records"] = [{"id": "customer-1"}]

    issues = validate_manifest(manifest)

    assert any("raw_input_records" in issue for issue in issues)


def test_record_and_row_payload_fields_are_rejected() -> None:
    manifest = sample()
    manifest["configuration"]["rows"] = [{"account": "redacted"}]

    issues = validate_manifest(manifest)

    assert any("rows" in issue for issue in issues)


def test_bearer_tokens_and_emails_in_values_are_rejected() -> None:
    for value in ("Bearer abc.def.ghi", "analyst@example.test"):
        manifest = copy.deepcopy(sample())
        manifest["configuration"]["note"] = value

        issues = validate_manifest(manifest)

        assert any("possible credential or personal data" in issue for issue in issues)


def test_unexpected_top_level_fields_are_rejected() -> None:
    manifest = sample()
    manifest["untracked_metadata"] = "not covered by the schema"

    issues = validate_manifest(manifest)

    assert any("Additional properties are not allowed" in issue for issue in issues)


def test_version_labels_are_not_mistaken_for_raw_prompts() -> None:
    manifest = sample()
    manifest["configuration"]["prompt_version"] = "prompt-template-v2"

    assert validate_manifest(manifest) == []
