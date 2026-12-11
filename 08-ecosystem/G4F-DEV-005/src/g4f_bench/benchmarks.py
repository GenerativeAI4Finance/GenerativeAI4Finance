"""Benchmark definitions and deterministic evaluation metrics."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Protocol


class BenchmarkDefinition(Protocol):
    identifier: str
    version: str

    def split(self, labels: list[int], *, seed: int, test_fraction: float) -> list[int]: ...

    def evaluate(self, labels: list[int], scores: list[float], *, threshold: float) -> dict[str, object]: ...


@dataclass(frozen=True)
class BinaryClassificationBenchmark:
    identifier: str = "binary-classification"
    version: str = "1.0.0"

    def split(self, labels: list[int], *, seed: int, test_fraction: float) -> list[int]:
        """Return sorted held-out row indexes with both classes represented."""
        buckets = {0: [], 1: []}
        for index, label in enumerate(labels):
            buckets[label].append(index)
        rng = random.Random(seed)
        held_out: list[int] = []
        for label in (0, 1):
            indexes = buckets[label][:]
            rng.shuffle(indexes)
            count = max(1, round(len(indexes) * test_fraction))
            count = min(count, len(indexes) - 1)
            held_out.extend(indexes[:count])
        return sorted(held_out)

    def evaluate(
        self,
        labels: list[int],
        scores: list[float],
        *,
        threshold: float,
    ) -> dict[str, object]:
        if len(labels) != len(scores) or not labels:
            raise ValueError("labels and scores must have the same nonzero length")
        predicted = [int(score >= threshold) for score in scores]
        tp = sum(y == 1 and p == 1 for y, p in zip(labels, predicted))
        tn = sum(y == 0 and p == 0 for y, p in zip(labels, predicted))
        fp = sum(y == 0 and p == 1 for y, p in zip(labels, predicted))
        fn = sum(y == 1 and p == 0 for y, p in zip(labels, predicted))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        positives = sum(labels)
        negatives = len(labels) - positives
        return {
            "rows": len(labels),
            "threshold": threshold,
            "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
            "accuracy": (tp + tn) / len(labels),
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "brier_score": sum((score - label) ** 2 for label, score in zip(labels, scores)) / len(labels),
            "roc_auc": _roc_auc(labels, scores) if positives and negatives else None,
        }


BENCHMARKS: dict[str, BenchmarkDefinition] = {
    "binary-classification": BinaryClassificationBenchmark(),
}


def get_benchmark(name: str) -> BenchmarkDefinition:
    try:
        return BENCHMARKS[name]
    except KeyError:
        raise ValueError(f"unknown benchmark {name!r}; available: {', '.join(sorted(BENCHMARKS))}") from None


def _roc_auc(labels: list[int], scores: list[float]) -> float:
    """Compute rank-based ROC AUC with half-credit for tied positive/negative pairs."""
    positive = [score for label, score in zip(labels, scores) if label == 1]
    negative = [score for label, score in zip(labels, scores) if label == 0]
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in positive for n in negative)
    return wins / (len(positive) * len(negative))
