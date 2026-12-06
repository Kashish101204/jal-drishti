"""Telegram bot commands (F10, blueprint §9.2, §4.3).

The command logic is plain functions that return a Reply, tested here without Telegram. The
python-telegram-bot wiring is checked by building the Application offline (no token is used).
"""

import re

import pytest

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.log import quiet_mode_on
from backend.alerts.settings import load_alert_settings
from backend.qc.thresholds import load_thresholds
from backend.reports.texts import TEXT as REPORT_TEXT
from backend.results import Area
from backend.structured_result import Verdict
from backend.terms import verdict_word
from bot import commands as cmd
from bot.main import COMMANDS, build_application
from tests.alert_helpers import AREA, DEVICE, run

ADMIN = "900"
USER = "101"
DEVANAGARI = re.compile("[ऀ-ॿ]")
GURMUKHI = re.compile("[਀-੿]")


@pytest.fixture
def ctx(tmp_path):
    db = tmp_path / "bot.sqlite"
    conn = store.connect(db)
    last = run(conn, 30)  # 30 minutes of normal, SYNTHETIC readings
    conn.close()
    return cmd.BotContext(
        db_path=db,
        areas=[Area(AREA, "Test tank", (DEVICE,))],
        admins=frozenset({ADMIN}),
        settings=load_alert_settings(),
        llm_client=None,  # templates only: no paid call in tests
        source="synthetic",
        clock=lambda: last + 30,
    )


def subscribe(ctx, chat=USER, lang="hi"):
    cmd.callback(ctx, chat, f"sub:area:{AREA}")
    cmd.callback(ctx, chat, f"sub:lang:{AREA}:{lang}")
    return cmd.callback(ctx, chat, f"sub:ok:{AREA}:{lang}")


def record(ctx, chat=USER):
    with ctx.connect() as conn:
        return subs.get_subscriber(conn, chat)


# --- onboarding and consent (§9.2, §4.3) ---------------------------------------------------------


def test_start_explains_the_alerts_and_what_is_stored_in_three_languages(ctx):
    text = cmd.start(ctx, USER).text
    assert "/subscribe" in text and "chat ID" in text and "/stop" in text
    assert DEVANAGARI.search(text) and GURMUKHI.search(text)


def test_subscribe_asks_area_then_language_then_consent(ctx):
    area = cmd.subscribe(ctx, USER)
    assert area.buttons == (("Test tank", f"sub:area:{AREA}"),)
    language = cmd.callback(ctx, USER, f"sub:area:{AREA}")
    assert [data for _, data in language.buttons] == [
        f"sub:lang:{AREA}:{x}" for x in ("en", "hi", "pa")
    ]
    consent = cmd.callback(ctx, USER, f"sub:lang:{AREA}:hi")
    assert DEVANAGARI.search(consent.text) and consent.buttons[0][1] == f"sub:ok:{AREA}:hi"
    assert record(ctx) is None  # nothing is stored before the person agrees


def test_agreeing_stores_chat_area_language_and_consent_time(ctx):
    reply = subscribe(ctx)
    s = record(ctx)
    assert (s.area_id, s.language, s.severity_min) == (AREA, "hi", "WARNING")
    assert s.consent_ts == ctx.clock()
    assert DEVANAGARI.search(reply.text)


def test_unknown_area_or_language_is_refused(ctx):
    cmd.callback(ctx, USER, "sub:ok:area-99:en")
    cmd.callback(ctx, USER, f"sub:ok:{AREA}:fr")
    assert record(ctx) is None


def test_stop_deletes_the_stored_record(ctx):
    subscribe(ctx)
    reply = cmd.stop(ctx, USER)
    assert record(ctx) is None and DEVANAGARI.search(reply.text)
    assert "no stored record" in cmd.stop(ctx, USER).text


def test_language_and_severity_can_be_changed(ctx):
    subscribe(ctx, lang="en")
    assert len(cmd.language(ctx, USER).buttons) == 3
    cmd.callback(ctx, USER, "lang:pa")
    assert record(ctx).language == "pa"
    assert [d for _, d in cmd.severity(ctx, USER).buttons] == [
        "sev:CRITICAL",
        "sev:WARNING",
        "sev:INFO",
    ]
    cmd.callback(ctx, USER, "sev:CRITICAL")
    assert record(ctx).severity_min == "CRITICAL"


def test_settings_need_a_subscription(ctx):
    assert "/subscribe" in cmd.callback(ctx, USER, "lang:hi").text
    assert record(ctx) is None


# --- information commands --------------------------------------------------------------------


def test_status_gives_the_verdict_first_in_the_subscriber_language(ctx):
    subscribe(ctx, lang="pa")
    text = cmd.status(ctx, USER).text
    assert text.startswith(REPORT_TEXT["pa"]["banner"])  # project rules §8, in Punjabi (S-41)
    word = verdict_word(Verdict.ACCEPTABLE, "pa")
    assert GURMUKHI.search(text) and word in text and "ACCEPTABLE" not in text
    assert text.index(word) < text.index("WQI")


def test_status_without_subscription_uses_the_only_area_in_english(ctx):
    text = cmd.status(ctx, USER).text
    assert "ACCEPTABLE" in text and "Test tank" in text


def test_report_is_the_validated_g1_report_and_is_rate_limited(ctx):
    subscribe(ctx, lang="en")
    text = cmd.report(ctx, USER).text
    assert "IS 10500 verdict: ACCEPTABLE" in text
    assert "not a substitute for laboratory testing" in text
    assert "wait" in cmd.report(ctx, USER).text  # §8.8 per-user rate limit on paid calls


def test_report_comes_with_the_pdf_in_the_subscriber_language(ctx):
    subscribe(ctx, lang="pa")
    reply = cmd.report(ctx, USER)
    filename, data = reply.document
    assert filename.endswith("_daily_31-Oct-2026_pa.pdf") and data.startswith(b"%PDF-")
    assert GURMUKHI.search(reply.text)


def test_trend_sends_a_png_chart(ctx):
    reply = cmd.trend(ctx, USER)
    assert reply.photo is not None and reply.photo[:8] == b"\x89PNG\r\n\x1a\n"
    assert "24" in reply.text and "single sensor node" in reply.text


def test_trend_without_data_says_so(ctx, tmp_path):
    empty = cmd.BotContext(**{**ctx.__dict__, "db_path": tmp_path / "empty.sqlite"})
    reply = cmd.trend(empty, USER)
    assert reply.photo is None and "No sensor data" in reply.text


def test_ask_puts_the_verdict_first_for_drinking_questions(ctx):
    text = cmd.ask(ctx, USER, "Can I drink the water?").text  # no LLM in tests
    assert text.startswith("SYNTHETIC DEMO DATA")
    assert "IS 10500 verdict: ACCEPTABLE." in text and "/status" in text


def test_ask_refuses_medical_questions(ctx):
    assert "doctor" in cmd.ask(ctx, USER, "Which medicine helps with fever?").text


def test_ask_needs_a_question_and_is_rate_limited(ctx):
    assert "/ask" in cmd.ask(ctx, USER, "  ").text
    for _ in range(5):
        cmd.ask(ctx, USER, "How is the water?")
    assert "many questions" in cmd.ask(ctx, USER, "How is the water?").text


def test_help_lists_every_resident_command_and_the_disclaimer(ctx):
    text = cmd.help_(ctx, USER).text
    for name in ("subscribe", "status", "report", "trend", "ask", "language", "severity", "stop"):
        assert f"/{name}" in text
    assert "not a substitute for laboratory testing" in text


# --- admin commands (§9.2) -------------------------------------------------------------------


def test_admin_commands_are_refused_for_residents(ctx):
    for reply in (
        cmd.stats(ctx, USER),
        cmd.mute(ctx, USER, "on"),
        cmd.broadcast(ctx, USER, "hello"),
    ):
        assert "only for the project team" in reply.text
    with ctx.connect() as conn:
        assert quiet_mode_on(conn) is False


def test_mute_switches_quiet_mode(ctx):
    assert "ON" in cmd.mute(ctx, ADMIN, "on").text
    with ctx.connect() as conn:
        assert quiet_mode_on(conn) is True
    cmd.mute(ctx, ADMIN, "off")
    with ctx.connect() as conn:
        assert quiet_mode_on(conn) is False
    assert "Usage" in cmd.mute(ctx, ADMIN, "").text


def test_stats_and_broadcast_for_admins(ctx):
    subscribe(ctx)
    text = cmd.stats(ctx, ADMIN).text
    assert "Subscribers: 1" in text and "Test mode: ON" in text
    reply = cmd.broadcast(ctx, ADMIN, "Tank cleaning at 3 pm")
    assert reply.outgoing == ("Tank cleaning at 3 pm",)
    assert "Usage" in cmd.broadcast(ctx, ADMIN, "  ").text


# --- python-telegram-bot wiring ------------------------------------------------------------------


def test_application_registers_every_command(ctx):
    app = build_application("123:offline-test", ctx, test_group=None)  # built, never started
    registered = set()
    for handlers in app.handlers.values():
        for handler in handlers:
            registered |= set(getattr(handler, "commands", ()))
    assert registered == set(COMMANDS)
    assert set(COMMANDS) >= {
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
    }


# --- team helper: chat IDs for .env (HT-25) ----------------------------------------------------


def test_chat_id_helper_lists_each_chat_once():
    from types import SimpleNamespace as NS

    from scripts.telegram_chat_ids import describe

    group = NS(id=-100123, type="supergroup", title="JD test group", first_name=None)
    person = NS(id=4242, type="private", title=None, first_name="Asha")
    updates = [NS(effective_chat=c) for c in (group, person, group)] + [NS(effective_chat=None)]
    assert describe(updates) == ["-100123\tsupergroup\tJD test group", "4242\tprivate\tAsha"]


# --- S-41: --demo answers from the SYNTHETIC demo database, labelled synthetic ----------------


def test_demo_mode_reads_the_synthetic_demo_and_labels_it(monkeypatch):
    import bot.main as bot_main

    monkeypatch.setattr(bot_main, "client_from_env", lambda: None)  # no LLM, no network
    environ = {"TELEGRAM_ADMIN_CHAT_IDS": "11, 22", "DATABASE_URL": "sqlite:///data/live.sqlite"}
    demo = bot_main.bot_context(demo=True, thresholds=load_thresholds(), environ=environ)
    live = bot_main.bot_context(demo=False, thresholds=load_thresholds(), environ=environ)
    assert demo.db_path == bot_main.DEMO_PATH and demo.source == "synthetic"
    assert live.db_path == store.sqlite_path_from_url(environ["DATABASE_URL"])
    assert live.source == "real"
    assert demo.admins == live.admins == frozenset({"11", "22"})
    assert cmd._banner(demo, "en") and not cmd._banner(live, "en")  # every demo reply is labelled
