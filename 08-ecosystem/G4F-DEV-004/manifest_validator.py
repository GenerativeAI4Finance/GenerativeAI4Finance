"""Validate benchmark-run manifests before describing them as reproducible."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "schema" / "run_manifest.schema.json"
SENSITIVE_KEY = re.compile(
    r"(?:(?:^|[_-])(?:api[_-]?key|(?:api|auth|bearer)[_-]?token|access[_-]?token|refresh[_-]?token|password|passwd|secret|"
    r"credential|private[_-]?key|authorization)(?:$|[_-])|"
    r"(?:^|[_-])raw[_-]?(?:input|data|records?|samples?)(?:$|[_-])|"
    r"(?:^|[_-])(?:input|record|sample)[_-](?:data|records?|samples?)(?:$|[_-])|"
    r"(?:^|[_-])(?:payload|messages?)(?:$|[_-])|(?:^|[_-])(?:records?|rows)$|"
    r"(?:^|[_-])prompt(?:[_-]?text)?$)",
    re.IGNORECASE,
)
BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
AWS_ACCESS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
API_TOKEN = re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")
URL_PASSWORD = re.compile(r"://[^/\s:@]+:[^/\s@]+@")
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")

SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def _scan_sensitive(value: Any, location: str = "$") -> list[str]:
    """Flag common credential/PII indicators; this is a guardrail, not DLP."""
    issues: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            key_text = str(key)
            if SENSITIVE_KEY.search(key_text):
                issues.append(f"{location}.{key_text}: sensitive or raw-input field names are not allowed")
            issues.extend(_scan_sensitive(child, f"{location}.{key_text}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            issues.extend(_scan_sensitive(child, f"{location}[{index}]"))
    elif isinstance(value, str) and any(
        pattern.search(value) for pattern in (BEARER, AWS_ACCESS_KEY, API_TOKEN, URL_PASSWORD, EMAIL)
    ):
        issues.append(f"{location}: possible credential or personal data found")
    return issues


def validate_manifest(manifest: Any) -> list[str]:
    """Return all schema and sensitive-content issues; an empty list means valid."""
    issues = [
        f"$.{'.'.join(str(part) for part in error.absolute_path)}: {error.message}"
        if error.absolute_path
        else f"$: {error.message}"
        for error in VALIDATOR.iter_errors(manifest)
    ]
    issues.extend(_scan_sensitive(manifest))
    return sorted(set(issues))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="path to a JSON run manifest")
    args = parser.parse_args(argv)

    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read manifest: {exc}", file=sys.stderr)
        return 2

    issues = validate_manifest(manifest)
    if issues:
        print("Manifest is not reproducible:", file=sys.stderr)
        for issue in issues:
            print(f"- {issue}", file=sys.stderr)
        return 1

    print("Manifest is valid and reproducible.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
