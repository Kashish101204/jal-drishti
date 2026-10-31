"""The alerts_log table (§4.2, §9.4): every alert decision, its delivery counts, and quiet mode.

Cooldown, hysteresis and recovery are worked out from this log (backend/alerts/rules.py), so the
alert state survives a restart of the bot and needs no extra table.
"""

from __future__ import annotations

import sqlite3

# §9.3 "Quiet mode": switched by an admin with /mute; stored as MAINTENANCE rows in alerts_log.
QUIET_ON = "quiet_mode:on"
QUIET_OFF = "quiet_mode:off"


def log_alert(
    conn: sqlite3.Connection,
    *,
    device_id: str | None,
    ts: int,
    severity: str,
    rule_id: str,
    message_hash: str | None,
    recipients: int,
    delivered: int,
    failed: int,
) -> None:
    """One row per alert decision (also when nobody received it, so the state stays right)."""
    conn.execute(
        "INSERT INTO alerts_log (device_id, ts, severity, rule_id, message_hash, recipients, "
        "delivered, failed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (device_id, ts, str(severity), rule_id, message_hash, recipients, delivered, failed),
    )
    conn.commit()


def last_sent_ts(
    conn: sqlite3.Connection, device_id: str, rule_id: str, severity: str | None = None
) -> int | None:
    sql = "SELECT MAX(ts) FROM alerts_log WHERE device_id = ? AND rule_id = ?"
    params: tuple = (device_id, rule_id)
    if severity is not None:
        sql += " AND severity = ?"
        params += (str(severity),)
    return conn.execute(sql, params).fetchone()[0]


def set_quiet_mode(conn: sqlite3.Connection, on: bool, ts: int) -> None:
    log_alert(
        conn,
        device_id=None,
        ts=ts,
        severity="MAINTENANCE",
        rule_id=QUIET_ON if on else QUIET_OFF,
        message_hash=None,
        recipients=0,
        delivered=0,
        failed=0,
    )


def quiet_mode_on(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT rule_id FROM alerts_log WHERE rule_id IN (?, ?) ORDER BY ts DESC, id DESC LIMIT 1",
        (QUIET_ON, QUIET_OFF),
    ).fetchone()
    return row is not None and row[0] == QUIET_ON


def alert_stats(conn: sqlite3.Connection, since_ts: int) -> dict[str, int]:
    """Delivery statistics for /stats (§9.2) and the evaluation (§9.4)."""
    row = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(recipients), 0), COALESCE(SUM(delivered), 0), "
        "COALESCE(SUM(failed), 0) FROM alerts_log WHERE ts >= ? AND rule_id NOT LIKE 'quiet_mode%'",
        (since_ts,),
    ).fetchone()
    return {"alerts": row[0], "messages": row[1], "delivered": row[2], "failed": row[3]}
