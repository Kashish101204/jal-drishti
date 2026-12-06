"""The sheets for the two human evaluations of blueprint §8.9 (F23), and their scoring.

"Translation quality: Native speaker rates 20 Hindi and 20 Punjabi outputs (1 to 5)."
"Readability: Short survey of 5 to 10 non-technical people vs a plain template."
No network: the LLM is a scripted fake.
"""

import pytest

from backend import store
from backend.genai.prompts import prompt_payload
from backend.genai.templates import template_report
from scripts.make_rating_sheets import (
    RATING_COLUMNS,
    RESPONSE_COLUMNS,
    Item,
    main,
    make_ratings,
    response_rows,
    survey_forms,
)
from scripts.score_human_ratings import score_ratings, score_survey, write_results
from tests.genai_helpers import SCENARIOS, ScriptedClient, make_result

NOT_JSON = "this is not the JSON report"
AREA = "Test tank"


def good_answer(result, language: str) -> str:
    return template_report(result, prompt_payload(result, AREA), language).model_dump_json()


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def item(conn, scenario: str, n: int) -> Item:
    return Item(n, make_result(**SCENARIOS[scenario]), "synthetic", conn, AREA)


# --- translation ratings ------------------------------------------------------------------------


def test_each_row_holds_an_ai_written_report_and_the_english_reference(conn):
    items = [item(conn, "EXCEEDED", 1), item(conn, "ACCEPTABLE", 2)]
    answers = [good_answer(i.result, lang) for i in items for lang in ("hi", "pa")]
    rows = make_ratings(items, ("hi", "pa"), ScriptedClient(answers), existing={})
    assert [r["ID"] for r in rows] == ["hi-01", "pa-01", "hi-02", "pa-02"]
    assert all(set(r) == set(RATING_COLUMNS) for r in rows)
    assert all(r["AI-written report"] for r in rows)
    assert "EXCEEDED" in rows[0]["English reference (fixed template)"]
    assert rows[0]["Verdict"] == "EXCEEDED" and rows[0]["Data"] == "synthetic"
    assert all(r["Rating 1-5"] == "" for r in rows)  # the rater fills these in


def test_only_texts_that_passed_the_validator_are_rated(conn):
    one = item(conn, "PERMISSIBLE_ONLY", 1)
    waits = []
    client = ScriptedClient([NOT_JSON, NOT_JSON, good_answer(one.result, "hi")])
    (row,) = make_ratings([one], ("hi",), client, existing={}, wait_s=30, sleep=waits.append)
    assert row["AI-written report"] and waits == [30]  # the template is never put up for rating


def test_a_row_without_an_ai_text_stays_empty_and_is_filled_on_the_next_run(conn):
    one = item(conn, "ACCEPTABLE", 1)
    failing = ScriptedClient([NOT_JSON] * 6)
    (row,) = make_ratings([one], ("pa",), failing, existing={}, attempts=3, sleep=lambda s: None)
    assert row["AI-written report"] == ""
    again = make_ratings(
        [one], ("pa",), ScriptedClient([good_answer(one.result, "pa")]), existing={"pa-01": row}
    )
    assert again[0]["AI-written report"]


def test_rows_already_made_or_rated_are_never_regenerated(conn):
    one = item(conn, "ACCEPTABLE", 1)
    kept = dict.fromkeys(RATING_COLUMNS, "")
    kept.update({"ID": "hi-01", "AI-written report": "पहले से बना", "Rating 1-5": "4"})
    client = ScriptedClient([])  # any call would fail: nothing is left to ask
    (row,) = make_ratings([one], ("hi",), client, existing={"hi-01": kept})
    assert row == kept and client.calls == []


# --- readability survey -------------------------------------------------------------------------


def test_the_two_forms_swap_which_report_is_a_and_never_say_which_is_which():
    result = make_result(**SCENARIOS["PERMISSIBLE_ONLY"])
    ai = {"en": "AI TEXT EN", "hi": "AI TEXT HI", "pa": "AI TEXT PA"}
    plain = {"en": "PLAIN EN", "hi": "PLAIN HI", "pa": "PLAIN PA"}
    forms = dict(survey_forms(result, "synthetic", ai, plain))
    assert sorted(forms) == [
        f"readability_survey_{lang}_form{v}.pdf" for lang in ("en", "hi", "pa") for v in (1, 2)
    ]
    one, two = forms["readability_survey_en_form1.pdf"], forms["readability_survey_en_form2.pdf"]
    assert one.sections[0].paragraphs == ("AI TEXT EN",) and one.sections[1].paragraphs == (
        "PLAIN EN",
    )
    assert two.sections[0].paragraphs == ("PLAIN EN",) and two.sections[1].paragraphs == (
        "AI TEXT EN",
    )
    for content in forms.values():
        visible = " ".join(
            [content.title, *content.meta, *(s.heading for s in content.sections)]
        ).lower()
        questions = " ".join(content.sections[2].paragraphs).lower()
        assert "ai" not in visible.split() and "template" not in visible + questions
        assert content.banner  # synthetic example data is labelled (project rules §8)


def test_the_survey_form_renders_in_hindi_and_punjabi():
    from backend.reports.pdf import render_pdf

    result = make_result(**SCENARIOS["PERMISSIBLE_ONLY"])
    texts = {"en": "a", "hi": "पानी की रिपोर्ट", "pa": "ਪਾਣੀ ਦੀ ਰਿਪੋਰਟ"}
    for name, content in survey_forms(result, "synthetic", texts, texts):
        if "form1" in name and content.language != "en":
            assert render_pdf(content).startswith(b"%PDF")


def test_the_response_sheet_alternates_the_forms():
    rows = response_rows(10)
    assert [r["Participant"] for r in rows] == [f"P{i}" for i in range(1, 11)]
    assert [r["Form (1 or 2)"] for r in rows] == ["1", "2"] * 5
    assert all(set(r) == set(RESPONSE_COLUMNS) for r in rows)


def test_nothing_is_called_or_written_without_yes(tmp_path, monkeypatch, capsys):
    import scripts.make_rating_sheets as sheets

    monkeypatch.setattr(sheets, "client_from_env", lambda: pytest.fail("no LLM without --yes"))
    code = main(["--labelled-dir", str(tmp_path / "l"), "--reports-dir", str(tmp_path / "r")])
    assert code == 2 and not (tmp_path / "l").exists() and not (tmp_path / "r").exists()
    assert "calls" in capsys.readouterr().out


# --- scoring ------------------------------------------------------------------------------------


def rating(lang: str, value: str, wrong: str = "") -> dict:
    row = dict.fromkeys(RATING_COLUMNS, "")
    row.update(
        {
            "ID": f"{lang}-01",
            "Language": lang,
            "Rating 1-5": value,
            "Meaning wrong? (yes/no)": wrong,
        }
    )
    return row


def test_translation_means_per_language_skip_blanks_and_list_bad_values():
    rows = [
        rating("hi", "5"),
        rating("hi", "4", "no"),
        rating("hi", ""),
        rating("pa", "3", "yes"),
        rating("pa", "6"),
        rating("pa", "x"),
    ]
    s = score_ratings(rows)
    assert s["hi"] == {"n": 2, "mean": 4.5, "counts": {4: 1, 5: 1}, "meaning_wrong": 0}
    assert s["pa"]["n"] == 1 and s["pa"]["mean"] == 3.0 and s["pa"]["meaning_wrong"] == 1
    assert s["invalid"] == ["pa-01: '6'", "pa-01: 'x'"]


def answer(form: str, easier: str, ease_a: str, ease_b: str) -> dict:
    row = dict.fromkeys(RESPONSE_COLUMNS, "")
    row.update(
        {
            "Participant": "P1",
            "Form (1 or 2)": form,
            "Q1 easier (A/B/same)": easier,
            "Q2 ease of A (1-5)": ease_a,
            "Q3 ease of B (1-5)": ease_b,
        }
    )
    return row


def test_survey_answers_are_mapped_through_the_form_key():
    # Form 1: A is the AI text. Form 2: A is the template.
    rows = [
        answer("1", "A", "5", "3"),
        answer("2", "B", "2", "4"),
        answer("2", "same", "4", "4"),
        answer("1", "", "", ""),
    ]  # an empty row is not a participant
    s = score_survey(rows)
    assert s["n"] == 3
    assert s["preferred"] == {"AI": 2, "template": 0, "same": 1}
    assert s["ease_ai"] == pytest.approx((5 + 4 + 4) / 3) and s["ease_template"] == pytest.approx(
        (3 + 2 + 4) / 3
    )
    assert s["clearer"] == "AI"


def test_the_written_result_states_the_numbers_and_the_sample(tmp_path):
    path = tmp_path / "evaluation.md"
    write_results(
        path,
        score_ratings([rating("hi", "4"), rating("pa", "5")]),
        score_survey([answer("1", "A", "5", "3")]),
    )
    text = path.read_text(encoding="utf-8")
    assert "Hindi: mean 4.00 (n = 1)" in text and "Punjabi: mean 5.00 (n = 1)" in text
    assert "1 participant" in text and "AI-written report: 1" in text
