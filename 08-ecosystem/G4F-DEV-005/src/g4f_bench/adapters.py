"""Small model-adapter interface and deterministic reference adapters."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol


class ModelAdapter(Protocol):
    """Interface implemented by model adapters."""

    identifier: str

    def predict(self, rows: list[dict[str, str]]) -> list[float]: ...

    def configuration(self) -> dict[str, float | str]: ...


@dataclass(frozen=True)
class LinearSigmoidAdapter:
    coefficient: float = 1.0
    intercept: float = 0.0
    identifier: str = "linear-sigmoid-v1"

    def predict(self, rows: list[dict[str, str]]) -> list[float]:
        scores = []
        for row in rows:
            z = self.coefficient * float(row["feature"]) + self.intercept
            if z >= 0:
                score = 1.0 / (1.0 + math.exp(-z))
            else:
                exp_z = math.exp(z)
                score = exp_z / (1.0 + exp_z)
            scores.append(score)
        return scores

    def configuration(self) -> dict[str, float | str]:
        return {"adapter": self.identifier, "coefficient": self.coefficient, "intercept": self.intercept}


@dataclass(frozen=True)
class PrecomputedScoreAdapter:
    identifier: str = "precomputed-score-v1"

    def predict(self, rows: list[dict[str, str]]) -> list[float]:
        return [float(row["score"]) for row in rows]

    def configuration(self) -> dict[str, float | str]:
        return {"adapter": self.identifier, "score_source": "score column"}


def build_adapter(name: str, *, coefficient: float | None, intercept: float | None) -> ModelAdapter:
    """Resolve a registered adapter; adding a model does not change benchmark code."""
    if name == "linear-sigmoid":
        return LinearSigmoidAdapter(
            coefficient=1.0 if coefficient is None else coefficient,
            intercept=0.0 if intercept is None else intercept,
        )
    if name == "precomputed-score":
        if coefficient is not None or intercept is not None:
            raise ValueError("--coefficient/--intercept apply only to the linear-sigmoid adapter")
        return PrecomputedScoreAdapter()
    raise ValueError(f"unknown model adapter {name!r}")
