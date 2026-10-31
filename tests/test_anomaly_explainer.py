"""Anomaly explainer (F18, G3, blueprint §8.4). Written before the code.

F18 "Done when": tests with mocked LLM output confirm the explanation keeps the rule-chosen
category, mentions uncertainty and passes the validator; the fallback template is tested.
SYNTHETIC readings only; no real LLM call.
"""

import asyncio
import json

import pytest

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.engine import process_device
from backend.alerts.settings import load_alert_settings
from backend.genai.anomaly_explainer import (
    check_explanation,
    event_payload,
    explain_event,
    main,
    template_explanation,
)
from backend.genai.client import LLMError
from backend.genai.validator import extract_numbers
from backend.ml.attribution.rules import (
    ACIDIC,
    ALKALINE,
    DRIFT,
    RUNOFF,
    SALT,
    SENSOR_FAULT,
    THERMAL,
)
from backend.qc.thresholds import load_thresholds
from backend.results import Area
from backend.structured_result import Event
from tests.alert_helpers import AREA, DEVICE, LIMITS, T0, FakeChannel, add, no_sleep
from tests.genai_helpers import ScriptedClient

TH = load_thresholds()
LIVE = load_alert_settings(TH).model_copy(update={"test_mode": False})
PILOT = Area(AREA, "Test tank", (DEVICE,))
TEN_MIN = 600
E0 = T0 + 86_400  # the event starts after a full 24 h baseline
E1 = E0 + 7_200  # two hours


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def salt_readings(conn) -> None:
    """SYNTHETIC: TDS 200 for 24 h, then 480 for two hours (turbidity and pH unchanged)."""
    for ts in range(T0, E0, TEN_MIN):
        add(conn, ts, tds=200.0)
    for ts in range(E0, E1 + 1, TEN_MIN):
        add(conn, ts, tds=480.0)


def event(category=SALT, confidence="medium", kind="change-point", params=("tds_ppm",)):
    return Event(
        type=kind,
        ts_start=E0,
        ts_end=E1,
        parameters=params,
        magnitude=8.0,
        severity="high",
        cause_category=category,
        cause_confidence=confidence,
        explanation="rule text (F12)",
    )


def answer(text: str) -> str:
    return json.dumps({"explanation": text})


GOOD_EN = (
    "TDS rose from 200 to 480 mg/L over 120 minutes while the other readings stayed steady, "
    "which fits dissolved-salt input; this is a likely cause, not a certain diagnosis."
)
GOOD_HI = (
    "TDS 200 से बढ़कर 480 mg/L हो गया, जो घुले हुए नमक के प्रवेश से मेल खाता है; यह संभावित "
    "कारण है, पक्का निदान नहीं।"
)


# --- the input (§8.4: the event, nearby readings, QC flags, the rule-based category) ----------


def test_payload_has_the_event_nearby_readings_flags_and_the_rule_category(conn):
    salt_readings(conn)
    p = event_payload(conn, DEVICE, event(), "en", TH)
    (tds,) = p["readings"]
    assert (tds["parameter"], tds["unit"]) == ("TDS", "mg/L")
    assert (tds["before_median"], tds["during_median"]) == (200, 480)
    assert p["duration_minutes"] == 120 and p["compared_with_previous_hours"] == 24
    assert p["likely_cause"].startswith("dissolved-salt input")
    assert p["confidence"] == "medium" and p["quality_flags"] == []


def test_payload_uses_the_requested_language_for_the_cause(conn):
    salt_readings(conn)
    assert "नमक" in event_payload(conn, DEVICE, event(), "hi", TH)["likely_cause"]
    assert "ਲੂਣ" in event_payload(conn, DEVICE, event(), "pa", TH)["likely_cause"]


# --- the fallback template passes the same checks, for every category and language ------------


@pytest.mark.parametrize("category", [SALT, RUNOFF, ACIDIC, ALKALINE, THERMAL, SENSOR_FAULT, DRIFT])
@pytest.mark.parametrize("language", ["en", "hi", "pa"])
def test_template_passes_the_validator(conn, category, language):
    salt_readings(conn)
    p = event_payload(conn, DEVICE, event(category), language, TH)
    text = template_explanation(p, language)
    allowed = extract_numbers(json.dumps(p, ensure_ascii=False))
    assert (
        check_explanation(
            text, allowed=allowed, category=category, language=language, max_sentences=2
        )
        == []
    )


def test_template_without_a_likely_cause_says_so(conn):
    salt_readings(conn)
    p = event_payload(conn, DEVICE, event(category=None, confidence="low"), "en", TH)
    assert "no likely cause" in template_explanation(p, "en")


# --- the LLM's wording, checked ------------------------------------------------------------


def test_a_good_explanation_is_used_and_logged(conn):
    salt_readings(conn)
    client = ScriptedClient([answer(GOOD_EN)])
    out = explain_event(conn, DEVICE, event(), "en", client=client, thresholds=TH, now_ts=E1)
    assert (out.source, out.text, out.attempts) == ("llm", GOOD_EN, 1)
    row = conn.execute("SELECT task, validation_passed FROM llm_log").fetchone()
    assert tuple(row) == ("G3:en", 1)


def test_a_hindi_explanation(conn):
    salt_readings(conn)
    client = ScriptedClient([answer(GOOD_HI)])
    out = explain_event(conn, DEVICE, event(), "hi", client=client, thresholds=TH, now_ts=E1)
    assert out.source == "llm" and out.text == GOOD_HI


BAD = {
    "another cause": "TDS rose from 200 to 480 mg/L, likely from surface runoff.",
    "cause left out": "TDS rose from 200 to 480 mg/L; the reason is not certain.",
    "no uncertainty": "TDS rose from 200 to 480 mg/L because of dissolved-salt input.",
    "invented number": "TDS rose from 200 to 950 mg/L, likely dissolved-salt input.",
    "safe claim": "TDS rose to 480 mg/L, likely from dissolved salt, but the water is safe.",
    "three sentences": "TDS rose to 480 mg/L. It is likely salt input. Nothing else changed.",
    "not json": "TDS rose, likely salt.",
}


@pytest.mark.parametrize("problem", list(BAD))
def test_a_bad_explanation_falls_back_to_the_template(conn, problem):
    salt_readings(conn)
    bad = BAD[problem] if problem == "not json" else answer(BAD[problem])
    client = ScriptedClient([bad, bad])
    out = explain_event(conn, DEVICE, event(), "en", client=client, thresholds=TH, now_ts=E1)
    assert out.source == "template" and out.attempts == 2 and out.errors
    p = event_payload(conn, DEVICE, event(), "en", TH)
    assert out.text == template_explanation(p, "en")
    passed = [r[0] for r in conn.execute("SELECT validation_passed FROM llm_log")]
    assert passed == [0, 0]


def test_english_is_refused_when_hindi_was_asked(conn):
    salt_readings(conn)
    client = ScriptedClient([answer(GOOD_EN), answer(GOOD_EN)])
    out = explain_event(conn, DEVICE, event(), "hi", client=client, thresholds=TH, now_ts=E1)
    assert out.source == "template" and any("Hindi" in e for e in out.errors)


def test_the_retry_carries_the_problems_and_can_succeed(conn):
    salt_readings(conn)
    client = ScriptedClient([answer(BAD["invented number"]), answer(GOOD_EN)])
    out = explain_event(conn, DEVICE, event(), "en", client=client, thresholds=TH, now_ts=E1)
    assert (out.source, out.attempts) == ("llm", 2)
    assert "950" in client.calls[1]["user"]


def test_no_likely_cause_and_no_llm_need_no_call(conn):
    salt_readings(conn)
    client = ScriptedClient([])
    uncaused = event(category=None, confidence="low")
    out = explain_event(conn, DEVICE, uncaused, "en", client=client, thresholds=TH, now_ts=E1)
    assert out.source == "template" and client.calls == []
    out = explain_event(conn, DEVICE, event(), "en", client=None, thresholds=TH, now_ts=E1)
    assert out.source == "template" and out.attempts == 0


def test_an_api_failure_gives_the_template(conn):
    salt_readings(conn)
    client = ScriptedClient(
        [LLMError("timeout", "no answer", model="fake-model", latency_ms=30_000)]
    )
    out = explain_event(conn, DEVICE, event(), "en", client=client, thresholds=TH, now_ts=E1)
    assert out.source == "template" and "LLM call failed" in out.errors[0]


# --- with the alert engine ---------------------------------------------------------------------


def engine_run(conn, now_ts, **extra):
    channel = FakeChannel()
    sent = asyncio.run(
        process_device(
            conn,
            DEVICE,
            PILOT,
            now_ts,
            channel=channel,
            settings=LIVE,
            thresholds=TH,
            limits=LIMITS,
            admins=("900",),
            test_group=None,
            source="synthetic",
            sleep=no_sleep,
            **extra,
        )
    )
    return [d.rule_id for d in sent], channel.sent


def test_the_anomaly_warning_carries_the_explanation(conn):
    salt_readings(conn)
    subs.upsert_subscriber(conn, "1", area_id=AREA, language="en", consent_ts=T0)
    store.replace_events(conn, DEVICE, T0, [event()])
    conn.commit()
    client = ScriptedClient([answer(GOOD_EN)])
    rules, sent = engine_run(conn, E1 + 30, llm_client=client)
    assert rules == ["anomaly"]
    resident = next(text for chat, text, _ in sent if chat == "1")
    assert resident.startswith("[WARNING] Unusual change") and GOOD_EN in resident
    assert len(client.calls) == 1  # one language needed (English)


def test_the_drift_notice_carries_the_template_explanation_without_an_llm(conn):
    for ts in range(T0, E1 + 1, TEN_MIN):
        add(conn, ts)
    store.replace_events(conn, DEVICE, T0, [event(DRIFT, "low", "drift", ("ph",))])
    conn.commit()
    rules, sent = engine_run(conn, E1 + 30)
    assert rules == ["drift"]
    ((chat, text, _),) = sent
    assert chat == "900" and "Compared with the previous 24 hours" in text
    assert "possible sensor drift" in text


# --- command line ------------------------------------------------------------------------------


def test_command_line_prints_template_explanations(tmp_path, capsys):
    path = tmp_path / "synthetic" / "x.sqlite"
    path.parent.mkdir()
    connection = store.connect(path)
    salt_readings(connection)
    store.replace_events(connection, DEVICE, T0, [event()])
    connection.commit()
    connection.close()
    assert main(["--db", str(path), "--template-only", "--lang", "en"]) == 0
    out = capsys.readouterr().out
    assert "SYNTHETIC" in out and "dissolved-salt input" in out


def test_template_when_every_reading_was_flagged(conn):
    from backend.structured_result import QualityFlag

    for ts in range(T0, E1 + 1, TEN_MIN):
        add(conn, ts, flag=int(QualityFlag.PH_SPIKE) if ts >= E0 else 0)
    fault = event(SENSOR_FAULT, "high", "fault", ("ph",))
    for language in ("en", "hi", "pa"):
        p = event_payload(conn, DEVICE, fault, language, TH)
        text = template_explanation(p, language)
        allowed = extract_numbers(json.dumps(p, ensure_ascii=False))
        assert (
            check_explanation(
                text, allowed=allowed, category=SENSOR_FAULT, language=language, max_sentences=2
            )
            == []
        )
    assert template_explanation(event_payload(conn, DEVICE, fault, "en", TH), "en").startswith(
        "The readings during this event could not be compared with the previous 24 hours"
    )
