"""TelegramChannel (F10, blueprint §9.1, §9.3 "Telegram limits").

Bot API sendMessage as plain text. A 429 (RetryAfter) waits the time Telegram asks for and tries
again, up to `max_retries_429` times; a 403 (Forbidden) means the person blocked the bot.
Broadcast throttling (about 30 messages per second overall) is done by the engine.
"""

from __future__ import annotations

import asyncio
import warnings
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from telegram.error import Forbidden, RetryAfter, TelegramError
from telegram.warnings import PTBDeprecationWarning

from backend.alerts.channels.base import DeliveryResult, DeliveryStatus


def _wait_s(exc: RetryAfter) -> float:
    """Seconds Telegram asked us to wait. python-telegram-bot 22 gives an int (deprecated) or a
    timedelta; both are handled, so its deprecation warning is not useful here."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PTBDeprecationWarning)
        retry_after = exc.retry_after
    return retry_after.total_seconds() if isinstance(retry_after, timedelta) else float(retry_after)


class TelegramChannel:
    def __init__(
        self,
        bot: Any,
        *,
        max_retries_429: int = 3,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self._bot = bot  # a telegram.Bot (a fake in the tests)
        self._max_retries = max_retries_429
        self._sleep = sleep

    async def send(self, recipient_id: str, text: str, *, lang: str) -> DeliveryResult:
        return await self._deliver(lambda: self._bot.send_message(chat_id=recipient_id, text=text))

    async def send_document(
        self, recipient_id: str, data: bytes, *, filename: str, caption: str, lang: str
    ) -> DeliveryResult:
        """A PDF report as a Telegram document (§10.2), with the same 429 / 403 handling."""
        return await self._deliver(
            lambda: self._bot.send_document(
                chat_id=recipient_id, document=data, filename=filename, caption=caption
            )
        )

    async def _deliver(self, call: Callable[[], Awaitable[Any]]) -> DeliveryResult:
        attempts = 0
        while True:
            attempts += 1
            try:
                await call()
                return DeliveryResult(DeliveryStatus.SENT, attempts)
            except RetryAfter as exc:
                if attempts > self._max_retries:
                    return DeliveryResult(DeliveryStatus.FAILED, attempts, "429: retries used up")
                await self._sleep(_wait_s(exc))
            except Forbidden:
                return DeliveryResult(DeliveryStatus.BLOCKED, attempts, "403: bot blocked")
            except TelegramError as exc:
                return DeliveryResult(DeliveryStatus.FAILED, attempts, type(exc).__name__)
