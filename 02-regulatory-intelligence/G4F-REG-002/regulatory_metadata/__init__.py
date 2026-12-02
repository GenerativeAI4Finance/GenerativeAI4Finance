"""Offline-first candidate metadata extraction for public regulatory documents."""

from pathlib import Path
from typing import Any


def extract_metadata(document_path: str | Path, source_url: str | None) -> dict[str, Any]:
    """Lazily load and run the extractor, keeping module CLI startup clean."""
    from .extractor import extract_metadata as _extract_metadata

    return _extract_metadata(document_path, source_url)


__all__ = ["extract_metadata"]
