"""Gaps, short-gap interpolation and spike replacement (F05, blueprint §5.2), ON DEMAND only (P-10).

Nothing here writes to the database. Filled or replaced points exist only in the series handed to
ML (F14) or to a chart, and they are always marked, so they can never be mistaken for measurements.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Gap:
    start_ts: int  # last reading before the gap
    end_ts: int  # first reading after the gap
    duration_s: int
    short: bool  # short enough to interpolate (§5.2)


def find_gaps(
    ts: np.ndarray, expected_interval_s: int, gap_factor: float, max_interpolate_s: int
) -> list[Gap]:
    """A gap is a step longer than gap_factor x the expected interval."""
    gaps = []
    for a, b in zip(ts[:-1], ts[1:], strict=True):
        step = int(b - a)
        if step > gap_factor * expected_interval_s:
            gaps.append(Gap(int(a), int(b), step, short=step <= max_interpolate_s))
    return gaps


def fill_short_gaps(
    ts: np.ndarray,
    values: np.ndarray,
    expected_interval_s: int,
    gap_factor: float,
    max_interpolate_s: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Linear interpolation inside short gaps only; long gaps stay empty (§5.2).

    Returns (timestamps, values, filled) where `filled` marks every invented point.
    """
    out_ts, out_vals, filled = list(ts), list(values.astype(float)), [False] * len(ts)
    for gap in find_gaps(ts, expected_interval_s, gap_factor, max_interpolate_s):
        if not gap.short:
            continue
        missing = round(gap.duration_s / expected_interval_s) - 1
        i = int(np.flatnonzero(ts == gap.start_ts)[0])
        v0, v1 = float(values[i]), float(values[i + 1])
        for k in range(1, missing + 1):
            frac = k / (missing + 1)
            out_ts.append(gap.start_ts + round(frac * gap.duration_s))
            out_vals.append(v0 + frac * (v1 - v0))
            filled.append(True)
    order = np.argsort(out_ts, kind="stable")
    return np.array(out_ts)[order], np.array(out_vals)[order], np.array(filled)[order]


def replace_spikes(
    values: np.ndarray, spikes: np.ndarray, window: int
) -> tuple[np.ndarray, np.ndarray]:
    """Replace spike samples by the median of their centred window ("optional replacement by
    median", §5.2). Returns (values, replaced)."""
    median = pd.Series(values, dtype=float).rolling(window, center=True, min_periods=1).median()
    out = np.where(spikes, median.to_numpy(), values.astype(float))
    return out, spikes.copy()
