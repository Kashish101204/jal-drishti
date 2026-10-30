"""The individual QC checks of blueprint §5.2, as pure functions over one series.

Each function returns a boolean array (True = flag this sample). None of them changes a value:
flagged samples are kept (§5.2) and only marked.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Turns a median absolute deviation into a standard-deviation estimate for normally distributed
# noise (the usual Hampel-filter constant).
MAD_TO_SIGMA = 1.4826
SECONDS_PER_MINUTE = 60


def out_of_range(values: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Physical range check. The limits themselves count as inside."""
    return (values < lo) | (values > hi)


def hampel_spikes(
    values: np.ndarray, window: int, n_sigma: float, min_deviation: float
) -> np.ndarray:
    """Hampel filter: a spike is a sample far from the median of its centred window.

    spike  <=>  |x - median| > max(n_sigma x 1.4826 x MAD, min_deviation)

    At the ends of the series the window is simply shorter. A lasting step change is NOT a spike,
    because after the step the median moves with the data.
    """
    s = pd.Series(values, dtype=float)
    rolling = s.rolling(window, center=True, min_periods=1)
    median = rolling.median()
    mad = rolling.apply(lambda w: np.median(np.abs(w - np.median(w))), raw=True)
    limit = np.maximum(n_sigma * MAD_TO_SIGMA * mad, min_deviation)
    return (np.abs(s - median) > limit).to_numpy()


def flatline(values: np.ndarray, samples: int, max_sd: float) -> np.ndarray:
    """Flag a sample when it and the `samples - 1` before it have a standard deviation below
    `max_sd` ("standard deviation near zero for N consecutive samples", §5.2)."""
    sd = pd.Series(values, dtype=float).rolling(samples, min_periods=samples).std(ddof=0)
    return (sd < max_sd).to_numpy()  # NaN (not enough samples yet) compares as False


def rate_jumps(ts: np.ndarray, values: np.ndarray, max_per_min: float) -> np.ndarray:
    """Flag the LATER sample of any pair that changes faster than `max_per_min` per minute."""
    flags = np.zeros(len(values), dtype=bool)
    if len(values) > 1:
        minutes = np.diff(ts.astype(float)) / SECONDS_PER_MINUTE
        flags[1:] = np.abs(np.diff(values.astype(float))) / minutes > max_per_min
    return flags
