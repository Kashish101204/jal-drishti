"""The conversational assistant (F17, blueprint §8.3). Written before the code.

A scripted fake LLM stands in for Claude (no network, no cost). Checked here: the tool loop, the
deterministic verdict first for "can I drink it?", refusals for medical questions, the answer
validator (no invented numbers, no "safe" unless ACCEPTABLE, the right language), the tool-call
limits, the fallback and the per-user rate limit.
"""

import pytest

from backend import store
from backend.genai.assistant import (
    RateLimiter,
    answer_question,
    is_drinking_question,
    is_medical_question,
)
from backend.genai.client import LLMError, LLMResult, ToolCall
from backend.genai.prompts import DISCLAIMER
from backend.genai.tools import ToolContext
from backend.qc.thresholds import load_thresholds
from backend.results import Area
from tests.alert_helpers import AREA, DEVICE, run


class ScriptedToolClient:
    """Returns prepared turns: ("tools", [(name, args), ...]), ("text", "..."), or an LLMError."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def generate(self, system, user, *, json_mode=False, tools=None, turns=()):
        self.calls.append({"system": system, "user": user, "tools": tools, "turns": list(turns)})
        step = self.script.pop(0)
        if isinstance(step, LLMError):
            raise step
        kind, value = step
        if kind == "tools":
            calls = tuple(ToolCall(f"c{i}", n, a) for i, (n, a) in enumerate(value))
            return LLMResult(
                "", "fake-model", 3, "tool_use", 1, 1, calls, raw=f"RAW{len(self.calls)}"
            )
        return LLMResult(value, "fake-model", 3, "end_turn", 1, 1)


def make_ctx(ph=7.5):
    conn = store.connect(":memory:")
    run(conn, 30, ph=ph)
    return ToolContext(
        conn=conn,
        device_id=DEVICE,
        devices=(DEVICE,),
        area=Area(AREA, "Test tank", (DEVICE,)),
        source="synthetic",
        thresholds=load_thresholds(),
    )


@pytest.fixture
def ctx():
    c = make_ctx()
    yield c
    c.conn.close()


def ask(ctx, question, script, language="en"):
    client = ScriptedToolClient(script)
    return answer_question(question, language=language, client=client, ctx=ctx, now_ts=1), client


LATEST = ("tools", [("get_latest", {"device_id": DEVICE})])


# --- the §8.3 loop -------------------------------------------------------------------------


def test_tool_loop_answers_from_tool_results(ctx):
    answer, client = ask(
        ctx,
        "Is the water okay right now?",
        [LATEST, ("text", "pH is 7.5 and TDS is 200 mg/L; the verdict is " "ACCEPTABLE.")],
    )
    assert answer.source == "llm" and answer.tools_used == ("get_latest",)
    assert "pH is 7.5" in answer.text and answer.text.endswith(DISCLAIMER["en"])
    (turn,) = client.calls[1]["turns"]  # the second call sees what the tool returned
    assert turn.assistant_raw == "RAW1" and '"verdict": "ACCEPTABLE"' in turn.results[0].content
    rows = ctx.conn.execute("SELECT task, validation_passed FROM llm_log ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("G2:en", None), ("G2:en", 1)]


def test_invalid_arguments_go_back_to_the_model_as_an_error(ctx):
    answer, client = ask(
        ctx,
        "How has TDS changed?",
        [
            ("tools", [("get_trend", {"parameter": "tds_ppm", "hours": 5000})]),
            ("text", "I do not have that information."),
        ],
    )
    (turn,) = client.calls[1]["turns"]
    assert turn.results[0].is_error and answer.source == "llm"


def test_too_many_tool_calls_end_in_the_fallback(ctx):
    answer, _ = ask(ctx, "Tell me everything.", [LATEST] * 4 + [LATEST] * 4)
    assert answer.source == "fallback" and any("tool" in e for e in answer.errors)
    assert "/status" in answer.text


# --- deterministic rules -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question, expected",
    [
        ("Can I drink this water?", True),
        ("Is it safe for my children?", True),
        ("क्या मैं यह पानी पी सकता हूँ?", True),
        ("ਕੀ ਇਹ ਪਾਣੀ ਪੀਣ ਲਈ ਠੀਕ ਹੈ?", True),
        ("पीएच कितना है?", False),  # "pH" in Hindi starts with the same letters as "drink"
        ("How has TDS changed since morning?", False),
    ],
)
def test_drinking_questions_are_recognised(question, expected):
    assert is_drinking_question(question) is expected


def test_drinking_question_gets_the_deterministic_verdict_first(ctx):
    answer, _ = ask(
        ctx,
        "Can I drink this water?",
        [LATEST, ("text", "The pH is 7.5; please also test for bacteria.")],
    )
    assert answer.text.startswith("IS 10500 verdict: ACCEPTABLE.")


def test_verdict_first_even_without_an_llm(ctx):
    answer = answer_question(
        "क्या मैं यह पानी पी सकता हूँ?", language="hi", client=None, ctx=ctx, now_ts=1
    )
    # S-41: the verdict in Hindi words, then the readings and what to do, all from code (D-144)
    assert answer.text.startswith("IS 10500 निर्णय: स्वीकार्य") and answer.source == "fallback"
    assert "TDS" in answer.text and "क्या करें:" in answer.text


@pytest.mark.parametrize(
    "question, language",
    [
        ("What medicine should I take for diarrhoea?", "en"),
        ("दस्त के लिए कौन सी दवा लूँ?", "hi"),
        ("ਬੁਖ਼ਾਰ ਦਾ ਇਲਾਜ ਕੀ ਹੈ?", "pa"),
    ],
)
def test_medical_questions_are_refused_without_calling_the_llm(ctx, question, language):
    answer, client = ask(ctx, question, [], language=language)  # an empty script: any call fails
    assert answer.source == "refusal" and client.calls == []
    assert answer.text.endswith(DISCLAIMER[language])
    if language == "en":
        assert "doctor" in answer.text and "water authority" in answer.text


# --- the answer validator -------------------------------------------------------------------


def test_invented_number_is_retried_then_accepted(ctx):
    answer, client = ask(
        ctx,
        "What is the TDS?",
        [
            LATEST,
            ("text", "TDS is 950 mg/L."),
            LATEST,
            ("text", "TDS is 200 mg/L."),
        ],
    )
    assert answer.source == "llm" and "200" in answer.text
    assert "950" in client.calls[2]["user"]  # the retry carries the error
    assert any("950" in e for e in answer.errors)


def test_safe_claim_is_refused_when_the_verdict_is_not_acceptable():
    ctx = make_ctx(ph=5.8)  # EXCEEDED
    answer, _ = ask(
        ctx,
        "How is the water?",
        [
            LATEST,
            ("text", "The water is safe."),
            LATEST,
            ("text", "It is safe to use."),
        ],
    )
    assert answer.source == "fallback" and any("safe" in e for e in answer.errors)
    ctx.conn.close()


def test_answer_in_the_wrong_language_is_refused(ctx):
    answer, _ = ask(
        ctx,
        "पानी कैसा है?",
        [
            LATEST,
            ("text", "The verdict is ACCEPTABLE."),
            LATEST,
            ("text", "The verdict is OK."),
        ],
        language="hi",
    )
    assert answer.source == "fallback" and any("Hindi" in e for e in answer.errors)


def test_api_failure_gives_the_fallback_at_once(ctx):
    answer, client = ask(ctx, "Is the water okay?", [LLMError("timeout", "slow")])
    assert answer.source == "fallback" and len(client.calls) == 1


# --- §8.3 limits ---------------------------------------------------------------------------


def test_rate_limit_per_user():
    now = [1000.0]
    limiter = RateLimiter(limit=2, window_s=600, clock=lambda: now[0])
    assert limiter.allow("u1") and limiter.allow("u1") and not limiter.allow("u1")
    assert limiter.allow("u2")  # per user
    now[0] += 601
    assert limiter.allow("u1")


@pytest.mark.parametrize("question", ["My child has a fever after drinking it", "मुझे बुखार है"])
def test_medical_words(question):
    assert is_medical_question(question)


# --- S-41: a clear answer to "can I drink this water?" -------------------------------------------


def test_a_drinking_answer_gives_the_readings_and_what_to_do(ctx):
    answer, _ = ask(ctx, "Can I drink this water?", [("text", "NOTHING_MORE")])
    lines = answer.text.split("\n")
    assert lines[0].startswith("IS 10500 verdict: ACCEPTABLE.")
    assert any(line.startswith("• pH") for line in lines)
    assert any(line.startswith("• TDS") for line in lines)
    assert "What to do:" in answer.text and "_" not in answer.text


def test_nothing_more_from_the_model_leaves_the_facts_alone(ctx):
    answer, _ = ask(ctx, "Can I drink this water?", [("text", "NOTHING_MORE")])
    assert answer.source == "llm" and "NOTHING_MORE" not in answer.text


def test_the_model_is_told_the_facts_are_already_shown(ctx):
    _, client = ask(ctx, "Can I drink this water?", [("text", "NOTHING_MORE")])
    assert "Do not repeat any of it" in client.calls[0]["user"]


def test_other_questions_do_not_get_the_facts_block(ctx):
    answer, client = ask(ctx, "What is the pH?", [LATEST, ("text", "The pH is 7.5.")])
    assert not answer.text.startswith("IS 10500") and "Do not repeat" not in client.calls[0]["user"]
