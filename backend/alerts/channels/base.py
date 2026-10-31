"""The AlertChannel interface (F10, blueprint §9.1).

    class AlertChannel(Protocol):
        def send(self, recipient_id: str, text: str, *, lang: str) -> DeliveryResult: ...

`send` is async here because python-telegram-bot is asyncio-based; the arguments and the result are
those of §9.1 (decisions.md D-081).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class DeliveryStatus(StrEnum):
    """§9.4: "Delivery results are written to alerts_log (sent, failed, blocked)"."""

    SENT = "sent"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class DeliveryResult:
    status: DeliveryStatus
    attempts: int
    error: str | None = None


class AlertChannel(Protocol):
    async def send(self, recipient_id: str, text: str, *, lang: str) -> DeliveryResult: ...
