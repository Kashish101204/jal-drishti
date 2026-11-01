"""SQLite processed store (F02, blueprint §4.2).

Holds every §4.2 table plus readings_raw (P-3, decisions.md D-020). Column names carry their
units, matching the structured result (P-4, D-021). Allowed values for statuses, verdicts and
event types are taken from backend/structured_result.py, so the database and the schema can
never disagree.

`connect()` creates any missing tables, so it is safe to call on every start-up.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from backend.ingest.records import RawReading
from backend.structured_result import (
    ComplianceRow,
    Event,
    EventType,
    Forecast,
    Parameter,
    ParameterStatus,
    Verdict,
)

# Stored in PRAGMA user_version. Bump it (and add a migration) when a table changes.
# 2 (P-25, F20): maintenance_log added; the CREATE TABLE IF NOT EXISTS below upgrades older
# stores when they are opened, so no other migration is needed.
DB_SCHEMA_VERSION = 2


def _one_of(values: Iterable[str]) -> str:
    """SQL list for a CHECK constraint, e.g. ('a', 'b')."""
    return "(" + ", ".join(f"'{v}'" for v in values) + ")"


PARAMETERS = _one_of(p.value for p in Parameter)
STATUSES = _one_of(s.value for s in ParameterStatus)
VERDICTS = _one_of(v.value for v in Verdict)
EVENT_TYPES = _one_of(e.value for e in EventType)

SCHEMA_SQL = f"""
-- P-3: mirror of Firebase /readings, exactly as the firmware sent it (no calibration).
CREATE TABLE IF NOT EXISTS readings_raw (
    device_id    TEXT    NOT NULL,
    ts           INTEGER NOT NULL,              -- UTC epoch seconds
    ph           REAL,                          -- firmware-converted pH
    ph_mv        REAL,
    tds_ppm      REAL,                          -- firmware TDS, uncorrected
    tds_mv       REAL,
    temp_c       REAL,
    turb_rel     REAL,                          -- relative turbidity, percent
    turb_mv      REAL,
    quality_flag INTEGER NOT NULL CHECK (quality_flag >= 0),
    ingested_at  INTEGER NOT NULL,              -- when the backend received it
    PRIMARY KEY (device_id, ts)                 -- dedup by (device_id, ts), §4.4
);

-- §4.2: calibrated and QC-checked readings. Filled by F04/F05, never by ingestion.
CREATE TABLE IF NOT EXISTS readings_clean (
    device_id    TEXT    NOT NULL,
    ts           INTEGER NOT NULL,
    ph           REAL,
    tds_ppm      REAL,
    ec_us_cm     REAL,
    salinity_ppt REAL,
    temp_c       REAL,
    turb_rel     REAL,
    turb_ntu_est REAL,
    do_sat_mg_l  REAL,
    quality_flag INTEGER NOT NULL CHECK (quality_flag >= 0),
    PRIMARY KEY (device_id, ts)
);

CREATE TABLE IF NOT EXISTS compliance (
    device_id         TEXT    NOT NULL,
    ts                INTEGER NOT NULL,
    parameter         TEXT    NOT NULL CHECK (parameter IN {PARAMETERS}),
    value             REAL,
    status            TEXT    NOT NULL CHECK (status IN {STATUSES}),
    limit_acceptable  TEXT,                     -- JSON {{"min": .., "max": ..}}
    limit_permissible TEXT,                     -- JSON, NULL = no relaxation
    overall_verdict   TEXT    NOT NULL CHECK (overall_verdict IN {VERDICTS}),
    PRIMARY KEY (device_id, ts, parameter)
);

CREATE TABLE IF NOT EXISTS wqi (
    device_id TEXT    NOT NULL,
    ts        INTEGER NOT NULL,
    wqi       REAL,
    wqi_class TEXT,
    PRIMARY KEY (device_id, ts)
);

-- §4.2 columns plus magnitude, parameters and the rule-based cause hint named in §7.1.
CREATE TABLE IF NOT EXISTS events (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id        TEXT    NOT NULL,
    ts_start         INTEGER NOT NULL,
    ts_end           INTEGER NOT NULL,
    type             TEXT    NOT NULL CHECK (type IN {EVENT_TYPES}),
    severity         TEXT,
    magnitude        REAL,
    parameters       TEXT,                      -- JSON list
    cause_category   TEXT,
    cause_confidence TEXT,
    explanation      TEXT,
    CHECK (ts_end >= ts_start)
);

-- §4.2 columns plus the error band (§8.3 get_forecast "with error bar").
CREATE TABLE IF NOT EXISTS forecasts (
    device_id     TEXT    NOT NULL,
    made_at       INTEGER NOT NULL,
    target_ts     INTEGER NOT NULL,
    parameter     TEXT    NOT NULL CHECK (parameter IN {PARAMETERS}),
    yhat          REAL    NOT NULL,
    yhat_lower    REAL,
    yhat_upper    REAL,
    model_version TEXT    NOT NULL,
    PRIMARY KEY (device_id, made_at, target_ts, parameter)
);

-- §4.3: subscribers are identified by Telegram chat_id only; no other personal data.
CREATE TABLE IF NOT EXISTS subscribers (
    chat_id      TEXT PRIMARY KEY,
    area_id      TEXT,
    language     TEXT,
    severity_min TEXT,
    consent_ts   INTEGER,
    active       INTEGER NOT NULL DEFAULT 1,
    blocked      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS alerts_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id    TEXT,
    ts           INTEGER NOT NULL,
    severity     TEXT    NOT NULL,
    rule_id      TEXT,
    message_hash TEXT,
    recipients   INTEGER,
    delivered    INTEGER,
    failed       INTEGER
);

CREATE TABLE IF NOT EXISTS calibration_history (
    device_id        TEXT    NOT NULL,
    parameter        TEXT    NOT NULL,
    ts               INTEGER NOT NULL,
    coefficients     TEXT    NOT NULL,          -- JSON
    reference_values TEXT,                      -- JSON
    operator         TEXT,
    PRIMARY KEY (device_id, parameter, ts)
);

-- P-25 (F20, §8.6 "produces a maintenance log"): G5 checklists and what the team did.
CREATE TABLE IF NOT EXISTS maintenance_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         INTEGER NOT NULL,            -- when the checklist was made
    device_id  TEXT    NOT NULL,
    sensor     TEXT    NOT NULL CHECK (sensor IN ('ph', 'tds', 'turbidity', 'temperature', 'node')),
    symptoms   TEXT    NOT NULL,            -- JSON list of symptom codes
    checklist  TEXT    NOT NULL,            -- JSON list of knowledge-base ids, in order
    source     TEXT    NOT NULL CHECK (source IN ('llm', 'template')),
    status     TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
    note       TEXT,                        -- what the team did and found
    done_by    TEXT,
    done_ts    INTEGER
);

CREATE TABLE IF NOT EXISTS llm_log (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    ts                INTEGER NOT NULL,
    task              TEXT    NOT NULL,
    prompt_hash       TEXT,
    output_hash       TEXT,
    validation_passed INTEGER,
    latency_ms        INTEGER,
    model             TEXT
);
"""


def sqlite_path_from_url(url: str) -> Path | str:
    """Turn DATABASE_URL (e.g. 'sqlite:///data/jal_drishti.sqlite') into a file path."""
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        raise ValueError(
            "DATABASE_URL must start with sqlite:/// (Postgres only if deployed, §4.2)"
        )
    rest = url[len(prefix) :]
    return rest if rest == ":memory:" else Path(rest)


def connect(path: Path | str) -> sqlite3.Connection:
    """Open the store and create any missing tables."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    conn.execute(f"PRAGMA user_version = {DB_SCHEMA_VERSION}")
    conn.commit()
    return conn


def table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    )
    return {row[0] for row in rows}


def insert_raw_readings(
    conn: sqlite3.Connection, readings: Iterable[RawReading], ingested_at: int
) -> list[int]:
    """Insert readings in the given order, skipping (device_id, ts) pairs already stored.

    Returns the timestamps that were actually inserted. The caller commits.
    """
    inserted: list[int] = []
    for r in readings:
        # ON CONFLICT ... DO NOTHING skips only duplicates. (INSERT OR IGNORE would also
        # silently skip rows that break a CHECK constraint.)
        cur = conn.execute(
            "INSERT INTO readings_raw (device_id, ts, ph, ph_mv, tds_ppm, tds_mv, "
            "temp_c, turb_rel, turb_mv, quality_flag, ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (device_id, ts) DO NOTHING",
            (
                r.device_id,
                r.ts,
                r.ph,
                r.ph_mv,
                r.tds_ppm,
                r.tds_mv,
                r.temp_c,
                r.turb_rel,
                r.turb_mv,
                r.quality_flag,
                ingested_at,
            ),
        )
        if cur.rowcount == 1:
            inserted.append(r.ts)
    return inserted


def latest_raw_ts(conn: sqlite3.Connection, device_id: str) -> int | None:
    """Newest stored timestamp for a device (the ingestion watermark), or None."""
    row = conn.execute(
        "SELECT MAX(ts) FROM readings_raw WHERE device_id = ?", (device_id,)
    ).fetchone()
    return row[0]


_RAW_COLUMNS = "device_id, ts, ph, ph_mv, tds_ppm, tds_mv, temp_c, turb_rel, turb_mv, quality_flag"


def _raw(row: sqlite3.Row) -> RawReading:
    return RawReading(*row)


def raw_readings_before(
    conn: sqlite3.Connection, device_id: str, ts: int, limit: int
) -> list[RawReading]:
    """The `limit` newest raw readings strictly before `ts`, oldest first (context for QC)."""
    rows = conn.execute(
        f"SELECT {_RAW_COLUMNS} FROM readings_raw WHERE device_id = ? AND ts < ? "
        "ORDER BY ts DESC LIMIT ?",
        (device_id, ts, limit),
    ).fetchall()
    return [_raw(r) for r in reversed(rows)]


def raw_readings_from(conn: sqlite3.Connection, device_id: str, ts: int) -> list[RawReading]:
    """All raw readings at or after `ts`, oldest first."""
    rows = conn.execute(
        f"SELECT {_RAW_COLUMNS} FROM readings_raw WHERE device_id = ? AND ts >= ? ORDER BY ts",
        (device_id, ts),
    ).fetchall()
    return [_raw(r) for r in rows]


def upsert_clean_reading(
    conn: sqlite3.Connection,
    device_id: str,
    ts: int,
    ph: float,
    tds_ppm: float,
    temp_c: float,
    turb_rel: float,
    turb_ntu_est: float | None,
    quality_flag: int,
    ec_us_cm: float | None,
    salinity_ppt: float | None,
    do_sat_mg_l: float | None,
) -> None:
    """Insert or recompute one readings_clean row (calibrated values, QC flag, F06 chemistry).

    The caller commits.
    """
    conn.execute(
        "INSERT INTO readings_clean (device_id, ts, ph, tds_ppm, temp_c, turb_rel, turb_ntu_est, "
        "quality_flag, ec_us_cm, salinity_ppt, do_sat_mg_l) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (device_id, ts) DO UPDATE SET ph = excluded.ph, "
        "tds_ppm = excluded.tds_ppm, temp_c = excluded.temp_c, turb_rel = excluded.turb_rel, "
        "turb_ntu_est = excluded.turb_ntu_est, quality_flag = excluded.quality_flag, "
        "ec_us_cm = excluded.ec_us_cm, salinity_ppt = excluded.salinity_ppt, "
        "do_sat_mg_l = excluded.do_sat_mg_l",
        (
            device_id,
            ts,
            ph,
            tds_ppm,
            temp_c,
            turb_rel,
            turb_ntu_est,
            quality_flag,
            ec_us_cm,
            salinity_ppt,
            do_sat_mg_l,
        ),
    )


def upsert_compliance(
    conn: sqlite3.Connection,
    device_id: str,
    ts: int,
    rows: Iterable[ComplianceRow],
    overall_verdict: str,
) -> None:
    """Insert or recompute the IS 10500 rows of one reading (§4.2 compliance table).

    Limits are stored as JSON {"min": .., "max": ..}; NULL permissible = no relaxation.
    The caller commits.
    """
    for row in rows:
        conn.execute(
            "INSERT INTO compliance (device_id, ts, parameter, value, status, limit_acceptable, "
            "limit_permissible, overall_verdict) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (device_id, ts, parameter) DO UPDATE SET value = excluded.value, "
            "status = excluded.status, limit_acceptable = excluded.limit_acceptable, "
            "limit_permissible = excluded.limit_permissible, "
            "overall_verdict = excluded.overall_verdict",
            (
                device_id,
                ts,
                row.parameter.value,
                row.value,
                row.status.value,
                row.limit_acceptable.model_dump_json() if row.limit_acceptable else None,
                row.limit_permissible.model_dump_json() if row.limit_permissible else None,
                overall_verdict,
            ),
        )


def upsert_wqi(
    conn: sqlite3.Connection,
    device_id: str,
    ts: int,
    wqi: float | None,
    wqi_class: str | None,
) -> None:
    """Insert or recompute one row of the §4.2 wqi table (NULL = not computable). Caller commits."""
    conn.execute(
        "INSERT INTO wqi (device_id, ts, wqi, wqi_class) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (device_id, ts) DO UPDATE SET wqi = excluded.wqi, "
        "wqi_class = excluded.wqi_class",
        (device_id, ts, wqi, wqi_class),
    )


def insert_llm_log(
    conn: sqlite3.Connection,
    *,
    ts: int,
    task: str,
    prompt_hash: str | None,
    output_hash: str | None,
    validation_passed: bool | None,
    latency_ms: int | None,
    model: str | None,
) -> None:
    """Add one row to the §4.2 llm_log table (§8.1: every LLM call is logged). Caller commits.

    Only hashes are stored, never the prompt or the answer text. validation_passed is NULL when the
    call failed and there was no answer to check.
    """
    conn.execute(
        "INSERT INTO llm_log (ts, task, prompt_hash, output_hash, validation_passed, latency_ms, "
        "model) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            ts,
            task,
            prompt_hash,
            output_hash,
            None if validation_passed is None else int(validation_passed),
            latency_ms,
            model,
        ),
    )


def replace_events(
    conn: sqlite3.Connection, device_id: str, after_ts: int, events: Iterable[Event]
) -> None:
    """Store the events one detection run found (F11): events of this device that start after
    `after_ts` (the run's window) are replaced, so re-running never adds copies. Caller commits."""
    conn.execute("DELETE FROM events WHERE device_id = ? AND ts_start > ?", (device_id, after_ts))
    conn.executemany(
        "INSERT INTO events (device_id, ts_start, ts_end, type, severity, magnitude, parameters, "
        "cause_category, cause_confidence, explanation) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                device_id,
                e.ts_start,
                e.ts_end,
                e.type.value,
                e.severity,
                e.magnitude,
                json.dumps(list(e.parameters)),
                e.cause_category,
                e.cause_confidence.value if e.cause_confidence else None,
                e.explanation,
            )
            for e in events
        ],
    )


def save_forecasts(conn: sqlite3.Connection, device_id: str, forecasts: Iterable[Forecast]) -> None:
    """Store forecasts (F14). A rerun for the same made_at replaces its rows. Caller commits."""
    conn.executemany(
        "INSERT OR REPLACE INTO forecasts (device_id, made_at, target_ts, parameter, yhat, "
        "yhat_lower, yhat_upper, model_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                device_id,
                f.made_at,
                f.target_ts,
                f.parameter.value,
                f.yhat,
                f.yhat_lower,
                f.yhat_upper,
                f.model_version,
            )
            for f in forecasts
        ],
    )


def latest_forecasts(
    conn: sqlite3.Connection, device_id: str, *, made_from: int, made_to: int
) -> list[Forecast]:
    """Each parameter's newest forecast set made in [made_from, made_to], by parameter and time."""
    rows = conn.execute(
        "SELECT f.* FROM forecasts f JOIN (SELECT parameter, MAX(made_at) AS made_at "
        "FROM forecasts WHERE device_id = ? AND made_at >= ? AND made_at <= ? GROUP BY parameter) "
        "n ON f.parameter = n.parameter AND f.made_at = n.made_at WHERE f.device_id = ? "
        "ORDER BY f.parameter, f.target_ts",
        (device_id, made_from, made_to, device_id),
    ).fetchall()
    return [
        Forecast(
            parameter=r["parameter"],
            made_at=r["made_at"],
            target_ts=r["target_ts"],
            yhat=r["yhat"],
            yhat_lower=r["yhat_lower"],
            yhat_upper=r["yhat_upper"],
            model_version=r["model_version"],
        )
        for r in rows
    ]


def event_by_id(conn: sqlite3.Connection, event_id: int) -> Event | None:
    """One stored event (F18 explains the event an alert is about)."""
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return _event(row) if row is not None else None


def _event(r: sqlite3.Row) -> Event:
    return Event(
        event_id=str(r["id"]),
        type=r["type"],
        ts_start=r["ts_start"],
        ts_end=r["ts_end"],
        parameters=tuple(json.loads(r["parameters"])),
        magnitude=r["magnitude"],
        severity=r["severity"],
        cause_category=r["cause_category"],
        cause_confidence=r["cause_confidence"],
        explanation=r["explanation"],
    )


def events_between(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int, limit: int = 50
) -> list[Event]:
    """Events overlapping [start_ts, end_ts], oldest first."""
    rows = conn.execute(
        "SELECT * FROM events WHERE device_id = ? AND ts_end >= ? AND ts_start <= ? "
        "ORDER BY ts_start LIMIT ?",
        (device_id, start_ts, end_ts, limit),
    ).fetchall()
    return [_event(r) for r in rows]
