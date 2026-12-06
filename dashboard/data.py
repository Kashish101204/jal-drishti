"""Data functions behind the dashboard pages (F09). Pure reads from the processed store, tested on
their own. Times are stored as UTC epoch seconds and shown in IST (project rules §6).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from backend import store
from backend.compliance.limits import Is10500Limits
from backend.ml.classify.rules import class_counts, class_series
from backend.qc.flags import fault_flagged
from backend.qc.health import DailyHealth, daily_flagged_fraction
from backend.structured_result import Parameter, Verdict
from backend.wqi.index import IDEAL_VALUE, standard_value, sub_index

IST = timezone(timedelta(hours=5, minutes=30))
SECONDS_PER_DAY = 86_400

# Display settings only; none of these touches a measurement or a verdict.
CHART_MAX_POINTS = 1500  # a browser draws this many smoothly; 30 days of minutes would be 43 200
GAP_BREAK_STEPS = 5  # a pause this many times the usual step breaks the chart line
ACTIVITY_LIMIT = 12  # lines in the recent-activity list
ACTIVITY_WINDOW_S = 7 * SECONDS_PER_DAY  # how far back it looks for verdict changes and events
SUMMARY_FIELDS = {  # field -> its QC flag column (set by load_series)
    "ph": "ph_flagged",
    "tds_ppm": "tds_flagged",
    "turb_ntu_est": "turb_flagged",
    "turb_rel": "turb_flagged",
    "temp_c": "temp_flagged",
}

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
                "made_at": f.made_at,
                "target_ts": f.target_ts,
            }
            for f in rows
        ],
        columns=[
            "parameter",
            "time",
            "yhat",
            "low",
            "high",
            "model_version",
            "made_at",
            "target_ts",
        ],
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


def link_state(last_ts: int | None, now_ts: int, gap_s: int, source: str) -> str:
    """Status of a link, from a timestamp only: "demo", "no_data", "online" or "offline".

    A demo database has no device behind it, so it never reports one as connected. `gap_s` is the
    same limit the alert engine uses for a data gap (`alerts.data_gap_s`)."""
    if source != "real":
        return "demo"
    if last_ts is None:
        return "no_data"
    return "online" if now_ts - last_ts <= gap_s else "offline"


@dataclass(frozen=True)
class DeviceLink:
    last_reading_ts: int | None  # when the node took its newest reading
    last_ingested_ts: int | None  # when the backend last stored a record from Firebase
    readings: int


def device_link(conn: sqlite3.Connection, device_id: str) -> DeviceLink:
    row = conn.execute(
        "SELECT MAX(ts), MAX(ingested_at), COUNT(*) FROM readings_raw WHERE device_id = ?",
        (device_id,),
    ).fetchone()
    return DeviceLink(row[0], row[1], row[2])


def thin_series(df: pd.DataFrame, field: str, max_points: int = CHART_MAX_POINTS) -> pd.DataFrame:
    """At most `max_points` rows for drawing: the lowest and highest real reading of each equal
    slice. Nothing is averaged, so every point on a chart was measured and spikes stay visible."""
    if len(df) <= max_points:
        return df
    slices = np.arange(len(df)) * (max_points // 2) // len(df)
    values = df[field].reset_index(drop=True)
    grouped = values.dropna().groupby(slices[values.notna().to_numpy()])
    keep = sorted(set(grouped.idxmin()) | set(grouped.idxmax()))
    return df.iloc[keep]


def break_gaps(df: pd.DataFrame, field: str) -> pd.DataFrame:
    """Put an empty row in each long gap, so a chart breaks its line there instead of joining the
    two sides as if readings had been taken in between."""
    if len(df) < 3:
        return df
    steps = df["ts"].diff()
    limit = steps.median() * GAP_BREAK_STEPS
    at = df.index[steps > limit]
    if len(at) == 0:
        return df
    breaks = df.loc[at].copy()
    breaks[field] = np.nan
    breaks["ts"] = breaks["ts"] - 1  # sorts just before the reading after the gap
    breaks["time"] = breaks["time"] - pd.Timedelta(seconds=1)
    return pd.concat([df, breaks]).sort_values("ts")


def change_since(df: pd.DataFrame, field: str, window_s: int) -> float | None:
    """Newest value minus the newest value at least `window_s` older, or None without both."""
    known = df.dropna(subset=[field])
    if known.empty:
        return None
    newest = known.iloc[-1]
    earlier = known[known["ts"] <= newest["ts"] - window_s]
    if earlier.empty:
        return None
    return float(newest[field] - earlier.iloc[-1][field])


@dataclass(frozen=True)
class Contribution:
    parameter: Parameter
    value: float
    sub_index: float  # Qi
    weight: float  # Wi
    points: float  # Qi x Wi / sum(Wi): this parameter's share of the WQI value


def wqi_contributions(
    values: dict[Parameter, float | None],
    used: tuple[Parameter, ...],
    limits: Is10500Limits,
) -> list[Contribution]:
    """How each parameter makes up the WQI, for display only. Built from the F08 functions and the
    §6.2 formula; the WQI itself is still computed only by `compute_wqi` (a test checks they agree).
    """
    if not used:
        return []
    si = {p: standard_value(p, limits) for p in used}
    k = 1.0 / sum(1.0 / s for s in si.values())
    rows = []
    for p in used:
        q = sub_index(values[p], IDEAL_VALUE[p], si[p])
        w = k / si[p]
        rows.append(Contribution(p, values[p], q, w, q * w))
    return rows


def parameter_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Min, mean, max and spread per parameter, leaving out readings flagged by QC (§5.2)."""
    rows = []
    for field, flag in SUMMARY_FIELDS.items():
        if df.empty or df[field].notna().sum() == 0:
            continue
        flagged = df[flag]
        good = df.loc[~flagged, field].dropna()
        if good.empty:
            continue
        rows.append(
            {
                "parameter": field,
                "readings": len(good),
                "flagged": int(flagged.sum()),
                "min": good.min(),
                "mean": good.mean(),
                "max": good.max(),
                "std": good.std() if len(good) > 1 else 0.0,
            }
        )
    return pd.DataFrame(rows)


def correlation_matrix(df: pd.DataFrame, fields: list[str], min_points: int) -> pd.DataFrame:
    """Pearson correlation of the fields that have data; empty below `min_points` readings."""
    usable = [f for f in fields if df[f].notna().sum() >= min_points and df[f].std() > 0]
    if len(usable) < 2:
        return pd.DataFrame()
    return df[usable].corr()


@dataclass(frozen=True)
class Activity:
    ts: int
    kind: str  # reading | verdict | event | alert | stored | calibration | maintenance
    detail: str


def recent_activity(
    conn: sqlite3.Connection, device_id: str, end_ts: int, limit: int = ACTIVITY_LIMIT
) -> list[Activity]:
    """Real records of what happened, newest first. Nothing here is written for display only."""
    items: list[Activity] = []
    latest = conn.execute(
        "SELECT ts, overall_verdict FROM compliance WHERE device_id = ? ORDER BY ts DESC LIMIT 1",
        (device_id,),
    ).fetchone()
    if latest:
        items.append(Activity(latest[0], "reading", latest[1]))
    # Only when the verdict changed: one line per reading would hide everything else.
    changes = conn.execute(
        "SELECT ts, v FROM (SELECT ts, overall_verdict AS v, "
        "LAG(overall_verdict) OVER (ORDER BY ts) AS before FROM "
        "(SELECT ts, overall_verdict FROM compliance WHERE device_id = ? AND ts > ? GROUP BY ts)) "
        "WHERE before IS NOT NULL AND v <> before ORDER BY ts DESC LIMIT ?",
        (device_id, end_ts - ACTIVITY_WINDOW_S, limit),
    ).fetchall()
    items += [Activity(r[0], "verdict", r[1]) for r in changes]
    for e in store.events_between(conn, device_id, end_ts - ACTIVITY_WINDOW_S, end_ts, limit=limit):
        items.append(Activity(e.ts_start, "event", ", ".join(e.parameters)))
    alerts = conn.execute(
        "SELECT ts, severity, rule_id FROM alerts_log WHERE device_id = ? "
        "ORDER BY ts DESC LIMIT ?",
        (device_id, limit),
    ).fetchall()
    items += [Activity(r[0], "alert", f"{r[1]}: {r[2]}") for r in alerts]
    stored = conn.execute(
        "SELECT ingested_at, COUNT(*) FROM readings_raw WHERE device_id = ? "
        "GROUP BY ingested_at ORDER BY ingested_at DESC LIMIT ?",
        (device_id, limit),
    ).fetchall()
    items += [Activity(r[0], "stored", str(r[1])) for r in stored]
    calibrations = conn.execute(
        "SELECT ts, parameter FROM calibration_history WHERE device_id = ? ORDER BY ts DESC "
        "LIMIT ?",
        (device_id, limit),
    ).fetchall()
    items += [Activity(r[0], "calibration", r[1]) for r in calibrations]
    maintenance = conn.execute(
        "SELECT ts, sensor, status FROM maintenance_log WHERE device_id = ? ORDER BY ts DESC "
        "LIMIT ?",
        (device_id, limit),
    ).fetchall()
    items += [Activity(r[0], "maintenance", f"{r[1]}: {r[2]}") for r in maintenance]
    items.sort(key=lambda a: a.ts, reverse=True)
    return items[:limit]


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
            # A sensor fault has no size: shown as a blank cell, not "None".
            "size (baseline SDs)": "" if e.magnitude is None else f"{e.magnitude:.1f}",
            "likely cause": e.cause_category or "none named",
            "confidence": e.cause_confidence.value if e.cause_confidence else "",
            "explanation": e.explanation or "",
        }
        for e in reversed(events)
    ]
    return pd.DataFrame(rows)
