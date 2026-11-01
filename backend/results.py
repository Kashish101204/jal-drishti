"""Building the structured result (F03 schema) for one device from the processed store.

This is the ONE function every output channel uses: the dashboard (F09), Telegram (F10),
GenAI (F16) and the PDF reports (F22). It does not decide anything itself. It collects what the
deterministic stages already produced:

* the reading: readings_clean (calibrated values, quality flag) + readings_raw (millivolts)
* derived chemistry: the stored F06 values, with their basis and limitation texts
* IS 10500 compliance: the F07 engine run on that reading (same inputs, same result as the stored
  compliance rows; the engine also supplies the notes the table has no column for)
* WQI: the F08 function, plus the 24 h rolling average from the wqi table
* window statistics over the last `window_s` seconds
The StructuredResult model then re-checks its own consistency (verdict = worst status,
numbers equal).
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from backend import store
from backend.chemistry.derived import Chemistry, derived_values
from backend.chemistry.settings import chemistry_settings
from backend.compliance.engine import assess
from backend.compliance.limits import Is10500Limits, load_limits
from backend.ml.forecast.settings import load_forecast_settings
from backend.qc.thresholds import load_thresholds
from backend.structured_result import (
    DataSource,
    Forecast,
    Parameter,
    ParameterStats,
    Reading,
    StructuredResult,
    TimeWindow,
)
from backend.wqi.index import compute_wqi, rolling_24h_average

AREAS_PATH = Path(__file__).resolve().parents[1] / "config" / "areas.json"
# Default window for statistics: the last 24 hours (matches the §6.2 rolling WQI average).
DEFAULT_WINDOW_S = 24 * 3600
STATS_FIELDS = ("ph", "tds_ppm", "temp_c", "turb_rel", "turb_ntu_est")


class NoDataError(LookupError):
    """There is no processed reading for this device (at or before the requested time)."""


@dataclass(frozen=True)
class Area:
    area_id: str
    name: str
    devices: tuple[str, ...]


def load_areas(path: Path = AREAS_PATH) -> list[Area]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return [Area(a["area_id"], a["name"], tuple(a["devices"])) for a in data["areas"]]


def area_for_device(device_id: str, areas: list[Area]) -> Area | None:
    return next((a for a in areas if device_id in a.devices), None)


def _window_stats(conn: sqlite3.Connection, device_id: str, start: int, end: int) -> list:
    stats = []
    for field in STATS_FIELDS:  # field names come from a fixed tuple, never from input
        row = conn.execute(
            f"SELECT COUNT({field}), MIN({field}), AVG({field}), MAX({field}) FROM readings_clean "
            "WHERE device_id = ? AND ts > ? AND ts <= ?",
            (device_id, start, end),
        ).fetchone()
        if row[0]:
            # AVG can differ from min/max by floating-point rounding when all values are equal
            mean = min(max(row[2], row[1]), row[3])
            stats.append(
                ParameterStats(parameter=field, n=row[0], min=row[1], mean=mean, max=row[3])
            )
    return stats


def latest_forecasts(conn: sqlite3.Connection, device_id: str, ts: int) -> tuple[Forecast, ...]:
    """F14: each parameter's newest forecast set made within `forecast.fresh_s` before the reading,
    at the scored horizons (1, 3 and 6 h) only. Empty when there is none."""
    thresholds = load_thresholds()
    if thresholds.forecast is None:
        return ()
    f = load_forecast_settings(thresholds)
    sets = store.latest_forecasts(conn, device_id, made_from=ts - f.fresh_s, made_to=ts + f.step_s)
    ahead = {h * 3600 for h in f.horizons_h}
    return tuple(fc for fc in sets if fc.target_ts - fc.made_at in ahead)


def build_structured_result(
    conn: sqlite3.Connection,
    device_id: str,
    *,
    source: DataSource | str,
    area_id: str,
    at_ts: int | None = None,
    window_s: int = DEFAULT_WINDOW_S,
    limits: Is10500Limits | None = None,
    now_ts: int | None = None,
) -> StructuredResult:
    """The structured result for the newest reading at or before `at_ts` (default: the newest)."""
    limits = limits if limits is not None else load_limits()
    clean = conn.execute(
        "SELECT * FROM readings_clean WHERE device_id = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
        (device_id, at_ts if at_ts is not None else 2**62),
    ).fetchone()
    if clean is None:
        raise NoDataError(f"no processed reading for {device_id}")
    raw = conn.execute(
        "SELECT ph_mv, tds_mv, turb_mv FROM readings_raw WHERE device_id = ? AND ts = ?",
        (device_id, clean["ts"]),
    ).fetchone()

    ts, flag = clean["ts"], clean["quality_flag"]
    reading = Reading(
        ts=ts,
        ph=clean["ph"],
        ph_mv=raw["ph_mv"] if raw else None,
        tds_ppm=clean["tds_ppm"],
        tds_mv=raw["tds_mv"] if raw else None,
        temp_c=clean["temp_c"],
        turb_rel=clean["turb_rel"],
        turb_mv=raw["turb_mv"] if raw else None,
        turb_ntu_est=clean["turb_ntu_est"],
        quality_flag=flag,
    )
    outcome = assess(clean["ph"], clean["tds_ppm"], clean["turb_ntu_est"], flag, limits)
    chem = Chemistry(clean["ec_us_cm"], clean["salinity_ppt"], clean["do_sat_mg_l"])
    derived = derived_values(chem, clean["temp_c"], flag, chemistry_settings().ec_tds_factor)

    wqi = compute_wqi(
        {
            Parameter.PH: clean["ph"],
            Parameter.TDS: clean["tds_ppm"],
            Parameter.TURBIDITY: clean["turb_ntu_est"],
        },
        flag,
        limits,
    )
    if wqi.computable:
        wqi = wqi.model_copy(update={"rolling_24h_avg": rolling_24h_average(conn, device_id, ts)})

    start = max(0, ts - window_s)
    oldest = conn.execute(
        "SELECT MIN(ts) FROM readings_clean WHERE device_id = ? AND ts > ? AND ts <= ?",
        (device_id, start, ts),
    ).fetchone()[0]
    return StructuredResult(
        source=source,
        device_id=device_id,
        area_id=area_id,
        generated_at=now_ts if now_ts is not None else int(time.time()),
        window=TimeWindow(start_ts=oldest, end_ts=ts),
        reading=reading,
        window_stats=tuple(_window_stats(conn, device_id, start, ts)),
        derived=tuple(derived),
        limits_version=outcome.limits_version,
        compliance=outcome.rows,
        verdict=outcome.verdict,
        not_assessed=outcome.not_assessed,
        wqi=wqi,
        # F11/F12 events overlapping the window (empty until detection has run).
        events=tuple(store.events_between(conn, device_id, oldest, ts)),
        # F14 forecasts: predictions, kept apart from the measurements; never change the verdict.
        forecasts=latest_forecasts(conn, device_id, ts),
    )
