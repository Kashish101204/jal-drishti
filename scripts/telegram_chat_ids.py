"""Show the chat IDs of recent messages to the bot, for TELEGRAM_ADMIN_CHAT_IDS and
TELEGRAM_TEST_GROUP_ID in .env (F10 team prerequisites; HT-25).

1. Stop the bot if it is running (both cannot read updates at the same time).
2. Each team member sends any message to the bot; someone posts a message in the test group.
3. Run:  python -m scripts.telegram_chat_ids

It reads TELEGRAM_TOKEN from .env and never prints it. Chat IDs are not secrets.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


def describe(updates: Iterable[Any]) -> list[str]:
    """One line per chat: id, type (private / group / supergroup) and its title or first name."""
    lines: dict[int, str] = {}
    for update in updates:
        chat = update.effective_chat
        if chat is not None and chat.id not in lines:
            name = chat.title or chat.first_name or ""
            lines[chat.id] = f"{chat.id}\t{chat.type}\t{name}"
    return list(lines.values())


async def _fetch(token: str) -> list[Any]:
    from telegram import Bot

    async with Bot(token) as bot:
        return list(await bot.get_updates(timeout=5))


def main() -> None:
    import os

    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs contain the token
    lines = describe(asyncio.run(_fetch(os.environ["TELEGRAM_TOKEN"])))
    print("chat_id\ttype\tname")
    print("\n".join(lines) if lines else "(no recent messages: send one to the bot, then rerun)")


if __name__ == "__main__":
    main()
