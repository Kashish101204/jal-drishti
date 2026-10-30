"""Calibration validation metrics (F04, blueprint §5.1 "Validation metrics").

These numbers go into the report's "Data Collection and Validation" phase, so each one is the
plain textbook definition:

* MAE   = mean(|predicted - reference|)
* RMSE  = sqrt(mean((predicted - reference)^2))
* R^2   = 1 - SS_res / SS_tot   (undefined when every reference value is the same)
* repeatability = sample standard deviation (n - 1) of repeated readings of one sample
* drift = slope of a least-squares line through (time in days, value), in units per day
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

SECONDS_PER_DAY = 86_400


def _pair(predicted: Sequence[float], reference: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    if len(predicted) != len(reference):
        raise ValueError("predicted and reference must have the same length")
    if len(predicted) == 0:
        raise ValueError("no values to compare")
    return np.asarray(predicted, dtype=float), np.asarray(reference, dtype=float)


def mae(predicted: Sequence[float], reference: Sequence[float]) -> float:
    p, r = _pair(predicted, reference)
    return float(np.mean(np.abs(p - r)))


def rmse(predicted: Sequence[float], reference: Sequence[float]) -> float:
    p, r = _pair(predicted, reference)
    return float(np.sqrt(np.mean((p - r) ** 2)))


def r_squared(predicted: Sequence[float], reference: Sequence[float]) -> float | None:
    p, r = _pair(predicted, reference)
    ss_tot = float(np.sum((r - r.mean()) ** 2))
    if ss_tot == 0:
        return None
    return 1.0 - float(np.sum((r - p) ** 2)) / ss_tot


def repeatability_sd(values: Sequence[float]) -> float:
    if len(values) < 2:
        raise ValueError("repeatability needs at least two repeated readings")
    return float(np.std(np.asarray(values, dtype=float), ddof=1))


def drift_per_day(timestamps: Sequence[int], values: Sequence[float]) -> float:
    t, v = _pair(timestamps, values)
    if np.ptp(t) == 0:
        raise ValueError("drift needs readings at different times")
    slope, _ = np.polyfit(t / SECONDS_PER_DAY, v, deg=1)
    return float(slope)
