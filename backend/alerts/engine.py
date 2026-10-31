"""Alert engine (F10, blueprint §9.3-§9.5): decide, compose, deliver, log.

    decisions = evaluate(...)                      # rules.py: what to send (deterministic)
    for each decision:
        recipients = recipients_for(...)          # §9.3 table, quiet mode
        texts = compose_alert(...) per language   # messages.py (§9.4)
        deliver(...)                               # throttled, 429/403 handled, alerts_log row

Safety (CLAUDE.md §7): while `test_mode` is on (config/thresholds.yaml), every message goes only to
the team's test group, never to residents. Each test message says how many people it would reach.
"""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from backend.alerts import subscribers as subs
from backend.alerts.channels.base import AlertChannel, DeliveryStatus
from backend.alerts.log import log_alert, quiet_mode_on
from backend.alerts.messages import compose_alert
from backend.alerts.rules import AlertDecision, Severity, evaluate
from backend.alerts.settings import AlertSettings
from backend.compliance.limits import Is10500Limits
from backend.genai.client import LLMClient
from backend.genai.g1_report import generate_g1_report, render_text
from backend.genai.prompts import LANGUAGES, ist_text
from backend.qc.thresholds import Thresholds
from backend.results import Area, NoDataError, build_structured_result

Sleep = Callable[[float], Awaitable[None]]
ADMIN_LANGUAGE = "en"  # the project team

SUMMARY_TITLE = {"en": "Daily summary", "hi": "दैनिक सारांश", "pa": "ਰੋਜ਼ਾਨਾ ਸਾਰ"}


@dataclass(frozen=True)
class Recipient:
    chat_id: str
    language: str
    is_admin: bool = False


def recipients_for(
    conn: sqlite3.Connection,
    decision: AlertDecision,
    area_id: str,
    *,
    admins: Sequence[str],
    quiet: bool,
) -> list[Recipient]:
    """§9.3: CRITICAL -> everyone in the area; WARNING -> WARNING+ subscribers; both -> admins;
    MAINTENANCE -> admins only. Quiet mode removes residents (§9.3 "Quiet mode")."""
    audience = decision.audience
    chosen: dict[str, Recipient] = {}
    if audience != Severity.MAINTENANCE and not quiet:
        for s in subs.subscribers_for(conn, area_id, audience):
            chosen[s.chat_id] = Recipient(s.chat_id, s.language)
    if audience != Severity.INFO:
        for admin in admins:
            chosen.setdefault(str(admin), Recipient(str(admin), ADMIN_LANGUAGE, is_admin=True))
    return sorted(chosen.values(), key=lambda r: r.chat_id)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def _send_all(
    targets: list[tuple[str, str, str]],
    conn: sqlite3.Connection,
    *,
    channel: AlertChannel,
    settings: AlertSettings,
    sleep: Sleep,
) -> tuple[int, int]:
    """Send (chat_id, lang, text) one by one, throttled (§9.3); returns (delivered, failed)."""
    delivered = failed = 0
    for i, (chat_id, lang, text) in enumerate(targets):
        if i:
            await sleep(1 / settings.broadcast_per_s)
        result = await channel.send(chat_id, text, lang=lang)
        if result.status == DeliveryStatus.SENT:
            delivered += 1
        else:
            failed += 1
            if result.status == DeliveryStatus.BLOCKED:
                subs.mark_blocked(conn, chat_id)  # §9.3: 403 -> blocked
    return delivered, failed


async def deliver(
    conn: sqlite3.Connection,
    decision: AlertDecision,
    texts: dict[str, str],
    recipients: list[Recipient],
    *,
    channel: AlertChannel,
    settings: AlertSettings,
    test_group: str | None,
    now_ts: int,
    sleep: Sleep = asyncio.sleep,
) -> None:
    """Send one decision to its recipients (or only to the test group) and log it (§9.4)."""
    if settings.test_mode:
        languages = (
            [ADMIN_LANGUAGE] if decision.audience == Severity.MAINTENANCE else list(LANGUAGES)
        )
        banner = f"TEST MODE (live: {len(recipients)} recipient(s))\n"
        targets = (
            [(test_group, lang, banner + texts[lang]) for lang in languages] if test_group else []
        )
    else:
        targets = [(r.chat_id, r.language, texts[r.language]) for r in recipients]
    delivered, failed = await _send_all(
        targets, conn, channel=channel, settings=settings, sleep=sleep
    )
    log_alert(
        conn,
        device_id=decision.device_id,
        ts=now_ts,
        severity=decision.severity,
        rule_id=decision.rule_id,
        message_hash=_hash(texts.get(ADMIN_LANGUAGE) or next(iter(texts.values()))),
        recipients=len(targets),
        delivered=delivered,
        failed=failed,
    )


def _languages(recipients: list[Recipient], settings: AlertSettings) -> set[str]:
    needed = {ADMIN_LANGUAGE} | {r.language for r in recipients}
    return needed | set(LANGUAGES) if settings.test_mode else needed


async def process_device(
    conn: sqlite3.Connection,
    device_id: str,
    area: Area,
    now_ts: int,
    *,
    channel: AlertChannel,
    settings: AlertSettings,
    thresholds: Thresholds,
    limits: Is10500Limits,
    admins: Sequence[str],
    test_group: str | None,
    source: str,
    sleep: Sleep = asyncio.sleep,
) -> list[AlertDecision]:
    """Run the rules for one device and deliver what they decide (§9.5 process_result)."""
    decisions = evaluate(
        conn, device_id, now_ts, settings=settings, thresholds=thresholds, limits=limits
    )
    if not decisions:
        return []
    result = build_structured_result(
        conn, device_id, source=source, area_id=area.area_id, limits=limits, now_ts=now_ts
    )
    quiet = quiet_mode_on(conn)
    for decision in decisions:
        recipients = recipients_for(conn, decision, area.area_id, admins=admins, quiet=quiet)
        texts = {
            lang: compose_alert(decision, result, lang, area.name)
            for lang in _languages(recipients, settings)
        }
        await deliver(
            conn,
            decision,
            texts,
            recipients,
            channel=channel,
            settings=settings,
            test_group=test_group,
            now_ts=now_ts,
            sleep=sleep,
        )
    return decisions


async def send_daily_summary(
    conn: sqlite3.Connection,
    area: Area,
    now_ts: int,
    *,
    channel: AlertChannel,
    settings: AlertSettings,
    test_group: str | None,
    llm_client: LLMClient | None,
    source: str,
    sleep: Sleep = asyncio.sleep,
) -> None:
    """§9.3 INFO "Daily summary" to subscribers who opted in: a G1 report (validated, §9.4)."""
    device_id = area.devices[0]
    try:
        result = build_structured_result(conn, device_id, source=source, area_id=area.area_id)
    except NoDataError:
        return
    quiet = quiet_mode_on(conn)
    opted_in = [] if quiet else subs.subscribers_for(conn, area.area_id, Severity.INFO)
    recipients = [Recipient(s.chat_id, s.language) for s in opted_in if s.severity_min == "INFO"]
    texts = {}
    for lang in _languages(recipients, settings):
        report = generate_g1_report(
            result, lang, client=llm_client, conn=conn, area_name=area.name, now_ts=now_ts
        )
        header = f"[INFO] {SUMMARY_TITLE[lang]} - {area.name}   {ist_text(result.reading.ts)}"
        texts[lang] = f"{header}\n\n{render_text(report.report, lang)}"
    decision = AlertDecision(
        device_id,
        "daily_summary",
        Severity.INFO,
        Severity.INFO,
        "summary",
        None,
        result.reading.ts,
    )
    await deliver(
        conn,
        decision,
        texts,
        recipients,
        channel=channel,
        settings=settings,
        test_group=test_group,
        now_ts=now_ts,
        sleep=sleep,
    )


async def broadcast(
    conn: sqlite3.Connection,
    text: str,
    *,
    channel: AlertChannel,
    settings: AlertSettings,
    test_group: str | None,
    now_ts: int = 0,
    sleep: Sleep = asyncio.sleep,
) -> tuple[int, int]:
    """Admin /broadcast (§9.2): a manual notice to every active subscriber (test group in test
    mode). The admin's text is sent as written."""
    if settings.test_mode:
        targets = (
            [(test_group, ADMIN_LANGUAGE, f"TEST MODE broadcast\n{text}")] if test_group else []
        )
    else:
        targets = [(s.chat_id, s.language, text) for s in subs.all_active(conn)]
    delivered, failed = await _send_all(
        targets, conn, channel=channel, settings=settings, sleep=sleep
    )
    log_alert(
        conn,
        device_id=None,
        ts=now_ts,
        severity=Severity.INFO,
        rule_id="broadcast",
        message_hash=_hash(text),
        recipients=len(targets),
        delivered=delivered,
        failed=failed,
    )
    return delivered, failed
