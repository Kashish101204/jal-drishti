"""Tests for parsing Firebase /readings records (F02: §4.1 field names -> P-4 SQL names)."""

import pytest
from pydantic import ValidationError

from backend.ingest.records import RawReading, format_ts_key, parse_record, parse_ts_key

# A synthetic record in the exact blueprint §4.1 shape.
RECORD = {
    "pH": 6.4,
    "pH_mV": 1100.0,
    "TDS_ppm": 920.0,
    "tds_mV": 800.0,
    "temp_C": 29.0,
    "turb_pct": 6.5,
    "turb_mV": 2000.0,
    "q": 9,
}


def test_record_maps_to_unit_named_fields_without_changing_values():
    reading = parse_record("jd-node-01", "1793340000", RECORD)
    assert reading == RawReading(
        device_id="jd-node-01",
        ts=1_793_340_000,
        ph=6.4,
        ph_mv=1100.0,
        tds_ppm=920.0,
        tds_mv=800.0,
        temp_c=29.0,
        turb_rel=6.5,  # §4.1 turb_pct is relative turbidity in percent
        turb_mv=2000.0,
        quality_flag=9,
    )


def test_whole_numbers_are_accepted():
    """Firebase returns 920 for 920.0 and 1.0 may come back for q."""
    reading = parse_record("d", "1793340000", {**RECORD, "TDS_ppm": 920, "q": 1.0})
    assert reading.tds_ppm == 920.0 and reading.quality_flag == 1


@pytest.mark.parametrize("key", ["abc", "179334000", "17933400001", "-793340000", "1793340000.5"])
def test_timestamp_key_must_be_ten_digits(key):
    with pytest.raises(ValueError):
        parse_ts_key(key)


def test_ts_key_round_trip():
    assert format_ts_key(1_793_340_000) == "1793340000"
    assert format_ts_key(0) == "0000000000"
    assert parse_ts_key(format_ts_key(1_793_340_060)) == 1_793_340_060


@pytest.mark.parametrize(
    "change",
    [
        {"pH": None},  # missing value
        {"pH": "6.4"},  # text instead of a number
        {"pH": True},  # boolean instead of a number
        {"q": -1},  # negative bit field
        {"q": 1.5},  # fractional bit field
        {"extra_field": 1},  # unknown field
    ],
)
def test_bad_records_rejected(change):
    record = {**RECORD, **change}
    record = {k: v for k, v in record.items() if v is not None}
    with pytest.raises(ValidationError):
        parse_record("d", "1793340000", record)
