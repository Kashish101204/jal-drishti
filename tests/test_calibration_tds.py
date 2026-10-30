"""TDS conversion and correction tests (F04, blueprint §3.3 polynomial and §5.1 correction)."""

import pytest

from backend.calibration.tds import (
    fit_tds,
    initial_tds_calibration,
    tds_from_mv,
    tds_polynomial_ppm,
)

approx = pytest.approx


def test_polynomial_known_value_at_25c():
    # v = 1.000 V, comp = 1 -> (133.42 - 255.86 + 857.39) * 0.5 = 367.475 ppm
    ppm, compensated = tds_polynomial_ppm(1000.0, temp_c=25.0)
    assert (ppm, compensated) == (approx(367.475), True)


def test_polynomial_temperature_compensation():
    # comp = 1 + 0.02*(30-25) = 1.1 ; vc = 1/1.1 ; (133.42 vc^3 - 255.86 vc^2 + 857.39 vc) * 0.5
    vc = 1 / 1.1
    expected = (133.42 * vc**3 - 255.86 * vc**2 + 857.39 * vc) * 0.5  # = 334.1157 ppm
    assert tds_polynomial_ppm(1000.0, temp_c=30.0)[0] == approx(expected)
    assert expected == approx(334.1157, abs=1e-4)


def test_polynomial_without_temperature_assumes_25c_and_says_so():
    ppm, compensated = tds_polynomial_ppm(1000.0, temp_c=None)
    assert (ppm, compensated) == (approx(367.475), False)


def test_initial_calibration_is_no_correction():
    cal = initial_tds_calibration()
    assert (cal.k, cal.offset, cal.fitted) == (1.0, 0.0, False)
    assert tds_from_mv(cal, 1000.0, temp_c=25.0)[0] == approx(367.475)


def test_fit_recovers_a_known_linear_correction():
    """Synthetic references built as reference = 1.25 * polynomial - 10."""
    points = []
    for mv in (300.0, 800.0, 1500.0):
        poly = tds_polynomial_ppm(mv, temp_c=25.0)[0]
        points.append((mv, 25.0, 1.25 * poly - 10.0))
    cal = fit_tds(points)
    assert cal.fitted is True
    assert cal.k == approx(1.25)
    assert cal.offset == approx(-10.0)
    # applying it: 1.25 * 367.475 - 10 = 449.34375
    assert tds_from_mv(cal, 1000.0, temp_c=25.0)[0] == approx(449.34375)


@pytest.mark.parametrize(
    "points",
    [
        [(800.0, 25.0, 342.0)],  # one reference is not enough (§5.1: standard + dilutions)
        [(800.0, 25.0, 342.0), (800.0, 25.0, 171.0)],  # same reading for two references
        [(300.0, 25.0, 342.0), (1500.0, 25.0, 100.0)],  # negative k: probe/wiring problem
    ],
)
def test_bad_reference_sets_rejected(points):
    with pytest.raises(ValueError):
        fit_tds(points)
