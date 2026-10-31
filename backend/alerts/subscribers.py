"""Subscriber records (§4.2 subscribers table, §4.3, §9.2).

Only the Telegram chat_id, area, language, alert level and consent time are stored: no phone
number or other personal data (§4.3). /stop deletes the record.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from backend.genai.prompts import LANGUAGES

# /severity: "CRITICAL only", "WARNING and above", or everything including the INFO daily summary.
SEVERITY_LEVELS = ("INFO", "WARNING", "CRITICAL")
RANK = {level: i for i, level in enumerate(SEVERITY_LEVELS)}
DEFAULT_SEVERITY = "WARNING"


@dataclass(frozen=True)
class Subscriber:
    chat_id: str
    area_id: str
    language: str
    severity_min: str
    consent_ts: int
    active: bool
    blocked: bool


def _check_language(language: str) -> None:
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {sorted(LANGUAGES)}")


def _row(row: sqlite3.Row | tuple) -> Subscriber:
    chat_id, area_id, language, severity_min, consent_ts, active, blocked = tuple(row)
    return Subscriber(
        chat_id, area_id, language, severity_min, consent_ts, bool(active), bool(blocked)
    )


_COLUMNS = "chat_id, area_id, language, severity_min, consent_ts, active, blocked"


def upsert_subscriber(
    conn: sqlite3.Connection, chat_id: str, *, area_id: str, language: str, consent_ts: int
) -> None:
    """Store the record after the person agreed (/subscribe). Re-subscribing keeps the level."""
    _check_language(language)
    conn.execute(
        f"INSERT INTO subscribers ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, 1, 0) "
        "ON CONFLICT (chat_id) DO UPDATE SET area_id = excluded.area_id, "
        "language = excluded.language, consent_ts = excluded.consent_ts, active = 1, blocked = 0",
        (str(chat_id), area_id, language, DEFAULT_SEVERITY, consent_ts),
    )
    conn.commit()


def get_subscriber(conn: sqlite3.Connection, chat_id: str) -> Subscriber | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM subscribers WHERE chat_id = ?", (str(chat_id),)
    ).fetchone()
    return _row(row) if row else None


def _update(conn: sqlite3.Connection, chat_id: str, column: str, value) -> bool:
    cur = conn.execute(f"UPDATE subscribers SET {column} = ? WHERE chat_id = ?", (value, chat_id))
    conn.commit()
    return cur.rowcount > 0


def set_language(conn: sqlite3.Connection, chat_id: str, language: str) -> bool:
    _check_language(language)
    return _update(conn, str(chat_id), "language", language)


def set_severity(conn: sqlite3.Connection, chat_id: str, severity_min: str) -> bool:
    if severity_min not in RANK:
        raise ValueError(f"severity must be one of {SEVERITY_LEVELS}")
    return _update(conn, str(chat_id), "severity_min", severity_min)


def mark_blocked(conn: sqlite3.Connection, chat_id: str) -> None:
    """§9.3: a 403 from Telegram means the person blocked the bot; stop sending to them."""
    _update(conn, str(chat_id), "blocked", 1)


def delete_subscriber(conn: sqlite3.Connection, chat_id: str) -> bool:
    """/stop: "Unsubscribe and delete the stored record" (§9.2, §4.3)."""
    cur = conn.execute("DELETE FROM subscribers WHERE chat_id = ?", (str(chat_id),))
    conn.commit()
    return cur.rowcount > 0


def subscribers_for(conn: sqlite3.Connection, area_id: str, severity: str) -> list[Subscriber]:
    """Active, unblocked subscribers of the area whose chosen level includes `severity`."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM subscribers WHERE area_id = ? AND active = 1 AND blocked = 0 "
        "ORDER BY chat_id",
        (area_id,),
    ).fetchall()
    level = RANK[str(severity)]
    return [s for s in map(_row, rows) if RANK.get(s.severity_min, RANK[DEFAULT_SEVERITY]) <= level]


def all_active(conn: sqlite3.Connection) -> list[Subscriber]:
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM subscribers WHERE active = 1 AND blocked = 0 ORDER BY chat_id"
    ).fetchall()
    return [_row(r) for r in rows]


def subscriber_counts(conn: sqlite3.Connection) -> dict[str, dict[str, int]]:
    """For /stats: active subscribers per area and per language, and the number blocked."""
    active = all_active(conn)
    by_area: dict[str, int] = {}
    by_language: dict[str, int] = {}
    for s in active:
        by_area[s.area_id] = by_area.get(s.area_id, 0) + 1
        by_language[s.language] = by_language.get(s.language, 0) + 1
    blocked = conn.execute("SELECT COUNT(*) FROM subscribers WHERE blocked = 1").fetchone()[0]
    return {
        "total": {"active": len(active), "blocked": blocked},
        "area": by_area,
        "language": by_language,
    }
