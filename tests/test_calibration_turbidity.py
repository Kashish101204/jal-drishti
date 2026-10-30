"""Turbidity curve tests (F04, blueprint §5.1: NTU = a x f(V) + b with a stated valid range)."""

import pytest

from backend.calibration.turbidity import fit_turbidity, ntu_from_mv

approx = pytest.approx

# Synthetic references lying exactly on NTU = -100 * V + 300.
POINTS = [(2000.0, 100.0), (2500.0, 50.0), (2950.0, 5.0)]


def test_fit_and_valid_range():
    cal = fit_turbidity(POINTS)
    assert cal.a_ntu_per_v == approx(-100.0)
    assert cal.b_ntu == approx(300.0)
    assert (cal.valid_min_ntu, cal.valid_max_ntu) == (5.0, 100.0)  # the reference range


def test_prediction_inside_and_outside_the_valid_range():
    cal = fit_turbidity(POINTS)
    assert ntu_from_mv(cal, 2900.0) == (approx(10.0), True)
    assert ntu_from_mv(cal, 1500.0) == (approx(150.0), False)  # above the highest reference
    assert ntu_from_mv(cal, 3000.0) == (approx(0.0), False)  # below the lowest reference


@pytest.mark.parametrize(
    "points",
    [
        [(2000.0, 100.0)],  # one reference
        [(2000.0, 100.0), (2000.0, 50.0)],  # same voltage for two references
        [(2000.0, 50.0), (2500.0, 50.0)],  # same reference twice: no range
    ],
)
def test_bad_reference_sets_rejected(points):
    with pytest.raises(ValueError):
        fit_turbidity(points)
