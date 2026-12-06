"""Pipeline: readings_raw -> calibration -> QC -> readings_clean (F05 + F04, blueprint §2, §4.4).

Synthetic readings only (project rules §8).
"""

import pytest

from backend import store
from backend.calibration.history import save_calibration
from backend.calibration.ph import fit_ph
from backend.ingest.records import RawReading
from backend.ingest.worker import ingest_once
from backend.pipeline import ProcessingPipeline
from backend.qc.thresholds import load_thresholds
from backend.structured_result import QualityFlag as Q

DEVICE = "jd-node-01"
T0 = 1_793_340_000
TH = load_thresholds()


def raw(i: int, tds_mv: float | None = None) -> RawReading:
    return RawReading(
        device_id=DEVICE,
        ts=T0 + 60 * i,
        ph=7.0,
        ph_mv=1000.0 + (2.0 if i % 2 else -2.0),  # small ADC wiggle
        tds_ppm=0.0,
        tds_mv=tds_mv if tds_mv is not None else 800.0 + (1.0 if i % 2 else -1.0),
        temp_c=25.0,
        turb_rel=3.0 + (0.1 if i % 2 else -0.1),
        turb_mv=2900.0,
        quality_flag=0,
    )


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def _insert(conn, rows):
    store.insert_raw_readings(conn, rows, ingested_at=1)
    conn.commit()


def _clean(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM readings_clean ORDER BY ts")]


def test_raw_rows_become_calibrated_clean_rows(conn):
    _insert(conn, [raw(i) for i in range(10)])
    written = ProcessingPipeline(conn, TH).process(DEVICE, T0)
    rows = _clean(conn)
    assert written == len(rows) == 10
    assert rows[0]["ph"] == pytest.approx(-5.70 * 0.998 + 12.73)  # initial equation, 998 mV, 25 C
    assert all(r["quality_flag"] & Q.TDS_UNCORRECTED for r in rows)  # no TDS fit yet
    # F06 chemistry: EC = TDS / 0.5 (P-11), salinity = TDS / 1000, DO saturation at 25 C = 8.263
    for r in rows:
        assert r["ec_us_cm"] == pytest.approx(r["tds_ppm"] / 0.5)
        assert r["salinity_ppt"] == pytest.approx(r["tds_ppm"] / 1000)
        assert r["do_sat_mg_l"] == pytest.approx(8.263, abs=0.002)


def test_spike_is_flagged_but_kept(conn):
    rows = [raw(i) for i in range(15)]
    rows[7] = raw(7, tds_mv=2000.0)
    _insert(conn, rows)
    ProcessingPipeline(conn, TH).process(DEVICE, T0)
    clean = _clean(conn)
    assert clean[7]["quality_flag"] & Q.TDS_SPIKE
    assert clean[7]["tds_ppm"] > 600  # §5.2: value kept, not replaced (P-10)
    assert len(clean) == 15  # nothing dropped


def test_backfill_recomputes_only_rows_whose_context_changed(conn):
    _insert(conn, [raw(i) for i in range(20)])
    pipeline = ProcessingPipeline(conn, TH)
    pipeline.process(DEVICE, T0)
    # mark an old row; it lies far before the new data and must NOT be rewritten
    conn.execute("UPDATE readings_clean SET quality_flag = 999999 WHERE ts = ?", (T0,))
    conn.commit()

    _insert(conn, [raw(i) for i in range(20, 30)])  # the backlog after an outage
    written = pipeline.process(DEVICE, T0 + 60 * 20)

    half_window = TH.hampel.window // 2
    assert written == 10 + half_window  # new rows + the rows whose centred window now changed
    assert _clean(conn)[0]["quality_flag"] == 999999
    assert len(_clean(conn)) == 30


def test_recalibration_reprocesses_old_readings(conn):
    _insert(conn, [raw(i) for i in range(5)])
    pipeline = ProcessingPipeline(conn, TH)
    pipeline.process(DEVICE, T0)
    before = _clean(conn)[0]["ph"]
    cal = fit_ph([(1800.0, 4.01), (1300.0, 6.86)], calibration_temp_c=25.0)
    save_calibration(conn, DEVICE, cal, ts=T0 + 3600, reference_values=[], operator="test")
    pipeline.process(DEVICE, 0)  # reprocess everything
    after = _clean(conn)[0]["ph"]
    assert after == pytest.approx(-5.70 * 0.998 + 14.27)  # first calibration back-applied (D-029)
    assert after != before


def test_nothing_new_writes_nothing(conn):
    _insert(conn, [raw(i) for i in range(3)])
    assert ProcessingPipeline(conn, TH).process(DEVICE, T0 + 60 * 99) == 0


class _OneDeviceSource:
    def __init__(self, n: int) -> None:
        self.rows = {
            f"{T0 + 60 * i:010d}": {
                "pH": 7.0,
                "pH_mV": 1000.0,
                "TDS_ppm": 0.0,
                "tds_mV": 800.0,
                "temp_C": 25.0,
                "turb_pct": 3.0,
                "turb_mV": 2900.0,
                "q": 0,
            }
            for i in range(n)
        }

    def device_ids(self):
        return [DEVICE]

    def fetch(self, device_id, start_key, limit):
        return sorted((k, v) for k, v in self.rows.items() if k >= start_key)[:limit]


def test_ingestion_worker_feeds_the_pipeline(conn):
    report = ingest_once(_OneDeviceSource(6), conn, ProcessingPipeline(conn, TH), now_ts=1)
    assert report.total_inserted == 6
    assert len(_clean(conn)) == 6
