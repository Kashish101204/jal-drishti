"""Source attribution by signature table (F12, blueprint §7.3; P-23). Written before the code.

A likely cause category with a confidence level, never a certain diagnosis. Changes are relative
to the device's own baseline (median of the 24 h before the event).
"""

import numpy as np
import pandas as pd
import pytest

from backend.ml.attribution.rules import (
    ACIDIC,
    ALKALINE,
    RUNOFF,
    SALT,
    SENSOR_FAULT,
    THERMAL,
    Change,
    attribute,
    baseline_change,
    load_attribution_settings,
)
from backend.structured_result import CauseConfidence as Conf
from backend.structured_result import QualityFlag

S = load_attribution_settings()


def cause(ph=0.0, tds_pct=0.0, turb=0.0, temp_c=0.0, fault=False):
    return attribute(Change(ph, tds_pct, turb, temp_c), sensor_fault=fault, settings=S)


def test_settings_come_from_the_config_file():
    assert S.baseline_hours == 24 and S.ph_change > S.ph_stable


@pytest.mark.parametrize(
    "change, category, confidence",
    [
        # §7.3 row 1: TDS rises sharply, turbidity flat, pH roughly stable
        (dict(tds_pct=40, turb=0.2, ph=0.05), SALT, Conf.MEDIUM),
        # row 2: turbidity rises, TDS roughly normal (rainfall not checked -> Low, P-23)
        (dict(turb=3.0, tds_pct=3, ph=0.05), RUNOFF, Conf.LOW),
        # row 3: pH falls with turbidity rise
        (dict(ph=-0.8, turb=3.0, tds_pct=2), ACIDIC, Conf.LOW_TO_MEDIUM),
        # row 4: pH rises with TDS rise
        (dict(ph=0.7, tds_pct=30), ALKALINE, Conf.LOW),
        # row 5: temperature rises abruptly with other changes
        (dict(temp_c=3.0, ph=-0.6), THERMAL, Conf.LOW),
    ],
)
def test_each_signature_of_the_table(change, category, confidence):
    result = cause(**change)
    assert (result.category, result.confidence) == (category, confidence)
    assert "not a certain diagnosis" in result.explanation


def test_runoff_says_rainfall_was_not_checked():
    assert "rainfall not checked" in cause(turb=3.0).explanation


def test_the_more_specific_acidic_signature_wins_over_runoff():
    assert cause(ph=-0.8, turb=3.0).category == ACIDIC


def test_salt_needs_flat_turbidity_and_stable_ph():
    assert cause(tds_pct=40, turb=3.0).category != SALT
    assert cause(tds_pct=40, ph=-0.4).category != SALT


def test_temperature_alone_is_not_thermal_discharge():
    result = cause(temp_c=3.0)
    assert result.category is None and result.confidence == Conf.LOW
    assert "no signature" in result.explanation


def test_sensor_fault_is_high_confidence_by_qc():
    result = cause(tds_pct=80, fault=True)
    assert (result.category, result.confidence) == (SENSOR_FAULT, Conf.HIGH)


def test_missing_values_match_no_rule_that_needs_them():
    assert (
        attribute(Change(None, None, 3.0, None), sensor_fault=False, settings=S).category == RUNOFF
    )
    assert attribute(Change(0.0, None, 0.0, 0.0), sensor_fault=False, settings=S).category is None


# --- change against the device's own baseline ---------------------------------------------------


def frame(n_base=120, n_event=20, tds_base=200.0, tds_event=300.0) -> pd.DataFrame:
    ts = np.arange(n_base + n_event) * 60
    df = pd.DataFrame(
        {
            "ts": ts,
            "ph": 7.0,
            "tds_ppm": [tds_base] * n_base + [tds_event] * n_event,
            "turb_rel": 1.0,
            "temp_c": 25.0,
            "quality_flag": 0,
        }
    )
    return df


def test_baseline_change_uses_medians_before_and_during_the_event():
    df = frame()
    start = int(df["ts"].iloc[120])
    change = baseline_change(df, start, int(df["ts"].iloc[-1]), baseline_s=3600 * 24)
    assert change.tds_pct == pytest.approx(50.0)
    assert change.ph == pytest.approx(0.0) and change.turb == pytest.approx(0.0)


def test_flagged_readings_are_left_out_of_the_comparison():
    df = frame()
    df.loc[125, "tds_ppm"] = 5000.0
    df.loc[125, "quality_flag"] = int(QualityFlag.TDS_SPIKE)
    df.loc[10, "ph"] = 2.0
    df.loc[10, "quality_flag"] = int(QualityFlag.PH_RATE)
    change = baseline_change(df, int(df["ts"].iloc[120]), int(df["ts"].iloc[-1]), 86_400)
    assert change.tds_pct == pytest.approx(50.0) and change.ph == pytest.approx(0.0)


def test_no_baseline_means_no_change_value():
    df = frame()
    change = baseline_change(df, int(df["ts"].iloc[0]), int(df["ts"].iloc[-1]), 86_400)
    assert change.tds_pct is None and change.ph is None
