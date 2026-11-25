"""G1 plain-language reports: retry, template fallback and llm_log (F16, blueprint §8.2, §8.8).

A scripted fake LLM replaces the real one (no network, no cost). F16's "Done when" asks for the
fallback path to be tested: an API failure, and validation failing twice, must both give the fixed
template, and the fixed template itself must always pass the validator.
"""

import json

import pytest

from backend import store
from backend.genai.client import LLMError, load_llm_config
from backend.genai.g1_report import generate_g1_report, main, render_text
from backend.genai.prompts import DISCLAIMER, G1Report, payload_json, prompt_payload
from backend.genai.templates import template_report
from backend.genai.validator import validate
from backend.ingest.records import RawReading
from backend.pipeline import ProcessingPipeline
from backend.qc.thresholds import load_thresholds
from tests.genai_helpers import SCENARIOS, ScriptedClient, T, make_result
from tests.test_genai_validator import GOOD, GOOD_EXCEEDED


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def answer(report: dict) -> str:
    return json.dumps(report, ensure_ascii=False)


def log_rows(conn):
    return conn.execute(
        "SELECT task, prompt_hash, output_hash, validation_passed, latency_ms, model "
        "FROM llm_log ORDER BY id"
    ).fetchall()


# --- the LLM path --------------------------------------------------------------------------------


def test_valid_first_answer_is_used_and_logged(conn):
    client = ScriptedClient([answer(GOOD["en"])])
    outcome = generate_g1_report(make_result(), "en", client=client, conn=conn, now_ts=T)

    assert outcome.source == "llm" and outcome.attempts == 1 and outcome.model == "fake-model"
    assert "ACCEPTABLE" in outcome.report.verdict_sentence
    (row,) = log_rows(conn)
    assert row["task"] == "G1:en"
    assert len(row["prompt_hash"]) == 64 and len(row["output_hash"]) == 64  # SHA-256 hex
    assert row["validation_passed"] == 1
    assert (row["latency_ms"], row["model"]) == (5, "fake-model")


def test_prompt_follows_the_blueprint_rules(conn):
    client = ScriptedClient([answer(GOOD["hi"])])
    result = make_result()
    generate_g1_report(result, "hi", client=client, conn=conn)
    (call,) = client.calls
    system = call["system"]
    assert "Use ONLY facts in the provided JSON" in system
    assert 'Copy the field "verdict" exactly as the verdict' in system
    assert 'Never claim water is safe unless verdict == "ACCEPTABLE"' in system
    assert "Write in Hindi" in system
    assert f"max {load_llm_config().g1.max_sentences} sentences" in system
    assert DISCLAIMER["hi"] in system
    # S-42: Gemini returned "limitations" as a one-item list in 27 of 102 first answers.
    assert '"limitations" are each one string, not a list' in system
    assert call["json_mode"] is True
    sent = json.loads(call["user"][call["user"].index("{") :])
    assert sent["verdict"] == result.verdict.value


def test_failed_check_is_retried_once_with_the_errors_appended(conn):
    bad = {**GOOD_EXCEEDED, "key_points": ["TDS is 950 mg/L."]}
    client = ScriptedClient([answer(bad), answer(GOOD_EXCEEDED)])
    result = make_result(**SCENARIOS["EXCEEDED"])
    outcome = generate_g1_report(result, "en", client=client, conn=conn)

    assert outcome.source == "llm" and outcome.attempts == 2
    assert "950" in client.calls[1]["user"]  # the error was appended to the second prompt
    assert any("950" in e for e in outcome.errors)
    assert [r["validation_passed"] for r in log_rows(conn)] == [0, 1]


def test_two_failed_checks_give_the_fixed_template(conn):
    softened = {**GOOD_EXCEEDED, "verdict_sentence": "Verdict: PERMISSIBLE_ONLY."}
    client = ScriptedClient([answer(softened), answer(softened)])
    result = make_result(**SCENARIOS["EXCEEDED"])
    outcome = generate_g1_report(result, "en", client=client, conn=conn)

    assert outcome.source == "template" and outcome.attempts == 2
    assert outcome.report == template_report(result, prompt_payload(result, None), "en")
    assert "EXCEEDED" in outcome.report.verdict_sentence  # verdict fidelity is kept
    assert [r["validation_passed"] for r in log_rows(conn)] == [0, 0]


def test_unparseable_answer_counts_as_a_failed_check(conn):
    client = ScriptedClient(["The water looks fine to me.", answer(GOOD["en"])])
    outcome = generate_g1_report(make_result(), "en", client=client, conn=conn)
    assert outcome.source == "llm" and outcome.attempts == 2
    assert "JSON" in client.calls[1]["user"]


def test_api_failure_gives_the_template_without_retrying(conn):
    client = ScriptedClient([LLMError("timeout", "no answer", model="claude-opus-5-5")])
    outcome = generate_g1_report(make_result(), "pa", client=client, conn=conn)

    assert outcome.source == "template" and outcome.attempts == 1
    assert any("timeout" in e for e in outcome.errors)
    (row,) = log_rows(conn)  # the failed call is logged too
    assert row["validation_passed"] is None and row["output_hash"] is None
    assert row["model"] == "claude-opus-5-5"


def test_no_client_gives_the_template_and_logs_nothing(conn):
    outcome = generate_g1_report(make_result(), "en", client=None, conn=conn)
    assert outcome.source == "template" and outcome.attempts == 0
    assert log_rows(conn) == []


def test_disclaimer_is_always_added_once(conn):
    client = ScriptedClient([answer(GOOD["en"])])  # GOOD has no disclaimer
    report = generate_g1_report(make_result(), "en", client=client, conn=conn).report
    assert report.limitations.endswith(DISCLAIMER["en"])

    with_it = {**GOOD["en"], "limitations": GOOD["en"]["limitations"] + " " + DISCLAIMER["en"]}
    client = ScriptedClient([answer(with_it)])
    report = generate_g1_report(make_result(), "en", client=client, conn=conn).report
    assert report.limitations.count(DISCLAIMER["en"]) == 1


def test_unknown_language_is_rejected(conn):
    with pytest.raises(ValueError, match="language"):
        generate_g1_report(make_result(), "fr", client=None, conn=conn)


# --- the fixed templates -------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["en", "hi", "pa"])
@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_every_template_passes_the_validator(scenario, language):
    result = make_result(**SCENARIOS[scenario])
    payload = prompt_payload(result, area_name=None)
    report = template_report(result, payload, language)
    assert validate(report, result, payload_json(payload), language) == []
    assert result.verdict.value in report.verdict_sentence
    assert report.limitations.endswith(DISCLAIMER[language])


def test_template_numbers_come_from_the_result():
    result = make_result(**SCENARIOS["EXCEEDED"])  # pH 6.40, TDS 920, turbidity 6.5 NTU
    report = template_report(result, prompt_payload(result, None), "en")
    text = " ".join(report.key_points)
    for number in ("6.4", "920", "6.5", "24.8"):
        assert number in text
    assert "EXCEEDED" in text


def test_template_explains_relative_turbidity_and_uncorrected_tds():
    result = make_result(quality_flag=128)  # TDS_UNCORRECTED, turbidity still relative
    text = " ".join(template_report(result, prompt_payload(result, None), "en").key_points)
    assert "relative scale" in text and "indicative" in text


# --- output text ---------------------------------------------------------------------------------


def test_rendered_text_puts_the_verdict_first():
    report = G1Report.model_validate(GOOD["en"])
    text = render_text(report, "en")
    assert text.index(report.verdict_sentence) < text.index(report.key_points[0])
    assert text.index(report.key_points[0]) < text.index(report.advice[0])


# --- command line ------------------------------------------------------------------------------


def test_command_line_prints_a_template_report(tmp_path, capsys):
    db = tmp_path / "test.sqlite"
    connection = store.connect(db)
    rows = [
        RawReading("jd-node-01", T + 60 * i, 7.0, 1000.0, 0.0, 800.0, 25.0, 3.0, 2900.0, 0)
        for i in range(5)
    ]
    store.insert_raw_readings(connection, rows, ingested_at=1)
    connection.commit()
    ProcessingPipeline(connection, load_thresholds()).process("jd-node-01", 0)
    connection.close()

    code = main(["--db", str(db), "--device", "jd-node-01", "--lang", "all", "--template-only"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.count("IS 10500") >= 3  # one report per language
    assert DISCLAIMER["hi"] in out and DISCLAIMER["pa"] in out
    assert "fixed template" in out
