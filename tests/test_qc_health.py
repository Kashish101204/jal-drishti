"""Daily sensor-health score (F05, §5.2: fraction of flagged samples per day per sensor)."""

import pytest

from backend.qc.health import daily_flagged_fraction
from backend.structured_result import QualityFlag as Q

IST = 19_800
# 2026-10-29 18:29:59 UTC = 23:59:59 IST on the 29th; one second later is the 30th in IST.
LAST_SECOND_29 = 1_793_298_599
FIRST_SECOND_30 = LAST_SECOND_29 + 1


def test_days_follow_ist_midnight():
    result = daily_flagged_fraction([LAST_SECOND_29, FIRST_SECOND_30], [0, 0], IST)
    assert sorted({r.day for r in result}) == ["2026-10-29", "2026-10-30"]


def test_fraction_per_sensor():
    ts = [FIRST_SECOND_30 + 60 * i for i in range(4)]
    flags = [0, int(Q.PH_SPIKE), int(Q.PH_SPIKE | Q.TDS_FLATLINE), 0]
    result = {(r.day, r.parameter): r for r in daily_flagged_fraction(ts, flags, IST)}
    ph = result[("2026-10-30", "ph")]
    assert (ph.samples, ph.flagged, ph.flagged_fraction) == (4, 2, pytest.approx(0.5))
    assert result[("2026-10-30", "tds")].flagged_fraction == pytest.approx(0.25)
    assert result[("2026-10-30", "temperature")].flagged_fraction == 0.0


def test_calibration_status_is_not_a_sensor_fault():
    """'TDS uncorrected' and 'NTU extrapolated' describe calibration, not a broken sensor."""
    flags = [int(Q.TDS_UNCORRECTED | Q.TURBIDITY_NTU_EXTRAPOLATED)] * 3
    result = daily_flagged_fraction([FIRST_SECOND_30 + i for i in range(3)], flags, IST)
    assert all(r.flagged == 0 for r in result)
