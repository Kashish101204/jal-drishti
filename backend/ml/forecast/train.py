"""Training and evaluating the forecasters (F14, blueprint §7.4).

For each target (pH, TDS, relative turbidity) of one device:

1. Prepare: QC-passed readings -> 10-minute steps -> short gaps filled -> chronological split
   (70 / 15 / 15 %) -> scaler fitted on the training part -> 48-step windows.
2. Train the LSTM on the training windows, with early stopping on the validation windows.
3. Score on the test windows (one forecast every hour): persistence, moving average,
   Holt-Winters and the LSTM, MAE and RMSE at 1, 3 and 6 hours, in the original units.
4. Save the model with a version and its metadata (scaler, validation error per step for the
   forecast band, test scores, whether it beats persistence).

Less than `min_days` of data -> the results are labelled PRELIMINARY (§7.4 "Without it, report
only the pipeline and preliminary results"). Too few windows -> nothing is trained.

    python -m backend.ml.forecast.train --device jd-node-01            # real data (.env)
    python -m backend.ml.forecast.train --device jd-node-01 --write    # + docs/evaluation.md
    python -m backend.ml.forecast.train --db data/synthetic/demo.sqlite  # SYNTHETIC: never written
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from backend import store
from backend.genai.prompts import ist_text
from backend.ml.forecast import baselines, prep
from backend.ml.forecast.lstm import LSTMForecaster, predict, train_lstm
from backend.ml.forecast.models import (
    DEMO_MODEL_DIR,
    MODEL_DIR,
    REPO_ROOT,
    latest_meta,
)
from backend.ml.forecast.settings import ForecastSettings, load_forecast_settings
from backend.qc.thresholds import Thresholds, load_thresholds

EVALUATION = REPO_ROOT / "docs" / "evaluation.md"
MODELS = ("persistence", "moving_average", "holt_winters", "lstm")
LABEL = {"ph": "pH", "tds": "TDS (mg/L)", "turbidity": "relative turbidity (%)"}
SHOWN_DP = {"ph": 3, "tds": 1, "turbidity": 2}


class NotEnoughData(Exception):
    """Too little QC-passed data to train and test a forecaster."""


def mae(y: np.ndarray, yhat: np.ndarray) -> np.ndarray:
    """Mean absolute error per step (column)."""
    return np.mean(np.abs(y - yhat), axis=0)


def rmse(y: np.ndarray, yhat: np.ndarray) -> np.ndarray:
    """Root mean squared error per step (column)."""
    return np.sqrt(np.mean((y - yhat) ** 2, axis=0))


Windows = tuple[np.ndarray, np.ndarray, list[int]]


@dataclass(frozen=True)
class Prepared:
    device_id: str
    target: str
    times: np.ndarray  # end time of each 10-minute step
    values: np.ndarray  # step means, short gaps filled, NaN where data is missing
    split: prep.Split
    scaler: prep.Scaler
    train: Windows  # scaled
    validation: Windows
    test: Windows
    readings: int
    days: float


def load_prepared(
    conn: sqlite3.Connection,
    device_id: str,
    target: str,
    s: ForecastSettings,
    thresholds: Thresholds,
    end_ts: int | None = None,
) -> Prepared:
    if end_ts is None:
        end_ts = (
            conn.execute(
                "SELECT MAX(ts) FROM readings_clean WHERE device_id = ?", (device_id,)
            ).fetchone()[0]
            or 0
        )
    raw = prep.load_values(conn, device_id, s.targets[target], target, 0, end_ts)
    return prepare_series(raw, device_id, target, s, thresholds.health_day_utc_offset_s)


def prepare_series(
    raw: pd.Series, device_id: str, target: str, s: ForecastSettings, utc_offset_s: int
) -> Prepared:
    """Steps, short gaps, split, scaler and windows, from readings by UTC time. NaN = not usable."""
    readings = int(raw.notna().sum())
    days = float(raw.dropna().index.max() - raw.dropna().index.min()) / 86_400 if readings else 0.0
    series = prep.fill_short_gaps(prep.resample(raw, s.step_s), s.max_gap_steps)
    values, times = series.to_numpy(dtype=float), series.index.to_numpy(dtype=np.int64)
    split = prep.chronological_split(len(values), s.train_fraction, s.validation_fraction)
    scaler = prep.Scaler.fit(values[split.train]) if split.train.stop else prep.Scaler(0.0, 1.0)
    scaled = scaler.transform(values)
    feats = prep.hour_features(times, utc_offset_s)

    def windows(part: slice, stride: int) -> Windows:
        return prep.make_windows(
            scaled,
            feats,
            s.input_steps,
            s.output_steps,
            first_target=part.start,
            end=part.stop,
            stride=stride,
        )

    train, validation = windows(split.train, 1), windows(split.validation, 1)
    test = windows(split.test, s.eval_stride_steps)
    if (
        len(train[2]) < s.min_train_windows
        or not validation[2]
        or len(test[2]) < s.min_test_windows
    ):
        raise NotEnoughData(
            f"not enough data for {target}: {readings} usable readings over {days:.1f} days of "
            f"data gave {len(train[2])} training, {len(validation[2])} validation and "
            f"{len(test[2])} test windows (at least {s.min_train_windows}, 1 and "
            f"{s.min_test_windows} needed; §7.4 asks for several weeks)"
        )
    return Prepared(
        device_id, target, times, values, split, scaler, train, validation, test, readings, days
    )


@dataclass(frozen=True)
class Score:
    model: str
    horizon_h: int
    mae: float
    rmse: float
    n: int


@dataclass(frozen=True)
class Evaluation:
    device_id: str
    target: str
    scores: list[Score]
    readings: int
    days: float
    preliminary: bool
    n_train: int
    n_validation: int
    n_test: int
    data_start: int
    data_end: int
    epochs: int
    test_origins: list[int] = field(repr=False)

    def score(self, model: str, horizon_h: int) -> Score:
        return next(x for x in self.scores if x.model == model and x.horizon_h == horizon_h)

    def beats_persistence(self) -> dict[int, bool]:
        """Lower test RMSE than "the last value", per horizon (§7.4)."""
        return {
            h: self.score("lstm", h).rmse < self.score("persistence", h).rmse
            for h in sorted({x.horizon_h for x in self.scores})
        }


def evaluate(p: Prepared, s: ForecastSettings) -> tuple[Evaluation, LSTMForecaster, np.ndarray]:
    """Train the LSTM and score all four models on the test windows. Also returns the LSTM's
    validation RMSE per step (for the forecast band)."""
    (Xt, Yt, _), (Xv, Yv, _), (Xs, Ys, origins) = p.train, p.validation, p.test
    model, history = train_lstm(Xt, Yt, Xv, Yv, s.lstm, output_steps=s.output_steps)
    val_rmse = rmse(p.scaler.inverse(Yv), p.scaler.inverse(predict(model, Xv)))

    out = s.output_steps
    truth = p.scaler.inverse(Ys)
    history_values = np.array([p.values[o - s.input_steps + 1 : o + 1] for o in origins])
    hw = baselines.HoltWinters(s.holt_winters.season_steps, s.holt_winters.history_steps)
    hw.fit(p.values[p.split.train])
    predictions = {
        "persistence": baselines.persistence(history_values, out),
        "moving_average": baselines.moving_average(history_values, s.moving_average_steps, out),
        "holt_winters": np.array([hw.forecast(p.values[: o + 1], out) for o in origins]),
        "lstm": p.scaler.inverse(predict(model, Xs)),
    }
    scores = []
    for name in MODELS:
        e_abs, e_sq = mae(truth, predictions[name]), rmse(truth, predictions[name])
        for h, k in s.horizon_steps.items():
            scores.append(Score(name, h, float(e_abs[k - 1]), float(e_sq[k - 1]), len(origins)))
    ev = Evaluation(
        device_id=p.device_id,
        target=p.target,
        scores=scores,
        readings=p.readings,
        days=p.days,
        preliminary=p.days < s.min_days,
        n_train=len(Xt),
        n_validation=len(Xv),
        n_test=len(Xs),
        data_start=int(p.times[0]),
        data_end=int(p.times[-1]),
        epochs=len(history["validation_loss"]),
        test_origins=list(origins),
    )
    return ev, model, val_rmse


# ---------------------------------------------------------------------------
# Versioned model files (§7.4 "version the model file")
# ---------------------------------------------------------------------------


def _version(target: str, device_id: str, now_ts: int) -> str:
    stamp = datetime.fromtimestamp(now_ts, UTC).strftime("%Y%m%dT%H%M")
    return f"lstm-{target}-{device_id}-{stamp}"


def save_model(model: LSTMForecaster, meta: dict, model_dir: Path) -> Path:
    model_dir.mkdir(parents=True, exist_ok=True)
    path = model_dir / f"{meta['model_version']}.pt"
    torch.save(model.state_dict(), path)
    (model_dir / f"{meta['model_version']}.json").write_text(
        json.dumps(meta, indent=1), encoding="utf-8"
    )
    return path


def load_latest(model_dir: Path, device_id: str, target: str) -> tuple[LSTMForecaster, dict] | None:
    """The newest model for this device and target, or None."""
    meta = latest_meta(model_dir, device_id, target)
    if meta is None:
        return None
    c = meta["settings"]
    model = LSTMForecaster(3, c["units"], c["layers"], c["dropout"], c["output_steps"])
    path = Path(model_dir) / f"{meta['model_version']}.pt"
    model.load_state_dict(torch.load(path, weights_only=True))
    model.eval()
    return model, meta


def run_training(
    conn: sqlite3.Connection,
    device_id: str,
    s: ForecastSettings,
    thresholds: Thresholds,
    model_dir: Path,
    *,
    now_ts: int,
    source: str,
    targets: tuple[str, ...] | None = None,
) -> dict[str, Evaluation | str]:
    """Train, score and save one model per target. A target without enough data gets the reason
    (a string) instead, and no model."""
    results: dict[str, Evaluation | str] = {}
    for target in targets or tuple(s.targets):
        try:
            p = load_prepared(conn, device_id, target, s, thresholds)
        except NotEnoughData as exc:
            results[target] = str(exc)
            continue
        ev, model, val_rmse = evaluate(p, s)
        meta = {
            "model_version": _version(target, device_id, now_ts),
            "device_id": device_id,
            "target": target,
            "field": s.targets[target],
            "source": source,  # project rules §8: real, synthetic or public, never mixed up
            "trained_at": now_ts,
            "data_start": ev.data_start,
            "data_end": ev.data_end,
            "days": round(ev.days, 2),
            "preliminary": ev.preliminary,
            "settings": {
                "step_s": s.step_s,
                "input_steps": s.input_steps,
                "output_steps": s.output_steps,
                "layers": s.lstm.layers,
                "units": s.lstm.units,
                "dropout": s.lstm.dropout,
                "epochs": ev.epochs,
            },
            "scaler": {"mean": p.scaler.mean, "sd": p.scaler.sd},
            "validation_rmse_per_step": [float(v) for v in val_rmse],
            "test_scores": {
                m: {
                    str(h): {"mae": ev.score(m, h).mae, "rmse": ev.score(m, h).rmse}
                    for h in s.horizons_h
                }
                for m in MODELS
            },
            "n_test": ev.n_test,
            "beats_persistence": {str(h): b for h, b in ev.beats_persistence().items()},
        }
        save_model(model, meta, model_dir)
        results[target] = ev
    return results


def retrain_if_due(
    conn: sqlite3.Connection,
    device_id: str,
    now_ts: int,
    *,
    s: ForecastSettings | None = None,
    thresholds: Thresholds | None = None,
    model_dir: Path = MODEL_DIR,
    source: str = "real",
    targets: tuple[str, ...] | None = None,
) -> dict[str, str]:
    """§7.4 "retrain weekly by scheduled job": train the targets whose newest model is missing or
    older than `retrain_every_days`. Returns what happened per target (for the worker's log)."""
    thresholds = thresholds or load_thresholds()
    s = s or load_forecast_settings(thresholds)
    due, summary = [], {}
    for target in targets or tuple(s.targets):
        meta = latest_meta(model_dir, device_id, target)
        if meta is None or now_ts - meta["trained_at"] >= s.retrain_every_days * 86_400:
            due.append(target)
        else:
            summary[target] = f"up to date ({meta['model_version']})"
    if due:
        results = run_training(
            conn,
            device_id,
            s,
            thresholds,
            model_dir,
            now_ts=now_ts,
            source=source,
            targets=tuple(due),
        )
        for target, r in results.items():
            summary[target] = r if isinstance(r, str) else f"trained ({r.n_test} test windows)"
    return summary


def evaluation_markdown(
    results: dict[str, Evaluation | str],
    device_id: str,
    source: str,
    labels: dict[str, str] | None = None,
) -> str:
    """The results table for docs/evaluation.md (§7.4: "Report MAE and RMSE for every model and
    horizon; an LSTM that does not beat persistence should be reported as such")."""
    label = {
        "real": "real data",
        "public": "public data, prototyping only; not this project's water",
    }.get(source, "SYNTHETIC test data, not a result")
    names = {**LABEL, **(labels or {})}
    lines = [f"### F14 forecasting: {device_id} ({label})", ""]
    for target, r in results.items():
        if isinstance(r, str):
            lines += [f"**{names[target]}:** {r}.", ""]
            continue
        dp = SHOWN_DP[target]
        lines.append(
            f"**{names[target]}:** {r.readings} readings over {r.days:.1f} days "
            f"({ist_text(r.data_start)} to {ist_text(r.data_end)}); {r.n_train} training, "
            f"{r.n_validation} validation and {r.n_test} test windows; LSTM trained for "
            f"{r.epochs} epochs."
        )
        if r.preliminary:
            lines.append(
                f"PRELIMINARY: only {r.days:.1f} days of data; §7.4 asks for at least several "
                "weeks."
            )
        lines += ["", "| model | horizon | MAE | RMSE | forecasts |", "|---|---|---|---|---|"]
        for x in r.scores:
            lines.append(
                f"| {x.model} | {x.horizon_h} h | {x.mae:.{dp}f} | {x.rmse:.{dp}f} | {x.n} |"
            )
        verdicts = ", ".join(
            f"{h} h {'yes' if b else 'no'}" for h, b in r.beats_persistence().items()
        )
        lines += ["", f"LSTM beats persistence (lower test RMSE): {verdicts}.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train and evaluate the forecasters (F14).")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    parser.add_argument(
        "--model-dir",
        help="default: backend/ml/models (data/synthetic/models for " "the synthetic demo)",
    )
    parser.add_argument("--write", action="store_true", help="append to docs/evaluation.md")
    args = parser.parse_args(argv)
    if args.db is None:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
    db_path = Path(args.db) if args.db else store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    source = "synthetic" if "synthetic" in Path(db_path).parts else "real"
    model_dir = Path(args.model_dir or (MODEL_DIR if source == "real" else DEMO_MODEL_DIR))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    thresholds = load_thresholds()
    s = load_forecast_settings(thresholds)
    conn = store.connect(db_path)
    try:
        now_ts = int(datetime.now(UTC).timestamp())
        results = run_training(
            conn, args.device, s, thresholds, model_dir, now_ts=now_ts, source=source
        )
    finally:
        conn.close()
    text = evaluation_markdown(results, args.device, source)
    print(text)
    if args.write:
        if source != "real":  # project rules §8: synthetic data is never used for claimed accuracy
            print("\nNot written: docs/evaluation.md takes results on real data only.")
            return 1
        with open(EVALUATION, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"\n## F14 forecasting ({datetime.now(UTC).date()})\n\n{text}\n")
        print(f"\nAppended to {EVALUATION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
