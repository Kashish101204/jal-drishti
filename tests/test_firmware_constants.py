"""Firmware <-> backend consistency checks (F01). Runs on any laptop: it only reads the C++ headers.

The firmware and the backend must agree on every shared constant, otherwise the same raw millivolts
would mean different things in the two places (decisions.md D-041 and the F01 decisions).
"""

import re
from pathlib import Path

import pytest

from backend.calibration import ph, tds
from backend.chemistry.settings import chemistry_settings
from backend.qc.thresholds import load_thresholds
from backend.structured_result import QualityFlag

ROOT = Path(__file__).resolve().parent.parent
CORE_H = (ROOT / "firmware" / "lib" / "jd_core" / "jd_core.h").read_text(encoding="utf-8")
SETTINGS_H = (ROOT / "firmware" / "include" / "jd_settings.h").read_text(encoding="utf-8")


def constant(text: str, name: str) -> float:
    match = re.search(rf"constexpr\s+[\w:]+\s+{name}\s*=\s*(-?[0-9.]+)[fFuU]?\s*;", text)
    assert match, f"{name} not found"
    return float(match.group(1))


def test_ec_tds_factor_matches_backend():
    """P-11 / D-041: ONE factor, defined in config/chemistry.yaml, also used by the firmware."""
    assert constant(CORE_H, "EC_TDS_FACTOR") == chemistry_settings().ec_tds_factor


def test_tds_polynomial_matches_backend():
    for name, value in [
        ("TDS_POLY_A3", tds.POLY_A3),
        ("TDS_POLY_A2", tds.POLY_A2),
        ("TDS_POLY_A1", tds.POLY_A1),
    ]:
        assert constant(CORE_H, name) == value
    assert constant(CORE_H, "TDS_TEMP_COEFF_PER_C") == tds.TEMP_COEFF_PER_C
    assert constant(CORE_H, "TDS_REF_TEMP_C") == tds.REFERENCE_TEMP_C


def test_initial_ph_equation_matches_backend():
    assert constant(CORE_H, "PH_INITIAL_SLOPE_PER_V") == ph.INITIAL_PH_SLOPE_PER_V
    assert constant(CORE_H, "PH_INITIAL_OFFSET") == ph.INITIAL_PH_OFFSET


def test_physical_ranges_match_qc_thresholds():
    th = load_thresholds()
    assert (constant(CORE_H, "PH_MIN"), constant(CORE_H, "PH_MAX")) == (
        th.physical_range["ph"].min,
        th.physical_range["ph"].max,
    )
    assert constant(CORE_H, "TDS_MAX_PPM") == th.physical_range["tds_ppm"].max
    assert constant(CORE_H, "TURB_MAX_PCT") == th.physical_range["turb_rel"].max


@pytest.mark.parametrize(
    "name, flag",
    [
        ("FLAG_PH_OUT_OF_RANGE", QualityFlag.PH_OUT_OF_RANGE),
        ("FLAG_TDS_OUT_OF_RANGE", QualityFlag.TDS_OUT_OF_RANGE),
        ("FLAG_TURBIDITY_OUT_OF_RANGE", QualityFlag.TURBIDITY_OUT_OF_RANGE),
        ("FLAG_TEMP_SENSOR_ERROR", QualityFlag.TEMP_SENSOR_ERROR),
        ("FLAG_ADC_SATURATED", QualityFlag.ADC_SATURATED),
        ("FLAG_SD_ERROR_RECOVERED", QualityFlag.SD_ERROR_RECOVERED),
    ],
)
def test_quality_flag_bits_match_blueprint_3_2(name, flag):
    assert constant(CORE_H, name) == int(flag)


def test_sampling_interval_matches_qc_gap_setting():
    """D-038 follow-up: the QC gap check expects the firmware's real interval."""
    assert constant(SETTINGS_H, "SAMPLE_INTERVAL_S") == load_thresholds().gaps.expected_interval_s


@pytest.mark.parametrize(
    "name, gpio",
    [("PIN_PH", 33), ("PIN_TDS", 35), ("PIN_TURBIDITY", 32), ("PIN_DS18B20", 13), ("PIN_SD_CS", 5)],
)
def test_frozen_pin_map(name, gpio):
    """project rules §1: hardware is frozen. This test fails if anyone changes a pin."""
    assert constant(SETTINGS_H, name) == gpio
