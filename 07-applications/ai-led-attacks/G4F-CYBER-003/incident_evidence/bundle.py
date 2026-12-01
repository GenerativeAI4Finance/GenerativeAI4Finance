"""Evidence bundle exporter with an explicit allowlist and integrity checks.

The manifest hashes copied artefacts; it does not establish who created them or
prove that their contents are accurate. See the task README for limitations.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from jsonschema import Draft202012Validator

TASK_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = TASK_ROOT / "schema" / "incident-evidence-bundle.schema.json"
SENSITIVE_KEY = re.compile(r"password|passwd|secret|token|api[_-]?key|credential|private[_-]?key", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.I)


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _scan_sensitive(value: Any, location: str = "$") -> None:
    """Reject common credential/PII indicators; this is a guardrail, not DLP."""
    if isinstance(value, dict):
        for key, child in value.items():
            if SENSITIVE_KEY.search(str(key)):
                raise ValueError(f"sensitive-looking field is not allowed at {location}.{key}")
            _scan_sensitive(child, f"{location}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _scan_sensitive(child, f"{location}[{index}]")
    elif isinstance(value, str) and (EMAIL.search(value) or BEARER.search(value)):
        raise ValueError(f"possible personal data or credential found at {location}")


def _load_schema() -> dict[str, Any]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def _validate_manifest(manifest: dict[str, Any]) -> None:
    errors = sorted(
        Draft202012Validator(_load_schema(), format_checker=Draft202012Validator.FORMAT_CHECKER).iter_errors(manifest),
        key=lambda e: list(e.path),
    )
    if errors:
        detail = "; ".join(f"{list(error.path)}: {error.message}" for error in errors)
        raise ValueError(f"invalid evidence bundle manifest: {detail}")
    _scan_sensitive(manifest)
    started = datetime.fromisoformat(manifest["started_at"].replace("Z", "+00:00"))
    completed = datetime.fromisoformat(manifest["completed_at"].replace("Z", "+00:00"))
    if started.tzinfo is None or completed.tzinfo is None or completed < started:
        raise ValueError("started_at and completed_at must include a timezone and be chronological")


def export_bundle(record: dict[str, Any], artefacts: dict[str, str | Path], output_dir: str | Path) -> Path:
    """Copy artefacts and write manifest.json; output_dir must not already exist.

    `record` contains scenario/run metadata and event, detection, response lists.
    `artefacts` maps safe relative bundle paths to local source files.
    """
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    _scan_sensitive(record)
    output = Path(output_dir)
    if output.exists():
        raise FileExistsError(f"bundle output already exists: {output}")
    output.mkdir(parents=True)
    entries: list[dict[str, Any]] = []
    try:
        for relative_name, source_value in sorted(artefacts.items()):
            relative = PurePosixPath(relative_name)
            if relative.is_absolute() or not relative.parts or any(part in {".", ".."} for part in relative.parts):
                raise ValueError(f"unsafe artefact path: {relative_name}")
            source = Path(source_value)
            if not source.is_file():
                raise FileNotFoundError(f"artefact is not a file: {source}")
            destination = output.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            data = destination.read_bytes()
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError:
                content = ""
            _scan_sensitive(content, f"artefacts.{relative_name}")
            entries.append({"path": relative.as_posix(), "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)})

        manifest = {
            "bundle_schema_version": "1.0.0",
            "scenario_id": record["scenario_id"],
            "run_id": record["run_id"],
            "run_configuration": record["run_configuration"],
            "started_at": record["started_at"],
            "completed_at": record["completed_at"],
            "events": record["events"],
            "detections": record["detections"],
            "response_actions": record["response_actions"],
            "artefacts": entries,
            "limitations": record.get("limitations", [
                "Hashes detect changes to bundled artefacts; they do not prove source authenticity, completeness, or truth."
            ]),
        }
        _validate_manifest(manifest)
        manifest_path = output / "manifest.json"
        manifest_path.write_bytes(_json_bytes(manifest))
        return manifest_path
    except Exception:
        shutil.rmtree(output, ignore_errors=True)
        raise


def validate_bundle(bundle_dir: str | Path) -> dict[str, Any]:
    """Validate manifest structure, safe paths and every artefact digest."""
    root = Path(bundle_dir).resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError("bundle is missing manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    _validate_manifest(manifest)
    seen: set[str] = set()
    for item in manifest["artefacts"]:
        name = item["path"]
        relative = PurePosixPath(name)
        if relative.is_absolute() or any(part in {".", ".."} for part in relative.parts) or name in seen:
            raise ValueError(f"unsafe or duplicate artefact path: {name}")
        seen.add(name)
        path = (root.joinpath(*relative.parts)).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError(f"missing or out-of-bundle artefact: {name}")
        data = path.read_bytes()
        if len(data) != item["size_bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"artefact integrity check failed: {name}")
        try:
            _scan_sensitive(data.decode("utf-8"), f"artefacts.{name}")
        except UnicodeDecodeError:
            pass
    actual_files = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    expected_files = seen | {"manifest.json"}
    if actual_files != expected_files:
        raise ValueError("bundle contains unlisted files or is missing declared files")
    return {"valid": True, "scenario_id": manifest["scenario_id"], "run_id": manifest["run_id"], "artefact_count": len(seen)}
