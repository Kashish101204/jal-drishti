"""Ingestion worker (F02, blueprint §4.4).

Every POLL_INTERVAL_S seconds, for each device:

1. Find the watermark: the newest timestamp already in readings_raw.
2. Fetch rows from Firebase with ts > watermark, a page at a time, oldest first.
3. Validate each row. A bad row is counted and logged, never allowed to crash the worker.
4. Insert the rows in timestamp order. INSERT OR IGNORE on (device_id, ts) removes duplicates.
5. Tell the pipeline "recompute this device from <earliest new ts>". That covers late,
   back-filled rows: windows that were computed before they arrived get recomputed (§4.4).

Why a watermark works for back-fill: the firmware uploads its SD backlog oldest first (§3.1),
so rows that arrive late are still newer than anything uploaded before the outage. For any
other case (manual re-upload, firmware bug) run once with --resync, which reads the whole
history and lets the dedup skip what is already stored.

Run:  python -m backend.ingest.worker          (poll forever)
      python -m backend.ingest.worker --once   (single pass)
      python -m backend.ingest.worker --once --resync
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from backend import store
from backend.ingest.records import RawReading, format_ts_key, parse_record
from backend.ingest.source import ReadingSource

log = logging.getLogger("jal_drishti.ingest")

# Blueprint §4.4: "polls every 30 s".
POLL_INTERVAL_S = 30
# Rows per Firebase request. Big enough to drain a day's backlog (1440 rows at one per minute)
# in a few requests, small enough to keep each response a few hundred kB.
PAGE_SIZE = 500


class Pipeline(Protocol):
    """The processing stages after ingestion (F04 calibration onward)."""

    def process(self, device_id: str, from_ts: int) -> None:
        """(Re)compute everything for `device_id` from `from_ts` onward, in timestamp order."""
        ...


class NoPipeline:
    """Placeholder until the processing stages exist (F04/F05). Only logs."""

    def process(self, device_id: str, from_ts: int) -> None:
        log.info("pipeline not built yet: %s would be processed from ts=%d", device_id, from_ts)


@dataclass
class DeviceReport:
    device_id: str
    fetched: int = 0
    inserted: int = 0
    duplicates: int = 0
    rejected: int = 0
    earliest_new_ts: int | None = None


@dataclass
class IngestReport:
    devices: list[DeviceReport] = field(default_factory=list)

    @property
    def total_inserted(self) -> int:
        return sum(d.inserted for d in self.devices)


def _ingest_device(
    source: ReadingSource,
    conn: sqlite3.Connection,
    device_id: str,
    now_ts: int,
    page_size: int,
    full_resync: bool,
) -> DeviceReport:
    if page_size < 2:
        raise ValueError("page_size must be at least 2")  # each later page repeats one row
    report = DeviceReport(device_id)
    watermark = None if full_resync else store.latest_raw_ts(conn, device_id)
    start_key = format_ts_key(0 if watermark is None else watermark + 1)
    already_seen: str | None = None

    valid: list[RawReading] = []
    while True:
        page = source.fetch(device_id, start_key, page_size)
        for ts_key, data in page:
            if ts_key == already_seen:  # start_at is inclusive: skip the repeated row
                continue
            report.fetched += 1
            try:
                valid.append(parse_record(device_id, ts_key, data))
            except (ValueError, ValidationError) as err:
                report.rejected += 1
                log.warning("rejected %s/%s: %s", device_id, ts_key, str(err).splitlines()[0])
        if len(page) < page_size:
            break
        # Continue from the last KEY seen (not "last ts + 1"), so a malformed key can neither
        # crash the worker nor make it skip valid keys that sort after it.
        start_key = already_seen = page[-1][0]

    valid.sort(key=lambda r: r.ts)  # §4.4: process in timestamp order
    inserted = store.insert_raw_readings(conn, valid, ingested_at=now_ts)
    conn.commit()
    report.inserted = len(inserted)
    report.duplicates = len(valid) - len(inserted)
    report.earliest_new_ts = min(inserted) if inserted else None
    return report


def ingest_once(
    source: ReadingSource,
    conn: sqlite3.Connection,
    pipeline: Pipeline,
    now_ts: int | None = None,
    page_size: int = PAGE_SIZE,
    full_resync: bool = False,
) -> IngestReport:
    """One ingestion pass over every device. Returns what happened, per device."""
    now_ts = int(time.time()) if now_ts is None else now_ts
    report = IngestReport()
    for device_id in source.device_ids():
        dev = _ingest_device(source, conn, device_id, now_ts, page_size, full_resync)
        report.devices.append(dev)
        log.info(
            "%s: fetched=%d inserted=%d duplicates=%d rejected=%d",
            device_id,
            dev.fetched,
            dev.inserted,
            dev.duplicates,
            dev.rejected,
        )
        if dev.earliest_new_ts is not None:
            pipeline.process(device_id, dev.earliest_new_ts)
    return report


def detect_all(conn: sqlite3.Connection, devices: list[str], run=None) -> dict[str, int]:
    """F11/F12: detect and store anomaly events for each device (number found per device).
    A failure for one device is logged and does not stop the others."""
    if run is None:
        from backend.ml.anomaly.events import run_detection as run
    found = {}
    for device_id in devices:
        try:
            found[device_id] = len(run(conn, device_id))
        except Exception:  # analytics must never stop ingestion
            log.exception("anomaly detection failed for %s", device_id)
    return found


def forecast_all(
    conn: sqlite3.Connection, devices: list[str], now_ts: int | None = None, run=None
) -> dict[str, int]:
    """F14: new forecasts for each device that has trained models (forecast points per device).
    A failure for one device is logged and does not stop the others."""
    if run is None:
        from backend.ml.forecast.predict import forecast_device as run
    now_ts = now_ts if now_ts is not None else int(time.time())
    made = {}
    for device_id in devices:
        try:
            made[device_id] = len(run(conn, device_id, now_ts))
        except Exception:  # analytics must never stop ingestion
            log.exception("forecasting failed for %s", device_id)
    return made


def retrain_all(
    conn: sqlite3.Connection, devices: list[str], now_ts: int | None = None, run=None
) -> dict[str, dict[str, str]]:
    """F14 (§7.4 "retrain weekly"): train the models that are missing or older than
    `forecast.retrain_every_days`. Checked daily; logs why a model was not trained."""
    if run is None:
        from backend.ml.forecast.train import retrain_if_due as run
    now_ts = now_ts if now_ts is not None else int(time.time())
    summary = {}
    for device_id in devices:
        try:
            summary[device_id] = run(conn, device_id, now_ts)
            for target, what in summary[device_id].items():
                log.info("forecast model %s/%s: %s", device_id, target, what)
        except Exception:
            log.exception("forecast training failed for %s", device_id)
    return summary


def with_store(path: Path | str, job: Callable[[sqlite3.Connection], object]) -> Callable[[], None]:
    """One scheduled run on its own connection, opened and closed in the thread that runs it.

    APScheduler runs jobs in pool threads, and a SQLite connection may only be used by the thread
    that opened it. Sharing the main thread's connection made every poll after the first fail
    (S-47)."""

    def run() -> None:
        with closing(store.connect(path)) as conn:
            job(conn)

    return run


def scheduled_jobs(
    path: Path | str,
    source: ReadingSource,
    thresholds,
    devices: list[str],
    *,
    anomaly_every_s: int,
    forecast_every_s: int,
    detect=None,
    forecast=None,
    retrain=None,
    forecasting: bool = True,
) -> list[tuple[Callable[[], None], dict]]:
    """The worker's recurring jobs, each with its interval: poll Firebase and process (§4.4),
    anomaly events (F11/F12), forecasts (F14) and the daily retraining check. The cloud app
    (P-30) runs without PyTorch, so it leaves the two forecasting jobs out."""
    from backend.pipeline import ProcessingPipeline

    def ingest(conn: sqlite3.Connection) -> None:
        ingest_once(source, conn, ProcessingPipeline(conn, thresholds))

    jobs = [
        (with_store(path, ingest), {"seconds": POLL_INTERVAL_S}),
        (
            with_store(path, lambda conn: detect_all(conn, devices, run=detect)),
            {"seconds": anomaly_every_s},
        ),
    ]
    if forecasting:
        jobs += [
            (
                with_store(path, lambda conn: forecast_all(conn, devices, run=forecast)),
                {"seconds": forecast_every_s},
            ),
            (with_store(path, lambda conn: retrain_all(conn, devices, run=retrain)), {"hours": 24}),
        ]
    return jobs


def main(argv: list[str] | None = None) -> None:
    from apscheduler.schedulers.blocking import BlockingScheduler
    from dotenv import load_dotenv

    from backend.ingest.source import FirebaseSource, create_app_from_env
    from backend.ml.anomaly.settings import load_anomaly_settings
    from backend.ml.forecast.settings import load_forecast_settings
    from backend.pipeline import ProcessingPipeline
    from backend.qc.thresholds import load_thresholds
    from backend.results import load_areas

    parser = argparse.ArgumentParser(description="JAL-DRISHTI ingestion worker (blueprint §4.4)")
    parser.add_argument("--once", action="store_true", help="run a single pass and exit")
    parser.add_argument("--resync", action="store_true", help="re-read the whole history once")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    path = store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    source = FirebaseSource(create_app_from_env())
    thresholds = load_thresholds()
    devices = [d for area in load_areas() for d in area.devices]
    with closing(store.connect(path)) as conn:  # the first pass, in this thread
        # calibrate, QC, chemistry -> readings_clean
        ingest_once(source, conn, ProcessingPipeline(conn, thresholds), full_resync=args.resync)
        detect_all(conn, devices)
        retrain_all(conn, devices)
        forecast_all(conn, devices)
    if args.once:
        return
    scheduler = BlockingScheduler()
    # F11/F12 every `anomaly.run_every_s` and F14 every `forecast.run_every_s` (config files).
    for job, interval in scheduled_jobs(
        path,
        source,
        thresholds,
        devices,
        anomaly_every_s=load_anomaly_settings().run_every_s,
        forecast_every_s=load_forecast_settings().run_every_s,
    ):
        scheduler.add_job(job, "interval", **interval)
    log.info("polling every %d s; Ctrl+C to stop", POLL_INTERVAL_S)
    scheduler.start()


if __name__ == "__main__":
    main()
