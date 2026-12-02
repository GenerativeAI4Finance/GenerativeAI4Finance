"""Extract candidate regulatory document metadata without inventing missing values.

The caller supplies the source URL. This module never fetches a URL or follows
links; use only permitted documents and preserve the URL supplied by the user.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from pypdf import PdfReader

MIN_CONFIDENCE = 0.80
DATE_FORMATS = ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y")
DATE_TOKEN = re.compile(
    r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s+\d{4}|(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4})(?!\d)",
    re.IGNORECASE,
)
LABELED_DATE = re.compile(r"\b(?:date|dated|published|publication date)\s*[:\-]\s*([^\n|]{4,40})", re.I)
REGULATORS = (
    "Reserve Bank of India",
    "Financial Conduct Authority",
    "Monetary Authority of Singapore",
    "Securities and Exchange Commission",
    "Federal Reserve",
    "European Banking Authority",
)
DOC_TYPES = (
    ("master direction", "Master Direction"),
    ("directions", "Directions"),
    ("circular", "Circular"),
    ("guidelines", "Guidelines"),
    ("consultation paper", "Consultation paper"),
    ("draft", "Draft instrument"),
    ("report", "Report"),
    ("press release", "Press release"),
    ("speech", "Speech"),
    ("frequently asked questions", "FAQ"),
    ("\bfaq\b", "FAQ"),
)


@dataclass(frozen=True)
class Candidate:
    value: Any
    confidence: float
    evidence: str | None
    method: str


def _normal_date(candidate: str) -> str | None:
    candidate = re.sub(r"\bSept\b", "Sep", candidate.strip(), flags=re.IGNORECASE)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(candidate, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _date_from_text(text: str) -> Candidate:
    label_match = LABELED_DATE.search(text)
    if label_match:
        date_match = DATE_TOKEN.search(label_match.group(1))
        if date_match:
            value = _normal_date(date_match.group(0))
            if value:
                return Candidate(value, 0.90, label_match.group(0).strip(), "labeled visible text")
    return Candidate(None, 0.0, None, "not found")


def _extract_html(path: Path) -> tuple[str, dict[str, Candidate]]:
    class DocumentParser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.text_parts: list[str] = []
            self.h1_parts: list[str] = []
            self.title_parts: list[str] = []
            self.meta: dict[str, str] = {}
            self.time_value: str | None = None
            self.capture: str | None = None
            self.skip_depth = 0

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            attributes = {key.lower(): value or "" for key, value in attrs}
            if tag.lower() in {"script", "style", "noscript"}:
                self.skip_depth += 1
                return
            if self.skip_depth:
                return
            if tag.lower() in {"h1", "title"}:
                self.capture = tag.lower()
            if tag.lower() == "meta":
                key = (attributes.get("property") or attributes.get("name") or "").lower()
                if key and attributes.get("content"):
                    self.meta[key] = attributes["content"].strip()
            if tag.lower() == "time" and attributes.get("datetime"):
                self.time_value = attributes["datetime"].strip()

        def handle_endtag(self, tag: str) -> None:
            if tag.lower() in {"script", "style", "noscript"} and self.skip_depth:
                self.skip_depth -= 1
            if tag.lower() == self.capture:
                self.capture = None

        def handle_data(self, data: str) -> None:
            if self.skip_depth:
                return
            cleaned = data.strip()
            if cleaned:
                self.text_parts.append(cleaned)
                if self.capture == "h1":
                    self.h1_parts.append(cleaned)
                elif self.capture == "title":
                    self.title_parts.append(cleaned)

    parser = DocumentParser()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    parser.close()
    text = re.sub(r"\s+", " ", " ".join(parser.text_parts)).strip()

    title_candidate = Candidate(None, 0.0, None, "not found")
    if parser.h1_parts:
        title = " ".join(parser.h1_parts).strip()
        title_candidate = Candidate(title, 0.98, title, "HTML h1")
    else:
        title = parser.meta.get("og:title") or " ".join(parser.title_parts).strip()
        if title:
            title_candidate = Candidate(title, 0.90, title, "HTML title metadata")

    date_candidate = Candidate(None, 0.0, None, "not found")
    for key in ("article:published_time", "date", "dc.date", "dcterms.date"):
        if parser.meta.get(key):
            raw = parser.meta[key]
            value = _normal_date(raw[:10]) or _normal_date(raw)
            if value:
                date_candidate = Candidate(value, 0.98, raw, f"HTML meta {key}")
                break
    if date_candidate.value is None:
        if parser.time_value:
            raw = parser.time_value
            value = _normal_date(raw[:10])
            if value:
                date_candidate = Candidate(value, 0.96, raw, "HTML time[datetime]")
    if date_candidate.value is None:
        date_candidate = _date_from_text(text)
    return text, {"title": title_candidate, "publication_date": date_candidate}


def _extract_pdf(path: Path) -> tuple[str, dict[str, Candidate]]:
    reader = PdfReader(str(path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    metadata = reader.metadata
    title = str(metadata.title).strip() if metadata and metadata.title else ""
    title_candidate = Candidate(title, 0.92, title, "PDF document metadata") if title else Candidate(None, 0.0, None, "not found")
    if title_candidate.value is None:
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if first_line and len(first_line) <= 240:
            title_candidate = Candidate(first_line, 0.72, first_line, "first non-empty PDF text line")
    return text, {"title": title_candidate, "publication_date": _date_from_text(text)}


def extract_metadata(document_path: str | Path, source_url: str | None) -> dict[str, Any]:
    """Return field candidates, confidence, evidence and human-review status.

    Supported inputs: HTML and text-based PDF files. The source URL is passed
    through unchanged and is never inferred from a filename or document body.
    """
    path = Path(document_path)
    if not path.is_file():
        raise FileNotFoundError(f"document not found: {path}")
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        text, candidates = _extract_html(path)
    elif suffix == ".pdf":
        text, candidates = _extract_pdf(path)
    else:
        raise ValueError("unsupported document format; provide .html, .htm or text-based .pdf")

    title = candidates["title"]
    publication_date = candidates["publication_date"]
    regulator = next((name for name in REGULATORS if name.casefold() in text.casefold()), None)
    regulator_candidate = Candidate(regulator, 0.98, regulator, "exact organization-name match") if regulator else Candidate(None, 0.0, None, "not found")

    type_candidate = Candidate(None, 0.0, None, "not found")
    if title.value:
        for pattern, label in DOC_TYPES:
            match = re.search(pattern, str(title), re.I)
            if match:
                type_candidate = Candidate(label, 0.95, match.group(0), "document title keyword")
                break

    url_candidate = Candidate(source_url, 1.0, source_url, "caller-supplied source URL") if source_url else Candidate(None, 0.0, None, "not supplied")
    fields = {
        "title": title,
        "regulator": regulator_candidate,
        "publication_date": publication_date,
        "document_type": type_candidate,
        "source_url": url_candidate,
    }
    required = {name: candidate for name, candidate in fields.items()}
    review_reasons = [
        f"{name} is missing" if candidate.value is None else f"{name} confidence {candidate.confidence:.2f} is below {MIN_CONFIDENCE:.2f}"
        for name, candidate in required.items()
        if candidate.value is None or candidate.confidence < MIN_CONFIDENCE
    ]
    return {
        "document_path": path.name,
        "fields": {
            name: {
                "value": candidate.value,
                "confidence": candidate.confidence,
                "evidence": candidate.evidence,
                "method": candidate.method,
            }
            for name, candidate in fields.items()
        },
        "human_review_required": bool(review_reasons),
        "review_reasons": review_reasons,
        "extraction_notes": [
            "Values are candidates extracted from this local file or supplied explicitly by the caller.",
            "No network request was made; verify each candidate against the linked primary source.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract candidate metadata from a local HTML or PDF document.")
    parser.add_argument("document", type=Path)
    parser.add_argument("--source-url", help="Exact permitted public source URL; passed through without fetching")
    parser.add_argument("--output", type=Path, help="Write JSON output here instead of stdout")
    args = parser.parse_args()
    result = extract_metadata(args.document, args.source_url)
    output = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
