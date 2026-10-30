"""Processing pipeline: raw -> calibration -> QC -> chemistry -> IS 10500 -> WQI (F04-F08).

The ingestion worker calls `process(device_id, from_ts)` after storing new raw rows (blueprint §2).
Results go to the readings_clean, compliance and wqi tables.

Which rows are recomputed? The Hampel check uses a CENTRED window, so new rows also change the
spike flags of up to window//2 rows just before them. Flatline and rate-of-change look backwards.
So we:
  1. load `context + half` raw rows before from_ts (enough history for every check),
  2. load every raw row from from_ts onward,
  3. calibrate and QC the whole stretch,
  4. write only the rows from `half` rows before from_ts onward.
Older rows are left exactly as they were. With from_ts = 0 everything is recomputed, which is what
to do after saving a new calibration (§1.2: recalibration without reflashing).

Run:  python -m backend.pipeline --device jd-node-01 --from 0
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3

from backend import store
from backend.calibration.apply import calibrate_reading
from backend.calibration.history import calibration_set_for
from backend.chemistry.derived import derive_chemistry
from backend.chemistry.settings import chemistry_settings
from backend.compliance.engine import assess
from backend.compliance.limits import Is10500Limits, load_limits
from backend.qc.run import run_qc
from backend.qc.thresholds import Thresholds, load_thresholds
from backend.structured_result import Parameter
from backend.wqi.index import compute_wqi

log = logging.getLogger("jal_drishti.pipeline")


class ProcessingPipeline:
    """Implements the ingestion worker's Pipeline interface (backend/ingest/worker.py)."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        thresholds: Thresholds,
        limits: Is10500Limits | None = None,
    ) -> None:
        self.conn = conn
        self.th = thresholds
        self.limits = limits if limits is not None else load_limits()

    def process(self, device_id: str, from_ts: int) -> int:
        """Recompute readings_clean for `device_id` from `from_ts`. Returns rows written."""
        half = self.th.hampel.window // 2
        context = max(self.th.hampel.window, self.th.flatline.samples)
        before = store.raw_readings_before(self.conn, device_id, from_ts, context + half)
        after = store.raw_readings_from(self.conn, device_id, from_ts)
        if not after:
            return 0

        rows = before + after
        calibrated = [
            calibrate_reading(raw, calibration_set_for(self.conn, device_id, raw.ts))
            for raw in rows
        ]
        flags = run_qc(calibrated, self.th)

        k = chemistry_settings().ec_tds_factor
        write_from = max(0, len(before) - half)
        for reading, flag in zip(calibrated[write_from:], flags[write_from:], strict=True):
            chem = derive_chemistry(reading.tds_ppm, reading.temp_c, flag, k)  # §5.3, after QC
            store.upsert_clean_reading(
                self.conn,
                device_id=reading.device_id,
                ts=reading.ts,
                ph=reading.ph,
                tds_ppm=reading.tds_ppm,
                temp_c=reading.temp_c,
                turb_rel=reading.turb_rel,
                turb_ntu_est=reading.turb_ntu_est,
                quality_flag=flag,
                ec_us_cm=chem.ec_us_cm,
                salinity_ppt=chem.salinity_ppt,
                do_sat_mg_l=chem.do_sat_mg_l,
            )
            outcome = assess(reading.ph, reading.tds_ppm, reading.turb_ntu_est, flag, self.limits)
            store.upsert_compliance(
                self.conn, reading.device_id, reading.ts, outcome.rows, outcome.verdict.value
            )
            wqi = compute_wqi(
                {
                    Parameter.PH: reading.ph,
                    Parameter.TDS: reading.tds_ppm,
                    Parameter.TURBIDITY: reading.turb_ntu_est,
                },
                flag,
                self.limits,
            )
            store.upsert_wqi(
                self.conn,
                reading.device_id,
                reading.ts,
                wqi.value,
                wqi.wqi_class.value if wqi.wqi_class else None,
            )
        self.conn.commit()
        written = len(rows) - write_from
        log.info("%s: wrote %d clean rows from ts=%d", device_id, written, rows[write_from].ts)
        return written


def main(argv: list[str] | None = None) -> None:
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(
        description="Recompute readings_clean (e.g. after calibration)"
    )
    parser.add_argument("--device", required=True)
    parser.add_argument("--from", dest="from_ts", type=int, default=0, help="epoch s (0 = all)")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.db:
        db_path = args.db
    else:
        load_dotenv()
        db_path = store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    conn = store.connect(db_path)
    written = ProcessingPipeline(conn, load_thresholds()).process(args.device, args.from_ts)
    print(f"{args.device}: {written} clean rows written")


if __name__ == "__main__":
    main()
