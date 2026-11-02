"""Evaluating the forecaster on public Indian river data (F14, §7.4, §7.6). Written before the code.

No network, and the real dataset is git-ignored: the zip below is built on the spot from SYNTHETIC
numbers. This tests the handling, not forecast quality. Nothing is written to docs/evaluation.md.
"""

import zipfile

import numpy as np
import pandas as pd
import pytest

from backend.ml.forecast.settings import load_forecast_settings
from backend.ml.forecast.train import evaluate, evaluation_markdown, prepare_series
from backend.qc.thresholds import load_thresholds
from scripts.evaluate_forecast_public import (
    hourly_settings,
    load_station,
    read_stations,
    select_stations,
    series_for,
)

TH = load_thresholds()
S = load_forecast_settings(TH)


def station_csv(n=200, ph=None, ec=None, start="2025-09-16 21:00:00"):
    times = pd.date_range(start, periods=n, freq="h")
    rng = np.random.default_rng(n)
    return pd.DataFrame(
        {
            "cpcb_time": times.strftime("%Y-%m-%d %H:%M:%S"),
            "ph": rng.normal(7.8, 0.2, n) if ph is None else ph,
            "ec": rng.normal(400, 30, n) if ec is None else ec,
        }
    )


def make_zip(path, stations):
    with zipfile.ZipFile(path, "w") as z:
        for name, frame in stations.items():
            z.writestr(name, frame.to_csv(index=False))
        z.writestr(
            "stations.csv",
            "station_id,station_name\n"
            + "\n".join(f"{n.split('/')[1][:-4]},Bridge {n}" for n in stations if "/" in n),
        )
    return path


def test_reading_a_station_converts_indian_time_to_utc(tmp_path):
    z = make_zip(tmp_path / "s.zip", {"BR/1.csv": station_csv(5)})
    frame = load_station(z, "BR/1.csv")
    # 2025-09-16 21:00 IST is 15:30 UTC.
    assert frame.index[0] == int(pd.Timestamp("2025-09-16 15:30:00", tz="UTC").timestamp())
    assert list(frame.columns) == ["ph", "ec"]


def test_stations_are_listed_without_the_index_file(tmp_path):
    z = make_zip(tmp_path / "s.zip", {"BR/1.csv": station_csv(5), "UP/2.csv": station_csv(5)})
    assert read_stations(z) == ["BR/1.csv", "UP/2.csv"]


def test_tds_is_estimated_with_the_project_factor():
    frame = pd.DataFrame({"ph": [7.0, 7.1], "ec": [400.0, 410.0]}, index=[0, 3600])
    tds = series_for(frame, "tds", TH)
    assert tds.tolist() == pytest.approx([200.0, 205.0])  # k = 0.5, config/chemistry.yaml


def test_out_of_range_and_stuck_values_are_removed():
    ph = [7.0, 7.1, 15.0, 7.2] + [7.3] * 7 + [7.4, 7.5]
    frame = pd.DataFrame({"ph": ph, "ec": [400.0] * 13}, index=range(0, 13 * 3600, 3600))
    out = series_for(frame, "ph", TH)
    assert np.isnan(out.iloc[2])  # 15 is outside the 0-14 physical range (§5.2)
    assert out.iloc[4:11].isna().all()  # the same value for 6 hours or more: a stuck sensor
    assert out.iloc[11] == 7.4 and out.iloc[0] == 7.0


def row(state, station, rows, ph_rep=0.0, ec_rep=0.0):
    return {
        "path": f"{state}/{station}.csv",
        "state": state,
        "rows": rows,
        "ph_repeat": ph_rep,
        "ec_repeat": ec_rep,
    }


def test_stations_are_chosen_by_a_fixed_rule():
    table = [
        row("BR", 1, 3900),
        row("BR", 2, 3800),
        row("BR", 3, 3700),  # third from Bihar: left out
        row("UP", 4, 3600, ph_rep=0.5),  # stuck pH: left out
        row("UP", 5, 2500),  # too short: left out
        row("UP", 6, 3500),
        row("WB", 7, 3400),
        row("JH", 8, 3300),
        row("UK", 9, 3200),  # sixth: left out
    ]
    assert select_stations(table) == ["BR/1.csv", "BR/2.csv", "UP/6.csv", "WB/7.csv", "JH/8.csv"]


def test_hourly_settings_follow_the_blueprint_example():
    h = hourly_settings(S)
    assert h.step_s == 3600 and h.input_steps == 48  # §7.4 "48 steps in"
    assert h.output_steps == 6  # §7.4 "6 steps out"
    assert h.horizon_steps == {1: 1, 3: 3, 6: 6}
    assert h.eval_stride_steps == 1 and h.holt_winters.season_steps == 24


@pytest.fixture(scope="module")
def evaluation():
    """SYNTHETIC hourly daily cycle, through the real evaluation code with a small LSTM."""
    n = 24 * 40
    t = np.arange(n) * 3600
    rng = np.random.default_rng(1)
    raw = pd.Series(7.8 + 0.2 * np.sin(2 * np.pi * t / 86_400) + rng.normal(0, 0.02, n), index=t)
    h = hourly_settings(S)
    fast = h.model_copy(
        update={"lstm": h.lstm.model_copy(update={"units": 8, "max_epochs": 3, "patience": 2})}
    )
    p = prepare_series(raw, "station", "ph", fast, TH.health_day_utc_offset_s)
    return evaluate(p, fast)[0]


def test_the_real_evaluation_code_runs_on_hourly_data(evaluation):
    assert {(s.model, s.horizon_h) for s in evaluation.scores} >= {("lstm", 6), ("persistence", 1)}
    assert all(np.isfinite(s.rmse) for s in evaluation.scores)


def test_public_results_are_labelled_as_not_this_projects_water(evaluation):
    text = evaluation_markdown(
        {"tds": evaluation},
        "Bridge on River Ganga",
        source="public",
        labels={"tds": "TDS estimated from conductivity (mg/L)"},
    )
    assert "public data" in text and "not this project's water" in text
    assert "TDS estimated from conductivity" in text
    assert "beats persistence" in text
