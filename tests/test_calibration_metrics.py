"""Validation metric tests (F04, blueprint §5.1: MAE, RMSE, R-squared, repeatability, drift)."""

import math

import pytest

from backend.calibration.metrics import drift_per_day, mae, r_squared, repeatability_sd, rmse

approx = pytest.approx

PRED = [1.0, 2.0, 3.0]
REF = [1.0, 2.0, 5.0]


def test_mae_and_rmse():
    assert mae(PRED, REF) == approx(2 / 3)  # (0 + 0 + 2) / 3
    assert rmse(PRED, REF) == approx(math.sqrt(4 / 3))  # sqrt((0 + 0 + 4) / 3)


def test_r_squared():
    # mean(ref) = 8/3 ; SS_tot = 26/3 ; SS_res = 4 ; R^2 = 1 - 4 / (26/3) = 7/13
    assert r_squared(PRED, REF) == approx(7 / 13)
    assert r_squared(REF, REF) == approx(1.0)


def test_r_squared_undefined_when_references_are_all_equal():
    assert r_squared([1.0, 2.0], [5.0, 5.0]) is None


def test_repeatability_is_sample_standard_deviation():
    # mean 7.05 ; squared deviations sum to 0.05 ; / (n - 1) = 0.016667 ; sqrt = 0.1291
    assert repeatability_sd([7.0, 7.2, 7.1, 6.9]) == approx(math.sqrt(0.05 / 3))


def test_drift_per_day():
    day = 86_400
    assert drift_per_day([0, day, 2 * day], [7.00, 7.05, 7.10]) == approx(0.05)


@pytest.mark.parametrize(
    "call",
    [
        lambda: mae([1.0], [1.0, 2.0]),  # length mismatch
        lambda: rmse([], []),  # nothing to compare
        lambda: repeatability_sd([7.0]),  # one sample has no spread
        lambda: drift_per_day([5, 5], [7.0, 7.1]),  # no time span
    ],
)
def test_invalid_inputs_rejected(call):
    with pytest.raises(ValueError):
        call()
