"""Tests for the ingestion worker logic (F02, blueprint §4.4), using an in-memory fake source.

All records here are synthetic (project rules §8). The emulator-based end-to-end test is in
tests/test_ingest_emulator.py.
"""

import pytest

from backend import store
from backend.ingest.worker import ingest_once

T0 = 1_793_340_000  # 2026-10-30 06:00 UTC
STEP = 60  # one reading per minute


def record(ph: float = 7.0, q: int = 0) -> dict:
    return {
        "pH": ph,
        "pH_mV": 1500.0,
        "TDS_ppm": 300.0,
        "tds_mV": 600.0,
        "temp_C": 25.0,
        "turb_pct": 2.0,
        "turb_mV": 2100.0,
        "q": q,
    }


class FakeSource:
    """Behaves like Firebase /readings: keys compared AS STRINGS, start_at inclusive, limit."""

    def __init__(self) -> None:
        self.data: dict[str, dict[str, dict]] = {}
        self.fetch_calls: list[tuple[str, str, int]] = []

    def add(self, device_id: str, ts: int, data: dict | None = None) -> None:
        self.data.setdefault(device_id, {})[f"{ts:010d}"] = data or record()

    def device_ids(self) -> list[str]:
        return sorted(self.data)

    def fetch(self, device_id: str, start_key: str, limit: int) -> list[tuple[str, dict]]:
        self.fetch_calls.append((device_id, start_key, limit))
        rows = sorted((k, v) for k, v in self.data.get(device_id, {}).items() if k >= start_key)
        return rows[:limit]


class RecordingPipeline:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def process(self, device_id: str, from_ts: int) -> None:
        self.calls.append((device_id, from_ts))


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def source() -> FakeSource:
    return FakeSource()


@pytest.fixture
def pipeline() -> RecordingPipeline:
    return RecordingPipeline()


def _count(conn, device_id: str = "jd-node-01") -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM readings_raw WHERE device_id = ?", (device_id,)
    ).fetchone()[0]


def test_first_run_ingests_everything(conn, source, pipeline):
    for i in range(3):
        source.add("jd-node-01", T0 + i * STEP)
    report = ingest_once(source, conn, pipeline, now_ts=T0 + 999)
    dev = report.devices[0]
    assert (dev.fetched, dev.inserted, dev.duplicates, dev.rejected) == (3, 3, 0, 0)
    assert pipeline.calls == [("jd-node-01", T0)]
    assert (
        conn.execute("SELECT DISTINCT ingested_at FROM readings_raw").fetchall()[0][0] == T0 + 999
    )


def test_second_run_fetches_only_after_the_watermark(conn, source, pipeline):
    for i in range(3):
        source.add("jd-node-01", T0 + i * STEP)
    ingest_once(source, conn, pipeline, now_ts=1)
    source.fetch_calls.clear()
    report = ingest_once(source, conn, pipeline, now_ts=2)
    assert source.fetch_calls[0][1] == str(T0 + 2 * STEP + 1)  # resumes after the newest row
    assert report.devices[0].inserted == 0
    assert pipeline.calls == [("jd-node-01", T0)]  # no new data -> pipeline not called again


def test_backfill_after_outage_triggers_recompute_from_earliest_new_row(conn, source, pipeline):
    """§4.4 / §3.4: after a 30-minute Wi-Fi outage the device uploads its SD backlog in order."""
    source.add("jd-node-01", T0)
    ingest_once(source, conn, pipeline, now_ts=1)
    for i in range(1, 31):  # the backlog: 30 rows recorded while offline
        source.add("jd-node-01", T0 + i * STEP)
    report = ingest_once(source, conn, pipeline, now_ts=2)
    assert report.devices[0].inserted == 30
    assert pipeline.calls[-1] == ("jd-node-01", T0 + STEP)
    assert _count(conn) == 31


def test_devices_are_independent(conn, source, pipeline):
    source.add("jd-node-01", T0)
    source.add("jd-node-02", T0 + 600)
    ingest_once(source, conn, pipeline, now_ts=1)
    assert sorted(pipeline.calls) == [("jd-node-01", T0), ("jd-node-02", T0 + 600)]


def test_bad_record_is_counted_and_skipped_not_fatal(conn, source, pipeline):
    source.add("jd-node-01", T0)
    source.add("jd-node-01", T0 + STEP, {**record(), "pH": "oops"})
    source.add("jd-node-01", T0 + 2 * STEP)
    source.data["jd-node-01"]["not-a-ts"] = record()
    dev = ingest_once(source, conn, pipeline, now_ts=1).devices[0]
    assert (dev.inserted, dev.rejected) == (2, 2)
    assert _count(conn) == 2


def test_paging_reads_everything(conn, source, pipeline):
    for i in range(5):
        source.add("jd-node-01", T0 + i * STEP)
    dev = ingest_once(source, conn, pipeline, now_ts=1, page_size=3).devices[0]
    assert (dev.fetched, dev.inserted) == (5, 5)  # the repeated boundary row is not counted
    # each later page starts AT the last key seen (inclusive) and skips that one row
    assert [c[1] for c in source.fetch_calls] == [
        "0000000000",
        str(T0 + 2 * STEP),
        str(T0 + 4 * STEP),
    ]


def test_malformed_key_inside_a_page_neither_crashes_nor_hides_later_rows(conn, source, pipeline):
    """'17933400ab' sorts between valid keys; paging must continue past it."""
    for i in range(4):
        source.add("jd-node-01", T0 + i * STEP)
    source.data["jd-node-01"]["17933400ab"] = record()
    assert sorted(source.data["jd-node-01"])[2] == "17933400ab"  # really in the middle
    dev = ingest_once(source, conn, pipeline, now_ts=1, page_size=2).devices[0]
    assert (dev.inserted, dev.rejected) == (4, 1)


def test_page_size_below_two_refused(conn, source, pipeline):
    source.add("jd-node-01", T0)
    with pytest.raises(ValueError):
        ingest_once(source, conn, pipeline, now_ts=1, page_size=1)


def test_resync_catches_an_out_of_order_row(conn, source, pipeline):
    """Safety net: a row older than the watermark (e.g. a manual re-upload) is found by --resync."""
    source.add("jd-node-01", T0)
    source.add("jd-node-01", T0 + 2 * STEP)
    ingest_once(source, conn, pipeline, now_ts=1)
    source.add("jd-node-01", T0 + STEP)  # arrives late AND older than the newest row

    normal = ingest_once(source, conn, pipeline, now_ts=2).devices[0]
    assert normal.inserted == 0  # the normal poll only looks after the watermark

    resync = ingest_once(source, conn, pipeline, now_ts=3, full_resync=True).devices[0]
    assert (resync.inserted, resync.duplicates) == (1, 2)
    assert pipeline.calls[-1] == ("jd-node-01", T0 + STEP)


def test_report_totals(conn, source, pipeline):
    source.add("jd-node-01", T0)
    source.add("jd-node-02", T0)
    report = ingest_once(source, conn, pipeline, now_ts=1)
    assert report.total_inserted == 2


def test_detection_runs_for_every_device_and_one_failure_does_not_stop_the_others():
    from backend.ingest.worker import detect_all

    calls = []

    def fake_run(conn, device_id):
        calls.append(device_id)
        if device_id == "bad":
            raise RuntimeError("broken")
        return ["event"]

    found = detect_all(None, ["jd-node-01", "bad", "jd-node-02"], run=fake_run)
    assert calls == ["jd-node-01", "bad", "jd-node-02"]
    assert found == {"jd-node-01": 1, "jd-node-02": 1}


def test_forecasting_and_retraining_run_for_every_device_despite_one_failure():
    from backend.ingest.worker import forecast_all, retrain_all

    def fake_forecast(conn, device_id, now_ts):
        if device_id == "bad":
            raise RuntimeError("broken")
        return ["f"] * 36

    def fake_retrain(conn, device_id, now_ts):
        if device_id == "bad":
            raise RuntimeError("broken")
        return {"tds": "up to date"}

    devices = ["jd-node-01", "bad", "jd-node-02"]
    assert forecast_all(None, devices, now_ts=1, run=fake_forecast) == {
        "jd-node-01": 36,
        "jd-node-02": 36,
    }
    assert set(retrain_all(None, devices, now_ts=1, run=fake_retrain)) == {
        "jd-node-01",
        "jd-node-02",
    }


# --- S-47: scheduled jobs run in the scheduler's own threads ------------------------------------


def test_every_scheduled_job_works_from_another_thread(tmp_path):
    """APScheduler runs jobs in pool threads, and a SQLite connection may only be used by the
    thread that opened it. The worker once shared the main thread's connection: its first pass
    worked and every scheduled poll after it failed, so no new reading arrived (2026-11-30)."""
    import threading

    from backend.ingest.worker import scheduled_jobs
    from backend.qc.thresholds import load_thresholds

    path = tmp_path / "store.sqlite"
    store.connect(path).close()
    source = FakeSource()
    source.add("jd-node-01", T0)
    calls = []
    jobs = scheduled_jobs(
        path,
        source,
        load_thresholds(),
        ["jd-node-01"],
        anomaly_every_s=900,
        forecast_every_s=3600,
        detect=lambda conn, device_id: calls.append(
            ("detect", conn.execute("SELECT 1").fetchone()[0])
        )
        or [],
        forecast=lambda conn, device_id, now_ts: calls.append(("forecast", 1)) or [],
        retrain=lambda conn, device_id, now_ts: calls.append(("retrain", 1)) or {},
    )
    errors = []

    def run(job):
        try:
            job()
        except Exception as exc:  # the bug surfaced as sqlite3.ProgrammingError
            errors.append(exc)

    for job, _trigger in jobs:
        thread = threading.Thread(target=run, args=(job,))
        thread.start()
        thread.join()
    assert errors == []
    connection = store.connect(path)
    assert connection.execute("SELECT COUNT(*) FROM readings_raw").fetchone()[0] == 1
    connection.close()
    assert [name for name, _ in calls] == ["detect", "forecast", "retrain"]
    assert [trigger for _job, trigger in jobs][0] == {"seconds": 30}
