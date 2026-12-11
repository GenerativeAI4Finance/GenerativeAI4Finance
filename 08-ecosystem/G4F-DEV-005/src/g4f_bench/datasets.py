"""CSV dataset loading and validation for the reference benchmark."""

from __future__ import annotations

import csv
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path


class DatasetError(ValueError):
    """Raised when a dataset does not meet the benchmark input contract."""


@dataclass(frozen=True)
class Dataset:
    path: Path
    rows: list[dict[str, str]]
    sha256: str
    columns: tuple[str, ...]


def _number(value: str, *, name: str, line: int) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise DatasetError(f"line {line}: {name} must be a number; got {value!r}") from None
    if not math.isfinite(number):
        raise DatasetError(f"line {line}: {name} must be finite")
    return number


def load_dataset(path: str | Path) -> Dataset:
    """Load and validate a labeled CSV used by a model adapter.

    Required columns are ``label`` plus at least one of ``feature`` or ``score``.
    ``record_id`` is optional and validated for uniqueness, but never written to
    benchmark outputs.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise DatasetError(f"dataset file does not exist: {file_path}")
    raw = file_path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DatasetError(f"dataset must be UTF-8 CSV: {exc}") from None

    try:
        reader = csv.DictReader(text.splitlines())
        columns = reader.fieldnames
        if not columns:
            raise DatasetError("dataset is empty or has no CSV header")
        if any(not column for column in columns):
            raise DatasetError("CSV header contains an empty column name")
        if len(set(columns)) != len(columns):
            raise DatasetError("CSV header contains duplicate column names")
        missing = {"label"} - set(columns)
        if missing:
            raise DatasetError("dataset is missing required column(s): " + ", ".join(sorted(missing)))
        if not ({"feature", "score"} & set(columns)):
            raise DatasetError("dataset needs at least one model input column: 'feature' or 'score'")

        rows: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        class_counts = {0: 0, 1: 0}
        for line, row in enumerate(reader, start=2):
            if None in row:
                raise DatasetError(f"line {line}: row has more values than the CSV header")
            label_text = (row.get("label") or "").strip()
            if label_text not in {"0", "1"}:
                raise DatasetError(f"line {line}: label must be 0 or 1; got {label_text!r}")
            label = int(label_text)
            row["label"] = str(label)
            class_counts[label] += 1

            if "record_id" in row:
                record_id = (row.get("record_id") or "").strip()
                if not record_id:
                    raise DatasetError(f"line {line}: record_id must not be empty")
                if record_id in seen_ids:
                    raise DatasetError(f"line {line}: duplicate record_id {record_id!r}")
                seen_ids.add(record_id)
                row["record_id"] = record_id

            if "feature" in row:
                _number((row.get("feature") or "").strip(), name="feature", line=line)
            if "score" in row:
                score = _number((row.get("score") or "").strip(), name="score", line=line)
                if not 0.0 <= score <= 1.0:
                    raise DatasetError(f"line {line}: score must be between 0 and 1")
            rows.append(row)
    except csv.Error as exc:
        raise DatasetError(f"invalid CSV: {exc}") from None

    if len(rows) < 4:
        raise DatasetError("dataset needs at least four rows for a train/test split")
    if any(count < 2 for count in class_counts.values()):
        raise DatasetError("dataset needs at least two rows for each label (0 and 1)")
    return Dataset(file_path, rows, hashlib.sha256(raw).hexdigest(), tuple(columns))


def load_predictions(path: str | Path) -> tuple[list[int], list[float]]:
    """Read the compact label/score CSV consumed by the evaluator."""
    file_path = Path(path)
    if not file_path.is_file():
        raise DatasetError(f"predictions file does not exist: {file_path}")
    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            columns = reader.fieldnames or []
            if len(set(columns)) != len(columns):
                raise DatasetError("predictions CSV has duplicate column names")
            missing = {"label", "score"} - set(columns)
            if missing:
                raise DatasetError("predictions file is missing required column(s): " + ", ".join(sorted(missing)))
            labels: list[int] = []
            scores: list[float] = []
            for line, row in enumerate(reader, start=2):
                label_text = (row.get("label") or "").strip()
                if label_text not in {"0", "1"}:
                    raise DatasetError(f"line {line}: label must be 0 or 1; got {label_text!r}")
                score = _number((row.get("score") or "").strip(), name="score", line=line)
                if not 0.0 <= score <= 1.0:
                    raise DatasetError(f"line {line}: score must be between 0 and 1")
                labels.append(int(label_text))
                scores.append(score)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise DatasetError(f"cannot read predictions CSV: {exc}") from None
    if not labels:
        raise DatasetError("predictions CSV has no rows")
    return labels, scores
