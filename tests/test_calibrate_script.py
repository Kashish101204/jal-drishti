"""Tests for the team's calibration command, scripts/calibrate.py (F04). Synthetic numbers only."""

import pytest

from backend import store
from backend.calibration.history import calibration_for
from backend.ingest.records import RawReading
from scripts.calibrate import main

DEVICE = "jd-node-01"


@pytest.fixture
def db(tmp_path):
    return tmp_path / "jd.sqlite"


def run(db, *args: str) -> None:
    main(["--db", str(db), *args])


def test_ph_fit_without_save_changes_nothing(db, capsys):
    run(
        db,
        "ph",
        "--device",
        DEVICE,
        "--point",
        "1800:4.01",
        "--point",
        "1300:6.86",
        "--temp-c",
        "25",
        "--operator",
        "A",
    )
    out = capsys.readouterr().out
    assert "slope" in out and "-5.7" in out
    assert "NOT saved" in out
    assert calibration_for(store.connect(db), DEVICE, "ph", at_ts=2**31).fitted is False


def test_ph_fit_with_save(db, capsys):
    run(
        db,
        "ph",
        "--device",
        DEVICE,
        "--point",
        "1800:4.01",
        "--point",
        "1300:6.86",
        "--point",
        "900:9.18",
        "--temp-c",
        "25",
        "--operator",
        "A",
        "--save",
        "--ts",
        "1000",
    )
    assert "saved" in capsys.readouterr().out
    cal = calibration_for(store.connect(db), DEVICE, "ph", at_ts=5_000)
    assert cal.fitted is True and len(cal.segments) == 2


def test_tds_and_turbidity_fits(db, capsys):
    run(
        db,
        "tds",
        "--device",
        DEVICE,
        "--point",
        "300:120:25",
        "--point",
        "1500:700:25",
        "--operator",
        "A",
        "--save",
        "--ts",
        "1000",
    )
    run(
        db,
        "turbidity",
        "--device",
        DEVICE,
        "--point",
        "2000:100",
        "--point",
        "2950:5",
        "--operator",
        "A",
        "--save",
        "--ts",
        "1000",
    )
    conn = store.connect(db)
    assert calibration_for(conn, DEVICE, "tds", at_ts=5_000).fitted is True
    assert calibration_for(conn, DEVICE, "turbidity", at_ts=5_000) is not None


def test_window_stats_reads_raw_readings(db, capsys):
    conn = store.connect(db)
    rows = [
        RawReading(DEVICE, 1000 + i * 60, 7.0, mv, 300.0, 600.0, 25.0, 2.0, 2100.0, 0)
        for i, mv in enumerate([1300.0, 1302.0, 1298.0, 1300.0])
    ]
    store.insert_raw_readings(conn, rows, ingested_at=1)
    conn.commit()
    run(
        db,
        "window-stats",
        "--device",
        DEVICE,
        "--column",
        "ph_mv",
        "--start",
        "1000",
        "--end",
        "1180",
    )
    out = capsys.readouterr().out
    assert "n=4" in out and "mean=1300" in out


def test_validate_reports_metrics(db, capsys):
    run(
        db,
        "ph",
        "--device",
        DEVICE,
        "--point",
        "1800:4.01",
        "--point",
        "1300:6.86",
        "--temp-c",
        "25",
        "--operator",
        "A",
        "--save",
        "--ts",
        "1000",
    )
    run(
        db,
        "validate",
        "--device",
        DEVICE,
        "--parameter",
        "ph",
        "--check",
        "1550:5.40:25",
        "--check",
        "1700:4.60:25",
    )
    out = capsys.readouterr().out
    assert "MAE" in out and "RMSE" in out


@pytest.mark.parametrize("bad", ["1800", "1800:x", "a:4.01"])
def test_bad_point_format_is_a_usage_error(db, bad):
    with pytest.raises(SystemExit) as exc:
        run(
            db,
            "ph",
            "--device",
            DEVICE,
            "--point",
            bad,
            "--point",
            "1300:6.86",
            "--temp-c",
            "25",
            "--operator",
            "A",
        )
    assert exc.value.code == 2
