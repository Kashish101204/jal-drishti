"""SYNTHETIC processed readings, a fake alert channel and settings for the F10 tests.

Readings are judged by the real IS 10500 engine (F07), so every status below is the engine's.
Nothing here talks to Telegram (project rules §5.1).
"""

from __future__ import annotations

from datetime import UTC, datetime

from backend import store
from backend.alerts.channels.base import DeliveryResult, DeliveryStatus
from backend.compliance.engine import assess
from backend.compliance.limits import load_limits

DEVICE = "jd-node-01"
AREA = "area-01"
LIMITS = load_limits()
# 2026-10-31 09:00 IST: leaves the whole IST day ahead for the daily-health tests.
T0 = int(datetime(2026, 10, 31, 3, 30, tzinfo=UTC).timestamp())
STEP = 60  # one reading a minute (F01)


def add(
    conn,
    ts: int,
    ph: float = 7.5,
    tds: float = 200.0,
    turb_ntu: float | None = None,
    flag: int = 0,
    temp: float = 25.0,
    device: str = DEVICE,
) -> None:
    """Store one processed reading and its IS 10500 rows, as the F02-F08 pipeline would."""
    outcome = assess(ph, tds, turb_ntu, flag, LIMITS)
    store.upsert_clean_reading(
        conn, device, ts, ph, tds, temp, 0.5, turb_ntu, flag, tds / 0.5, tds / 1000, 8.26
    )
    store.upsert_compliance(conn, device, ts, outcome.rows, outcome.verdict.value)
    conn.commit()


def run(conn, n: int, start: int = T0, **reading) -> int:
    """n readings one minute apart from `start`; returns the time of the last one."""
    for i in range(n):
        add(conn, start + STEP * i, **reading)
    return start + STEP * (n - 1)


class FakeChannel:
    """Records what would be sent. `outcome` maps chat_id -> DeliveryStatus (default SENT)."""

    def __init__(self, outcome: dict[str, DeliveryStatus] | None = None):
        self.sent: list[tuple[str, str, str]] = []
        self.outcome = outcome or {}

    async def send(self, recipient_id: str, text: str, *, lang: str) -> DeliveryResult:
        self.sent.append((recipient_id, text, lang))
        return DeliveryResult(self.outcome.get(recipient_id, DeliveryStatus.SENT), 1)


async def no_sleep(_seconds: float) -> None:
    """Replaces asyncio.sleep in tests (throttling and 429 back-off)."""
