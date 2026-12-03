import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from change_tracker import compare_snapshots, record_disposition

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "examples" / "snapshots" / "sample-v1" / "metadata.json"
CURRENT = ROOT / "examples" / "snapshots" / "sample-v2" / "metadata.json"


@pytest.fixture
def temp_dir():
    with TemporaryDirectory(prefix="reg003-test-", dir=ROOT) as directory:
        yield Path(directory)


def test_changed_versions_produce_hash_diff_and_pending_review(temp_dir):
    output = temp_dir / "run"
    result = compare_snapshots(BASE, CURRENT, output, "2026-12-03")
    assert result["comparison"]["change_detected"] is True
    assert result["comparison"]["review_required"] is True
    assert result["comparison"]["automated_legal_impact_assessment"] is None
    item = result["review_queue"]["items"][0]
    assert item["review_status"] == "pending_review"
    assert item["reviewer_disposition"] is None
    assert len(item["baseline_sha256"]) == 64
    assert "Added sample paragraph" in (output / "change.diff").read_text(encoding="utf-8")


def test_review_disposition_is_saved_with_reviewer_and_time(temp_dir):
    output = temp_dir / "run"
    compare_snapshots(BASE, CURRENT, output, "2026-12-03")
    queue_path = output / "review_queue.json"
    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    item_id = queue["items"][0]["item_id"]
    updated = record_disposition(
        queue_path, item_id, "Reviewer A", "metadata_only", "2026-12-03T10:30:00Z", "Verified sample fixture; no substantive text assessment implied."
    )
    assert updated["items"][0]["review_status"] == "reviewed"
    assert updated["items"][0]["reviewer_disposition"] == "metadata_only"
    assert updated["items"][0]["reviewed_at"] == "2026-12-03T10:30:00Z"


def test_identical_versions_return_no_review_item(temp_dir):
    output = temp_dir / "run"
    # Compare the same text and metadata under a distinct version identifier.
    version_dir = temp_dir / "same-content"
    version_dir.mkdir()
    metadata = json.loads(BASE.read_text(encoding="utf-8"))
    metadata["version_id"] = "sample-v1-copy"
    metadata["content_path"] = "document.txt"
    (version_dir / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    (version_dir / "document.txt").write_text((BASE.parent / "document.txt").read_text(encoding="utf-8"), encoding="utf-8")
    result = compare_snapshots(BASE, version_dir / "metadata.json", output, "2026-12-03")
    assert result["comparison"]["change_detected"] is False
    assert result["review_queue"]["items"] == []
    assert (output / "change.diff").read_text(encoding="utf-8") == ""


def test_snapshot_content_path_cannot_escape_snapshot_directory(temp_dir):
    bad_dir = temp_dir / "bad"
    bad_dir.mkdir()
    metadata = json.loads(BASE.read_text(encoding="utf-8"))
    metadata["content_path"] = "../outside.txt"
    path = bad_dir / "metadata.json"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="inside the snapshot directory"):
        compare_snapshots(path, CURRENT, temp_dir / "run", "2026-12-03")


def test_invalid_disposition_is_rejected(temp_dir):
    output = temp_dir / "run"
    compare_snapshots(BASE, CURRENT, output, "2026-12-03")
    queue_path = output / "review_queue.json"
    item_id = json.loads(queue_path.read_text(encoding="utf-8"))["items"][0]["item_id"]
    with pytest.raises(ValueError, match="disposition must be one of"):
        record_disposition(queue_path, item_id, "Reviewer A", "legal_impact_low", "2026-12-03T10:30:00Z", "Invalid disposition")
