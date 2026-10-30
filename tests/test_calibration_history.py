"""Calibration storage tests (F04, blueprint §4.2 calibration_history; selection rule D-029)."""

import sqlite3

import pytest

from backend import store
from backend.calibration.history import calibration_for, calibration_set_for, save_calibration
from backend.calibration.ph import fit_ph, initial_ph_calibration
from backend.calibration.tds import fit_tds, tds_polynomial_ppm
from backend.calibration.turbidity import fit_turbidity

DEVICE = "jd-node-01"
REFS = [{"buffer_ph": 4.01, "ph_mv": 1800.0}, {"buffer_ph": 6.86, "ph_mv": 1300.0}]


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def _ph(offset_shift: float = 0.0):
    return fit_ph([(1800.0, 4.01 + offset_shift), (1300.0, 6.86 + offset_shift)], 25.0)


def test_without_history_ph_and_tds_use_initial_values_and_turbidity_has_none(conn):
    cals = calibration_set_for(conn, DEVICE, at_ts=1_000)
    assert cals.ph == initial_ph_calibration()
    assert cals.tds.fitted is False
    assert cals.turbidity is None  # stays relative turbidity (§5.1)


def test_saved_calibration_round_trips_exactly(conn):
    cal = _ph()
    save_calibration(conn, DEVICE, cal, ts=1_000, reference_values=REFS, operator="team member A")
    assert calibration_for(conn, DEVICE, "ph", at_ts=5_000) == cal
    row = conn.execute("SELECT * FROM calibration_history").fetchone()
    assert (row["device_id"], row["parameter"], row["ts"], row["operator"]) == (
        DEVICE,
        "ph",
        1_000,
        "team member A",
    )
    assert "4.01" in row["reference_values"]


def test_each_reading_uses_the_calibration_in_force_at_its_time(conn):
    first, second = _ph(0.0), _ph(0.1)
    save_calibration(conn, DEVICE, first, ts=1_000, reference_values=REFS, operator="A")
    save_calibration(conn, DEVICE, second, ts=2_000, reference_values=REFS, operator="A")
    assert calibration_for(conn, DEVICE, "ph", at_ts=1_500) == first
    assert calibration_for(conn, DEVICE, "ph", at_ts=2_000) == second
    assert calibration_for(conn, DEVICE, "ph", at_ts=9_999) == second


def test_readings_before_the_first_calibration_use_the_first_calibration(conn):
    """D-029: early raw data is re-usable once a real calibration exists (blueprint §1.2)."""
    first = _ph()
    save_calibration(conn, DEVICE, first, ts=1_000, reference_values=REFS, operator="A")
    assert calibration_for(conn, DEVICE, "ph", at_ts=10) == first


def test_devices_and_parameters_are_independent(conn):
    save_calibration(conn, DEVICE, _ph(), ts=1_000, reference_values=REFS, operator="A")
    assert calibration_for(conn, "jd-node-02", "ph", at_ts=5_000).fitted is False
    assert calibration_for(conn, DEVICE, "tds", at_ts=5_000).fitted is False


def test_all_three_parameters_can_be_stored(conn):
    tds_points = [(mv, 25.0, tds_polynomial_ppm(mv, 25.0)[0] * 1.2) for mv in (300.0, 1500.0)]
    tds = fit_tds(tds_points)
    turb = fit_turbidity([(2000.0, 100.0), (2950.0, 5.0)])
    save_calibration(conn, DEVICE, tds, ts=1_000, reference_values=[], operator="A")
    save_calibration(conn, DEVICE, turb, ts=1_000, reference_values=[], operator="A")
    cals = calibration_set_for(conn, DEVICE, at_ts=2_000)
    assert (cals.tds, cals.turbidity) == (tds, turb)


def test_initial_equation_cannot_be_saved_as_a_calibration(conn):
    with pytest.raises(ValueError):
        save_calibration(
            conn, DEVICE, initial_ph_calibration(), ts=1, reference_values=[], operator="A"
        )


def test_same_device_parameter_and_time_cannot_be_saved_twice(conn):
    save_calibration(conn, DEVICE, _ph(), ts=1_000, reference_values=REFS, operator="A")
    with pytest.raises(sqlite3.IntegrityError):
        save_calibration(conn, DEVICE, _ph(0.1), ts=1_000, reference_values=REFS, operator="A")
