"""Building the structured result from the processed store (F09 support for F03; blueprint §2).

Synthetic readings only. The builder must produce exactly what the deterministic stages decided:
its verdict, numbers and texts all come from the stored rows and the F06-F08 functions.
"""

import pytest

from backend import store
from backend.calibration.history import save_calibration
from backend.calibration.tds import fit_tds, tds_polynomial_ppm
from backend.compliance.limits import load_limits
from backend.ingest.records import RawReading
from backend.pipeline import ProcessingPipeline
from backend.qc.thresholds import load_thresholds
from backend.results import (
    NoDataError,
    area_for_device,
    build_structured_result,
    load_areas,
)
from backend.structured_result import DerivedName, Verdict

DEVICE = "jd-node-01"
T0 = 1_793_340_000


def raw(i: int, ph_mv: float = 1000.0, tds_mv: float = 800.0) -> RawReading:
    wiggle = 2.0 if i % 2 else -2.0
    return RawReading(
        DEVICE,
        T0 + 60 * i,
        7.0,
        ph_mv + wiggle,
        0.0,
        tds_mv + wiggle / 2,
        25.0,
        3.0 + wiggle / 20,
        2900.0,
        0,
    )


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    store.insert_raw_readings(connection, [raw(i) for i in range(30)], ingested_at=1)
    connection.commit()
    ProcessingPipeline(connection, load_thresholds()).process(DEVICE, 0)
    yield connection
    connection.close()


def test_latest_result_is_valid_and_labelled(conn):
    result = build_structured_result(
        conn, DEVICE, source="synthetic", area_id="area-01", now_ts=T0 + 9999
    )
    assert result.source == "synthetic"
    assert result.reading.ts == T0 + 60 * 29  # newest reading
    assert result.generated_at == T0 + 9999
    assert result.limits_version == load_limits().version


def test_verdict_and_numbers_come_from_the_deterministic_stages(conn):
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id="area-01")
    row = conn.execute("SELECT * FROM readings_clean ORDER BY ts DESC LIMIT 1").fetchone()
    stored = conn.execute(
        "SELECT overall_verdict FROM compliance WHERE ts = ? LIMIT 1", (row["ts"],)
    ).fetchone()[0]
    assert result.verdict.value == stored  # same verdict the pipeline stored
    assert result.reading.ph == row["ph"] and result.reading.tds_ppm == row["tds_ppm"]
    assert result.reading.ph_mv == pytest.approx(1002.0)  # raw mV of reading 29 (odd: +2 mV)
    assert "E. coli" in result.not_assessed


def test_derived_values_carry_the_stored_numbers(conn):
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id="area-01")
    row = conn.execute("SELECT * FROM readings_clean ORDER BY ts DESC LIMIT 1").fetchone()
    derived = {d.name: d for d in result.derived}
    assert derived[DerivedName.EC].value == row["ec_us_cm"]
    assert derived[DerivedName.DO_SATURATION].value == row["do_sat_mg_l"]
    assert all(d.basis and d.limitation for d in result.derived)


def test_wqi_not_computable_explains_why_before_tds_calibration(conn):
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id="area-01")
    assert result.wqi is not None and result.wqi.computable is False
    assert "TDS_UNCORRECTED" in result.wqi.reason


def test_wqi_and_rolling_average_after_tds_calibration(conn):
    points = [(mv, 25.0, 1.1 * tds_polynomial_ppm(mv, 25.0)[0]) for mv in (300.0, 1500.0)]
    save_calibration(conn, DEVICE, fit_tds(points), ts=1, reference_values=[], operator="test")
    ProcessingPipeline(conn, load_thresholds()).process(DEVICE, 0)
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id="area-01")
    assert result.wqi.computable and result.wqi.value is not None
    assert result.wqi.rolling_24h_avg is not None


def test_window_stats_cover_the_window(conn):
    result = build_structured_result(
        conn, DEVICE, source="synthetic", area_id="area-01", window_s=600
    )
    stats = {s.parameter: s for s in result.window_stats}
    assert stats["ph"].n == 10  # rows with ts in (newest - 600 s, newest]
    assert stats["ph"].min <= stats["ph"].mean <= stats["ph"].max
    assert result.window.end_ts - result.window.start_ts <= 600


def test_result_at_an_earlier_time(conn):
    result = build_structured_result(conn, DEVICE, source="real", area_id="area-01", at_ts=T0 + 300)
    assert result.reading.ts == T0 + 300
    assert result.source == "real"


def test_no_data_is_an_explicit_error(conn):
    with pytest.raises(NoDataError):
        build_structured_result(conn, "jd-node-99", source="real", area_id="area-01")


def test_verdict_is_never_invented_when_nothing_can_be_judged():
    connection = store.connect(":memory:")
    bad = [
        RawReading(DEVICE, T0 + 60 * i, 7.0, 1000.0, 0.0, 800.0, 25.0, 3.0, 2900.0, 16)
        for i in range(3)
    ]
    store.insert_raw_readings(connection, bad, ingested_at=1)  # ADC saturated on every row
    connection.commit()
    ProcessingPipeline(connection, load_thresholds()).process(DEVICE, 0)
    result = build_structured_result(connection, DEVICE, source="synthetic", area_id="area-01")
    assert result.verdict == Verdict.NOT_ASSESSABLE  # P-1, never "ACCEPTABLE" by default


def test_areas_file():
    areas = load_areas()
    area = area_for_device(DEVICE, areas)
    assert area is not None and area.area_id == "area-01"
    assert area_for_device("unknown", areas) is None
