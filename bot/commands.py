"""What each bot command does (F10, blueprint §9.2), as plain functions that return a Reply.

Kept apart from python-telegram-bot (bot/main.py) so every command can be tested without Telegram.
Each call opens its own database connection, because the bot runs commands in worker threads.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.log import alert_stats, quiet_mode_on, set_quiet_mode
from backend.alerts.messages import status_text
from backend.alerts.settings import AlertSettings
from backend.compliance.limits import load_limits
from backend.genai.assistant import RATE_LIMITED, RateLimiter, answer_question
from backend.genai.client import LLMClient, load_llm_config
from backend.genai.g1_report import generate_g1_report, render_text
from backend.genai.prompts import DISCLAIMER, LANGUAGES, ist_text
from backend.genai.tools import ToolContext
from backend.qc.thresholds import load_thresholds
from backend.reports.pdf import render_pdf, report_content, report_filename
from backend.reports.texts import TEXT as REPORT_TEXT  # noqa: E402
from backend.results import Area, NoDataError, build_structured_result
from bot import texts
from bot.trend_chart import render_trend_png

SYNTHETIC_BANNER = "SYNTHETIC DEMO DATA (not a real measurement)\n\n"  # project rules §8
WEEK_S = 7 * 86_400


def _default_limiter() -> RateLimiter:
    a = load_llm_config().assistant
    return RateLimiter(a.questions_per_window, a.window_s)


@dataclass(frozen=True)
class Reply:
    text: str
    buttons: tuple[tuple[str, str], ...] = ()  # (label, callback data), one button per row
    photo: bytes | None = None
    outgoing: tuple[str, ...] = ()  # an admin broadcast for the engine to deliver
    document: tuple[str, bytes] | None = None  # (filename, PDF) sent after the text (F22)


def guidance_search():
    """F19 document search, or None until the index is built. Imported here: ChromaDB is heavy,
    and the slim cloud build (P-30) leaves it out, so search is then reported as unavailable."""
    try:
        from backend.genai.rag.index import default_search
    except ImportError:
        return None
    return default_search()


@dataclass
class BotContext:
    db_path: Path | str
    areas: list[Area]
    admins: frozenset[str]
    settings: AlertSettings
    llm_client: LLMClient | None = None
    source: str = "real"
    clock: Callable[[], int] = field(default=lambda: int(time.time()))
    last_report: dict[str, int] = field(default_factory=dict)
    # §8.3 per-user rate limit for /ask (config/llm.yaml `assistant:`)
    ask_limiter: RateLimiter = field(default_factory=_default_limiter)

    def connect(self) -> sqlite3.Connection:
        return store.connect(self.db_path)


# --- helpers ---------------------------------------------------------------------------------


def _subscriber(ctx: BotContext, chat_id: str) -> subs.Subscriber | None:
    with closing(ctx.connect()) as conn:
        return subs.get_subscriber(conn, chat_id)


def _lang(ctx: BotContext, chat_id: str) -> str:
    s = _subscriber(ctx, chat_id)
    return s.language if s else "en"


def _area(ctx: BotContext, area_id: str) -> Area | None:
    return next((a for a in ctx.areas if a.area_id == area_id), None)


def _area_for(ctx: BotContext, chat_id: str) -> Area | None:
    """The subscriber's area; without a subscription, the only area if there is just one."""
    s = _subscriber(ctx, chat_id)
    if s:
        return _area(ctx, s.area_id)
    return ctx.areas[0] if len(ctx.areas) == 1 else None


def _banner(ctx: BotContext, lang: str = "en") -> str:
    """project rules §8: synthetic data is always labelled, in the subscriber's language (S-41)."""
    if ctx.source != "synthetic":
        return ""
    return SYNTHETIC_BANNER if lang == "en" else f"{REPORT_TEXT[lang]['banner']}\n\n"


def _is_admin(ctx: BotContext, chat_id: str) -> bool:
    return str(chat_id) in ctx.admins


# --- onboarding (§9.2, §4.3) -----------------------------------------------------------------


def start(ctx: BotContext, chat_id: str) -> Reply:
    return Reply("\n\n".join(texts.UI[lang]["welcome"] for lang in LANGUAGES))


def help_(ctx: BotContext, chat_id: str) -> Reply:
    lang = _lang(ctx, chat_id)
    return Reply(f"{texts.UI[lang]['help']}\n\n{DISCLAIMER[lang]}")


def subscribe(ctx: BotContext, chat_id: str) -> Reply:
    return Reply(
        texts.CHOOSE_AREA,
        tuple((a.name, f"sub:area:{a.area_id}") for a in ctx.areas),
    )


def callback(ctx: BotContext, chat_id: str, data: str) -> Reply:
    """Inline-keyboard answers: sub:area / sub:lang / sub:ok (consent), lang:, sev:."""
    parts = data.split(":")
    if parts[:2] == ["sub", "area"] and len(parts) == 3 and _area(ctx, parts[2]):
        return Reply(
            texts.CHOOSE_LANGUAGE,
            tuple(
                (name, f"sub:lang:{parts[2]}:{code}") for code, name in texts.LANGUAGE_NAMES.items()
            ),
        )
    if len(parts) == 4 and parts[0] == "sub" and _area(ctx, parts[2]) and parts[3] in LANGUAGES:
        area, lang = _area(ctx, parts[2]), parts[3]
        ui = texts.UI[lang]
        if parts[1] == "lang":  # nothing is stored until the person agrees
            return Reply(
                ui["consent"].format(area=area.name),
                ((ui["agree"], f"sub:ok:{area.area_id}:{lang}"),),
            )
        if parts[1] == "ok":
            with closing(ctx.connect()) as conn:
                subs.upsert_subscriber(
                    conn, chat_id, area_id=area.area_id, language=lang, consent_ts=ctx.clock()
                )
            return Reply(ui["subscribed"].format(area=area.name))
    if parts[0] in ("lang", "sev") and len(parts) == 2:
        if _subscriber(ctx, chat_id) is None:
            return Reply(texts.UI["en"]["not_subscribed"])
        with closing(ctx.connect()) as conn:
            if parts[0] == "lang" and parts[1] in LANGUAGES:
                subs.set_language(conn, chat_id, parts[1])
                return Reply(texts.UI[parts[1]]["language_set"])
            if parts[0] == "sev" and parts[1] in subs.SEVERITY_LEVELS:
                subs.set_severity(conn, chat_id, parts[1])
                ui = texts.UI[_lang(ctx, chat_id)]
                return Reply(ui["severity_set"].format(label=ui[f"sev_{parts[1]}"]))
    return Reply(texts.UNKNOWN_CHOICE)


def language(ctx: BotContext, chat_id: str) -> Reply:
    if _subscriber(ctx, chat_id) is None:
        return Reply(texts.UI["en"]["not_subscribed"])
    return Reply(
        texts.CHOOSE_LANGUAGE,
        tuple((name, f"lang:{code}") for code, name in texts.LANGUAGE_NAMES.items()),
    )


def severity(ctx: BotContext, chat_id: str) -> Reply:
    if _subscriber(ctx, chat_id) is None:
        return Reply(texts.UI["en"]["not_subscribed"])
    ui = texts.UI[_lang(ctx, chat_id)]
    levels = ("CRITICAL", "WARNING", "INFO")
    return Reply(ui["choose_severity"], tuple((ui[f"sev_{lv}"], f"sev:{lv}") for lv in levels))


def stop(ctx: BotContext, chat_id: str) -> Reply:
    lang = _lang(ctx, chat_id)
    with closing(ctx.connect()) as conn:
        deleted = subs.delete_subscriber(conn, chat_id)
    return Reply(texts.UI[lang]["stopped"] if deleted else texts.NO_RECORD)


# --- information (§9.2) ----------------------------------------------------------------------


def _result(ctx: BotContext, conn: sqlite3.Connection, area: Area):
    return build_structured_result(
        conn, area.devices[0], source=ctx.source, area_id=area.area_id, now_ts=ctx.clock()
    )


def status(ctx: BotContext, chat_id: str) -> Reply:
    lang, area = _lang(ctx, chat_id), _area_for(ctx, chat_id)
    if area is None:
        return Reply(texts.UI[lang]["not_subscribed"])
    with closing(ctx.connect()) as conn:
        try:
            result = _result(ctx, conn, area)
        except NoDataError:
            return Reply(texts.UI[lang]["no_data"])
    return Reply(_banner(ctx, lang) + status_text(result, lang, area.name))


def report(ctx: BotContext, chat_id: str) -> Reply:
    """§9.2 "On-demand GenAI explanation": the validated G1 report (template when no LLM)."""
    lang, area = _lang(ctx, chat_id), _area_for(ctx, chat_id)
    if area is None:
        return Reply(texts.UI[lang]["not_subscribed"])
    now = ctx.clock()
    last = ctx.last_report.get(chat_id)
    if last is not None and now - last < ctx.settings.report_cooldown_s:
        return Reply(texts.UI[lang]["report_wait"])  # §8.8: per-user rate limit
    ctx.last_report[chat_id] = now
    with closing(ctx.connect()) as conn:
        try:
            result = _result(ctx, conn, area)
        except NoDataError:
            return Reply(texts.UI[lang]["no_data"])
        outcome = generate_g1_report(
            result, lang, client=ctx.llm_client, conn=conn, area_name=area.name, now_ts=now
        )
    # F22: the daily PDF report built from the same G1 outcome (no second LLM call).
    content = report_content(
        result, lang=lang, period="daily", area_name=area.name, summary=outcome
    )
    pdf = (report_filename(result.device_id, "daily", result.reading.ts, lang), render_pdf(content))
    return Reply(_banner(ctx, lang) + render_text(outcome.report, lang), document=pdf)


def trend(ctx: BotContext, chat_id: str) -> Reply:
    lang, area = _lang(ctx, chat_id), _area_for(ctx, chat_id)
    if area is None:
        return Reply(texts.UI[lang]["not_subscribed"])
    now = ctx.clock()
    with closing(ctx.connect()) as conn:
        png = render_trend_png(conn, area.devices[0], now, load_limits())
    if png is None:
        return Reply(texts.UI[lang]["no_data"])
    caption = texts.UI[lang]["trend_caption"].format(area=area.name, time=ist_text(now))
    return Reply(_banner(ctx, lang) + caption, photo=png)


def ask(ctx: BotContext, chat_id: str, question: str) -> Reply:
    """/ask and free text: the G2 assistant (F17, §8.3), with the per-user rate limit."""
    lang, area = _lang(ctx, chat_id), _area_for(ctx, chat_id)
    if area is None:
        return Reply(texts.UI[lang]["not_subscribed"])
    if not question.strip():
        return Reply(texts.UI[lang]["ask_usage"])
    if not ctx.ask_limiter.allow(chat_id):
        return Reply(RATE_LIMITED[lang])
    with closing(ctx.connect()) as conn:
        tool_ctx = ToolContext(
            conn=conn,
            device_id=area.devices[0],
            devices=area.devices,
            area=area,
            source=ctx.source,
            thresholds=load_thresholds(),
            guidance=guidance_search(),
        )
        answer = answer_question(
            question, language=lang, client=ctx.llm_client, ctx=tool_ctx, now_ts=ctx.clock()
        )
    return Reply(_banner(ctx, lang) + answer.text)


# --- admin (§9.2) ------------------------------------------------------------------------------


def stats(ctx: BotContext, chat_id: str) -> Reply:
    if not _is_admin(ctx, chat_id):
        return Reply(texts.ADMIN_ONLY)
    with closing(ctx.connect()) as conn:
        counts = subs.subscriber_counts(conn)
        sent = alert_stats(conn, ctx.clock() - WEEK_S)
        quiet = quiet_mode_on(conn)
    lines = [
        f"Subscribers: {counts['total']['active']} active, {counts['total']['blocked']} blocked",
        f"By area: {counts['area'] or '-'}",
        f"By language: {counts['language'] or '-'}",
        f"Last 7 days: {sent['alerts']} alerts, {sent['messages']} messages, "
        f"{sent['delivered']} delivered, {sent['failed']} failed",
        f"Quiet mode: {'ON' if quiet else 'OFF'}",
        f"Test mode: {'ON (test group only)' if ctx.settings.test_mode else 'OFF (live)'}",
    ]
    return Reply("\n".join(lines))


def mute(ctx: BotContext, chat_id: str, argument: str) -> Reply:
    if not _is_admin(ctx, chat_id):
        return Reply(texts.ADMIN_ONLY)
    choice = argument.strip().lower()
    if choice not in ("on", "off"):
        return Reply(texts.MUTE_USAGE)
    with closing(ctx.connect()) as conn:
        set_quiet_mode(conn, choice == "on", ctx.clock())
    return Reply(texts.MUTE_ON if choice == "on" else texts.MUTE_OFF)


def broadcast(ctx: BotContext, chat_id: str, message: str) -> Reply:
    if not _is_admin(ctx, chat_id):
        return Reply(texts.ADMIN_ONLY)
    message = message.strip()
    if not message:
        return Reply(texts.BROADCAST_USAGE)
    mode = " (test mode: test group only)" if ctx.settings.test_mode else ""
    return Reply(texts.BROADCAST_QUEUED.format(mode=mode), outgoing=(message,))
