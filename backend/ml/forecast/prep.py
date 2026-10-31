"""Data preparation for forecasting (F14, blueprint §7.4).

§7.4: "resample to a fixed interval (for example 10 minutes), fill only short gaps, scale with
MinMax or standard scaling fitted on the training split, build sliding windows (for example 48
steps in, 6 steps out), add hour-of-day features", with a "chronological train/validation/test
split (never shuffle time series)".

Only readings without a QC fault flag on the sensor are used (§5.2: flagged rows are kept but
excluded from ML training).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

import numpy as np
import pandas as pd

from backend.qc.flags import fault_flagged


def load_values(
    conn: sqlite3.Connection, device_id: str, field: str, sensor: str, start_ts: int, end_ts: int
) -> pd.Series:
    """One reading column by time; values with a fault flag on `sensor` become NaN."""
    rows = conn.execute(
        f"SELECT ts, {field}, quality_flag FROM readings_clean "  # field is from the config
        "WHERE device_id = ? AND ts >= ? AND ts <= ? ORDER BY ts",
        (device_id, start_ts, end_ts),
    ).fetchall()
    values = [np.nan if r[1] is None or fault_flagged(r[2], sensor) else float(r[1]) for r in rows]
    return pd.Series(values, index=[r[0] for r in rows], dtype=float)


def resample(values: pd.Series, step_s: int) -> pd.Series:
    """Mean of each step. A step covers [end - step_s, end) and is labelled by its END time, so
    a forecast made at a step's end is about later steps only. Empty steps are NaN."""
    if values.empty:
        return pd.Series(dtype=float)
    ends = (values.index.to_numpy() // step_s + 1) * step_s
    means = values.groupby(ends).mean()
    full = np.arange(ends.min(), ends.max() + step_s, step_s)
    return means.reindex(full)


def fill_short_gaps(series: pd.Series, max_gap_steps: int) -> pd.Series:
    """Linear interpolation across gaps of at most `max_gap_steps` steps, between two values.
    Longer gaps, and anything before the first or after the last value, stay NaN."""
    filled = series.interpolate(limit_area="inside")
    missing = series.isna()
    run_id = (missing != missing.shift()).cumsum()
    run_length = missing.groupby(run_id).transform("sum")
    filled[missing & (run_length > max_gap_steps)] = np.nan
    return filled


def hour_features(ts: np.ndarray, utc_offset_s: int) -> np.ndarray:
    """sin and cos of the local (IST) hour of day: 23:50 and 00:10 are close (§7.4)."""
    hour = ((np.asarray(ts) + utc_offset_s) % 86_400) / 3600
    angle = 2 * np.pi * hour / 24
    return np.column_stack([np.sin(angle), np.cos(angle)])


@dataclass(frozen=True)
class Split:
    train: slice
    validation: slice
    test: slice


def chronological_split(n: int, train_fraction: float, validation_fraction: float) -> Split:
    """First part trains, the next validates (early stopping), the last tests. Never shuffled."""
    a = int(n * train_fraction)
    b = int(n * (train_fraction + validation_fraction))
    return Split(slice(0, a), slice(a, b), slice(b, n))


@dataclass(frozen=True)
class Scaler:
    """Standard scaling (§7.4), fitted on the training part only."""

    mean: float
    sd: float

    @classmethod
    def fit(cls, values: np.ndarray) -> Scaler:
        mean, sd = float(np.nanmean(values)), float(np.nanstd(values))
        return cls(mean, sd if sd > 0 else 1.0)  # a constant series: only shift it

    def transform(self, values: np.ndarray) -> np.ndarray:
        return (np.asarray(values, dtype=float) - self.mean) / self.sd

    def inverse(self, values: np.ndarray) -> np.ndarray:
        return np.asarray(values, dtype=float) * self.sd + self.mean


def make_windows(
    values: np.ndarray,
    feats: np.ndarray,
    input_steps: int,
    output_steps: int,
    *,
    first_target: int,
    end: int,
    stride: int,
) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """Sliding windows: `input_steps` of history (value + hour features) -> the next
    `output_steps` values. The outputs lie in [first_target, end); windows with any missing value
    are skipped. Returns X (n, input_steps, 3), Y (n, output_steps) and each window's origin (the
    index of its last input step)."""
    X, Y, origins = [], [], []
    start = max(input_steps - 1, first_target - 1)
    for o in range(start, end - output_steps, stride):
        x_values = values[o - input_steps + 1 : o + 1]
        y = values[o + 1 : o + 1 + output_steps]
        if np.isnan(x_values).any() or np.isnan(y).any():
            continue
        X.append(np.column_stack([x_values, feats[o - input_steps + 1 : o + 1]]))
        Y.append(y)
        origins.append(o)
    if not X:
        return np.empty((0, input_steps, 3)), np.empty((0, output_steps)), []
    return np.array(X), np.array(Y), origins
