"""From detections to dated, attributed events (F11 + F12, blueprint §7.1 output, §7.3).
Written before the code. SYNTHETIC series with bounded deterministic noise (project rules §8).
"""

import json

import numpy as np
import pandas as pd

from backend import store
from backend.ml.anomaly.events import detect, run_detection
from backend.ml.anomaly.settings import load_anomaly_settings
from backend.ml.attribution.rules import (
    ACIDIC,
    DRIFT,
    RUNOFF,
    SALT,
    SENSOR_FAULT,
    load_attribution_settings,
)
from backend.results import build_structured_result
from backend.structured_result import CauseConfidence, EventType, QualityFlag

SETTINGS = load_anomaly_settings()
ATTRIBUTION = load_attribution_settings()
T0 = 1_793_000_000
HOUR = 3600


def wavy(n: int, amplitude: float, phase: float) -> np.ndarray:
    return amplitude * np.sin(np.arange(n) * 1.3 + phase)


def series(hours: float = 48) -> pd.DataFrame:
    """Minute readings: normal water with small bounded noise, no flags."""
    n = int(hours * 60)
    return pd.DataFrame(
        {
            "ts": T0 + 60 * np.arange(n),
            "ph": 7.2 + wavy(n, 0.01, 0),
            "tds_ppm": 300 + wavy(n, 1.0, 1),
            "turb_rel": 1.0 + wavy(n, 0.1, 2),
            "temp_c": 25 + wavy(n, 0.05, 3),
            "quality_flag": 0,
        }
    )


def end_of(df: pd.DataFrame) -> int:
    return int(df["ts"].iloc[-1])


def last_hours(df: pd.DataFrame, hours: float) -> pd.Series:
    return df["ts"] > end_of(df) - hours * HOUR


def run(df):
    return detect(df, end_of(df), SETTINGS, ATTRIBUTION)


def test_settings_come_from_the_config_file():
    assert SETTINGS.ewma.lam == 0.2 and SETTINGS.ewma.L == 3.0  # §7.1
    assert SETTINGS.window_hours == 24


def test_normal_water_has_no_events():
    assert run(series()) == []


def test_salt_step_is_one_change_point_attributed_to_salt():
    df = series()
    step_at = end_of(df) - 3 * HOUR
    df.loc[df["ts"] >= step_at, "tds_ppm"] += 120  # +40 %
    (e,) = run(df)
    assert e.type == EventType.CHANGE_POINT and e.parameters == ("tds_ppm",)
    # Dated within 15 min: PELT works on 5-minute means, so its location is good to ~2 buckets.
    assert abs(e.ts_start - step_at) <= 15 * 60 and e.ts_end == end_of(df)
    assert (e.cause_category, e.cause_confidence) == (SALT, CauseConfidence.MEDIUM)
    assert e.severity == "high" and e.magnitude > SETTINGS.severity_z.high
    assert "not a certain diagnosis" in e.explanation


def test_acid_with_turbidity_is_attributed_to_acidic_discharge():
    df = series()
    mask = last_hours(df, 2)
    df.loc[mask, "ph"] -= 0.8
    df.loc[mask, "turb_rel"] += 3.0
    (e,) = run(df)
    assert set(e.parameters) >= {"ph", "turb_rel"}
    assert (e.cause_category, e.cause_confidence) == (ACIDIC, CauseConfidence.LOW_TO_MEDIUM)


def test_turbidity_alone_is_runoff_with_low_confidence():
    df = series()
    df.loc[last_hours(df, 2), "turb_rel"] += 3.0
    (e,) = run(df)
    assert (e.cause_category, e.cause_confidence) == (RUNOFF, CauseConfidence.LOW)  # P-23


def test_flatline_in_one_channel_is_a_sensor_fault_not_pollution():
    df = series()
    mask = last_hours(df, 1)
    df.loc[mask, "tds_ppm"] = 300.0
    df.loc[mask, "quality_flag"] = int(QualityFlag.TDS_FLATLINE)
    (e,) = run(df)
    assert e.type == EventType.FAULT and e.parameters == ("tds_ppm",)
    assert (e.cause_category, e.cause_confidence) == (SENSOR_FAULT, CauseConfidence.HIGH)


def test_an_isolated_jump_in_one_channel_is_a_sensor_fault():
    df = series()
    i = len(df) - 120
    df.loc[i, "tds_ppm"] += 200
    df.loc[i, "quality_flag"] = int(QualityFlag.TDS_SPIKE)
    (e,) = run(df)
    assert e.type == EventType.FAULT and e.cause_category == SENSOR_FAULT


def test_the_jump_at_the_start_of_a_real_step_is_not_a_fault():
    df = series()
    step_at = end_of(df) - 3 * HOUR
    df.loc[df["ts"] >= step_at, "tds_ppm"] += 120
    df.loc[df["ts"] == step_at, "quality_flag"] = int(QualityFlag.TDS_RATE)  # QC saw the jump
    (e,) = run(df)
    assert e.type == EventType.CHANGE_POINT and e.cause_category == SALT


def test_gradual_drift_is_reported_as_drift():
    df = series(hours=96)
    days = (df["ts"] - df["ts"].iloc[0]) / 86_400
    df["ph"] = df["ph"] + 0.3 * days  # 0.3 pH per day, steadily
    events = run(df)
    assert [e.type for e in events] == [EventType.DRIFT]
    assert events[0].parameters == ("ph",) and events[0].cause_category == DRIFT


def test_without_a_baseline_only_quality_flag_events_are_reported():
    df = series(hours=20)  # shorter than window + baseline
    df.loc[last_hours(df, 2), "tds_ppm"] += 120
    assert run(df) == []


# --- stored in the events table and attached to the structured result ---------------------------


def store_series(conn, df: pd.DataFrame, device: str = "jd-node-01") -> None:
    conn.executemany(
        "INSERT INTO readings_clean (device_id, ts, ph, tds_ppm, temp_c, turb_rel, quality_flag) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (device, int(r.ts), r.ph, r.tds_ppm, r.temp_c, r.turb_rel, int(r.quality_flag))
            for r in df.itertuples()
        ],
    )
    conn.commit()


def test_run_detection_stores_events_once(tmp_path):
    conn = store.connect(tmp_path / "events.sqlite")
    df = series()
    df.loc[df["ts"] >= end_of(df) - 3 * HOUR, "tds_ppm"] += 120
    store_series(conn, df)
    for _ in range(2):  # re-running replaces the window's events instead of adding copies
        run_detection(conn, "jd-node-01", end_of(df))
    rows = conn.execute("SELECT type, parameters, cause_category FROM events").fetchall()
    assert len(rows) == 1
    assert rows[0]["type"] == "change-point" and json.loads(rows[0]["parameters"]) == ["tds_ppm"]

    result = build_structured_result(conn, "jd-node-01", source="synthetic", area_id="area-01")
    assert [e.cause_category for e in result.events] == [SALT]
    conn.close()
