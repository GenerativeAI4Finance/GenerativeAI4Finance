"""Manifest creation and validation, using the packaged JSON Schema."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_PATH = files("g4f_bench").joinpath("schema/run_manifest.schema.json")
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
FULL_REVISION = re.compile(r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")
SENSITIVE_KEY = re.compile(
    r"(?:(?:^|[_-])(?:api[_-]?key|(?:api|auth|bearer)[_-]?token|access[_-]?token|"
    r"refresh[_-]?token|password|passwd|secret|credential|private[_-]?key|authorization)(?:$|[_-])|"
    r"(?:^|[_-])raw[_-]?(?:input|data|records?|samples?)(?:$|[_-])|"
    r"(?:^|[_-])(?:input|record|sample)[_-](?:data|records?|samples?)(?:$|[_-])|"
    r"(?:^|[_-])(?:payload|messages?)(?:$|[_-])|(?:^|[_-])prompt(?:[_-]?text)?$|"
    r"(?:^|[_-])(?:records?|rows)$)",
    re.IGNORECASE,
)
SENSITIVE_VALUE = re.compile(
    r"\bBearer\s+[A-Za-z0-9._~+/=-]+|\bAKIA[0-9A-Z]{16}\b|"
    r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b|://[^/\s:@]+:[^/\s@]+@|"
    r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reproducibility_reasons(manifest: dict[str, Any]) -> list[str]:
    reasons = []
    revision = manifest.get("code_revision")
    if not isinstance(revision, str) or not FULL_REVISION.fullmatch(revision):
        reasons.append("a full Git commit ID is not available")
    if manifest.get("working_tree_clean") is not True:
        reasons.append("the benchmark source tree was dirty")
    return reasons


def _sensitive_issues(value: Any, location: str = "$") -> list[str]:
    issues: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            name = str(key)
            if SENSITIVE_KEY.search(name):
                issues.append(f"{location}.{name}: secret or raw-input field names are not allowed")
            issues.extend(_sensitive_issues(child, f"{location}.{name}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            issues.extend(_sensitive_issues(child, f"{location}[{index}]"))
    elif isinstance(value, str) and SENSITIVE_VALUE.search(value):
        issues.append(f"{location}: possible credential or personal data found")
    return issues


def validate_manifest(manifest: Any) -> tuple[list[str], bool]:
    """Return validation issues and whether the manifest is reproducible."""
    schema_issues = [
        f"$.{'.'.join(str(part) for part in error.absolute_path)}: {error.message}"
        if error.absolute_path
        else f"$: {error.message}"
        for error in VALIDATOR.iter_errors(manifest)
    ]
    issues = sorted(set(schema_issues + _sensitive_issues(manifest)))
    if not isinstance(manifest, dict):
        return issues, False
    reasons = reproducibility_reasons(manifest)
    reproducible = not reasons
    if manifest.get("reproducible") is not reproducible:
        issues.append("$.reproducible: value does not match the code revision and working-tree status")
    return sorted(set(issues)), reproducible


def validate_local_artifacts(manifest: dict[str, Any], manifest_dir: Path) -> list[str]:
    """Verify relative artifact references without accessing remote locations."""
    issues = []
    for index, artifact in enumerate(manifest.get("output_artifacts", [])):
        uri = artifact.get("uri", "")
        parsed = urlsplit(uri)
        if parsed.scheme or parsed.netloc:
            continue
        relative = Path(uri)
        if relative.is_absolute() or ".." in relative.parts:
            issues.append(f"$.output_artifacts[{index}].uri: local artifact path must stay inside the manifest folder")
            continue
        artifact_path = manifest_dir / relative
        if not artifact_path.is_file():
            issues.append(f"$.output_artifacts[{index}].uri: referenced file does not exist: {uri}")
        elif sha256_file(artifact_path) != artifact["sha256"]:
            issues.append(f"$.output_artifacts[{index}].sha256: file checksum does not match: {uri}")
    return issues


def build_manifest(run_metadata: dict[str, Any], run_dir: Path) -> dict[str, Any]:
    artifacts = []
    for filename, media_type in (
        ("predictions.csv", "text/csv"),
        ("metrics.json", "application/json"),
    ):
        path = run_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"cannot export a run manifest: {filename} is missing; run evaluation first")
        artifacts.append({"uri": filename, "sha256": sha256_file(path), "media_type": media_type})

    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    if not isinstance(metrics, dict) or not isinstance(metrics.get("threshold"), (int, float)):
        raise ValueError("metrics.json does not record a numeric evaluation threshold")
    configuration = dict(run_metadata["configuration"])
    configuration["evaluation"] = {"threshold": metrics["threshold"]}

    manifest = {
        "manifest_version": "1.0.0",
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        **{key: run_metadata[key] for key in (
            "run_id", "dataset_version", "dataset_reference", "benchmark_version",
            "model_identifier", "code_revision", "working_tree_clean", "seed", "environment",
        )},
        "configuration": configuration,
        "output_artifacts": artifacts,
    }
    manifest["reproducible"] = not reproducibility_reasons(manifest)
    return manifest
