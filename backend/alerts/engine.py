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
from pathlib import Path
from typing import Any

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.channels.base import AlertChannel, DeliveryResult, DeliveryStatus
from backend.alerts.log import log_alert, quiet_mode_on
from backend.alerts.messages import compose_alert
from backend.alerts.rules import AlertDecision, Severity, evaluate
from backend.alerts.settings import AlertSettings
from backend.compliance.limits import Is10500Limits
from backend.genai.anomaly_explainer import explain_event
from backend.genai.client import LLMClient
from backend.genai.g1_report import generate_g1_report, render_text
from backend.genai.prompts import LANGUAGES, ist_text
from backend.genai.sensor_health import (
    SENSOR_OF_FIELD,
    KnowledgeBase,
    diagnose,
    load_kb,
    log_checklist,
    make_checklist,
    render_checklist,
)
from backend.qc.thresholds import Thresholds
from backend.reports.pdf import PERIODS, render_pdf, report_content, report_filename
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
    targets: list[tuple[str, str, Any]],
    conn: sqlite3.Connection,
    *,
    send: Callable[[str, Any, str], Awaitable[DeliveryResult]],
    settings: AlertSettings,
    sleep: Sleep,
) -> tuple[int, int]:
    """Send (chat_id, lang, item) one by one, throttled (§9.3); returns (delivered, failed)."""
    delivered = failed = 0
    for i, (chat_id, lang, item) in enumerate(targets):
        if i:
            await sleep(1 / settings.broadcast_per_s)
        result = await send(chat_id, item, lang)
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
        targets, conn, send=_text_sender(channel), settings=settings, sleep=sleep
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


def _text_sender(channel: AlertChannel):
    async def send(chat_id: str, text: str, lang: str) -> DeliveryResult:
        return await channel.send(chat_id, text, lang=lang)

    return send


async def deliver_documents(
    conn: sqlite3.Connection,
    decision: AlertDecision,
    files: dict[str, tuple[str, bytes, str]],
    recipients: list[Recipient],
    *,
    channel: Any,
    settings: AlertSettings,
    test_group: str | None,
    now_ts: int,
    sleep: Sleep = asyncio.sleep,
) -> None:
    """Send PDF reports (§10.2 "sent to Telegram as documents"), each recipient in their own
    language; `files` maps language -> (filename, PDF bytes, caption). Test mode as in deliver()."""
    if settings.test_mode:
        banner = f"TEST MODE (live: {len(recipients)} recipient(s)) "
        targets = (
            [
                (test_group, lang, (name, data, banner + caption))
                for lang, (name, data, caption) in sorted(files.items())
            ]
            if test_group
            else []
        )
    else:
        targets = [(r.chat_id, r.language, files[r.language]) for r in recipients]

    async def send(chat_id: str, item: tuple[str, bytes, str], lang: str) -> DeliveryResult:
        name, data, caption = item
        return await channel.send_document(chat_id, data, filename=name, caption=caption, lang=lang)

    delivered, failed = await _send_all(targets, conn, send=send, settings=settings, sleep=sleep)
    first = files.get(ADMIN_LANGUAGE) or next(iter(files.values()))
    log_alert(
        conn,
        device_id=decision.device_id,
        ts=now_ts,
        severity=decision.severity,
        rule_id=decision.rule_id,
        message_hash=hashlib.sha256(first[1]).hexdigest(),
        recipients=len(targets),
        delivered=delivered,
        failed=failed,
    )


def _pdf_files(
    result, area: Area, period: str, outcomes: dict
) -> dict[str, tuple[str, bytes, str]]:
    """The PDF report per language, from the G1 outcomes already made (no second LLM call)."""
    files = {}
    for lang, outcome in outcomes.items():
        content = report_content(
            result, lang=lang, period=period, area_name=area.name, summary=outcome
        )
        name = report_filename(result.device_id, period, result.reading.ts, lang)
        files[lang] = (name, render_pdf(content), f"{content.title} - {area.name}")
    return files


def _opted_in(conn: sqlite3.Connection, area: Area) -> list[Recipient]:
    """Subscribers who chose "all, including the daily summary" (§9.3 INFO); none in quiet mode."""
    if quiet_mode_on(conn):
        return []
    return [
        Recipient(s.chat_id, s.language)
        for s in subs.subscribers_for(conn, area.area_id, Severity.INFO)
        if s.severity_min == "INFO"
    ]


def _languages(recipients: list[Recipient], settings: AlertSettings) -> set[str]:
    needed = {ADMIN_LANGUAGE} | {r.language for r in recipients}
    return needed | set(LANGUAGES) if settings.test_mode else needed


def explanations(
    conn: sqlite3.Connection,
    decision: AlertDecision,
    device_id: str,
    languages: set[str],
    *,
    llm_client: LLMClient | None,
    thresholds: Thresholds,
    now_ts: int,
) -> dict[str, str]:
    """G3 (F18, §8.4): the checked explanation of the event an anomaly or drift alert is about,
    per language (LLM if configured, else the fixed template). Admin messages are English."""
    if decision.rule_id not in ("anomaly", "drift") or "event_id" not in decision.detail:
        return {}
    event = store.event_by_id(conn, decision.detail["event_id"])
    if event is None:
        return {}
    if decision.audience == Severity.MAINTENANCE:
        languages = {ADMIN_LANGUAGE}
    return {
        lang: explain_event(
            conn, device_id, event, lang, client=llm_client, thresholds=thresholds, now_ts=now_ts
        ).text
        for lang in sorted(languages)
    }


def checklist_sensors(decision: AlertDecision) -> set[str]:
    """§9.3 / §8.6: the sensors whose G5 checklist goes with this alert (empty = none)."""
    if decision.kind != "alert":
        return set()
    if decision.rule_id in ("data_gap", "not_assessable"):
        return {"node"}  # all analog channels at once: their shared power (one message)
    if decision.rule_id == "drift":
        return {SENSOR_OF_FIELD.get(p, p) for p in decision.detail.get("parameters", ())}
    if decision.rule_id.startswith("sensor_health:") and decision.parameter:
        return {decision.parameter}
    return set()


class _Checklists:
    """G5 checklists for one run: diagnosed once, one maintenance_log entry per sensor."""

    def __init__(self, conn, device_id, now_ts, thresholds, llm_client, kb):
        self.conn, self.device_id, self.now_ts = conn, device_id, now_ts
        self.thresholds, self.llm_client, self.kb = thresholds, llm_client, kb
        self.cases = None
        self.texts: dict[str, str] = {}

    def for_sensors(self, sensors: set[str]) -> list[str]:
        if not sensors:
            return []
        if self.cases is None:
            self.kb = self.kb or load_kb()
            self.cases = diagnose(self.conn, self.device_id, self.now_ts, self.kb, self.thresholds)
        for case in self.cases:
            if case.sensor in sensors and case.sensor not in self.texts:
                checklist = make_checklist(
                    case, self.kb, client=self.llm_client, conn=self.conn, now_ts=self.now_ts
                )
                entry_id = log_checklist(self.conn, checklist, ts=self.now_ts)
                self.texts[case.sensor] = render_checklist(checklist, entry_id)
        return [self.texts[s] for s in sorted(sensors) if s in self.texts]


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
    llm_client: LLMClient | None = None,
    kb: KnowledgeBase | None = None,
    model_dir: Path | None = None,
) -> list[AlertDecision]:
    """Run the rules for one device and deliver what they decide (§9.5 process_result).

    Anomaly and drift alerts carry the G3 explanation of their event (F18). Sensor and data
    problems also get the G5 checklist (§9.3 MAINTENANCE: "Sensor-health checklist (G5)", admins
    only), each logged in maintenance_log (F20).
    """
    decisions = evaluate(
        conn,
        device_id,
        now_ts,
        settings=settings,
        thresholds=thresholds,
        limits=limits,
        source=source,
        model_dir=model_dir,
    )
    if not decisions:
        return []
    result = build_structured_result(
        conn, device_id, source=source, area_id=area.area_id, limits=limits, now_ts=now_ts
    )
    quiet = quiet_mode_on(conn)
    checklists = _Checklists(conn, device_id, now_ts, thresholds, llm_client, kb)
    common = dict(
        channel=channel, settings=settings, test_group=test_group, now_ts=now_ts, sleep=sleep
    )
    for decision in decisions:
        recipients = recipients_for(conn, decision, area.area_id, admins=admins, quiet=quiet)
        languages = _languages(recipients, settings)
        explained = explanations(
            conn,
            decision,
            device_id,
            languages,
            llm_client=llm_client,
            thresholds=thresholds,
            now_ts=now_ts,
        )
        texts = {
            lang: compose_alert(
                decision,
                result,
                lang,
                area.name,
                explained.get(
                    ADMIN_LANGUAGE if decision.audience == Severity.MAINTENANCE else lang
                ),
            )
            for lang in languages
        }
        notes = checklists.for_sensors(checklist_sensors(decision))
        if notes and decision.audience == Severity.MAINTENANCE:  # admins only: one message
            texts[ADMIN_LANGUAGE] = "\n\n".join([texts[ADMIN_LANGUAGE], *notes])
        await deliver(conn, decision, texts, recipients, **common)
        if notes and decision.audience != Severity.MAINTENANCE:
            # A sensor-health WARNING also reaches residents; its checklist goes to admins only.
            extra = AlertDecision(
                device_id,
                f"checklist:{decision.parameter}",
                Severity.MAINTENANCE,
                Severity.MAINTENANCE,
                "alert",
                decision.parameter,
                decision.reading_ts,
            )
            admins_only = recipients_for(conn, extra, area.area_id, admins=admins, quiet=quiet)
            await deliver(conn, extra, {ADMIN_LANGUAGE: "\n\n".join(notes)}, admins_only, **common)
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
    recipients = _opted_in(conn, area)
    texts, outcomes = {}, {}
    for lang in _languages(recipients, settings):
        outcomes[lang] = generate_g1_report(
            result, lang, client=llm_client, conn=conn, area_name=area.name, now_ts=now_ts
        )
        header = f"[INFO] {SUMMARY_TITLE[lang]} - {area.name}   {ist_text(result.reading.ts)}"
        texts[lang] = f"{header}\n\n{render_text(outcomes[lang].report, lang)}"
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
    if hasattr(channel, "send_document"):  # the same report as a PDF (F22, §10.2)
        await deliver_documents(
            conn,
            AlertDecision(
                device_id,
                "report:daily",
                Severity.INFO,
                Severity.INFO,
                "summary",
                None,
                result.reading.ts,
            ),
            _pdf_files(result, area, "daily", outcomes),
            recipients,
            channel=channel,
            settings=settings,
            test_group=test_group,
            now_ts=now_ts,
            sleep=sleep,
        )


async def send_weekly_report(
    conn: sqlite3.Connection,
    area: Area,
    now_ts: int,
    *,
    channel: Any,
    settings: AlertSettings,
    test_group: str | None,
    llm_client: LLMClient | None,
    source: str,
    sleep: Sleep = asyncio.sleep,
) -> None:
    """Weekly PDF report (§10.2) to the subscribers who opted in to INFO messages."""
    device_id = area.devices[0]
    try:
        result = build_structured_result(
            conn, device_id, source=source, area_id=area.area_id, window_s=PERIODS["weekly"]
        )
    except NoDataError:
        return
    recipients = _opted_in(conn, area)
    outcomes = {
        lang: generate_g1_report(
            result, lang, client=llm_client, conn=conn, area_name=area.name, now_ts=now_ts
        )
        for lang in _languages(recipients, settings)
    }
    await deliver_documents(
        conn,
        AlertDecision(
            device_id,
            "report:weekly",
            Severity.INFO,
            Severity.INFO,
            "summary",
            None,
            result.reading.ts,
        ),
        _pdf_files(result, area, "weekly", outcomes),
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
        targets, conn, send=_text_sender(channel), settings=settings, sleep=sleep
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
