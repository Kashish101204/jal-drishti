"""Data functions behind the dashboard pages (F09). Pure reads from the processed store, tested on
their own. Times are stored as UTC epoch seconds and shown in IST (CLAUDE.md §6).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta, timezone

import pandas as pd

from backend import store
from backend.compliance.limits import Is10500Limits
from backend.ml.classify.rules import class_counts, class_series
from backend.qc.flags import fault_flagged
from backend.qc.health import DailyHealth, daily_flagged_fraction
from backend.structured_result import Verdict

IST = timezone(timedelta(hours=5, minutes=30))
SECONDS_PER_DAY = 86_400

# Colour and label for the verdict badge. Never green-for-"safe": the badge names the verdict only.
VERDICT_STYLE: dict[Verdict, tuple[str, str]] = {
    Verdict.ACCEPTABLE: ("#1b7f3b", "ACCEPTABLE"),
    Verdict.PERMISSIBLE_ONLY: ("#b26a00", "PERMISSIBLE ONLY"),
    Verdict.EXCEEDED: ("#b3261e", "EXCEEDED"),
    Verdict.NOT_ASSESSABLE: ("#5f6368", "NOT ASSESSABLE"),
}

# Which IS 10500 parameter (and unit) each plotted field belongs to.
_LIMIT_PARAMETER = {"ph": "ph", "tds_ppm": "tds", "turb_ntu_est": "turbidity"}

_RAW_COLUMNS = (
    "device_id, ts, ph, ph_mv, tds_ppm, tds_mv, temp_c, turb_rel, turb_mv, "
    "quality_flag, ingested_at"
)
_CLEAN_COLUMNS = (
    "c.device_id, c.ts, c.ph, c.tds_ppm, c.ec_us_cm, c.salinity_ppt, c.temp_c, c.turb_rel, "
    "c.turb_ntu_est, c.do_sat_mg_l, c.quality_flag"
)


def ist_text(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).astimezone(IST).strftime("%d %b %Y, %H:%M IST")


def ist_datetime(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, UTC).astimezone(IST)


def devices(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT DISTINCT device_id FROM readings_clean ORDER BY 1")]


def latest_ts(conn: sqlite3.Connection, device_id: str) -> int | None:
    return conn.execute(
        "SELECT MAX(ts) FROM readings_clean WHERE device_id = ?", (device_id,)
    ).fetchone()[0]


def latest_forecast_frame(
    conn: sqlite3.Connection, device_id: str, end_ts: int, fresh_s: int, step_s: int
) -> pd.DataFrame:
    """F14: each parameter's newest forecast set made within `fresh_s` before `end_ts`."""
    rows = store.latest_forecasts(
        conn, device_id, made_from=end_ts - fresh_s, made_to=end_ts + step_s
    )
    return pd.DataFrame(
        [
            {
                "parameter": f.parameter.value,
                "time": ist_datetime(f.target_ts),
                "yhat": f.yhat,
                "low": f.yhat_lower,
                "high": f.yhat_upper,
                "model_version": f.model_version,
            }
            for f in rows
        ],
        columns=["parameter", "time", "yhat", "low", "high", "model_version"],
    )


def past_forecast_frame(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int, hours_ahead: int
) -> pd.DataFrame:
    """F14 "forecast vs actual" (§7.4): what was forecast `hours_ahead` before each time."""
    rows = conn.execute(
        "SELECT parameter, target_ts, yhat FROM forecasts WHERE device_id = ? AND target_ts >= ? "
        "AND target_ts <= ? AND target_ts - made_at = ? ORDER BY parameter, target_ts",
        (device_id, start_ts, end_ts, hours_ahead * 3600),
    ).fetchall()
    return pd.DataFrame(
        [
            {"parameter": r["parameter"], "time": ist_datetime(r["target_ts"]), "yhat": r["yhat"]}
            for r in rows
        ],
        columns=["parameter", "time", "yhat"],
    )


def _clean_query(start_ts: int, end_ts: int) -> tuple[str, tuple]:
    sql = (
        f"SELECT {_CLEAN_COLUMNS}, "
        "(SELECT overall_verdict FROM compliance x WHERE x.device_id = c.device_id AND x.ts = c.ts "
        " LIMIT 1) AS verdict, w.wqi AS wqi "
        "FROM readings_clean c LEFT JOIN wqi w ON w.device_id = c.device_id AND w.ts = c.ts "
        "WHERE c.device_id = ? AND c.ts > ? AND c.ts <= ? ORDER BY c.ts"
    )
    return sql, (start_ts, end_ts)


def load_series(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int
) -> pd.DataFrame:
    """Clean readings in (start_ts, end_ts] with verdict, WQI, IST time and per-sensor faults."""
    sql, (start, end) = _clean_query(start_ts, end_ts)
    df = pd.read_sql_query(sql, conn, params=(device_id, start, end))
    df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(IST)
    # Fault marks only: "TDS uncorrected" is a calibration status, not a sensor fault (F05).
    for name, sensor in [
        ("ph", "ph"),
        ("tds", "tds"),
        ("turb", "turbidity"),
        ("temp", "temperature"),
    ]:
        df[f"{name}_flagged"] = [fault_flagged(int(f), sensor) for f in df["quality_flag"]]
    return df


def raw_vs_clean(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int
) -> pd.DataFrame:
    """Firmware values next to the backend's calibrated values (the §10.1 'raw vs cleaned' view)."""
    df = pd.read_sql_query(
        "SELECT r.ts, r.ph AS ph_firmware, c.ph AS ph_calibrated, r.tds_ppm AS tds_firmware, "
        "c.tds_ppm AS tds_calibrated FROM readings_raw r JOIN readings_clean c "
        "ON c.device_id = r.device_id AND c.ts = r.ts "
        "WHERE r.device_id = ? AND r.ts > ? AND r.ts <= ? ORDER BY r.ts",
        conn,
        params=(device_id, start_ts, end_ts),
    )
    df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(IST)
    return df


def limit_lines(field: str, limits: Is10500Limits) -> list[tuple[float, str]]:
    """IS 10500 lines for a chart of `field`. Relative turbidity and temperature have none."""
    parameter = _LIMIT_PARAMETER.get(field)
    if parameter is None:
        return []
    lim = limits.parameters[parameter]
    lines = []
    if lim.acceptable.min is not None:
        lines.append((lim.acceptable.min, "acceptable min"))
    if lim.acceptable.max is not None:
        lines.append((lim.acceptable.max, "acceptable max"))
    if lim.permissible is not None and lim.permissible.max is not None:
        if lim.permissible.max != lim.acceptable.max:
            lines.append((lim.permissible.max, "permissible max"))
    return lines


def export_csv(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int, kind: str
) -> str:
    """CSV of raw (as received) or clean (calibrated + QC + verdict) rows, plus IST time."""
    if kind == "raw":
        df = pd.read_sql_query(
            f"SELECT {_RAW_COLUMNS} FROM readings_raw WHERE device_id = ? AND ts > ? AND ts <= ? "
            "ORDER BY ts",
            conn,
            params=(device_id, start_ts, end_ts),
        )
    elif kind == "clean":
        sql, (start, end) = _clean_query(start_ts, end_ts)
        df = pd.read_sql_query(sql, conn, params=(device_id, start, end))
    else:
        raise ValueError("kind must be 'raw' or 'clean'")
    df["time_ist"] = [ist_text(int(t)) for t in df["ts"]]
    return df.to_csv(index=False)


def health_for_day(
    conn: sqlite3.Connection, device_id: str, at_ts: int, day_utc_offset_s: int
) -> list[DailyHealth]:
    """Flagged fraction per sensor for the local calendar day containing `at_ts` (§5.2)."""
    day_start = (at_ts + day_utc_offset_s) // SECONDS_PER_DAY * SECONDS_PER_DAY - day_utc_offset_s
    rows = conn.execute(
        "SELECT ts, quality_flag FROM readings_clean WHERE device_id = ? AND ts >= ? AND ts < ?",
        (device_id, day_start, day_start + SECONDS_PER_DAY),
    ).fetchall()
    return daily_flagged_fraction([r[0] for r in rows], [r[1] for r in rows], day_utc_offset_s)


def calibration_history(conn: sqlite3.Connection, device_id: str) -> pd.DataFrame:
    df = pd.read_sql_query(
        "SELECT parameter, ts, operator, coefficients, reference_values FROM calibration_history "
        "WHERE device_id = ? ORDER BY ts DESC",
        conn,
        params=(device_id,),
    )
    df["time"] = [ist_text(int(t)) for t in df["ts"]]
    return df


def class_distribution(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int
) -> pd.DataFrame:
    """Readings per rule-based class (F13, P-22) in (start_ts, end_ts]."""
    counts = class_counts(class_series(conn, device_id, start_ts, end_ts))
    return pd.DataFrame({"class": list(counts), "readings": list(counts.values())})


def alert_history(conn: sqlite3.Connection, since_ts: int, limit: int = 200) -> pd.DataFrame:
    """Recent alerts_log rows (F10), newest first. Counts only: no chat IDs (§4.3)."""
    rows = conn.execute(
        "SELECT ts, device_id, severity, rule_id, recipients, delivered, failed FROM alerts_log "
        "WHERE ts >= ? ORDER BY ts DESC, id DESC LIMIT ?",
        (since_ts, limit),
    ).fetchall()
    columns = ["ts", "device", "severity", "rule", "recipients", "delivered", "failed"]
    df = pd.DataFrame([tuple(r) for r in rows], columns=columns)
    df.insert(0, "time (IST)", [ist_text(int(t)) for t in df["ts"]])
    return df.drop(columns="ts")


def events_table(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int
) -> pd.DataFrame:
    """F11 events with their F12 likely cause, newest first, for the Analytics page."""
    events = store.events_between(conn, device_id, start_ts, end_ts, limit=200)
    rows = [
        {
            "from (IST)": ist_text(e.ts_start),
            "to (IST)": ist_text(e.ts_end),
            "type": e.type.value,
            "parameters": ", ".join(e.parameters),
            "severity": e.severity or "",
            "size (baseline SDs)": e.magnitude,
            "likely cause": e.cause_category or "none named",
            "confidence": e.cause_confidence.value if e.cause_confidence else "",
            "explanation": e.explanation or "",
        }
        for e in reversed(events)
    ]
    return pd.DataFrame(rows)
