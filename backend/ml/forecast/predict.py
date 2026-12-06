"""Making forecasts for the forecasts table (F14, blueprint §7.4 "store forecasts in the
forecasts table").

Every hour (the ingestion worker), for each target with a trained model: the last 48 ten-minute
steps up to the end of the last complete step -> the next 36 steps (6 hours), each with a band of
`band_z` x the model's validation RMSE at that step. No forecast is made when the last 8 hours
have a gap that cannot be filled, so stale data never produces a forecast.

Forecasts never change the verdict (golden rule); a forecast crossing a limit can only ever lead
to a WARNING (§7.4, F10).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np

from backend import store
from backend.ml.forecast import prep
from backend.ml.forecast.lstm import predict
from backend.ml.forecast.settings import ForecastSettings, load_forecast_settings
from backend.ml.forecast.train import MODEL_DIR, load_latest
from backend.qc.thresholds import Thresholds, load_thresholds
from backend.structured_result import Forecast


def make_forecasts(
    conn: sqlite3.Connection,
    device_id: str,
    now_ts: int,
    s: ForecastSettings,
    thresholds: Thresholds,
    model_dir: Path,
    *,
    source: str = "real",
) -> list[Forecast]:
    """Forecast every target that has a model and recent, unbroken data; store and return them.

    Only a model trained on the same kind of data is used (project rules §8: a model trained on the
    synthetic demo never forecasts the real node, even though both are called jd-node-01)."""
    made_at = now_ts // s.step_s * s.step_s  # the end of the last complete step
    window_ends = made_at - s.step_s * np.arange(s.input_steps - 1, -1, -1)
    made: list[Forecast] = []
    for target, column in s.targets.items():
        loaded = load_latest(model_dir, device_id, target)
        if loaded is None:
            continue
        model, meta = loaded
        if meta["source"] != source:
            continue
        start = int(window_ends[0]) - (s.max_gap_steps + 1) * s.step_s
        raw = prep.load_values(conn, device_id, column, target, start, made_at - 1)
        series = prep.fill_short_gaps(prep.resample(raw, s.step_s), s.max_gap_steps)
        values = series.reindex(window_ends).to_numpy(dtype=float)
        if np.isnan(values).any():  # a long gap, or no recent data
            continue
        scaler = prep.Scaler(meta["scaler"]["mean"], meta["scaler"]["sd"])
        feats = prep.hour_features(window_ends, thresholds.health_day_utc_offset_s)
        x = np.column_stack([scaler.transform(values), feats])[None]
        yhat = scaler.inverse(predict(model, x))[0]
        band = s.band_z * np.asarray(meta["validation_rmse_per_step"], dtype=float)
        for k, (y, b) in enumerate(zip(yhat, band, strict=True), start=1):
            made.append(
                Forecast(
                    parameter=target,
                    made_at=made_at,
                    target_ts=made_at + k * s.step_s,
                    yhat=float(y),
                    yhat_lower=float(y - b),
                    yhat_upper=float(y + b),
                    model_version=meta["model_version"],
                )
            )
    store.save_forecasts(conn, device_id, made)
    conn.commit()
    return made


def forecast_device(conn: sqlite3.Connection, device_id: str, now_ts: int) -> list[Forecast]:
    """The worker's hourly job for one device, with the configured settings and model folder."""
    thresholds = load_thresholds()
    s = load_forecast_settings(thresholds)
    return make_forecasts(conn, device_id, now_ts, s, thresholds, MODEL_DIR)
