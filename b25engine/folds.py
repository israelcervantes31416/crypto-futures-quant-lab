"""Nested rolling-origin walk-forward with purge and embargo.

Two things B24 declared but did not enforce are enforced here:

* the purge is at least the **maximum label horizon** (23 h) plus an embargo, so
  no calibration label can overlap an evaluation bar;
* an **inner** validation window lives strictly inside the calibration span, so
  thresholds and hyper-parameters are chosen without ever touching the fold that
  will judge them.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .clock import HARD_CAP_BARS, HOUR_MS, M15_MS

EMBARGO_BARS = 8
PURGE_BARS = HARD_CAP_BARS + EMBARGO_BARS  # 100 bars = 25 hours

#: Six-month rolling-origin evaluation boundaries inside TRAIN.
EVALUATION_BOUNDARIES = (
    "2021-07-01",
    "2022-01-01",
    "2022-07-01",
    "2023-01-01",
    "2023-07-01",
    "2024-01-01",
    "2024-07-01",
    "2025-01-01",
)

CALIBRATION_START_UTC = "2020-01-01"
INNER_VALIDATION_BARS = 96 * 120  # final 120 days of calibration


class B25FoldError(RuntimeError):
    pass


@dataclass(frozen=True)
class Fold:
    index: int
    outer_fit_start: int
    outer_fit_end: int
    inner_fit_end: int
    inner_validation_start: int
    inner_validation_end: int
    evaluation_start: int
    evaluation_end: int
    purge_bars: int
    embargo_bars: int

    def contains(self, index: int) -> bool:
        return self.evaluation_start <= index < self.evaluation_end


def _ms(date: str) -> int:
    return int(
        np.datetime64(date + "T00:00:00").astype("datetime64[ms]").astype(np.int64)
    )


def decision_mask(opens: np.ndarray) -> np.ndarray:
    """True on bars whose close lands exactly on the hour."""
    return ((opens + M15_MS) % HOUR_MS) == 0


def decision_indices(opens: np.ndarray, start: int, end: int) -> np.ndarray:
    indices = np.arange(start, end, dtype=np.int64)
    return indices[decision_mask(opens[indices])]


def build_folds(
    opens: np.ndarray,
    *,
    purge_bars: int = PURGE_BARS,
    embargo_bars: int = EMBARGO_BARS,
    inner_validation_bars: int = INNER_VALIDATION_BARS,
) -> tuple[Fold, ...]:
    calibration_start = int(np.searchsorted(opens, _ms(CALIBRATION_START_UTC)))
    boundaries = [_ms(value) for value in EVALUATION_BOUNDARIES]
    folds: list[Fold] = []
    for index, (start_ms, end_ms) in enumerate(zip(boundaries, boundaries[1:])):
        evaluation_start = int(np.searchsorted(opens, start_ms))
        evaluation_end = int(np.searchsorted(opens, end_ms))
        outer_fit_end = evaluation_start - purge_bars
        inner_validation_end = outer_fit_end
        inner_validation_start = inner_validation_end - inner_validation_bars
        inner_fit_end = inner_validation_start - purge_bars
        if inner_fit_end - calibration_start < 96 * 270:
            raise B25FoldError(
                f"fold {index}: fewer than 270 days of inner calibration"
            )
        folds.append(
            Fold(
                index=index,
                outer_fit_start=calibration_start,
                outer_fit_end=outer_fit_end,
                inner_fit_end=inner_fit_end,
                inner_validation_start=inner_validation_start,
                inner_validation_end=inner_validation_end,
                evaluation_start=evaluation_start,
                evaluation_end=evaluation_end,
                purge_bars=purge_bars,
                embargo_bars=embargo_bars,
            )
        )
    _assert_partition(folds)
    return tuple(folds)


def _assert_partition(folds: list[Fold]) -> None:
    """Evaluation windows must tile the timeline exactly once, in order."""
    for previous, current in zip(folds, folds[1:]):
        if previous.evaluation_end != current.evaluation_start:
            raise B25FoldError("evaluation windows are not contiguous")
    for fold in folds:
        if not (
            fold.outer_fit_start
            < fold.inner_fit_end
            < fold.inner_validation_start
            < fold.inner_validation_end
            <= fold.outer_fit_end
            < fold.evaluation_start
            < fold.evaluation_end
        ):
            raise B25FoldError(f"fold {fold.index} boundaries are not ordered")
        if fold.evaluation_start - fold.outer_fit_end < HARD_CAP_BARS:
            raise B25FoldError(
                f"fold {fold.index} purge is shorter than the maximum horizon"
            )


def fold_of(folds: tuple[Fold, ...], index: int) -> int | None:
    for fold in folds:
        if fold.contains(index):
            return fold.index
    return None


def fold_contract(folds: tuple[Fold, ...], opens: np.ndarray) -> list[dict]:
    def stamp(index: int) -> str:
        # Evaluation ends are exclusive, so the last fold's end is one past the
        # final bar; render it as the timestamp that bar would have had.
        if index >= opens.size:
            value = int(opens[-1]) + (index - opens.size + 1) * M15_MS
        else:
            value = int(opens[index])
        return str(np.datetime64(value, "ms"))

    return [
        {
            "index": fold.index,
            "outer_fit": [stamp(fold.outer_fit_start), stamp(fold.outer_fit_end)],
            "inner_fit_end": stamp(fold.inner_fit_end),
            "inner_validation": [
                stamp(fold.inner_validation_start),
                stamp(fold.inner_validation_end),
            ],
            "evaluation": [
                stamp(fold.evaluation_start),
                stamp(fold.evaluation_end),
            ],
            "purge_bars": fold.purge_bars,
            "embargo_bars": fold.embargo_bars,
        }
        for fold in folds
    ]
