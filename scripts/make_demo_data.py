"""Create a SYNTHETIC demo database for the dashboard (F09). Not real measurements (CLAUDE.md §8).

    python -m scripts.make_demo_data            # writes data/synthetic/demo.sqlite (3 days)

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
import math
import time
from pathlib import Path

import numpy as np

from backend import store
from backend.calibration.history import save_calibration
from backend.calibration.ph import fit_ph
from backend.calibration.tds import fit_tds, tds_polynomial_ppm
from backend.ingest.records import RawReading
from backend.ml.anomaly.events import run_detection
from backend.pipeline import ProcessingPipeline
from backend.qc.thresholds import load_thresholds

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_PATH = REPO_ROOT / "data" / "synthetic" / "demo.sqlite"
DEVICE = "jd-node-01"
DEMO_OPERATOR = "SYNTHETIC DEMO (not a real calibration)"
STEP_S = 60
V_CLEAR_MV = 2500.0  # same placeholder as the firmware (P-18)


def _event(hour: float, start: float, end: float) -> bool:
    return start <= hour < end


def _rows(start_ts: int, n: int, rng: np.random.Generator) -> list[RawReading]:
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
    path: Path = DEMO_PATH, days: int = 3, end_ts: int | None = None, seed: int = 7
) -> int:
    """Build the demo database at `path` (replaced if it exists). Returns the number of rows."""
    end_ts = end_ts if end_ts is not None else int(time.time()) // STEP_S * STEP_S
    n = days * 24 * 3600 // STEP_S
    start_ts = end_ts - STEP_S * (n - 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = store.connect(path)
    store.insert_raw_readings(
        conn, _rows(start_ts, n, np.random.default_rng(seed)), ingested_at=end_ts
    )
    conn.commit()

    cal_ts = start_ts - 86_400
    ph_cal = fit_ph([(1800.0, 4.01), (1300.0, 6.86), (900.0, 9.18)], calibration_temp_c=25.0)
    save_calibration(conn, DEVICE, ph_cal, cal_ts, [{"note": "synthetic"}], DEMO_OPERATOR)
    tds_points = [(mv, 25.0, 1.1 * tds_polynomial_ppm(mv, 25.0)[0]) for mv in (300.0, 1500.0)]
    save_calibration(
        conn, DEVICE, fit_tds(tds_points), cal_ts, [{"note": "synthetic"}], DEMO_OPERATOR
    )

    ProcessingPipeline(conn, load_thresholds()).process(DEVICE, 0)
    # F11/F12: detect events for each full day that has a day of baseline before it (oldest first).
    for window_end in (end_ts - 86_400, end_ts):
        run_detection(conn, DEVICE, window_end)
    conn.close()
    return n


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the SYNTHETIC dashboard demo database")
    parser.add_argument("--days", type=int, default=3)
    args = parser.parse_args()
    n = make_demo(days=args.days)
    print(f"wrote {n} SYNTHETIC rows to {DEMO_PATH.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
