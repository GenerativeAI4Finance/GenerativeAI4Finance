# G4F-REG-003: Regulatory change tracking with human verification

## Purpose and relationship to REG-001 / REG-002

This local-first tool compares two saved versions of a regulatory document and/or its metadata. It records version identifiers, source URL, checked dates, SHA-256 hashes, content diff, changed metadata fields, and a review queue. It does not fetch documents, infer regulatory impact, or automatically update the source register. Use the source register conventions in [G4F-REG-001](../G4F-REG-001/README.md); the metadata fields are compatible with the source details captured by [G4F-REG-002](../G4F-REG-002/README.md), but snapshots are explicitly curated and reviewed before comparison.

All files in `examples/snapshots/` are synthetic demonstration data and use the reserved `.invalid` domain. They are not regulatory sources, quotations, or claims about a real regulator. `examples/sample_run/` is the reproducible diff and pending-review output generated from those fixtures.

## Setup

From this directory, install the only dependency and run the tests:

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

## Prepare local snapshots

Each snapshot is a directory containing `metadata.json` and a UTF-8 `document.txt` (or another relative UTF-8 text file). Metadata has this shape:

```json
{
  "schema_version": "1.0.0",
  "document_id": "RBI-DIGITAL-LENDING-DIRECTIONS",
  "version_id": "rbi-page-version-2026-12-03",
  "title": "Document title",
  "regulator": "Reserve Bank of India",
  "jurisdiction": "India",
  "document_type": "Directions",
  "publication_date": "2025-05-08",
  "status": "current as checked by analyst",
  "source_url": "https://official.example/document",
  "checked_date": "2026-12-03",
  "content_path": "document.txt"
}
```

Use the actual version/date information shown by the permitted public source. `version_id` is an analyst-assigned stable label for each captured state; do not treat the file's capture date as a publication date. The tool accepts local snapshots only and makes no network calls. Check and comply with the publisher's access terms before creating snapshots. Never commit access credentials, personal data, or internal/non-public source material.

## Compare versions

```powershell
python -m change_tracker compare --baseline snapshots/older/metadata.json --current snapshots/newer/metadata.json --output-dir out/review-001 --checked-date 2026-12-03
```

The output directory must not already exist. It contains:

- `comparison.json` — both versions, checked dates, source URL, content hashes, metadata differences, and an explicit `automated_legal_impact_assessment: null`.
- `change.diff` — unified text diff; metadata-only changes can produce an empty text diff while still creating a review item.
- `review_queue.json` — one pending item when content or comparable metadata changed; unchanged versions produce an empty queue.

Content hashes provide file-integrity evidence only; they do not authenticate the publisher, prove completeness, or attest to truth. Any detected change can be caused by formatting, accessibility, navigation text, page-template changes, or extraction variation.

## Record reviewer disposition

Review the source itself and the diff; do not infer legal consequences from the comparison output. Then update the queue item:

```powershell
python -m change_tracker review --queue out/review-001/review_queue.json --item-id ITEM_ID --reviewer "Analyst name" --disposition needs_follow_up --reviewed-at 2026-12-03T10:30:00Z --notes "Describe what was checked and any open questions."
```

Allowed dispositions are `substantive_change_confirmed`, `no_substantive_change`, `metadata_only`, `false_positive`, and `needs_follow_up`. These are human-entered review outcomes, not model classifications. Notes, reviewer, disposition, and time are stored on the queue item. If substantive legal or supervisory meaning is uncertain, use `needs_follow_up` and route to the appropriate qualified reviewer.

## False positives and operating limits

The comparison is literal. Whitespace, pagination, boilerplate, formatting, OCR, or website-template changes may create noise. Conversely, snapshots can omit material changes if the source was captured incompletely. Maintain the original downloaded/captured version, its source URL and retrieval date according to policy; review its authenticity and completeness independently. This prototype does not schedule itself. A CI job or scheduler may invoke it against approved local snapshots, but scheduling must not bypass human review or source access restrictions.
