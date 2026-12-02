# G4F-REG-002: Regulatory document metadata extractor

## Purpose

This offline-first prototype extracts candidate title, regulator, publication date, document type, and source URL from local HTML or text-based PDF files. It returns evidence and a confidence score for each field and routes missing or low-confidence fields for human verification. It is a companion tool for the bounded RBI digital-lending source work in [G4F-REG-001](../G4F-REG-001/README.md); it does not update or adjudicate the source register automatically.

The source URL must be supplied by the caller and is passed through unchanged. The program does not make network requests, discover URLs, follow page links, or fill missing metadata from guesses. The regulator value is emitted only when an exact known regulator name appears in extracted text. Unknown or ambiguous values are `null`.

## Setup and use

From this directory:

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

Extract candidates from a local document:

```powershell
python -m regulatory_metadata.extractor fixtures/rbi_digital_lending.html --source-url "https://www.rbi.org.in/Scripts/FS_Notification.aspx?Id=12848"
```

Optionally write output to a JSON file:

```powershell
python -m regulatory_metadata.extractor path/to/permitted-document.pdf --source-url "https://official.example/document" --output candidate.json
```

The URL is provenance supplied by the caller, not fetched or verified by the tool. Only process documents that are permitted for local use and follow each publisher's access terms. There is no crawling or arbitrary URL fetch mode.

## Output and review policy

`fields` contains a value, confidence, short supporting evidence, and extraction method for each requested field. `human_review_required` becomes true if a required value is missing or falls below the configured confidence threshold (0.80). The threshold only controls routing; it does not mean a candidate above threshold is correct. Reviewers should verify each candidate against the linked primary source, especially title/date metadata that may describe a webpage update rather than document publication.

## Fixtures and limitations

- `fixtures/rbi_digital_lending.html` is a small synthetic page snapshot based on public source metadata, not a copy or representation of an RBI-hosted page.
- `fixtures/ambiguous_document.html` is an intentionally incomplete synthetic negative case.
- PDF extraction is tested using a generated local fixture; image-only/scanned PDFs are not OCR'd and will need manual review or an approved OCR workflow.

The extractor uses simple patterns and a short built-in regulator-name list. It may miss valid formats, confuse dates, misclassify document types, or fail on unusual encodings/layouts. It does not establish legal status, effective date, binding force, jurisdictional applicability, or authenticity. Do not treat its output as verified legal metadata or use it as a substitute for human review.
