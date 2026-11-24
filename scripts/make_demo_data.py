"""Create a SYNTHETIC demo database for the dashboard (F09). Not real measurements (CLAUDE.md §8).

    python -m scripts.make_demo_data            # writes data/synthetic/demo.sqlite (3 days)
    python -m scripts.make_demo_data --days 30 --with-forecasts   # the full presentation demo

What it contains (one row per minute, device jd-node-01, times relative to the start):
* normal tap-like water: pH about 7.15, TDS about 250 ppm, clear, temperature 24-30 C over the day;
* hours 10-13:  an "acid discharge" (pH about 6.2  -> IS 10500 EXCEEDED);
* hours 15-17:  a "runoff" episode (relative turbidity about 24 %);
* hour 20:      one single-sample pH spike (caught by the Hampel filter);
* from hour 30: a "salt step" (TDS about 520-585 ppm -> PERMISSIBLE_ONLY).
Synthetic pH and TDS calibrations are stored so the WQI can be shown; their operator says SYNTHETIC.
The raw rows are then processed by the real pipeline, exactly like real data.
"""

from __future__ import annotations

import argparse
import asyncio
import math
import time
from pathlib import Path

import numpy as np

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.channels.base import DeliveryResult, DeliveryStatus
from backend.alerts.engine import process_device
from backend.alerts.settings import load_alert_settings
from backend.calibration.history import save_calibration
from backend.calibration.ph import fit_ph
from backend.calibration.tds import fit_tds, tds_polynomial_ppm
from backend.compliance.limits import load_limits
from backend.ingest.records import RawReading
from backend.ml.anomaly.events import run_detection
from backend.ml.forecast.models import DEMO_MODEL_DIR
from backend.ml.forecast.predict import make_forecasts
from backend.ml.forecast.settings import load_forecast_settings
from backend.ml.forecast.train import run_training
from backend.pipeline import ProcessingPipeline
from backend.qc.thresholds import load_thresholds
from backend.results import area_for_device, load_areas

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_PATH = REPO_ROOT / "data" / "synthetic" / "demo.sqlite"
DEVICE = "jd-node-01"
DEMO_OPERATOR = "SYNTHETIC DEMO (not a real calibration)"
STEP_S = 60
V_CLEAR_MV = 2500.0  # same placeholder as the firmware (P-18)
LONG_DEMO_DAYS = 3  # above this the demo uses the daily cycle and recent events (_long_demo_mv)
DETECTION_DAYS = 14  # F11 runs on at most this many recent days, to keep a long build quick
FORECAST_HOLDOUT_S = 86_400  # the last day is hidden from training (F14 "forecast vs actual")
ALERT_REPLAY_DAYS = 7  # a long demo replays the alert engine over its last week (S-41)
ALERT_STEP_S = 600  # ... every 10 minutes, as a worker checking new data would
# SYNTHETIC subscribers and test group: alerts are recorded, never sent (no Telegram).
DEMO_SUBSCRIBERS = (
    ("demo-resident-en", "en"),
    ("demo-resident-hi", "hi"),
    ("demo-resident-pa", "pa"),
)
DEMO_ADMINS = ("demo-admin",)
DEMO_TEST_GROUP = "demo-test-group"
# What the replay copies in, step by step, and the time column of each.
REPLAY_TABLES = (
    ("readings_raw", "ts"),
    ("readings_clean", "ts"),
    ("compliance", "ts"),
    ("wqi", "ts"),
)


def _event(hour: float, start: float, end: float) -> bool:
    return start <= hour < end


def _long_demo_mv(i: int, n: int, rng: np.random.Generator) -> tuple[float, float, float]:
    """(pH, TDS, turbidity) millivolts of a long demo: a daily cycle, so a forecast has something
    to learn, and scripted events near the end, so the recent time ranges have something to show.
    """
    hour = i * STEP_S / 3600
    left = (n - 1 - i) * STEP_S / 3600  # hours before the last reading
    day = 2 * math.pi * hour / 24
    ph_mv = 1250 + 12 * math.sin(day) + rng.normal(0, 1.5)
    tds_mv = 650 + 45 * math.sin(day - 1.0) + rng.normal(0, 1.5)
    turb_mv = 2480 + 6 * math.sin(day + 2.0) + rng.normal(0, 2.0)
    # Recurring events, so the part of the history a model trains on contains them too.
    if left <= 9 or hour % 96 >= 86:  # dissolved-salt episodes; the last is still going on
        tds_mv += 750
    if 57 < left <= 60 or hour % 216 < 3:  # acid discharge
        ph_mv += 170
    if 32 < left <= 34 or hour % 168 < 2:  # runoff
        turb_mv -= 580
    if i == n - 1 - 20 * 60:  # one-sample spike, 20 hours before the end
        ph_mv = 700.0
    return ph_mv, tds_mv, turb_mv


def _rows(
    start_ts: int, n: int, rng: np.random.Generator, long_demo: bool = False
) -> list[RawReading]:
    rows = []
    for i in range(n):
        ts = start_ts + STEP_S * i
        hour = i * STEP_S / 3600
        temp_c = (
            round((27 + 3 * math.sin(2 * math.pi * (hour - 9) / 24) + rng.normal(0, 0.05)) * 16)
            / 16
        )
        ph_mv = 1250 + rng.normal(0, 1.5)
        if _event(hour, 10, 13):  # acid discharge
            ph_mv = 1420 + rng.normal(0, 1.5)
        if abs(hour - 20) < 1e-9:  # one-sample spike
            ph_mv = 700.0
        tds_mv = (1400 if hour >= 30 else 650) + rng.normal(0, 1.5)  # salt step at hour 30
        turb_mv = (1900 if _event(hour, 15, 17) else 2480) + rng.normal(0, 2.0)  # runoff
        if long_demo:
            ph_mv, tds_mv, turb_mv = _long_demo_mv(i, n, rng)
        rows.append(
            RawReading(
                device_id=DEVICE,
                ts=ts,
                ph=-5.70 * ph_mv / 1000 + 12.73,  # what the firmware would send (initial equation)
                ph_mv=round(ph_mv, 1),
                tds_ppm=tds_polynomial_ppm(tds_mv, temp_c)[0],  # firmware value, uncorrected
                tds_mv=round(tds_mv, 1),
                temp_c=temp_c,
                turb_rel=100 * (V_CLEAR_MV - turb_mv) / V_CLEAR_MV,
                turb_mv=round(turb_mv, 1),
                quality_flag=0,
            )
        )
    return rows


def make_demo(
    path: Path = DEMO_PATH,
    days: int = 3,
    end_ts: int | None = None,
    seed: int = 7,
    forecasts: bool = False,
) -> int:
    """Build the demo database at `path` (replaced if it exists). Returns the number of rows.

    `forecasts=True` trains the real LSTM on all but the last day and forecasts through that day,
    so "forecast vs actual" compares predictions with readings the model never saw."""
    end_ts = end_ts if end_ts is not None else int(time.time()) // STEP_S * STEP_S
    n = days * 24 * 3600 // STEP_S
    start_ts = end_ts - STEP_S * (n - 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = store.connect(path)
    rows = _rows(start_ts, n, np.random.default_rng(seed), days > LONG_DEMO_DAYS)
    held_back = FORECAST_HOLDOUT_S // STEP_S if forecasts else 0
    store.insert_raw_readings(conn, rows[: n - held_back], ingested_at=end_ts)
    conn.commit()

    cal_ts = start_ts - 86_400
    ph_cal = fit_ph([(1800.0, 4.01), (1300.0, 6.86), (900.0, 9.18)], calibration_temp_c=25.0)
    save_calibration(conn, DEVICE, ph_cal, cal_ts, [{"note": "synthetic"}], DEMO_OPERATOR)
    tds_points = [(mv, 25.0, 1.1 * tds_polynomial_ppm(mv, 25.0)[0]) for mv in (300.0, 1500.0)]
    save_calibration(
        conn, DEVICE, fit_tds(tds_points), cal_ts, [{"note": "synthetic"}], DEMO_OPERATOR
    )

    pipeline = ProcessingPipeline(conn, load_thresholds())
    pipeline.process(DEVICE, 0)
    if forecasts:
        _train_on_all_but_the_last_day(conn, end_ts)
        store.insert_raw_readings(conn, rows[n - held_back :], ingested_at=end_ts)
        conn.commit()
        pipeline.process(DEVICE, 0)
    # F11/F12: detect events for each full day that has a day of baseline before it (oldest first).
    for days_back in range(min(days - 1, DETECTION_DAYS), -1, -1):
        run_detection(conn, DEVICE, end_ts - days_back * 86_400)
    if forecasts:
        _forecast_the_last_day(conn, end_ts)
    if days > LONG_DEMO_DAYS:
        conn.commit()
        _replay_alerts(conn, path, end_ts, min(days - 1, ALERT_REPLAY_DAYS))
    conn.close()
    return n


class RecordingChannel:
    """An alert channel that only counts messages: the demo never sends anything (CLAUDE.md §7)."""

    def __init__(self):
        self.sent = 0

    async def send(self, recipient_id: str, text: str, *, lang: str) -> DeliveryResult:
        self.sent += 1
        return DeliveryResult(DeliveryStatus.SENT, 1)


def _replay_alerts(conn, path: Path, end_ts: int, days: int) -> None:
    """Run the real alert engine (F10) as if the worker had checked every ALERT_STEP_S.

    The engine judges the newest reading in its database, so it runs on an in-memory copy that
    receives the processed readings, events and forecasts step by step, never a reading from its
    future. The alert log, the SYNTHETIC subscribers and any maintenance entries are then copied
    into the demo database. Test mode stays on: everything goes to a SYNTHETIC test group."""
    memory = store.connect(":memory:")
    memory.execute("ATTACH DATABASE ? AS src", (str(path),))
    memory.execute("INSERT INTO calibration_history SELECT * FROM src.calibration_history")
    start = end_ts - days * 86_400
    for table, column in REPLAY_TABLES:  # the history before the replay starts
        memory.execute(
            f"INSERT INTO {table} SELECT * FROM src.{table} WHERE {column} <= ?", (start,)
        )
    area = area_for_device(DEVICE, load_areas())
    for chat_id, language in DEMO_SUBSCRIBERS:
        subs.upsert_subscriber(
            memory, chat_id, area_id=area.area_id, language=language, consent_ts=start
        )
    thresholds = load_thresholds()
    settings = load_alert_settings(thresholds)
    channel = RecordingChannel()
    previous = start
    for now in range(start + ALERT_STEP_S, end_ts + 1, ALERT_STEP_S):
        for table, column in REPLAY_TABLES:
            memory.execute(
                f"INSERT INTO {table} SELECT * FROM src.{table} "
                f"WHERE {column} > ? AND {column} <= ?",
                (previous, now),
            )
        memory.execute(
            "INSERT INTO events SELECT * FROM src.events WHERE ts_end > ? AND ts_end <= ?",
            (previous, now),
        )
        memory.execute(
            "INSERT INTO forecasts SELECT * FROM src.forecasts WHERE made_at > ? AND made_at <= ?",
            (previous, now),
        )
        memory.commit()
        asyncio.run(
            process_device(
                memory,
                DEVICE,
                area,
                now,
                channel=channel,
                settings=settings,
                thresholds=thresholds,
                limits=load_limits(),
                admins=DEMO_ADMINS,
                test_group=DEMO_TEST_GROUP,
                source="synthetic",
                model_dir=DEMO_MODEL_DIR,
            )
        )
        previous = now
    for table in ("alerts_log", "subscribers", "maintenance_log"):
        rows = memory.execute(f"SELECT * FROM {table}").fetchall()
        if rows:
            marks = ", ".join("?" * len(rows[0]))
            conn.executemany(f"INSERT INTO {table} VALUES ({marks})", [tuple(r) for r in rows])
    conn.commit()
    memory.close()
    print(f"alerts replayed: {channel.sent} messages recorded, none sent")


def _train_on_all_but_the_last_day(conn, end_ts: int) -> None:
    results = run_training(
        conn,
        DEVICE,
        load_forecast_settings(),
        load_thresholds(),
        DEMO_MODEL_DIR,
        now_ts=end_ts - FORECAST_HOLDOUT_S,
        source="synthetic",
    )
    for target, outcome in results.items():
        print(f"{target}: {outcome if isinstance(outcome, str) else 'trained'}")


def _forecast_the_last_day(conn, end_ts: int) -> None:
    """Hourly through the held-back day, as the worker does, ending at the last reading."""
    settings = load_forecast_settings()
    thresholds = load_thresholds()
    for hours_back in range(FORECAST_HOLDOUT_S // 3600, -1, -1):
        make_forecasts(
            conn,
            DEVICE,
            end_ts - hours_back * 3600,
            settings,
            thresholds,
            DEMO_MODEL_DIR,
            source="synthetic",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the SYNTHETIC dashboard demo database")
    parser.add_argument("--days", type=int, default=3)
    parser.add_argument(
        "--with-forecasts",
        action="store_true",
        help="also train the LSTM and forecast the last day (use with --days 30; takes minutes)",
    )
    args = parser.parse_args()
    n = make_demo(days=args.days, forecasts=args.with_forecasts)
    print(f"wrote {n} SYNTHETIC rows to {DEMO_PATH.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
