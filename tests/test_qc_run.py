"""Combining the QC checks into per-parameter flag bits (F05, P-8). Synthetic readings."""

from dataclasses import replace

import pytest

from backend.calibration.apply import CalibratedReading
from backend.qc.flags import parameter_flagged, usable_for_ml
from backend.qc.run import run_qc
from backend.qc.thresholds import load_thresholds
from backend.structured_result import QualityFlag as Q

TH = load_thresholds()
T0 = 1_793_340_000


def reading(i: int, **overrides) -> CalibratedReading:
    """A normal, fully calibrated reading taken i minutes after T0."""
    values = dict(
        device_id="jd-node-01",
        ts=T0 + 60 * i,
        ph=7.0 + (0.02 if i % 2 else -0.02),
        ph_mv=1000.0,
        tds_ppm=300.0 + (1.0 if i % 2 else -1.0),
        tds_mv=800.0,
        temp_c=25.0 + (0.1 if i % 2 else 0.0),
        turb_rel=3.0 + (0.1 if i % 2 else -0.1),
        turb_mv=2900.0,
        turb_ntu_est=None,
        turb_ntu_in_range=None,
        quality_flag=0,
        ph_calibrated=True,
        ph_temp_compensated=True,
        tds_corrected=True,
        tds_temp_compensated=True,
        notes=(),
    )
    values.update(overrides)
    return CalibratedReading(**values)


def series(n: int = 15) -> list[CalibratedReading]:
    return [reading(i) for i in range(n)]


def test_clean_series_has_no_flags():
    assert run_qc(series(), TH) == [0] * 15


def test_firmware_bits_are_kept():
    rows = series()
    rows[3] = replace(rows[3], quality_flag=int(Q.SD_ERROR_RECOVERED))
    assert run_qc(rows, TH)[3] == Q.SD_ERROR_RECOVERED


def test_uncorrected_tds_keeps_its_flag_on_every_row():
    """§3.3 / project rules §8: TDS keeps its quality flag until a reference fit exists."""
    rows = [replace(r, tds_corrected=False) for r in series()]
    assert all(f & Q.TDS_UNCORRECTED for f in run_qc(rows, TH))


def test_extrapolated_ntu_is_flagged():
    rows = series()
    rows[4] = replace(rows[4], turb_ntu_est=150.0, turb_ntu_in_range=False)
    assert run_qc(rows, TH)[4] & Q.TURBIDITY_NTU_EXTRAPOLATED


@pytest.mark.parametrize(
    "change, expected",
    [
        ({"ph": 14.5}, Q.PH_OUT_OF_RANGE),
        ({"tds_ppm": -3.0}, Q.TDS_OUT_OF_RANGE),
        ({"turb_rel": 101.0}, Q.TURBIDITY_OUT_OF_RANGE),
        ({"temp_c": 60.0}, Q.TEMP_OUT_OF_RANGE | Q.TEMP_IMPLAUSIBLE),
        ({"temp_c": 3.0}, Q.TEMP_IMPLAUSIBLE),  # inside 0-50, outside plausible 5-40 (P-9)
    ],
)
def test_range_and_plausibility_bits(change, expected):
    rows = [reading(i) for i in range(3)]  # too short for spike/rate effects to matter here
    rows[0] = replace(rows[0], **change)
    flag = run_qc(rows, TH)[0]
    assert flag & expected == expected


def test_a_tds_spike_flags_tds_only():
    """P-8: a TDS spike must not make the pH reading suspect."""
    rows = series()
    rows[7] = replace(rows[7], tds_ppm=900.0)
    flag = run_qc(rows, TH)[7]
    assert flag & Q.TDS_SPIKE
    assert parameter_flagged(flag, "tds") is True
    assert parameter_flagged(flag, "ph") is False


def test_flatlined_tds_is_flagged():
    """The blueprint's G5 example: TDS flatlined (here at zero), a possible sensor fault."""
    rows = [replace(r, tds_ppm=0.0) for r in series(12)]
    flags = run_qc(rows, TH)
    assert flags[11] & Q.TDS_FLATLINE
    assert not flags[11] & Q.PH_FLATLINE


def test_rows_must_be_in_time_order():
    rows = series(3)
    with pytest.raises(ValueError):
        run_qc([rows[1], rows[0], rows[2]], TH)


def test_flag_helpers():
    assert parameter_flagged(int(Q.ADC_SATURATED), "ph") is True  # ADC rails affect analog sensors
    assert parameter_flagged(int(Q.ADC_SATURATED), "temperature") is False  # DS18B20 is digital
    assert usable_for_ml(int(Q.SD_ERROR_RECOVERED)) is True  # storage event, values fine
    assert usable_for_ml(int(Q.PH_SPIKE)) is False
    assert usable_for_ml(int(Q.PH_SPIKE), parameters=("tds",)) is True  # a TDS-only model
    with pytest.raises(ValueError):
        parameter_flagged(0, "cod")
