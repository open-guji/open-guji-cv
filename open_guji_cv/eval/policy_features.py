# -*- coding: utf-8 -*-
"""Declarative feature schema and pure feature extractor for CV4 trainable admit scorer.

Pure stdlib + `open_guji_cv.steps.{cell_signals, admit_scorer}` only:
- Zero `numpy`, `scipy`, `sklearn`, `pandas`, `torch`, `cv2`, or `PIL` imports at runtime.
- Re-exports the canonical Layer-3 schema (`FEATURE_SCHEMA_VERSION`, `FeatureSpec`,
  `FEATURE_SPECS`, `feature_signs`, `extract_feature_vector`) so runtime scoring in
  `open_guji_cv.steps.admit_scorer` and offline evaluation/training share one exact schema
  without violating `tests/guards/test_architecture.py` (L3 -> L4 forbidden).
"""
from __future__ import annotations

import math
from typing import Mapping, Optional

from ..steps.admit_scorer import (
    FEATURE_SCHEMA_VERSION,
    FEATURE_SPECS,
    FeatureSpec,
    extract_feature_vector,
    feature_signs,
)
from ..steps.cell_signals import CellSignals


def feature_names() -> tuple[str, ...]:
    """Return ordered canonical feature names matching `FEATURE_SPECS`."""
    return tuple(spec.name for spec in FEATURE_SPECS)


def feature_groups() -> dict[str, tuple[str, ...]]:
    """Group canonical feature names by `FeatureSpec.group`."""
    grouped: dict[str, list[str]] = {}
    for spec in FEATURE_SPECS:
        grouped.setdefault(spec.group, []).append(spec.name)
    return {k: tuple(v) for k, v in grouped.items()}


def validate_feature_vector(vec: Mapping[str, float]) -> None:
    """Validate that `vec` has exact `FEATURE_SPECS` keys and finite float values."""
    expected = set(feature_names())
    actual = set(vec.keys())
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ValueError(f"Feature vector key mismatch: missing={missing}, extra={extra}")
    for k, v in vec.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise ValueError(f"Feature {k!r} must be a finite float, got {v!r}")


def extract_labeled_row(
    sig: CellSignals,
    *,
    y_correct: bool | int,
    book: str,
    char: Optional[str] = None,
    rail_block: Optional[str] = None,
    sample_weight: float = 1.0,
) -> dict[str, object]:
    """Build a JSON-serializable training/evaluation row for `scripts/train_admit_scorer.py`."""
    return {
        "cell_id": sig.cell_id,
        "book": str(book),
        "y_correct": 1 if bool(y_correct) else 0,
        "sample_weight": float(sample_weight),
        "rail_block": rail_block,
        "features": extract_feature_vector(sig, char=char),
    }


__all__ = [
    "FEATURE_SCHEMA_VERSION",
    "FeatureSpec",
    "FEATURE_SPECS",
    "feature_signs",
    "feature_names",
    "feature_groups",
    "extract_feature_vector",
    "validate_feature_vector",
    "extract_labeled_row",
]
