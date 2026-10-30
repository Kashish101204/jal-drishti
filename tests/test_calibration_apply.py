"""Applying calibration to one raw reading (F04, blueprint §2 step 2). Synthetic readings only."""

import pytest

from backend.calibration.apply import CalibrationSet, calibrate_reading
from backend.calibration.ph import fit_ph, initial_ph_calibration, ph_from_mv
from backend.calibration.tds import (
    fit_tds,
    initial_tds_calibration,
    tds_from_mv,
    tds_polynomial_ppm,
)
from backend.calibration.turbidity import fit_turbidity
from backend.ingest.records import RawReading

approx = pytest.approx

UNCALIBRATED = CalibrationSet(
    ph=initial_ph_calibration(), tds=initial_tds_calibration(), turbidity=None
)


def raw(temp_c: float = 25.0, quality_flag: int = 0, turb_mv: float = 2900.0) -> RawReading:
    return RawReading(
        device_id="jd-node-01",
        ts=1_793_340_000,
        ph=6.9,  # firmware's own pH: ignored, the backend recomputes from ph_mv
        ph_mv=1000.0,
        tds_ppm=999.0,  # firmware's own TDS: ignored, recomputed from tds_mv
        tds_mv=1000.0,
        temp_c=temp_c,
        turb_rel=12.5,
        turb_mv=turb_mv,
        quality_flag=quality_flag,
    )


def fitted_set() -> CalibrationSet:
    tds_points = [
        (mv, 25.0, 1.25 * tds_polynomial_ppm(mv, 25.0)[0] - 10.0) for mv in (300.0, 1500.0)
    ]
    return CalibrationSet(
        ph=fit_ph([(1800.0, 4.01), (1300.0, 6.86), (900.0, 9.18)], 25.0),
        tds=fit_tds(tds_points),
        turbidity=fit_turbidity([(2000.0, 100.0), (2500.0, 50.0), (2950.0, 5.0)]),
    )


def test_uncalibrated_reading_is_honestly_labelled():
    out = calibrate_reading(raw(), UNCALIBRATED)
    assert out.ph == approx(7.03)  # initial equation at 1.000 V, 25 C
    assert out.tds_ppm == approx(367.475)  # §3.3 polynomial, no correction
    assert out.turb_ntu_est is None and out.turb_ntu_in_range is None  # relative only
    assert (out.ph_calibrated, out.tds_corrected) == (False, False)
    assert any("initial equation" in n for n in out.notes)
    assert any("TDS correction not fitted" in n for n in out.notes)


def test_calibrated_reading_matches_each_formula():
    cals = fitted_set()
    out = calibrate_reading(raw(temp_c=29.0), cals)
    assert out.ph == approx(ph_from_mv(cals.ph, 1000.0, 29.0)[0])
    assert out.tds_ppm == approx(tds_from_mv(cals.tds, 1000.0, 29.0)[0])
    assert out.turb_ntu_est == approx(10.0)  # -100 * 2.9 + 300
    assert out.turb_ntu_in_range is True
    assert (out.ph_calibrated, out.tds_corrected) == (True, True)
    assert (out.ph_temp_compensated, out.tds_temp_compensated) == (True, True)


def test_turbidity_outside_calibrated_range_is_marked():
    out = calibrate_reading(raw(turb_mv=1500.0), fitted_set())
    assert out.turb_ntu_est == approx(150.0) and out.turb_ntu_in_range is False
    assert any("outside the calibrated range" in n for n in out.notes)


@pytest.mark.parametrize(
    "temp_c, quality_flag",
    [
        (25.0, 8),  # firmware flagged a temperature sensor error (§3.2 bit 8)
        (-127.0, 0),  # DS18B20 "disconnected" value, outside the sensor's -55..125 C range
    ],
)
def test_bad_temperature_is_not_used_for_compensation(temp_c, quality_flag):
    out = calibrate_reading(raw(temp_c=temp_c, quality_flag=quality_flag), UNCALIBRATED)
    assert (out.ph_temp_compensated, out.tds_temp_compensated) == (False, False)
    assert out.ph == approx(7.03) and out.tds_ppm == approx(367.475)
    assert out.temp_c == temp_c  # the value itself is kept, QC (F05) flags it
    assert any("not temperature-compensated" in n for n in out.notes)


def test_raw_values_pass_through_unchanged():
    out = calibrate_reading(raw(), UNCALIBRATED)
    assert (out.device_id, out.ts, out.ph_mv, out.tds_mv, out.turb_rel, out.turb_mv) == (
        "jd-node-01",
        1_793_340_000,
        1000.0,
        1000.0,
        12.5,
        2900.0,
    )
    assert out.quality_flag == 0
