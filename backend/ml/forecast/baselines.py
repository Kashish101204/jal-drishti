"""The mandatory forecasting baselines (F14, blueprint §7.4: "persistence (last value), moving
average, and ARIMA or Holt-Winters"). An LSTM is only worth using where it beats these.

All work in the original units (mg/L, pH, % relative turbidity).
"""

from __future__ import annotations

import warnings

import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing

MIN_HOLT_POINTS = 10  # statsmodels' "heuristic" start needs at least 10 values


def persistence(history: np.ndarray, steps: int) -> np.ndarray:
    """The last value, repeated. history: (windows, input_steps) -> (windows, steps)."""
    return np.repeat(history[:, -1:], steps, axis=1)


def moving_average(history: np.ndarray, k: int, steps: int) -> np.ndarray:
    """The mean of the last k values, repeated."""
    return np.repeat(history[:, -k:].mean(axis=1, keepdims=True), steps, axis=1)


def _trailing_run(values: np.ndarray) -> np.ndarray:
    """The values after the last missing one (Holt-Winters needs an unbroken series)."""
    missing = np.flatnonzero(np.isnan(values))
    return values[missing[-1] + 1 :] if missing.size else values


def _longest_run(values: np.ndarray) -> np.ndarray:
    """The longest stretch without a missing value, to fit the parameters on."""
    missing = np.flatnonzero(np.isnan(values))
    edges = np.concatenate(([-1], missing, [len(values)]))
    i = int(np.argmax(np.diff(edges)))
    return values[edges[i] + 1 : edges[i + 1]]


class HoltWinters:
    """Holt-Winters with an additive damped trend and, with at least two days of history, an
    additive daily season (§7.4). The smoothing parameters are fitted once on the training part;
    each forecast then re-runs the model with those parameters on the history before its origin.
    """

    def __init__(self, season_steps: int, history_steps: int):
        self.season_steps = season_steps
        self.history_steps = history_steps
        self.params: dict[bool, dict[str, float]] = {}  # seasonal? -> smoothing parameters

    @property
    def seasonal(self) -> bool:
        return True in self.params

    def _model(self, y: np.ndarray, seasonal: bool, method: str) -> ExponentialSmoothing:
        return ExponentialSmoothing(
            y,
            trend="add",
            damped_trend=True,
            seasonal="add" if seasonal else None,
            seasonal_periods=self.season_steps if seasonal else None,
            initialization_method=method,
        )

    def fit(self, train: np.ndarray) -> HoltWinters:
        y = _longest_run(np.asarray(train, dtype=float))[-self.history_steps :]
        options = [False] + ([True] if len(y) >= 2 * self.season_steps else [])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # statsmodels convergence notes
            for seasonal in options:
                if len(y) < MIN_HOLT_POINTS:
                    continue
                fitted = self._model(y, seasonal, "estimated").fit()
                keys = ("smoothing_level", "smoothing_trend", "damping_trend")
                keys += ("smoothing_seasonal",) if seasonal else ()
                self.params[seasonal] = {k: float(fitted.params[k]) for k in keys}
        return self

    def forecast(self, history: np.ndarray, steps: int) -> np.ndarray:
        """`steps` values after the end of `history`; the last value if it is too short."""
        y = _trailing_run(np.asarray(history, dtype=float))[-self.history_steps :]
        seasonal = self.seasonal and len(y) >= 2 * self.season_steps
        if len(y) < MIN_HOLT_POINTS or seasonal not in self.params:
            return np.full(steps, y[-1])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fitted = self._model(y, seasonal, "heuristic").fit(
                **self.params[seasonal], optimized=False
            )
            return np.asarray(fitted.forecast(steps), dtype=float)
