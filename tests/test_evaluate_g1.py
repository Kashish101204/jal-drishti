"""G1 report evaluation (F23, blueprint §8.9: number-consistency pass rate and verdict fidelity).
Written before the code. Offline: a fake model, no network and no cost. A correct answer is the
fixed template's own text, which the validator accepts for every verdict and language.
"""

import pytest

from backend import store
from backend.genai.client import LLMError
from backend.genai.prompts import prompt_payload
from backend.genai.templates import template_report
from backend.structured_result import Verdict
from scripts.evaluate_g1 import (
    Case,
    Paced,
    choose_timestamps,
    evaluate,
    main,
    summarize,
    verdict_matches,
)
from scripts.make_demo_data import make_demo
from tests.genai_helpers import SCENARIOS, ScriptedClient, make_result

END_TS = 1_793_340_000
NOT_JSON = "this is not the JSON report"


def good_answer(result, language: str) -> str:
    return template_report(result, prompt_payload(result, "Test tank"), language).model_dump_json()


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def one_case(conn, scenario="EXCEEDED", language="en") -> Case:
    result = make_result(**SCENARIOS[scenario])
    return Case(f"{scenario}-{language}", result, language, conn, "Test tank", "synthetic")


# --- each report is classified -------------------------------------------------------------------


def test_a_report_that_passes_at_once_is_a_first_try_pass(conn):
    case = one_case(conn)
    (row,) = evaluate([case], ScriptedClient([good_answer(case.result, "en")]))
    assert row.outcome == "first_try" and row.verdict_ok


def test_a_report_that_passes_after_the_retry(conn):
    case = one_case(conn)
    (row,) = evaluate([case], ScriptedClient([NOT_JSON, good_answer(case.result, "en")]))
    assert row.outcome == "retry"


def test_two_failures_fall_back_to_the_template(conn):
    case = one_case(conn)
    (row,) = evaluate([case], ScriptedClient([NOT_JSON, NOT_JSON]))
    assert row.outcome == "fallback" and row.verdict_ok  # the template keeps the verdict
    assert row.problems


def test_an_api_failure_is_not_a_validator_failure(conn):
    case = one_case(conn)
    (row,) = evaluate([case], ScriptedClient([LLMError("rate_limit", "slow down")]))
    assert row.outcome == "api_error"


# --- verdict fidelity ----------------------------------------------------------------------


def test_verdict_fidelity_needs_the_right_word_and_no_other():
    assert verdict_matches("IS 10500 verdict: EXCEEDED. Do not drink.", Verdict.EXCEEDED)
    assert not verdict_matches("IS 10500 verdict: ACCEPTABLE.", Verdict.EXCEEDED)
    assert not verdict_matches("EXCEEDED, nearly ACCEPTABLE.", Verdict.EXCEEDED)
    assert verdict_matches("Verdict: EXCEEDED (UNACCEPTABLE).", Verdict.EXCEEDED)  # not a 2nd word


# --- the summary ---------------------------------------------------------------------------


def test_summary_rates_leave_api_errors_out_of_the_first_try_rate(conn):
    cases = [one_case(conn, "ACCEPTABLE", lang) for lang in ("en", "hi", "pa")] + [one_case(conn)]
    answers = [good_answer(c.result, c.language) for c in cases[:2]]
    answers += [NOT_JSON, NOT_JSON, LLMError("timeout", "slow")]
    summary = summarize(evaluate(cases, ScriptedClient(answers)))
    assert summary["runs"] == 4 and summary["api_error"] == 1
    assert summary["first_try"] == 2 and summary["fallback"] == 1
    assert summary["first_try_rate"] == pytest.approx(2 / 3)
    assert summary["verdict_fidelity"] == pytest.approx(1.0)
    assert summary["per_language"]["hi"] == "1/1"


# --- choosing demo readings ----------------------------------------------------------------------


def test_demo_readings_are_chosen_to_cover_every_verdict(tmp_path):
    path = tmp_path / "demo.sqlite"
    make_demo(path, days=2, end_ts=END_TS)
    connection = store.connect(path)
    chosen = choose_timestamps(connection, "jd-node-01", 9)
    verdicts = {
        connection.execute(
            "SELECT overall_verdict FROM compliance WHERE ts = ? LIMIT 1", (ts,)
        ).fetchone()[0]
        for ts in chosen
    }
    everything = choose_timestamps(connection, "jd-node-01", 100_000)
    connection.close()
    assert len(chosen) == 9 and len(set(chosen)) == 9 and chosen == sorted(chosen)
    assert {"ACCEPTABLE", "PERMISSIBLE_ONLY", "EXCEEDED"} <= verdicts
    assert len(everything) == 2 * 1440  # never more readings than exist


# --- pacing and the command line -----------------------------------------------------------------


def test_pacing_spaces_the_calls(conn, monkeypatch):
    waits = []
    clock = iter([0.0, 0.0, 1.0, 1.0])
    monkeypatch.setattr("scripts.evaluate_g1.time.monotonic", lambda: next(clock))
    monkeypatch.setattr("scripts.evaluate_g1.time.sleep", waits.append)
    case = one_case(conn)
    inner = ScriptedClient([NOT_JSON, good_answer(case.result, "en")])
    evaluate([case], Paced(inner, gap_s=4.5))
    assert waits == [pytest.approx(3.5)]  # the second call waited the rest of the 4.5 s


def test_no_calls_without_explicit_consent(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    demo = tmp_path / "demo.sqlite"
    make_demo(demo, days=2, end_ts=END_TS)
    code = main(["--demo-db", str(demo), "--real-db", str(demo), "--synthetic", "4"])
    out = capsys.readouterr().out
    assert code == 2 and "at most" in out and "--yes" in out


def test_the_written_result_names_model_data_and_counts(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from scripts import evaluate_g1 as ev

    class Failing:
        settings = SimpleNamespace(model="gemini-test-model")

        def generate(self, *args, **kwargs):
            raise LLMError("rate_limit", "slow down")

    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(ev, "client_from_env", lambda: Failing())
    monkeypatch.setattr(ev, "EVALUATION_PATH", tmp_path / "evaluation.md")
    demo = tmp_path / "synthetic" / "demo.sqlite"
    demo.parent.mkdir()
    make_demo(demo, days=2, end_ts=END_TS)
    argv = ["--demo-db", str(demo), "--real-db", str(demo), "--synthetic", "2", "--real", "1"]
    argv += ["--gap-s", "0", "--yes", "--write"]
    assert ev.main(argv) == 0
    text = (tmp_path / "evaluation.md").read_text(encoding="utf-8")
    assert "gemini-test-model" in text and "SYNTHETIC" in text
    assert "No answer from the API" in text


# --- S-42: a report that got no answer is asked again once, after a pause ------------------------


def test_an_api_error_is_asked_again_after_a_pause(conn):
    case = one_case(conn)
    waits = []
    client = ScriptedClient([LLMError("http_503", "ServerError"), good_answer(case.result, "en")])
    (row,) = evaluate([case], client, api_retries=1, wait_s=60, sleep=waits.append)
    assert row.outcome == "first_try" and row.reasked
    assert waits == [60]


def test_no_pause_when_nothing_failed_and_errors_can_stay_errors(conn):
    ok, failing = one_case(conn, "ACCEPTABLE"), one_case(conn, "EXCEEDED")
    waits = []
    client = ScriptedClient(
        [
            good_answer(ok.result, "en"),
            LLMError("http_503", "ServerError"),
            LLMError("http_503", "ServerError"),
        ]
    )
    rows = evaluate([ok, failing], client, api_retries=1, wait_s=60, sleep=waits.append)
    assert [r.outcome for r in rows] == ["first_try", "api_error"]
    assert [r.reasked for r in rows] == [False, True]
    assert summarize(rows)["reasked"] == 1
    again = one_case(conn, "ACCEPTABLE")
    client = ScriptedClient([good_answer(again.result, "en")])
    assert evaluate([again], client, sleep=waits.append)  # default: no re-asking needed
    assert waits == [60]  # one pause, for the one failed report
