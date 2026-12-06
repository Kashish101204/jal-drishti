"""The Telegram bot process (F10, blueprint §9.5, §9.6): command handlers plus the alert jobs.

    python -m bot.main            # live: the processed store named in DATABASE_URL
    python -m bot.main --demo     # SYNTHETIC demo database, every reply labelled synthetic

Needs TELEGRAM_TOKEN and DATABASE_URL in .env (TELEGRAM_ADMIN_CHAT_IDS and TELEGRAM_TEST_GROUP_ID
for admins and testing; LLM_PROVIDER for GenAI reports). Long polling, so no public URL is needed
(§9.6). The ingestion worker runs as a separate process and fills the database; this process
checks the newest readings every minute and sends what the alert rules decide.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
import os
from contextlib import closing
from datetime import time as clock_time
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from backend import store
from backend.alerts.channels.telegram import TelegramChannel
from backend.alerts.engine import (
    broadcast,
    process_device,
    send_daily_summary,
    send_weekly_report,
)
from backend.alerts.settings import load_alert_settings
from backend.compliance.limits import Is10500Limits, load_limits
from backend.genai.client import client_from_env
from backend.genai.prompts import IST
from backend.qc.thresholds import Thresholds, load_thresholds
from backend.results import load_areas
from bot import commands as cmd

REPO_ROOT = Path(__file__).resolve().parents[1]
# Written by scripts.make_demo_data (SYNTHETIC). Lets the team try every command before the node
# has logged real data; replies and alerts then carry the synthetic banner (project rules §8).
DEMO_PATH = REPO_ROOT / "data" / "synthetic" / "demo.sqlite"
# §9.2 resident commands, then the admin commands.
COMMANDS = (
    "start",
    "subscribe",
    "status",
    "report",
    "trend",
    "ask",
    "language",
    "severity",
    "stop",
    "help",
    "broadcast",
    "mute",
    "stats",
)
HANDLERS = {
    "start": cmd.start,
    "subscribe": cmd.subscribe,
    "status": cmd.status,
    "report": cmd.report,
    "trend": cmd.trend,
    "ask": cmd.ask,
    "language": cmd.language,
    "severity": cmd.severity,
    "stop": cmd.stop,
    "help": cmd.help_,
    "broadcast": cmd.broadcast,
    "mute": cmd.mute,
    "stats": cmd.stats,
}
TAKES_TEXT = {"ask", "broadcast", "mute"}  # the text after the command is passed on
ALERT_CHECK_EVERY_S = 60  # one reading a minute (F01)
TELEGRAM_CAPTION_MAX = 1024
MONDAY = 1  # python-telegram-bot run_daily: 0 = Sunday

log = logging.getLogger("jal_drishti.bot")


def chat_hash(chat_id: str | int) -> str:
    """§8.8 Privacy: "chat_id hashed in logs"."""
    return hashlib.sha256(str(chat_id).encode()).hexdigest()[:12]


async def _send(update: Update, reply: cmd.Reply) -> None:
    chat = update.effective_chat
    if reply.photo is not None:
        await chat.send_photo(photo=reply.photo, caption=reply.text[:TELEGRAM_CAPTION_MAX])
        return
    markup = None
    if reply.buttons:
        markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton(label, callback_data=data)] for label, data in reply.buttons]
        )
    await chat.send_message(reply.text, reply_markup=markup)
    if reply.document is not None:  # F22 PDF report
        filename, data = reply.document
        await chat.send_document(document=data, filename=filename)


def _command(name: str, ctx: cmd.BotContext, test_group: str | None):
    function = HANDLERS[name]

    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = str(update.effective_chat.id)
        log.info("/%s from chat %s", name, chat_hash(chat_id))
        extra = ()
        if name in TAKES_TEXT:
            extra = ((update.effective_message.text or "").partition(" ")[2],)
        # Commands read the database (and /report may call the LLM): run them off the event loop.
        reply = await asyncio.to_thread(function, ctx, chat_id, *extra)
        await _send(update, reply)
        for message in reply.outgoing:
            channel = TelegramChannel(context.bot, max_retries_429=ctx.settings.max_retries_429)
            with closing(ctx.connect()) as conn:
                await broadcast(
                    conn,
                    message,
                    channel=channel,
                    settings=ctx.settings,
                    test_group=test_group,
                    now_ts=ctx.clock(),
                )

    return handler


def _on_button(ctx: cmd.BotContext):
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        await query.answer()
        reply = await asyncio.to_thread(
            cmd.callback, ctx, str(update.effective_chat.id), query.data or ""
        )
        await _send(update, reply)

    return handler


def _on_text(ctx: cmd.BotContext):
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        # The assistant may call the LLM: run it off the event loop like the commands.
        reply = await asyncio.to_thread(
            cmd.ask, ctx, str(update.effective_chat.id), update.effective_message.text or ""
        )
        await _send(update, reply)

    return handler


def build_application(token: str, ctx: cmd.BotContext, *, test_group: str | None) -> Application:
    """All §9.2 handlers. Building it makes no network call; run_polling() starts the bot."""
    app = Application.builder().token(token).build()
    for name in COMMANDS:
        app.add_handler(CommandHandler(name, _command(name, ctx, test_group)))
    app.add_handler(CallbackQueryHandler(_on_button(ctx)))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _on_text(ctx)))
    return app


def schedule_jobs(
    app: Application,
    ctx: cmd.BotContext,
    *,
    test_group: str | None,
    thresholds: Thresholds,
    limits: Is10500Limits,
) -> None:
    async def check_alerts(context: ContextTypes.DEFAULT_TYPE) -> None:
        channel = TelegramChannel(context.bot, max_retries_429=ctx.settings.max_retries_429)
        now = ctx.clock()
        with closing(ctx.connect()) as conn:
            for area in ctx.areas:
                for device_id in area.devices:
                    try:
                        await process_device(
                            conn,
                            device_id,
                            area,
                            now,
                            channel=channel,
                            settings=ctx.settings,
                            thresholds=thresholds,
                            limits=limits,
                            admins=sorted(ctx.admins),
                            test_group=test_group,
                            source=ctx.source,
                            llm_client=ctx.llm_client,  # G5 checklists (F20)
                        )
                    except Exception:  # one device's problem must not stop the others
                        log.exception("alert check failed for %s", device_id)

    async def daily_summary(context: ContextTypes.DEFAULT_TYPE) -> None:
        channel = TelegramChannel(context.bot, max_retries_429=ctx.settings.max_retries_429)
        with closing(ctx.connect()) as conn:
            for area in ctx.areas:
                await send_daily_summary(
                    conn,
                    area,
                    ctx.clock(),
                    channel=channel,
                    settings=ctx.settings,
                    test_group=test_group,
                    llm_client=ctx.llm_client,
                    source=ctx.source,
                )

    async def weekly_report(context: ContextTypes.DEFAULT_TYPE) -> None:
        channel = TelegramChannel(context.bot, max_retries_429=ctx.settings.max_retries_429)
        with closing(ctx.connect()) as conn:
            for area in ctx.areas:
                await send_weekly_report(
                    conn,
                    area,
                    ctx.clock(),
                    channel=channel,
                    settings=ctx.settings,
                    test_group=test_group,
                    llm_client=ctx.llm_client,
                    source=ctx.source,
                )

    app.job_queue.run_repeating(check_alerts, interval=ALERT_CHECK_EVERY_S, first=10)
    summary_time = clock_time(hour=ctx.settings.daily_summary_hour_ist, tzinfo=IST)
    app.job_queue.run_daily(daily_summary, time=summary_time)
    # F22 weekly PDF on Mondays (python-telegram-bot counts days from 0 = Sunday).
    app.job_queue.run_daily(weekly_report, time=summary_time, days=(MONDAY,))


def bot_context(*, demo: bool, thresholds: Thresholds, environ=os.environ) -> cmd.BotContext:
    """Live: the store named in DATABASE_URL, labelled real. Demo: the SYNTHETIC demo database,
    labelled synthetic, so nothing from it can pass for a real measurement."""
    return cmd.BotContext(
        db_path=DEMO_PATH if demo else store.sqlite_path_from_url(environ["DATABASE_URL"]),
        areas=load_areas(),
        admins=frozenset(
            c.strip() for c in environ.get("TELEGRAM_ADMIN_CHAT_IDS", "").split(",") if c.strip()
        ),
        settings=load_alert_settings(thresholds),
        llm_client=client_from_env(),
        source="synthetic" if demo else "real",
    )


def run_polling(app: Application, *, in_thread: bool = False) -> None:
    """Long polling (§9.6). The cloud app (P-30) runs the bot in a background thread: a new thread
    has no event loop, and signal handlers can only be set in the main thread, so it gets its own
    loop and no stop signals."""
    if in_thread:
        asyncio.set_event_loop(asyncio.new_event_loop())
        app.run_polling(stop_signals=None, close_loop=False)
    else:
        app.run_polling()


def main() -> None:
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description="JAL-DRISHTI Telegram bot (F10)")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="answer from the SYNTHETIC demo database (python -m scripts.make_demo_data --days 30)",
    )
    args = parser.parse_args()
    if args.demo and not DEMO_PATH.exists():
        raise SystemExit("No demo database: run python -m scripts.make_demo_data --days 30 first.")
    load_dotenv(REPO_ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    # The HTTP library logs every request URL at INFO, and Telegram URLs contain the bot token.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    thresholds = load_thresholds()
    ctx = bot_context(demo=args.demo, thresholds=thresholds)
    test_group = os.environ.get("TELEGRAM_TEST_GROUP_ID", "").strip() or None
    if ctx.settings.test_mode and test_group is None:
        log.warning("test_mode is on but TELEGRAM_TEST_GROUP_ID is empty: alerts go nowhere")
    app = build_application(os.environ["TELEGRAM_TOKEN"], ctx, test_group=test_group)
    schedule_jobs(app, ctx, test_group=test_group, thresholds=thresholds, limits=load_limits())
    log.info(
        "bot starting on %s data; test mode %s",
        ctx.source.upper(),
        "ON" if ctx.settings.test_mode else "OFF",
    )
    run_polling(app)


if __name__ == "__main__":
    main()
