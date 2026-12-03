"""Compare saved document snapshots and request human review of differences."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

SNAPSHOT_FIELDS = {
    "schema_version", "document_id", "version_id", "title", "regulator", "jurisdiction",
    "document_type", "publication_date", "status", "source_url", "checked_date", "content_path",
}
COMPARABLE_METADATA = (
    "title", "regulator", "jurisdiction", "document_type", "publication_date", "status", "source_url",
)
DISPOSITIONS = {
    "substantive_change_confirmed",
    "no_substantive_change",
    "metadata_only",
    "false_positive",
    "needs_follow_up",
}


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def load_snapshot(snapshot_path: str | Path) -> tuple[dict[str, Any], str]:
    """Read a snapshot manifest and its text file, enforcing local path boundaries."""
    manifest_path = Path(snapshot_path).resolve()
    snapshot = _read_json(manifest_path)
    missing = SNAPSHOT_FIELDS - snapshot.keys()
    unknown = snapshot.keys() - SNAPSHOT_FIELDS
    if missing or unknown:
        raise ValueError(f"snapshot fields invalid; missing={sorted(missing)}, unknown={sorted(unknown)}")
    for field in ("document_id", "version_id", "title", "regulator", "jurisdiction", "document_type", "source_url"):
        if not isinstance(snapshot[field], str) or not snapshot[field].strip():
            raise ValueError(f"{field} must be a non-empty string")
    if snapshot["schema_version"] != "1.0.0":
        raise ValueError("unsupported snapshot schema_version")
    try:
        date.fromisoformat(snapshot["checked_date"])
        if snapshot["publication_date"] is not None:
            date.fromisoformat(snapshot["publication_date"])
    except (TypeError, ValueError) as exc:
        raise ValueError("checked_date and publication_date must be ISO dates (publication_date may be null)") from exc
    if snapshot["status"] is not None and not isinstance(snapshot["status"], str):
        raise ValueError("status must be a string or null")

    content_path = Path(snapshot["content_path"])
    if content_path.is_absolute():
        raise ValueError("content_path must be relative to the snapshot manifest")
    resolved_content = (manifest_path.parent / content_path).resolve()
    if manifest_path.parent not in resolved_content.parents or not resolved_content.is_file():
        raise ValueError("content_path must resolve to a file inside the snapshot directory")
    try:
        content = resolved_content.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("snapshot content must be UTF-8 text") from exc
    return snapshot, content


def compare_snapshots(
    baseline_path: str | Path,
    current_path: str | Path,
    output_dir: str | Path,
    checked_date: str | None = None,
) -> dict[str, Any]:
    """Compare two saved versions and write comparison, unified diff, and review queue."""
    baseline, baseline_text = load_snapshot(baseline_path)
    current, current_text = load_snapshot(current_path)
    if baseline["document_id"] != current["document_id"]:
        raise ValueError("snapshots must have the same document_id")
    if baseline["version_id"] == current["version_id"]:
        raise ValueError("snapshots must have different version_id values")
    compared_date = checked_date or datetime.now(timezone.utc).date().isoformat()
    try:
        date.fromisoformat(compared_date)
    except ValueError as exc:
        raise ValueError("checked_date must be an ISO date (YYYY-MM-DD)") from exc

    baseline_bytes = baseline_text.encode("utf-8")
    current_bytes = current_text.encode("utf-8")
    baseline_hash = hashlib.sha256(baseline_bytes).hexdigest()
    current_hash = hashlib.sha256(current_bytes).hexdigest()
    content_changed = baseline_hash != current_hash
    metadata_changes = [
        {"field": field, "baseline": baseline.get(field), "current": current.get(field)}
        for field in COMPARABLE_METADATA
        if baseline.get(field) != current.get(field)
    ]
    changed = content_changed or bool(metadata_changes)
    diff_text = "".join(difflib.unified_diff(
        baseline_text.splitlines(keepends=True),
        current_text.splitlines(keepends=True),
        fromfile=f"{baseline['document_id']}@{baseline['version_id']}",
        tofile=f"{current['document_id']}@{current['version_id']}",
    ))
    comparison = {
        "schema_version": "1.0.0",
        "document_id": baseline["document_id"],
        "source_url": current["source_url"],
        "baseline": {
            "version_id": baseline["version_id"],
            "checked_date": baseline["checked_date"],
            "sha256": baseline_hash,
        },
        "current": {
            "version_id": current["version_id"],
            "checked_date": current["checked_date"],
            "sha256": current_hash,
        },
        "comparison_checked_date": compared_date,
        "content_changed": content_changed,
        "metadata_changes": metadata_changes,
        "change_detected": changed,
        "review_required": changed,
        "automated_legal_impact_assessment": None,
        "review_note": "Differences are not a determination of legal or supervisory impact; human verification is required.",
    }
    item_id = hashlib.sha256(
        f"{baseline['document_id']}|{baseline_hash}|{current_hash}|{json.dumps(metadata_changes, sort_keys=True)}".encode("utf-8")
    ).hexdigest()[:16]
    queue = {
        "schema_version": "1.0.0",
        "document_id": baseline["document_id"],
        "comparison_checked_date": compared_date,
        "items": ([{
            "item_id": item_id,
            "source_url": current["source_url"],
            "baseline_version": baseline["version_id"],
            "current_version": current["version_id"],
            "baseline_sha256": baseline_hash,
            "current_sha256": current_hash,
            "review_status": "pending_review",
            "reviewer_disposition": None,
            "reviewer": None,
            "reviewed_at": None,
            "review_notes": None,
        }] if changed else []),
    }

    output = Path(output_dir)
    if output.exists():
        raise FileExistsError(f"output directory already exists: {output}")
    output.mkdir(parents=True)
    try:
        (output / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
        (output / "change.diff").write_text(diff_text, encoding="utf-8")
        (output / "review_queue.json").write_text(json.dumps(queue, indent=2) + "\n", encoding="utf-8")
    except Exception:
        for path in output.iterdir():
            path.unlink()
        output.rmdir()
        raise
    return {"comparison": comparison, "review_queue": queue, "diff": diff_text}


def record_disposition(
    queue_path: str | Path,
    item_id: str,
    reviewer: str,
    disposition: str,
    reviewed_at: str,
    notes: str,
) -> dict[str, Any]:
    """Record a human review outcome in the existing queue item."""
    queue_file = Path(queue_path)
    queue = _read_json(queue_file)
    if not reviewer.strip() or not notes.strip():
        raise ValueError("reviewer and notes must be non-empty")
    if disposition not in DISPOSITIONS:
        raise ValueError(f"disposition must be one of: {', '.join(sorted(DISPOSITIONS))}")
    try:
        parsed = datetime.fromisoformat(reviewed_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("reviewed_at must be an ISO datetime") from exc
    if parsed.tzinfo is None:
        raise ValueError("reviewed_at must include a timezone")
    matches = [item for item in queue.get("items", []) if item.get("item_id") == item_id]
    if len(matches) != 1:
        raise ValueError(f"review item not found or ambiguous: {item_id}")
    item = matches[0]
    item.update({
        "review_status": "reviewed",
        "reviewer_disposition": disposition,
        "reviewer": reviewer.strip(),
        "reviewed_at": reviewed_at,
        "review_notes": notes.strip(),
    })
    queue_file.write_text(json.dumps(queue, indent=2) + "\n", encoding="utf-8")
    return queue


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare saved regulatory document versions and record human review.")
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("compare", help="compare two local snapshot manifests")
    compare.add_argument("--baseline", required=True, type=Path)
    compare.add_argument("--current", required=True, type=Path)
    compare.add_argument("--output-dir", required=True, type=Path)
    compare.add_argument("--checked-date", help="comparison date YYYY-MM-DD; defaults to today's UTC date")
    review = commands.add_parser("review", help="record a human disposition on one pending review item")
    review.add_argument("--queue", required=True, type=Path)
    review.add_argument("--item-id", required=True)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--disposition", required=True, choices=sorted(DISPOSITIONS))
    review.add_argument("--reviewed-at", required=True, help="ISO datetime with timezone, e.g. 2026-12-03T10:30:00Z")
    review.add_argument("--notes", required=True)
    args = parser.parse_args()
    if args.command == "compare":
        result = compare_snapshots(args.baseline, args.current, args.output_dir, args.checked_date)
        print(json.dumps({"change_detected": result["comparison"]["change_detected"], "review_queue": str(args.output_dir / 'review_queue.json')}, indent=2))
    else:
        queue = record_disposition(args.queue, args.item_id, args.reviewer, args.disposition, args.reviewed_at, args.notes)
        print(json.dumps(queue, indent=2))


if __name__ == "__main__":
    main()
