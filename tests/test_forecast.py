"""LSTM forecasting pipeline (F14, blueprint §7.4). Written before the code.

All data here is SYNTHETIC (a daily cycle plus noise), used only to test the pipeline (project rules
§8): no accuracy is claimed from it, and nothing is written to docs/evaluation.md.
"""

import json
import math

import numpy as np
import pandas as pd
import pytest

from backend import store
from backend.ml.forecast import baselines, prep
from backend.ml.forecast.lstm import LSTMForecaster, predict, train_lstm
from backend.ml.forecast.predict import make_forecasts
from backend.ml.forecast.settings import load_forecast_settings
from backend.ml.forecast.train import (
    NotEnoughData,
    evaluate,
    evaluation_markdown,
    load_latest,
    load_prepared,
    mae,
    rmse,
    run_training,
)
from backend.qc.thresholds import load_thresholds
from backend.structured_result import QualityFlag

TH = load_thresholds()
S = load_forecast_settings(TH)
# Small and quick for tests (the real settings follow §7.4: 32-64 units, up to 100 epochs).
FAST = S.model_copy(
    update={"lstm": S.lstm.model_copy(update={"units": 8, "max_epochs": 4, "patience": 2})}
)
DEVICE = "jd-node-01"
STEP = S.step_s
START = 1_793_000_400  # a multiple of 600 s (2026-10-26, UTC)


def daily_cycle(n_steps: int, seed: int = 0) -> np.ndarray:
    """SYNTHETIC TDS: 300 mg/L with a +-40 daily cycle and noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(n_steps) * STEP
    return 300 + 40 * np.sin(2 * np.pi * t / 86_400) + rng.normal(0, 2, n_steps)


def fill_db(conn, values, start=START, flags=None) -> int:
    """One reading per 10-minute step; returns the last time."""
    rows = []
    for i, v in enumerate(values):
        flag = 0 if flags is None else flags[i]
        rows.append((DEVICE, start + i * STEP, 7.5, float(v), 25.0, 0.5, flag))
    conn.executemany(
        "INSERT INTO readings_clean (device_id, ts, ph, tds_ppm, temp_c, turb_rel, quality_flag) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return start + (len(values) - 1) * STEP


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


# --- settings ------------------------------------------------------------------------------------


def test_settings_follow_the_blueprint():
    assert S.step_s == 600 and S.input_steps == 48 and S.horizons_h == (1, 3, 6)
    assert S.output_steps == 36 and S.horizon_steps == {1: 6, 3: 18, 6: 36}
    assert set(S.targets) == {"ph", "tds", "turbidity"}
    assert 1 <= S.lstm.layers <= 2 and 32 <= S.lstm.units <= 64 and S.lstm.dropout == 0.2


# --- data preparation (§7.4) ---------------------------------------------------------------------


def test_resample_takes_the_mean_of_each_step_labelled_by_its_end():
    ts = pd.Series([1.0, 3.0, 10.0], index=[START + 60, START + 120, START + 2 * STEP + 5])
    out = prep.resample(ts, STEP)
    assert list(out.index) == [START + STEP, START + 2 * STEP, START + 3 * STEP]
    assert out.iloc[0] == 2.0 and math.isnan(out.iloc[1]) and out.iloc[2] == 10.0


def test_only_short_gaps_are_filled():
    s = pd.Series([1.0, np.nan, np.nan, np.nan, 5.0, np.nan, np.nan, np.nan, np.nan, 10.0, np.nan])
    out = prep.fill_short_gaps(s, max_gap_steps=3)
    assert list(out.iloc[:5]) == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert out.iloc[5:9].isna().all()  # a 4-step gap stays empty
    assert math.isnan(out.iloc[10])  # nothing after the last value is invented


def test_fault_flagged_values_are_not_used(conn):
    flags = [0, int(QualityFlag.TDS_FLATLINE), 0, 0]
    fill_db(conn, [100, 999, 300, 400], flags=flags)
    values = prep.load_values(conn, DEVICE, "tds_ppm", "tds", START, START + 4 * STEP)
    assert 999 not in values.to_numpy()
    assert values.isna().sum() == 1


def test_hour_of_day_features_use_indian_time():
    midnight_ist = 1_793_385_000  # 2026-10-31 00:00 IST
    feats = prep.hour_features(np.array([midnight_ist, midnight_ist + 6 * 3600]), 19_800)
    assert feats[0] == pytest.approx([0.0, 1.0], abs=1e-9)
    assert feats[1] == pytest.approx([1.0, 0.0], abs=1e-9)


def test_split_is_chronological():
    split = prep.chronological_split(100, 0.7, 0.15)
    assert (split.train, split.validation, split.test) == (
        slice(0, 70),
        slice(70, 85),
        slice(85, 100),
    )


def test_scaler_is_fitted_on_the_training_part_only():
    values = np.array([1.0, 2.0, 3.0, np.nan, 100.0])
    scaler = prep.Scaler.fit(values[:4])
    assert scaler.mean == 2.0 and scaler.sd == pytest.approx(np.std([1.0, 2.0, 3.0]))
    assert scaler.inverse(scaler.transform(values))[4] == pytest.approx(100.0)


def test_windows_skip_gaps_and_stay_inside_their_part():
    values = np.arange(120, dtype=float)
    values[100] = np.nan
    feats = np.zeros((120, 2))
    X, Y, origins = prep.make_windows(values, feats, 48, 36, first_target=48, end=120, stride=1)
    assert X.shape[1:] == (48, 3) and Y.shape[1] == 36
    assert all(o + 1 >= 48 and o + 36 < 120 for o in origins)
    assert not np.isnan(X).any() and not np.isnan(Y).any()
    assert 64 not in origins  # its outputs (65-100) include the gap at 100
    assert Y[0][0] == values[origins[0] + 1]


# --- the mandatory baselines (§7.4) ---------------------------------------------------------------


def test_persistence_and_moving_average():
    history = np.array([[1.0, 2.0, 3.0, 4.0]])
    assert baselines.persistence(history, 3).tolist() == [[4.0, 4.0, 4.0]]
    assert baselines.moving_average(history, 2, 3).tolist() == [[3.5, 3.5, 3.5]]


def test_holt_winters_follows_a_daily_cycle():
    values = 300 + 40 * np.sin(2 * np.pi * np.arange(144 * 5) * STEP / 86_400)
    hw = baselines.HoltWinters(season_steps=144, history_steps=1008).fit(values[: 144 * 4])
    forecast = hw.forecast(values[: 144 * 4], 36)
    actual = values[144 * 4 : 144 * 4 + 36]
    persistence = np.full(36, values[144 * 4 - 1])
    assert hw.seasonal
    assert np.abs(forecast - actual).mean() < np.abs(persistence - actual).mean()


def test_holt_winters_is_fitted_even_if_the_training_part_ends_in_a_gap():
    """Found on real data: a gap at the end left nothing to fit, so "Holt-Winters" silently became
    persistence and its scores were identical."""
    values = 300 + 40 * np.sin(2 * np.pi * np.arange(144 * 5) * STEP / 86_400)
    train = values[: 144 * 4].copy()
    train[-3:] = np.nan
    hw = baselines.HoltWinters(season_steps=144, history_steps=1008).fit(train)
    assert hw.seasonal
    forecast = hw.forecast(values[: 144 * 4], 36)
    assert not np.allclose(forecast, forecast[0])  # not "the last value, repeated"


def test_holt_winters_without_enough_history_uses_the_last_value():
    hw = baselines.HoltWinters(season_steps=144, history_steps=1008).fit(np.arange(200.0))
    assert hw.forecast(np.array([np.nan, 5.0, 6.0]), 4).tolist() == [6.0] * 4


def test_error_measures():
    y, yhat = np.array([[1.0, 2.0], [3.0, 4.0]]), np.array([[2.0, 2.0], [3.0, 8.0]])
    assert mae(y, yhat) == pytest.approx([0.5, 2.0])
    assert rmse(y, yhat) == pytest.approx([math.sqrt(0.5), math.sqrt(8.0)])


# --- the LSTM (§7.4: 1-2 layers, dropout, dense output, Adam, early stopping) --------------------


@pytest.fixture(scope="module")
def windows():
    values = daily_cycle(144 * 4)
    scaler = prep.Scaler.fit(values[:400])
    feats = prep.hour_features(START + np.arange(len(values)) * STEP, 19_800)
    scaled = scaler.transform(values)
    train = prep.make_windows(scaled, feats, 48, 36, first_target=48, end=400, stride=1)
    val = prep.make_windows(scaled, feats, 48, 36, first_target=400, end=500, stride=1)
    return train, val


def test_lstm_output_shape():
    model = LSTMForecaster(n_features=3, units=8, layers=2, dropout=0.2, output_steps=36)
    assert predict(model, np.zeros((5, 48, 3))).shape == (5, 36)


def test_lstm_training_is_repeatable_and_learns(windows):
    (Xt, Yt, _), (Xv, Yv, _) = windows
    model_a, history_a = train_lstm(Xt, Yt, Xv, Yv, FAST.lstm, output_steps=36)
    model_b, _ = train_lstm(Xt, Yt, Xv, Yv, FAST.lstm, output_steps=36)
    assert np.allclose(predict(model_a, Xv), predict(model_b, Xv))
    assert min(history_a["validation_loss"]) < history_a["validation_loss"][0]


# --- training and evaluation on (SYNTHETIC) stored readings ---------------------------------------


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    """SYNTHETIC: 8 days of TDS; one quick training run for the tests below."""
    connection = store.connect(":memory:")
    last = fill_db(connection, daily_cycle(144 * 8))
    model_dir = tmp_path_factory.mktemp("models")
    results = run_training(
        connection,
        DEVICE,
        FAST,
        TH,
        model_dir,
        now_ts=last + 60,
        source="synthetic",
        targets=("tds",),
    )
    yield connection, model_dir, results, last
    connection.close()


def test_every_model_is_scored_at_every_horizon(trained):
    _, _, results, _ = trained
    ev = results["tds"]
    scores = {(s.model, s.horizon_h) for s in ev.scores}
    assert scores == {
        (m, h) for m in ("persistence", "moving_average", "holt_winters", "lstm") for h in (1, 3, 6)
    }
    assert all(s.n > 0 and math.isfinite(s.mae) and s.rmse >= s.mae for s in ev.scores)
    assert ev.preliminary and ev.days == pytest.approx(8, abs=0.1)  # under min_days (21)
    assert ev.n_train > ev.n_validation > 0 and ev.n_test > 0


def test_the_model_is_saved_with_a_version_and_its_metadata(trained):
    _, model_dir, results, _ = trained
    model, meta = load_latest(model_dir, DEVICE, "tds")
    assert meta["model_version"].startswith("lstm-tds-") and meta["source"] == "synthetic"
    assert len(meta["validation_rmse_per_step"]) == 36
    assert set(meta["beats_persistence"]) == {"1", "3", "6"}
    assert meta["scaler"]["sd"] > 0 and meta["preliminary"] is True
    assert (model_dir / f"{meta['model_version']}.pt").exists()


def test_evaluation_table_labels_synthetic_and_preliminary_results(trained):
    _, _, results, _ = trained
    text = evaluation_markdown(results, DEVICE, source="synthetic")
    assert "SYNTHETIC" in text and "PRELIMINARY" in text
    assert "| lstm | 6 h |" in text and "| persistence | 1 h |" in text
    assert "beats persistence" in text


def test_three_readings_are_not_enough(conn):
    fill_db(conn, [300.0, 301.0, 302.0])
    with pytest.raises(NotEnoughData, match="days of data"):
        load_prepared(conn, DEVICE, "tds", FAST, TH)


def test_not_enough_data_is_reported_not_raised(conn, tmp_path):
    last = fill_db(conn, [300.0, 301.0, 302.0])
    results = run_training(conn, DEVICE, FAST, TH, tmp_path, now_ts=last, source="real")
    assert all(isinstance(r, str) and "not enough data" in r for r in results.values())
    assert list(tmp_path.iterdir()) == []


def test_evaluate_on_prepared_data_uses_only_the_test_part(trained):
    connection, _, _, _ = trained
    p = load_prepared(connection, DEVICE, "tds", FAST, TH)
    ev, _, _ = evaluate(p, FAST)
    assert all(o >= p.split.test.start - 1 for o in ev.test_origins)


# --- forecasts for the forecasts table (§7.4 "store forecasts in the forecasts table") ------------


def test_forecasts_are_stored_with_bands_and_the_model_version(trained):
    connection, model_dir, _, last = trained
    now = last + 60
    made = make_forecasts(connection, DEVICE, now, FAST, TH, model_dir, source="synthetic")
    assert len(made) == 36 and {f.parameter.value for f in made} == {"tds"}
    made_at = made[0].made_at
    assert made_at <= now and made_at % STEP == 0
    assert [f.target_ts - made_at for f in made] == [STEP * k for k in range(1, 37)]
    assert all(f.yhat_lower < f.yhat < f.yhat_upper for f in made)
    assert made[0].model_version.startswith("lstm-tds-")
    stored = connection.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0]
    make_forecasts(
        connection, DEVICE, now, FAST, TH, model_dir, source="synthetic"
    )  # same hour again
    assert connection.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0] == stored == 36


def test_no_forecast_from_old_data_or_without_a_model(trained, tmp_path):
    connection, model_dir, _, last = trained
    old = make_forecasts(
        connection, DEVICE, last + 6 * 3600, FAST, TH, model_dir, source="synthetic"
    )
    assert old == []
    assert (
        make_forecasts(connection, DEVICE, last + 60, FAST, TH, tmp_path, source="synthetic") == []
    )


def test_a_model_trained_on_synthetic_data_never_forecasts_real_data(trained):
    connection, model_dir, _, last = trained
    assert make_forecasts(connection, DEVICE, last + 60, FAST, TH, model_dir, source="real") == []


def test_metadata_is_plain_json(trained):
    _, model_dir, _, _ = trained
    (path,) = model_dir.glob("*.json")
    json.loads(path.read_text(encoding="utf-8"))


# --- weekly retraining (§7.4 "retrain weekly by scheduled job") -----------------------------------


def test_retraining_happens_only_when_due(trained, tmp_path):
    from backend.ml.forecast.train import latest_meta, retrain_if_due

    connection, _, _, last = trained
    kwargs = dict(s=FAST, thresholds=TH, model_dir=tmp_path, source="synthetic", targets=("tds",))
    first = retrain_if_due(connection, DEVICE, last, **kwargs)
    assert first["tds"].startswith("trained")
    version = latest_meta(tmp_path, DEVICE, "tds")["model_version"]
    assert retrain_if_due(connection, DEVICE, last + 86_400, **kwargs)["tds"].startswith(
        "up to date"
    )
    week_later = last + int(FAST.retrain_every_days * 86_400)
    assert retrain_if_due(connection, DEVICE, week_later, **kwargs)["tds"].startswith("trained")
    assert latest_meta(tmp_path, DEVICE, "tds")["model_version"] != version


# --- command line: synthetic results never reach docs/evaluation.md (project rules §8) ------------


def test_command_line_never_writes_synthetic_results(tmp_path, monkeypatch, capsys):
    from backend.ml.forecast import train

    evaluation = tmp_path / "evaluation.md"
    evaluation.write_text("before\n", encoding="utf-8")
    monkeypatch.setattr(train, "EVALUATION", evaluation)
    db = tmp_path / "synthetic" / "x.sqlite"
    db.parent.mkdir()
    connection = store.connect(db)
    fill_db(connection, [300.0, 301.0, 302.0])
    connection.close()
    code = train.main(["--db", str(db), "--model-dir", str(tmp_path / "m"), "--write"])
    assert code == 1 and evaluation.read_text(encoding="utf-8") == "before\n"
    out = capsys.readouterr().out
    assert "SYNTHETIC" in out and "not enough data" in out and "Not written" in out
