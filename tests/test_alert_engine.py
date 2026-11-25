"""Alert delivery: recipients, test mode, quiet mode, channels, messages, alerts_log (F10, §9).

A fake channel replaces Telegram (CLAUDE.md §5.1). The real TelegramChannel is tested with a fake
bot that raises the library's own errors (429 RetryAfter, 403 Forbidden).
"""

import asyncio
import re
import warnings
from datetime import timedelta

import pytest
from telegram.error import BadRequest, Forbidden, RetryAfter
from telegram.warnings import PTBDeprecationWarning

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.channels.base import DeliveryResult, DeliveryStatus
from backend.alerts.channels.sms_stub import SmsChannel
from backend.alerts.channels.telegram import TelegramChannel
from backend.alerts.engine import (
    broadcast,
    deliver,
    process_device,
    recipients_for,
    send_daily_summary,
    send_weekly_report,
)
from backend.alerts.log import quiet_mode_on, set_quiet_mode
from backend.alerts.messages import compose_alert, status_text
from backend.alerts.rules import AlertDecision, Severity, evaluate
from backend.alerts.settings import load_alert_settings
from backend.genai.prompts import ist_text
from backend.qc.thresholds import load_thresholds
from backend.results import Area, build_structured_result
from backend.structured_result import Verdict
from backend.terms import verdict_word
from tests.alert_helpers import AREA, DEVICE, LIMITS, STEP, T0, FakeChannel, no_sleep, run

THRESHOLDS = load_thresholds()
TEST_SETTINGS = load_alert_settings(THRESHOLDS)  # test_mode: true, as in the config file
LIVE = TEST_SETTINGS.model_copy(update={"test_mode": False})
PILOT = Area(AREA, "Test tank", (DEVICE,))
ADMINS = ("900",)
TEST_GROUP = "-100123"
DEVANAGARI = re.compile("[ऀ-ॿ]")
GURMUKHI = re.compile("[਀-੿]")


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    # Subscribers: area-01 in three languages and levels, one elsewhere, one blocked.
    for chat, area, lang, sev in [
        ("1", AREA, "en", "WARNING"),
        ("2", AREA, "hi", "CRITICAL"),
        ("3", AREA, "pa", "INFO"),
        ("4", "area-02", "en", "WARNING"),
        ("5", AREA, "en", "WARNING"),
    ]:
        subs.upsert_subscriber(connection, chat, area_id=area, language=lang, consent_ts=T0)
        subs.set_severity(connection, chat, sev)
    subs.mark_blocked(connection, "5")
    connection.commit()
    yield connection
    connection.close()


def decision(severity, audience=None, rule="exceeded:ph", kind="alert", parameter="ph", ts=None):
    return AlertDecision(
        device_id=DEVICE,
        rule_id=rule,
        severity=severity,
        audience=audience or severity,
        kind=kind,
        parameter=parameter,
        reading_ts=ts,
        detail={},
    )


def who(recipients):
    return sorted((r.chat_id, r.language) for r in recipients)


# --- recipients (§9.3 table) ---------------------------------------------------------------------


def test_critical_goes_to_every_subscriber_in_the_area_and_admins(conn):
    got = recipients_for(conn, decision(Severity.CRITICAL), AREA, admins=ADMINS, quiet=False)
    assert who(got) == [("1", "en"), ("2", "hi"), ("3", "pa"), ("900", "en")]


def test_warning_goes_to_warning_and_above_subscribers_and_admins(conn):
    got = recipients_for(conn, decision(Severity.WARNING), AREA, admins=ADMINS, quiet=False)
    assert who(got) == [("1", "en"), ("3", "pa"), ("900", "en")]


def test_maintenance_goes_to_admins_only(conn):
    d = decision(Severity.MAINTENANCE, rule="data_gap", parameter=None)
    assert who(recipients_for(conn, d, AREA, admins=ADMINS, quiet=False)) == [("900", "en")]


def test_recovery_reaches_everyone_who_got_the_alert(conn):
    d = decision(Severity.INFO, audience=Severity.CRITICAL, rule="recovered:ph", kind="recovery")
    got = recipients_for(conn, d, AREA, admins=ADMINS, quiet=False)
    assert who(got) == [("1", "en"), ("2", "hi"), ("3", "pa"), ("900", "en")]


def test_quiet_mode_suppresses_resident_alerts_but_not_admins(conn):
    got = recipients_for(conn, decision(Severity.CRITICAL), AREA, admins=ADMINS, quiet=True)
    assert who(got) == [("900", "en")]


def test_an_admin_who_subscribed_gets_one_message(conn):
    got = recipients_for(conn, decision(Severity.CRITICAL), AREA, admins=("1",), quiet=False)
    assert [r.chat_id for r in got].count("1") == 1


def test_quiet_mode_is_stored(conn):
    assert quiet_mode_on(conn) is False
    set_quiet_mode(conn, True, T0)
    assert quiet_mode_on(conn) is True
    set_quiet_mode(conn, False, T0 + 60)
    assert quiet_mode_on(conn) is False


# --- delivery, test mode and alerts_log ----------------------------------------------------------


def texts():
    return {"en": "EN text", "hi": "HI text", "pa": "PA text"}


def log_rows(conn):
    return conn.execute(
        "SELECT severity, rule_id, message_hash, recipients, delivered, failed FROM alerts_log "
        "WHERE rule_id NOT LIKE 'quiet_mode%' ORDER BY id"
    ).fetchall()


def test_live_delivery_is_logged_and_403_marks_blocked(conn):
    channel = FakeChannel(outcome={"2": DeliveryStatus.BLOCKED})
    d = decision(Severity.CRITICAL)
    recipients = recipients_for(conn, d, AREA, admins=ADMINS, quiet=False)
    asyncio.run(
        deliver(
            conn,
            d,
            texts(),
            recipients,
            channel=channel,
            settings=LIVE,
            test_group=None,
            now_ts=T0,
            sleep=no_sleep,
        )
    )
    assert sorted((c, lang) for c, _, lang in channel.sent) == who(recipients)
    assert ("2", "HI text", "hi") in channel.sent  # each person in their own language
    (row,) = log_rows(conn)
    assert (row["severity"], row["rule_id"]) == ("CRITICAL", "exceeded:ph")
    assert (row["recipients"], row["delivered"], row["failed"]) == (4, 3, 1)
    assert len(row["message_hash"]) == 64
    assert subs.get_subscriber(conn, "2").blocked  # §9.3: 403 -> blocked


def test_test_mode_sends_only_to_the_test_group_in_every_language(conn):
    channel = FakeChannel()
    d = decision(Severity.CRITICAL)
    recipients = recipients_for(conn, d, AREA, admins=ADMINS, quiet=False)
    asyncio.run(
        deliver(
            conn,
            d,
            texts(),
            recipients,
            channel=channel,
            settings=TEST_SETTINGS,
            test_group=TEST_GROUP,
            now_ts=T0,
            sleep=no_sleep,
        )
    )
    assert {c for c, _, _ in channel.sent} == {TEST_GROUP}
    assert sorted(lang for _, _, lang in channel.sent) == ["en", "hi", "pa"]
    assert all(
        text.startswith("TEST MODE") and "4 recipient" in text for _, text, _ in channel.sent
    )


def test_test_mode_maintenance_is_english_only(conn):
    channel = FakeChannel()
    d = decision(Severity.MAINTENANCE, rule="data_gap", parameter=None)
    asyncio.run(
        deliver(
            conn,
            d,
            texts(),
            recipients_for(conn, d, AREA, admins=ADMINS, quiet=False),
            channel=channel,
            settings=TEST_SETTINGS,
            test_group=TEST_GROUP,
            now_ts=T0,
            sleep=no_sleep,
        )
    )
    assert [(c, lang) for c, _, lang in channel.sent] == [(TEST_GROUP, "en")]


def test_test_mode_without_a_test_group_sends_nothing_but_logs(conn):
    channel = FakeChannel()
    d = decision(Severity.CRITICAL)
    asyncio.run(
        deliver(
            conn,
            d,
            texts(),
            recipients_for(conn, d, AREA, admins=ADMINS, quiet=False),
            channel=channel,
            settings=TEST_SETTINGS,
            test_group=None,
            now_ts=T0,
            sleep=no_sleep,
        )
    )
    assert channel.sent == []
    (row,) = log_rows(conn)
    assert row["recipients"] == 0  # logged, so cooldown and recovery still work


def test_broadcasts_are_throttled(conn):
    pauses = []

    async def record(seconds):
        pauses.append(seconds)

    d = decision(Severity.CRITICAL)
    asyncio.run(
        deliver(
            conn,
            d,
            texts(),
            recipients_for(conn, d, AREA, admins=ADMINS, quiet=False),
            channel=FakeChannel(),
            settings=LIVE,
            test_group=None,
            now_ts=T0,
            sleep=record,
        )
    )
    assert pauses and all(p == pytest.approx(1 / LIVE.broadcast_per_s) for p in pauses)


# --- the whole loop on stored readings -----------------------------------------------------------


def test_process_device_alerts_once_then_respects_the_cooldown(conn):
    last = run(conn, 3, ph=5.8)
    channel = FakeChannel()
    kwargs = dict(
        channel=channel,
        settings=LIVE,
        thresholds=THRESHOLDS,
        limits=LIMITS,
        admins=ADMINS,
        test_group=None,
        source="synthetic",
        sleep=no_sleep,
    )
    sent = asyncio.run(process_device(conn, DEVICE, PILOT, last + 30, **kwargs))
    assert [d.rule_id for d in sent] == ["exceeded:ph"]
    assert len(channel.sent) == 4
    english = next(text for c, text, _ in channel.sent if c == "1")
    assert english.startswith("[CRITICAL]") and "Test tank" in english
    assert asyncio.run(process_device(conn, DEVICE, PILOT, last + 90, **kwargs)) == []


def test_daily_summary_goes_to_opted_in_subscribers(conn):
    run(conn, 5)
    channel = FakeChannel()
    asyncio.run(
        send_daily_summary(
            conn,
            PILOT,
            T0 + 3600,
            channel=channel,
            settings=LIVE,
            test_group=None,
            llm_client=None,
            source="synthetic",
            sleep=no_sleep,
        )
    )
    assert [(c, lang) for c, _, lang in channel.sent] == [("3", "pa")]  # only severity INFO
    assert GURMUKHI.search(channel.sent[0][1]) and "ACCEPTABLE" in channel.sent[0][1]
    assert [r["rule_id"] for r in log_rows(conn)] == ["daily_summary"]


def test_broadcast_reaches_all_active_subscribers_or_only_the_test_group(conn):
    channel = FakeChannel()
    asyncio.run(
        broadcast(
            conn,
            "Maintenance at 3 pm",
            channel=channel,
            settings=LIVE,
            test_group=TEST_GROUP,
            sleep=no_sleep,
        )
    )
    assert sorted(c for c, _, _ in channel.sent) == ["1", "2", "3", "4"]  # not the blocked one
    channel = FakeChannel()
    asyncio.run(
        broadcast(
            conn,
            "Maintenance at 3 pm",
            channel=channel,
            settings=TEST_SETTINGS,
            test_group=TEST_GROUP,
            sleep=no_sleep,
        )
    )
    assert [c for c, _, _ in channel.sent] == [TEST_GROUP]


# --- messages (§9.4) -----------------------------------------------------------------------------


def critical_setup(conn):
    last = run(conn, 3, ph=5.8)
    (d,) = evaluate(conn, DEVICE, last + 30, settings=LIVE, thresholds=THRESHOLDS, limits=LIMITS)
    return d, build_structured_result(conn, DEVICE, source="synthetic", area_id=AREA)


def test_critical_message_follows_the_blueprint_design(conn):
    d, result = critical_setup(conn)
    text = compose_alert(d, result, "en", "Test tank")
    assert text.startswith("[CRITICAL] Water quality alert - Area: Test tank")
    assert ist_text(result.reading.ts) in text  # §9.4: the data time
    assert "single sensor node" in text  # §9.4: from a single sensor node
    assert "pH 5.8" in text and "EXCEEDED" in text
    assert text.index("Status:") < text.index("Readings:") < text.index("What to do:")
    assert "/status" in text


@pytest.mark.parametrize("language, script", [("hi", DEVANAGARI), ("pa", GURMUKHI)])
def test_alerts_are_written_in_hindi_and_punjabi(conn, language, script):
    d, result = critical_setup(conn)
    text = compose_alert(d, result, language, "Test tank")
    word = verdict_word(Verdict.EXCEEDED, language)  # S-41 (D-144): the verdict in the language
    assert script.search(text) and word in text and "EXCEEDED" not in text and "5.8" in text


def test_recovery_and_maintenance_messages(conn):
    _, result = critical_setup(conn)
    rec = decision(Severity.INFO, audience=Severity.CRITICAL, rule="recovered:ph", kind="recovery")
    assert compose_alert(rec, result, "en", "Test tank").startswith("[INFO] Back to normal")
    gap = decision(Severity.MAINTENANCE, rule="data_gap", parameter=None)
    text = compose_alert(gap, result, "en", "Test tank")
    assert text.startswith("[MAINTENANCE]") and DEVICE in text


def test_status_text_shows_the_verdict_before_the_wqi(conn):
    run(conn, 5)
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id=AREA)
    text = status_text(result, "en", "Test tank")
    assert text.index("ACCEPTABLE") < text.index("WQI")
    assert "does not replace" in text and "single sensor node" in text


def test_status_text_names_the_wqi_class_in_the_chosen_language():
    """S-36: the class after the WQI value stayed in English in Hindi and Punjabi messages."""
    from backend.alerts.messages import WQI_CLASS_TEXT
    from tests.genai_helpers import make_result

    result = make_result()
    english = result.wqi.wqi_class.value
    for lang in ("hi", "pa"):
        text = status_text(result, lang, "Test tank")
        assert f"({WQI_CLASS_TEXT[lang][english]})" in text and f"({english})" not in text


# --- channels (§9.1, §9.3 Telegram limits) -------------------------------------------------------


def flood(seconds: int) -> RetryAfter:
    """A 429 as Telegram's library raises it (its own deprecation notice is not ours to fix)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PTBDeprecationWarning)
        return RetryAfter(timedelta(seconds=seconds))


class FakeBot:
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = 0

    async def send_message(self, chat_id, text):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)


def test_telegram_429_is_retried_after_the_wait():
    waits = []

    async def record(seconds):
        waits.append(seconds)

    bot = FakeBot([flood(2)])
    result = asyncio.run(
        TelegramChannel(bot, max_retries_429=3, sleep=record).send("1", "x", lang="en")
    )
    assert result.status == DeliveryStatus.SENT and result.attempts == 2
    assert waits and waits[0] >= 2


def test_telegram_gives_up_after_the_retries():
    bot = FakeBot([flood(1)] * 10)
    result = asyncio.run(
        TelegramChannel(bot, max_retries_429=3, sleep=no_sleep).send("1", "x", lang="en")
    )
    assert result.status == DeliveryStatus.FAILED and bot.calls == 4


def test_telegram_403_means_blocked_and_other_errors_fail():
    blocked = FakeBot([Forbidden("Forbidden: bot was blocked by the user")])
    assert asyncio.run(TelegramChannel(blocked).send("1", "x", lang="en")).status == (
        DeliveryStatus.BLOCKED
    )
    bad = FakeBot([BadRequest("Bad Request: chat not found")])
    assert asyncio.run(TelegramChannel(bad).send("1", "x", lang="en")).status == (
        DeliveryStatus.FAILED
    )


def test_sms_stub_is_disabled():
    result = asyncio.run(SmsChannel().send("+910000000000", "x", lang="en"))
    assert result.status == DeliveryStatus.FAILED and "disabled" in result.error


# --- subscriber records (§4.2, §4.3) -------------------------------------------------------------


def test_subscriber_record_lifecycle(conn):
    s = subs.get_subscriber(conn, "1")
    assert (s.area_id, s.language, s.severity_min, s.consent_ts) == (AREA, "en", "WARNING", T0)
    subs.set_language(conn, "1", "pa")
    assert subs.get_subscriber(conn, "1").language == "pa"
    assert subs.delete_subscriber(conn, "1") is True  # /stop deletes the stored record
    assert subs.get_subscriber(conn, "1") is None
    assert subs.delete_subscriber(conn, "1") is False


def test_new_subscribers_get_warning_and_above_by_default(conn):
    subs.upsert_subscriber(conn, "77", area_id=AREA, language="hi", consent_ts=T0)
    assert subs.get_subscriber(conn, "77").severity_min == "WARNING"


@pytest.mark.parametrize(
    "call",
    [
        lambda c: subs.set_language(c, "1", "fr"),
        lambda c: subs.set_severity(c, "1", "MAINTENANCE"),
        lambda c: subs.upsert_subscriber(c, "8", area_id=AREA, language="de", consent_ts=T0),
    ],
)
def test_invalid_subscriber_values_are_refused(conn, call):
    with pytest.raises(ValueError):
        call(conn)


def test_alerts_are_based_on_fresh_readings_only(conn):
    # process_device after a long silence sends the data-gap notice, not a stale water alert.
    last = run(conn, 3, ph=5.8)
    channel = FakeChannel()
    sent = asyncio.run(
        process_device(
            conn,
            DEVICE,
            PILOT,
            last + 20 * 60,
            channel=channel,
            settings=LIVE,
            thresholds=THRESHOLDS,
            limits=LIMITS,
            admins=ADMINS,
            test_group=None,
            source="synthetic",
            sleep=no_sleep,
        )
    )
    assert [d.rule_id for d in sent] == ["data_gap"]
    assert [c for c, _, _ in channel.sent] == ["900"]
    assert STEP == 60


def test_anomaly_warning_names_a_likely_cause_not_a_diagnosis(conn):
    _, result = critical_setup(conn)
    d = AlertDecision(
        device_id=DEVICE,
        rule_id="anomaly",
        severity=Severity.WARNING,
        audience=Severity.WARNING,
        kind="alert",
        parameter=None,
        reading_ts=None,
        detail={
            "parameters": ["tds_ppm"],
            "since_ts": result.reading.ts,
            "cause": "Dissolved-salt input (saline or industrial discharge, groundwater mixing)",
            "confidence": "medium",
        },
    )
    text = compose_alert(d, result, "en", "Test tank")
    assert text.startswith("[WARNING] Unusual change") and "TDS" in text
    assert "dissolved-salt input" in text.lower() and "not a certain diagnosis" in text
    assert DEVANAGARI.search(compose_alert(d, result, "hi", "Test tank"))
    drift = decision(Severity.MAINTENANCE, rule="drift", parameter=None)
    assert "calibration" in compose_alert(drift, result, "en", "Test tank")


# --- PDF reports to Telegram (F22, §10.2) ----------------------------------------------------


class DocChannel(FakeChannel):
    """A fake channel that also takes documents."""

    def __init__(self, outcome=None):
        super().__init__(outcome)
        self.documents: list[tuple[str, str, bytes, str]] = []

    async def send_document(self, recipient_id, data, *, filename, caption, lang):
        self.documents.append((recipient_id, filename, data, caption))
        return DeliveryResult(self.outcome.get(recipient_id, DeliveryStatus.SENT), 1)


def test_daily_summary_comes_with_its_pdf(conn):
    run(conn, 5)
    channel = DocChannel()
    asyncio.run(
        send_daily_summary(
            conn,
            PILOT,
            T0 + 3600,
            channel=channel,
            settings=LIVE,
            test_group=None,
            llm_client=None,
            source="synthetic",
            sleep=no_sleep,
        )
    )
    ((chat, filename, data, caption),) = channel.documents
    assert chat == "3" and filename.endswith("_daily_31-Oct-2026_pa.pdf")
    assert data.startswith(b"%PDF-") and "Test tank" in caption
    assert [r["rule_id"] for r in log_rows(conn)] == ["daily_summary", "report:daily"]


def test_weekly_report_goes_to_the_test_group_in_every_language(conn):
    run(conn, 5)
    channel = DocChannel()
    asyncio.run(
        send_weekly_report(
            conn,
            PILOT,
            T0 + 3600,
            channel=channel,
            settings=TEST_SETTINGS,
            test_group=TEST_GROUP,
            llm_client=None,
            source="synthetic",
            sleep=no_sleep,
        )
    )
    assert {c for c, _, _, _ in channel.documents} == {TEST_GROUP}
    assert sorted(f.rsplit("_", 1)[1] for _, f, _, _ in channel.documents) == [
        "en.pdf",
        "hi.pdf",
        "pa.pdf",
    ]
    assert all(c.startswith("TEST MODE") and "weekly" in f for _, f, _, c in channel.documents)


class DocBot(FakeBot):
    async def send_document(self, chat_id, document, filename, caption):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)


def test_telegram_documents_get_the_same_429_and_403_handling():
    bot = DocBot([flood(1)])
    result = asyncio.run(
        TelegramChannel(bot, sleep=no_sleep).send_document(
            "1", b"%PDF-", filename="r.pdf", caption="c", lang="en"
        )
    )
    assert result.status == DeliveryStatus.SENT and result.attempts == 2
    blocked = DocBot([Forbidden("Forbidden: bot was blocked by the user")])
    result = asyncio.run(
        TelegramChannel(blocked).send_document(
            "1", b"%PDF-", filename="r.pdf", caption="c", lang="en"
        )
    )
    assert result.status == DeliveryStatus.BLOCKED


# --- P-28: the alert footnote does not ask residents to confirm the result -----------------------


def test_the_alert_note_is_a_disclaimer_not_a_request_to_confirm():
    from backend.alerts.messages import MSG

    lab = {"en": "laboratory testing", "hi": "प्रयोगशाला जाँच", "pa": "ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ"}
    confirm = {"en": "confirm", "hi": "पुष्टि", "pa": "ਪੁਸ਼ਟੀ"}
    for lang in ("en", "hi", "pa"):
        note = MSG[lang]["note"]
        assert lab[lang] in note  # still honest: the node does not replace a laboratory
        assert confirm[lang] not in note
