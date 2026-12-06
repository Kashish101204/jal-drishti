"""Tests for the SQLite processed store (F02: §4.2 tables, P-3 readings_raw, P-4 names)."""

import sqlite3
from pathlib import Path

import pytest

from backend import store
from backend.ingest.records import RawReading

SECTION_4_2_TABLES = {
    "readings_clean",
    "compliance",
    "wqi",
    "events",
    "forecasts",
    "subscribers",
    "alerts_log",
    "calibration_history",
    "llm_log",
}


def _raw(ts: int, device_id: str = "jd-node-01", **overrides) -> RawReading:
    values = dict(
        device_id=device_id,
        ts=ts,
        ph=7.1,
        ph_mv=1500.0,
        tds_ppm=310.0,
        tds_mv=600.0,
        temp_c=25.5,
        turb_rel=3.0,
        turb_mv=2100.0,
        quality_flag=0,
    )
    values.update(overrides)
    return RawReading(**values)


@pytest.fixture
def conn() -> sqlite3.Connection:
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]


def test_all_tables_exist(conn):
    """Every §4.2 table plus readings_raw (P-3)."""
    # readings_raw: P-3; maintenance_log: P-25 (F20)
    assert store.table_names(conn) == SECTION_4_2_TABLES | {"readings_raw", "maintenance_log"}


def test_schema_version_is_recorded(conn):
    # 2: maintenance_log added (P-25); CREATE TABLE IF NOT EXISTS upgrades a version-1 store
    assert conn.execute("PRAGMA user_version").fetchone()[0] == store.DB_SCHEMA_VERSION == 2


def test_connect_twice_is_safe(tmp_path: Path):
    path = tmp_path / "jd.sqlite"
    store.connect(path).close()
    again = store.connect(path)  # CREATE TABLE IF NOT EXISTS: no error, no data loss
    assert "readings_raw" in store.table_names(again)
    again.close()


def test_column_names_carry_units(conn):
    """P-4: SQL columns follow project rules §6 names, the same as the structured result."""
    assert _columns(conn, "readings_raw") == [
        "device_id",
        "ts",
        "ph",
        "ph_mv",
        "tds_ppm",
        "tds_mv",
        "temp_c",
        "turb_rel",
        "turb_mv",
        "quality_flag",
        "ingested_at",
    ]
    clean = _columns(conn, "readings_clean")
    for name in ["tds_ppm", "ec_us_cm", "salinity_ppt", "temp_c", "turb_ntu_est", "do_sat_mg_l"]:
        assert name in clean


def test_duplicate_reading_is_ignored(conn):
    """Dedup by (device_id, ts), blueprint §4.4."""
    assert store.insert_raw_readings(conn, [_raw(1_793_340_000)], ingested_at=1) == [1_793_340_000]
    assert store.insert_raw_readings(conn, [_raw(1_793_340_000, ph=9.9)], ingested_at=2) == []
    row = conn.execute("SELECT ph, ingested_at FROM readings_raw").fetchone()
    assert (row["ph"], row["ingested_at"]) == (7.1, 1)  # first write wins


def test_same_ts_on_two_devices_is_not_a_duplicate(conn):
    inserted = store.insert_raw_readings(
        conn, [_raw(1_793_340_000), _raw(1_793_340_000, device_id="jd-node-02")], ingested_at=1
    )
    assert inserted == [1_793_340_000, 1_793_340_000]


def test_latest_raw_ts(conn):
    assert store.latest_raw_ts(conn, "jd-node-01") is None
    store.insert_raw_readings(conn, [_raw(1_793_340_060), _raw(1_793_340_000)], ingested_at=1)
    store.insert_raw_readings(conn, [_raw(1_793_349_999, device_id="jd-node-02")], ingested_at=1)
    assert store.latest_raw_ts(conn, "jd-node-01") == 1_793_340_060


def test_negative_quality_flag_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        store.insert_raw_readings(conn, [_raw(1_793_340_000, quality_flag=-1)], ingested_at=1)


def test_compliance_status_must_be_a_known_value(conn):
    """CHECK constraints reuse the structured-result enums, so the two can never disagree."""
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO compliance (device_id, ts, parameter, value, status, overall_verdict) "
            "VALUES ('d', 1, 'ph', 7.0, 'SAFE', 'ACCEPTABLE')"
        )
    conn.execute(
        "INSERT INTO compliance (device_id, ts, parameter, value, status, overall_verdict) "
        "VALUES ('d', 1, 'ph', 7.0, 'ACCEPTABLE', 'ACCEPTABLE')"
    )


def test_event_end_before_start_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO events (device_id, ts_start, ts_end, type) VALUES ('d', 10, 5, 'spike')"
        )


@pytest.mark.parametrize(
    "url, expected",
    [
        ("sqlite:///data/jal_drishti.sqlite", Path("data/jal_drishti.sqlite")),
        ("sqlite:///:memory:", ":memory:"),
    ],
)
def test_sqlite_path_from_url(url, expected):
    assert store.sqlite_path_from_url(url) == expected


def test_non_sqlite_url_rejected():
    with pytest.raises(ValueError, match="sqlite"):
        store.sqlite_path_from_url("postgresql://host/db")
