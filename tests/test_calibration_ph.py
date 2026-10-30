"""pH calibration tests (F04, blueprint §5.1; temperature compensation per P-5, decisions.md D-027).

Expected values are worked out by hand from the blueprint formulas, not from the code.
"""

import pytest

from backend.calibration.ph import (
    compensate_ph,
    fit_ph,
    initial_ph_calibration,
    ph_at_calibration_temp,
    ph_from_mv,
)

approx = pytest.approx


def test_initial_equation_is_the_blueprint_one():
    """§5.1: pH = -5.70 x V + 12.73 is the initial value of the table."""
    cal = initial_ph_calibration()
    assert cal.fitted is False
    assert ph_at_calibration_temp(cal, 1000.0) == approx(7.03)  # -5.70*1.0 + 12.73
    assert ph_at_calibration_temp(cal, 1500.0) == approx(4.18)  # -5.70*1.5 + 12.73


def test_two_point_fit():
    # slope = (6.86 - 4.01) / (1.3 - 1.8) = -5.70 per V ; offset = 4.01 + 5.70*1.8 = 14.27
    cal = fit_ph([(1800.0, 4.01), (1300.0, 6.86)], calibration_temp_c=25.0)
    assert cal.fitted is True
    assert len(cal.segments) == 1
    assert cal.segments[0].slope_per_v == approx(-5.70)
    assert cal.segments[0].offset == approx(14.27)
    assert ph_at_calibration_temp(cal, 1550.0) == approx(5.435)  # -5.70*1.55 + 14.27


def test_three_point_fit_is_piecewise_and_passes_through_every_buffer():
    points = [(1800.0, 4.01), (1300.0, 6.86), (900.0, 9.18)]
    cal = fit_ph(points, calibration_temp_c=25.0)
    assert len(cal.segments) == 2
    for mv, buffer_ph in points:
        assert ph_at_calibration_temp(cal, mv) == approx(buffer_ph)
    # low-voltage segment: slope (6.86-9.18)/(1.3-0.9) = -5.8, offset 9.18 + 5.8*0.9 = 14.40
    assert ph_at_calibration_temp(cal, 1100.0) == approx(8.02)  # -5.8*1.1 + 14.40
    # high-voltage segment (-5.70, 14.27) also extends beyond the last buffer
    assert ph_at_calibration_temp(cal, 2000.0) == approx(2.87)  # -5.70*2.0 + 14.27


def test_point_order_does_not_matter():
    a = fit_ph([(1800.0, 4.01), (1300.0, 6.86), (900.0, 9.18)], calibration_temp_c=25.0)
    b = fit_ph([(900.0, 9.18), (1800.0, 4.01), (1300.0, 6.86)], calibration_temp_c=25.0)
    assert a == b


@pytest.mark.parametrize(
    "points",
    [
        [(1800.0, 4.01)],  # one point is not a calibration
        [(1800.0, 4.01), (1300.0, 6.86), (900.0, 9.18), (700.0, 10.0)],  # max 3 (§5.1)
        [(1800.0, 4.01), (1800.0, 6.86)],  # same voltage for two buffers
        [(1800.0, 4.01), (1300.0, 4.01)],  # same buffer twice
        [(1800.0, 4.01), (1300.0, 6.86), (1500.0, 9.18)],  # not monotonic: probe/wiring problem
    ],
)
def test_bad_point_sets_rejected(points):
    with pytest.raises(ValueError):
        fit_ph(points, calibration_temp_c=25.0)


# --- Temperature compensation (Nernst slope, P-5) ---------------------------------------


def test_compensation_known_value():
    # 7 + (6.40 - 7) * (298.15 / 302.15) = 6.40794...
    assert compensate_ph(6.40, calibration_temp_c=25.0, temp_c=29.0) == approx(6.4079431, abs=1e-6)
    # 7 + (9.00 - 7) * (298.15 / 283.15) = 9.10595...
    assert compensate_ph(9.00, calibration_temp_c=25.0, temp_c=10.0) == approx(9.1059509, abs=1e-6)


def test_compensation_has_no_effect_at_calibration_temperature_or_at_ph_7():
    assert compensate_ph(5.0, calibration_temp_c=25.0, temp_c=25.0) == approx(5.0)
    assert compensate_ph(7.0, calibration_temp_c=25.0, temp_c=40.0) == approx(7.0)


def test_ph_from_mv_compensates_when_temperature_known():
    cal = initial_ph_calibration()  # assumed calibrated at 25 C
    ph, compensated = ph_from_mv(cal, 1000.0, temp_c=29.0)
    assert compensated is True
    assert ph == approx(7 + (7.03 - 7) * (298.15 / 302.15))


def test_ph_from_mv_without_temperature_is_uncompensated():
    ph, compensated = ph_from_mv(initial_ph_calibration(), 1000.0, temp_c=None)
    assert (ph, compensated) == (approx(7.03), False)
