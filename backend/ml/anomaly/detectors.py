"""The F11 detectors (blueprint §7.1), as pure functions over numpy arrays.

    Technique          What it detects                  Here
    EWMA chart         slow shifts of the mean          ewma_alarms()   (lambda, L sigma limits)
    CUSUM              small persistent level change    cusum_alarms()  (k, h in SD units)
    PELT (ruptures)    offline change-point locations   pelt_changes()  (model "rbf")
    Isolation Forest   unusual combinations             isolation_runs() (standardised features)
    Drift              gradual drift vs real change     drift_per_day() (long-window trend)

Single-sample spikes (rolling Hampel) are already found by the QC stage (F05, backend/qc/checks.py)
and arrive as quality-flag bits, so they are not detected twice.

Inputs are one value per reading. NaN marks a reading removed because a QC fault flag was set:
the detectors skip it, so a sensor fault is never reported as pollution. Each detector returns
`Detection`s (index range plus the size of the change); backend/ml/anomaly/events.py turns them
into dated events.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

SECONDS_PER_DAY = 86_400
MIN_DRIFT_POINTS = 2


@dataclass(frozen=True)
class Detection:
    detector: str
    fields: tuple[str, ...]  # reading fields involved, e.g. ("tds_ppm",)
    start: int  # index of the first reading of the change
    end: int  # index of the last reading of the change (inclusive)
    shift: float  # signed size: mean during the change minus the reference (field units)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) index pairs of consecutive True values."""
    runs, start = [], None
    for i, flag in enumerate(mask):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(mask) - 1))
    return runs


def _shift(values: np.ndarray, start: int, end: int, reference: float) -> float:
    return float(np.nanmean(values[start : end + 1]) - reference)


def ewma_alarms(
    values: np.ndarray, mu0: float, sd0: float, *, lam: float, L: float, field: str
) -> list[Detection]:
    """EWMA chart: z_t = lam x_t + (1 - lam) z_(t-1), z_0 = mu0. Alarm while
    |z_t - mu0| > L sd0 sqrt(lam / (2 - lam) (1 - (1 - lam)^(2t)))  (exact time-varying limits)."""
    z, t, state = mu0, 0, False
    alarm = np.zeros(len(values), dtype=bool)
    for i, x in enumerate(values):
        if np.isnan(x):
            alarm[i] = state  # a removed reading neither starts nor ends an alarm
            continue
        t += 1
        z = lam * x + (1 - lam) * z
        limit = L * sd0 * np.sqrt(lam / (2 - lam) * (1 - (1 - lam) ** (2 * t)))
        alarm[i] = state = abs(z - mu0) > limit
    return [Detection("ewma", (field,), s, e, _shift(values, s, e, mu0)) for s, e in _runs(alarm)]


def cusum_alarms(
    values: np.ndarray, mu0: float, sd0: float, *, k: float, h: float, field: str
) -> list[Detection]:
    """Tabular CUSUM on standardised values, both directions:
    S+ = max(0, S+ + x - k), S- = max(0, S- - x - k); alarm when S > h, then restart.
    The change is dated from the last time the sum was zero."""
    detections = []
    hi = lo = 0.0
    hi_start = lo_start = 0
    for i, x in enumerate(values):
        if np.isnan(x):
            continue
        u = (x - mu0) / sd0
        if hi == 0.0:
            hi_start = i
        if lo == 0.0:
            lo_start = i
        hi = max(0.0, hi + u - k)
        lo = max(0.0, lo - u - k)
        for total, start in ((hi, hi_start), (lo, lo_start)):
            if total > h:
                detections.append(
                    Detection("cusum", (field,), start, i, _shift(values, start, i, mu0))
                )
        if hi > h:
            hi = 0.0
        if lo > h:
            lo = 0.0
    return detections


def pelt_changes(
    values: np.ndarray, sd0: float, *, penalty: float, min_size: int, min_z: float, field: str
) -> list[Detection]:
    """PELT with the "rbf" cost (ruptures). Only changes of at least `min_z` SDs are kept."""
    import ruptures

    index = np.flatnonzero(~np.isnan(values))
    if len(index) < 2 * min_size:
        return []
    signal = ((values[index] - np.nanmean(values)) / sd0).reshape(-1, 1)
    breaks = ruptures.Pelt(model="rbf", min_size=min_size).fit(signal).predict(pen=penalty)
    edges = [0, *breaks]
    detections = []
    for before, at, after in zip(edges, edges[1:], edges[2:], strict=False):
        shift = float(np.mean(signal[at:after]) - np.mean(signal[before:at])) * sd0
        if abs(shift) >= min_z * sd0:
            i = int(index[at])
            detections.append(Detection("pelt", (field,), i, i, shift))
    return detections


def isolation_runs(
    window: np.ndarray,
    baseline: np.ndarray,
    fields: Sequence[str],
    *,
    contamination: float,
    min_run: int,
    random_state: int = 0,
    z_involved: float = 3.0,
) -> list[Detection]:
    """Isolation Forest fitted on the standardised baseline; runs of >= `min_run` outlying
    readings in the window. A detection names the fields more than `z_involved` SDs from the
    baseline mean during the run (the "unusual combination")."""
    from sklearn.ensemble import IsolationForest

    base = baseline[~np.isnan(baseline).any(axis=1)]
    if len(base) < 10:
        return []
    mean = base.mean(axis=0)
    sd = np.where(base.std(axis=0) > 0, base.std(axis=0), 1.0)
    model = IsolationForest(contamination=contamination, random_state=random_state)
    model.fit((base - mean) / sd)

    usable = ~np.isnan(window).any(axis=1)
    outlier = np.zeros(len(window), dtype=bool)
    if usable.any():
        outlier[usable] = model.predict((window[usable] - mean) / sd) == -1
    detections = []
    for start, end in _runs(outlier):
        if end - start + 1 < min_run:
            continue
        z = np.abs((np.nanmean(window[start : end + 1], axis=0) - mean) / sd)
        involved = tuple(f for f, zi in zip(fields, z, strict=True) if zi > z_involved)
        top = int(np.argmax(z))
        involved = involved or (fields[top],)
        shift = float(np.nanmean(window[start : end + 1, top]) - mean[top])
        detections.append(Detection("isolation_forest", involved, start, end, shift))
    return detections


def drift_per_day(ts: np.ndarray, values: np.ndarray) -> float | None:
    """Slope of a straight line through the readings, in field units per day (None if too few)."""
    ok = ~np.isnan(values)
    if ok.sum() < MIN_DRIFT_POINTS:
        return None
    slope = np.polyfit(np.asarray(ts, dtype=float)[ok], values[ok], 1)[0]
    return float(slope * SECONDS_PER_DAY)
