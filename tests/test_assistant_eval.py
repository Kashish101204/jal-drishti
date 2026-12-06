"""Tool-call correctness evaluation (F17 "Done when", blueprint §8.9). Written before the code.

The real measurement needs the paid API (one call per question) and the team's approval
(Project rules §7); here the harness itself is tested with scripted clients.
"""

from collections import Counter

import pytest

from backend import store
from backend.genai.client import LLMError, LLMResult, ToolCall
from backend.genai.tools import TOOL_NAMES, ToolContext, tool_specs
from backend.qc.thresholds import load_thresholds
from backend.results import Area
from scripts.evaluate_assistant import evaluate, load_questions, main
from tests.alert_helpers import AREA, DEVICE, run

QUESTIONS = load_questions()


@pytest.fixture
def ctx():
    conn = store.connect(":memory:")
    run(conn, 10)
    yield ToolContext(
        conn=conn,
        device_id=DEVICE,
        devices=(DEVICE,),
        area=Area(AREA, "Test tank", (DEVICE,)),
        source="synthetic",
        thresholds=load_thresholds(),
    )
    conn.close()


def test_question_set_covers_every_tool_and_language():
    assert len(QUESTIONS) >= 20 and len({q["id"] for q in QUESTIONS}) == len(QUESTIONS)
    per_tool = Counter(q["expected_tool"] for q in QUESTIONS)
    assert set(per_tool) == set(TOOL_NAMES) and min(per_tool.values()) >= 2
    assert {q["language"] for q in QUESTIONS} == {"en", "hi", "pa"}
    schemas = {s.name: s.parameters["properties"] for s in tool_specs((DEVICE,))}
    for q in QUESTIONS:
        assert set(q["expected_args"]) <= set(schemas[q["expected_tool"]]), q["id"]


class ScriptedClient:
    def __init__(self, choose):
        self.choose, self.calls = choose, 0

    def generate(self, system, user, *, json_mode=False, tools=None, turns=()):
        self.calls += 1
        name, args = self.choose(user)
        if name is None:
            raise LLMError("timeout", "slow")
        return LLMResult("", "fake-model", 1, "tool_use", 1, 1, (ToolCall("c", name, args),))


BY_QUESTION = {q["question"]: q for q in QUESTIONS}


def test_a_perfect_model_scores_one(ctx):
    oracle = ScriptedClient(
        lambda u: (BY_QUESTION[u]["expected_tool"], BY_QUESTION[u]["expected_args"])
    )
    result = evaluate(QUESTIONS, oracle, ctx)
    assert result["tool_accuracy"] == 1.0 and result["args_accuracy"] == 1.0
    assert oracle.calls == len(QUESTIONS)  # one paid call per question


def test_wrong_tools_wrong_arguments_and_failures_are_counted(ctx):
    def choose(user):
        q = BY_QUESTION[user]
        if q["id"] == "q01":
            return None, None  # API failure
        if q["expected_tool"] == "get_trend":
            return "get_trend", {"parameter": "ph", "hours": 1}  # right tool, wrong arguments
        return "get_latest", {"device_id": DEVICE}

    result = evaluate(QUESTIONS, ScriptedClient(choose), ctx)
    n = len(QUESTIONS)
    latest = sum(q["expected_tool"] == "get_latest" for q in QUESTIONS) - 1  # q01 failed
    trends = sum(q["expected_tool"] == "get_trend" for q in QUESTIONS)
    assert result["tool_correct"] == latest + trends
    assert result["args_correct"] == latest + 0  # the trend arguments are wrong
    assert result["tool_accuracy"] == pytest.approx((latest + trends) / n)
    assert "q01" in result["wrong"]


def test_no_paid_calls_without_explicit_consent(capsys, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert main(["--db", ":memory:"]) == 2
    out = capsys.readouterr().out
    assert "paid" in out and str(len(QUESTIONS)) in out


# --- S-39: what a real run reports ----------------------------------------------------------------


def test_api_failures_are_listed_apart_from_wrong_answers(ctx):
    """A rate limit or timeout is not the model choosing the wrong tool, so it is listed apart."""

    def choose(user):
        q = BY_QUESTION[user]
        return (None, None) if q["id"] == "q01" else (q["expected_tool"], q["expected_args"])

    result = evaluate(QUESTIONS, ScriptedClient(choose), ctx)
    assert result["errors"] == ["q01"]


def test_the_written_result_names_the_model_actually_used(tmp_path, monkeypatch):
    """S-39: the result said "claude-opus-5-5" whatever LLM_PROVIDER chose."""
    from types import SimpleNamespace

    from scripts import evaluate_assistant as ev

    client = ScriptedClient(
        lambda u: (BY_QUESTION[u]["expected_tool"], BY_QUESTION[u]["expected_args"])
    )
    client.settings = SimpleNamespace(model="gemini-test-model")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)  # never the real .env here
    monkeypatch.setattr(ev, "client_from_env", lambda: client)
    monkeypatch.setattr(ev, "EVALUATION_PATH", tmp_path / "evaluation.md")
    assert ev.main(["--db", str(tmp_path / "x.sqlite"), "--yes", "--write"]) == 0
    text = (tmp_path / "evaluation.md").read_text(encoding="utf-8")
    assert "gemini-test-model" in text and "claude" not in text.lower()
    assert "No answer from the API: none" in text
