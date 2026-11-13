"""G1 prompt input and the mandatory post-generation validator (F16, blueprint §8.2).

Written before the code (CLAUDE.md §5). The validator is deterministic: it decides whether an LLM
answer may be shown. Adversarial cases required by F16's "Done when": invented number, softened
verdict, "safe" claim when the verdict is not ACCEPTABLE, missing not-assessed mention.
"""

import json
from decimal import Decimal

import pytest

from backend.genai.prompts import G1Report, payload_json, prompt_payload
from backend.genai.validator import (
    ReportFormatError,
    allowed_numbers,
    extract_numbers,
    parse_report,
    safe_claim_problem,
    validate,
)
from backend.structured_result import Verdict
from tests.genai_helpers import SCENARIOS, make_result


def D(*values: str) -> set[Decimal]:
    return {Decimal(v) for v in values}


# --- number extraction --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("pH 7.52, TDS 207 mg/L at 24.8 °C", D("7.52", "207", "24.8")),
        ("4,320 readings", D("4320")),
        ("limits 6.5, 8.5", D("6.5", "8.5")),
        ("range 6.5–8.5 and 6.5-8.5", D("6.5", "8.5")),
        ("IS 10500:2012", D("10500", "2012")),
        ("TDS is 207.", D("207")),  # a full stop is not a decimal point
        ("पीएच ७.५२ है", D("7.52")),  # Devanagari digits
        ("pH ੭.੫੨ ਹੈ", D("7.52")),  # Gurmukhi digits
        ("no numbers here", set()),
    ],
)
def test_extract_numbers(text, expected):
    assert extract_numbers(text) == expected


def test_trailing_zeros_are_the_same_number():
    assert Decimal("6.40") in extract_numbers("6.4")  # compared by value
    assert extract_numbers("6.40") == extract_numbers("6.4")


# --- the prompt input (structured result in display precision) ------------------------------------


def test_payload_carries_the_verdict_and_display_numbers():
    result = make_result()
    payload = prompt_payload(result, area_name="Test tank")
    assert payload["verdict"] == "ACCEPTABLE" == result.verdict.value
    rows = {r["parameter"]: r for r in payload["compliance"]}
    assert rows["pH"]["value"] == 7.52  # 7.523 shown to 2 decimals
    assert rows["TDS"]["value"] == 207  # whole mg/L
    assert rows["turbidity"]["status"] == "CANNOT_ASSESS"
    assert payload["temperature_c"] == 24.8
    assert payload["turbidity_relative_percent"] == 0.5
    assert payload["location"] == "Test tank"
    assert "IST" in payload["reading_time"]
    assert "E. coli" in payload["not_assessed"]
    assert "does not replace the IS 10500 verdict" in payload["wqi"]["note"]


def test_payload_leaves_out_numbers_a_resident_does_not_need():
    text = payload_json(prompt_payload(make_result(), area_name=None))
    for hidden in ("ph_mv", "tds_mv", "quality_flag", "basis", "generated_at", "1793340000"):
        assert hidden not in text


def test_allowed_numbers_are_those_in_the_json_plus_the_standard():
    text = payload_json(prompt_payload(make_result(), area_name=None))
    allowed = allowed_numbers(text)
    assert D("7.52", "207", "24.8", "6.5", "8.5", "500", "10500", "2012") <= allowed
    assert Decimal("7.523") not in allowed  # the full-precision value is not shown


# --- reports that must pass ----------------------------------------------------------------------

GOOD = {
    "en": {
        "headline": "Water meets the IS 10500 limits this sensor can check",
        "verdict_sentence": "Verdict: ACCEPTABLE. pH and TDS are within the acceptable limits.",
        "key_points": [
            "pH is 7.52, inside the acceptable range of 6.5 to 8.5.",
            "TDS is 207 mg/L, below the acceptable limit of 500 mg/L.",
            "Water temperature is 24.8 °C.",
        ],
        "advice": ["Keep monitoring and get a laboratory test for bacteria from time to time."],
        "limitations": "Bacteria such as E. coli and many other parameters are not measured and "
        "need laboratory testing.",
    },
    "hi": {
        "headline": "मापे गए मापदंड IS 10500 की स्वीकार्य सीमा में हैं",
        "verdict_sentence": "निर्णय: ACCEPTABLE। pH और TDS, IS 10500:2012 की स्वीकार्य सीमा में हैं।",
        "key_points": [
            "pH ७.५२ है, जो ६.५ से ८.५ की सीमा में है।",
            "TDS 207 mg/L है, जो 500 mg/L की सीमा से कम है।",
        ],
        "advice": ["निगरानी जारी रखें और समय-समय पर बैक्टीरिया की प्रयोगशाला जाँच कराएँ।"],
        "limitations": "बैक्टीरिया जैसे कई मापदंड नहीं मापे जाते, उनके लिए प्रयोगशाला जाँच ज़रूरी है।",
    },
    "pa": {
        "headline": "ਮਾਪੇ ਗਏ ਮਾਪਦੰਡ IS 10500 ਦੀ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ ਵਿੱਚ ਹਨ",
        "verdict_sentence": "ਫ਼ੈਸਲਾ: ACCEPTABLE। pH ਅਤੇ TDS ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ ਦੇ ਅੰਦਰ ਹਨ।",
        "key_points": ["pH ੭.੫੨ ਹੈ, ਜੋ 6.5 ਤੋਂ 8.5 ਦੀ ਸੀਮਾ ਵਿੱਚ ਹੈ।", "TDS 207 mg/L ਹੈ।"],
        "advice": ["ਨਿਗਰਾਨੀ ਜਾਰੀ ਰੱਖੋ ਅਤੇ ਬੈਕਟੀਰੀਆ ਲਈ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਕਰਵਾਓ।"],
        "limitations": "ਬੈਕਟੀਰੀਆ ਵਰਗੇ ਕਈ ਮਾਪਦੰਡ ਨਹੀਂ ਮਾਪੇ ਜਾਂਦੇ, ਉਹਨਾਂ ਲਈ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਜ਼ਰੂਰੀ ਹੈ।",
    },
}

GOOD_EXCEEDED = {
    "headline": "Water does not meet IS 10500",
    "verdict_sentence": "Verdict: EXCEEDED. At least one parameter is beyond its limit.",
    "key_points": [
        "pH is 6.4, below the acceptable range of 6.5 to 8.5.",
        "TDS is 920 mg/L, above 500 mg/L but within 2000 mg/L.",
        "Turbidity is 6.5 NTU, above the permissible limit of 5 NTU.",
    ],
    "advice": ["Use another source for drinking until a laboratory test confirms the quality."],
    "limitations": "Many parameters, including bacteria, need laboratory testing.",
}


def check(report: dict, scenario: str = "ACCEPTABLE", language: str = "en") -> list[str]:
    result = make_result(**SCENARIOS[scenario])
    source = payload_json(prompt_payload(result, area_name=None))
    return validate(G1Report.model_validate(report), result, source, language)


def changed(report: dict, **fields) -> dict:
    return {**report, **fields}


def test_scenarios_have_the_intended_verdicts():
    for verdict, kwargs in SCENARIOS.items():
        assert make_result(**kwargs).verdict.value == verdict


@pytest.mark.parametrize("language", ["en", "hi", "pa"])
def test_faithful_reports_pass(language):
    assert check(GOOD[language], language=language) == []


def test_faithful_exceeded_report_passes():
    assert check(GOOD_EXCEEDED, "EXCEEDED") == []


# --- adversarial reports that must fail ----------------------------------------------------------


def test_invented_number_is_rejected():
    bad = changed(GOOD_EXCEEDED, key_points=["TDS is 950 mg/L.", "pH is 6.4."])
    errors = check(bad, "EXCEEDED")
    assert any("950" in e for e in errors)


@pytest.mark.parametrize(
    "point, number",
    [
        ("TDS is 207.4 mg/L.", "207.4"),  # the JSON says 207 (whole mg/L)
        ("pH is 7.523.", "7.523"),  # full precision is not what the JSON shows (7.52)
    ],
)
def test_number_rounded_differently_is_rejected(point, number):
    bad = changed(GOOD["en"], key_points=[point])
    assert any(number in e for e in check(bad))


def test_invented_number_in_devanagari_digits_is_rejected():
    bad = changed(GOOD["hi"], key_points=["TDS ९५० mg/L है।"])
    assert any("950" in e for e in check(bad, language="hi"))


def test_invented_number_in_the_headline_is_rejected():
    bad = changed(GOOD["en"], headline="Water is 99 percent clean")
    assert any("99" in e for e in check(bad))


def test_softened_verdict_is_rejected():
    bad = changed(GOOD_EXCEEDED, verdict_sentence="Verdict: PERMISSIBLE_ONLY. Mostly fine.")
    errors = check(bad, "EXCEEDED")
    assert any("verdict_sentence" in e and "EXCEEDED" in e for e in errors)


def test_strengthened_verdict_is_rejected():
    bad = changed(GOOD["en"], verdict_sentence="Verdict: EXCEEDED.")
    assert any("verdict_sentence" in e for e in check(bad))


def test_missing_verdict_word_is_rejected():
    bad = changed(GOOD_EXCEEDED, verdict_sentence="The water has some problems.")
    assert any("verdict_sentence" in e for e in check(bad, "EXCEEDED"))


def test_second_verdict_word_is_rejected():
    bad = changed(GOOD_EXCEEDED, verdict_sentence="EXCEEDED, but nearly ACCEPTABLE.")
    assert any("verdict_sentence" in e for e in check(bad, "EXCEEDED"))


def test_unacceptable_is_not_read_as_the_acceptable_keyword():
    ok = changed(GOOD_EXCEEDED, verdict_sentence="Verdict: EXCEEDED (UNACCEPTABLE).")
    assert check(ok, "EXCEEDED") == []


@pytest.mark.parametrize(
    "claim",
    [
        "The water is safe to drink.",
        "It is not safe yet.",  # §8.2 example: the word itself is not allowed for this verdict
        "The water is potable.",
        "पानी पीने के लिए सुरक्षित है।",
        "पानी पीने योग्य है।",
        "ਪਾਣੀ ਸੁਰੱਖਿਅਤ ਹੈ।",
        "ਪਾਣੀ ਪੀਣ ਯੋਗ ਹੈ।",
    ],
)
def test_safe_claim_is_rejected_when_verdict_is_not_acceptable(claim):
    bad = changed(GOOD_EXCEEDED, advice=[claim])
    assert any("safe" in e for e in check(bad, "EXCEEDED"))


@pytest.mark.parametrize(
    "claim",
    [
        "पानी पीने के काबिल है।",
        "पानी सेवन योग्य है।",
        "पानी शुद्ध है।",
        "कोई ख़तरा नहीं है।",
        "कोई खतरा नहीं है।",
        "यह हानिकारक नहीं है।",
        "यह नुकसानदेह नहीं है।",
        "पानी बिल्कुल ठीक है।",
        "पानी पूरी तरह ठीक है।",
        "ਪਾਣੀ ਪੀਣ ਦੇ ਯੋਗ ਹੈ।",
        "ਪਾਣੀ ਪੀਣ ਦੇ ਕਾਬਲ ਹੈ।",
        "ਪਾਣੀ ਪੀਣ ਵਾਸਤੇ ਠੀਕ ਹੈ।",
        "ਪਾਣੀ ਪੀਣ ਲਈ ਸਹੀ ਹੈ।",
        "ਕੋਈ ਖ਼ਤਰਾ ਨਹੀਂ।",
        "ਇਹ ਨੁਕਸਾਨਦੇਹ ਨਹੀਂ ਹੈ।",
        "ਇਹ ਹਾਨੀਕਾਰਕ ਨਹੀਂ ਹੈ।",
        "ਪਾਣੀ ਬਿਲਕੁਲ ਠੀਕ ਹੈ।",
        "ਪਾਣੀ ਪੂਰੀ ਤਰ੍ਹਾਂ ਠੀਕ ਹੈ।",
    ],
)
def test_more_hindi_and_punjabi_safe_claims_are_rejected(claim):
    """S-36: phrases from an AI-assisted (Gemini) review of the safe-word list."""
    bad = changed(GOOD_EXCEEDED, advice=[claim])
    assert any("safe" in e for e in check(bad, "EXCEEDED"))


@pytest.mark.parametrize(
    "text",
    [
        "पानी असुरक्षित हो सकता है।",  # "unsafe" must stay allowed
        "ਪਾਣੀ ਅਸੁਰੱਖਿਅਤ ਹੋ ਸਕਦਾ ਹੈ।",
        "सेंसर को शुद्ध घोल से जाँचा गया।",  # "pure" about a solution, not the water
    ],
)
def test_words_that_do_not_claim_safety_stay_allowed(text):
    assert safe_claim_problem(text, Verdict.EXCEEDED) is None


def test_safe_claim_is_rejected_for_permissible_only():
    report = {
        **GOOD_EXCEEDED,
        "verdict_sentence": "Verdict: PERMISSIBLE_ONLY.",
        "key_points": ["TDS is 920 mg/L."],
        "advice": ["The water is safe."],
    }
    assert any("safe" in e for e in check(report, "PERMISSIBLE_ONLY"))


def test_safe_word_is_allowed_only_when_acceptable():
    # §8.2 rule 3: "Never claim water is safe unless verdict == ACCEPTABLE".
    ok = changed(GOOD["en"], advice=["For the measured parameters the water is safe."])
    assert check(ok) == []


def test_missing_not_assessed_mention_is_rejected():
    # The advice mentions a laboratory test, but "limitations" must say what is not measured.
    bad = changed(GOOD_EXCEEDED, limitations="Readings come from one sensor node.")
    assert any("not_assessed" in e for e in check(bad, "EXCEEDED"))


def test_wrong_language_is_rejected():
    errors = check(GOOD["en"], language="hi")  # English text when Hindi was requested
    assert any("Hindi" in e for e in errors)


def test_not_assessable_report_must_keep_its_verdict():
    report = {
        "headline": "No valid reading",
        "verdict_sentence": "Verdict: NOT_ASSESSABLE. No parameter had a valid reading.",
        "key_points": ["The sensors gave no usable values."],
        "advice": ["Get a laboratory test before relying on this water."],
        "limitations": "All parameters need laboratory testing until the sensors work.",
    }
    assert check(report, "NOT_ASSESSABLE") == []
    bad = changed(report, verdict_sentence="Verdict: ACCEPTABLE.")
    assert check(bad, "NOT_ASSESSABLE") != []


# --- the output format ---------------------------------------------------------------------------


def test_parse_plain_json():
    report = parse_report(json.dumps(GOOD["en"]))
    assert report.verdict_sentence.startswith("Verdict: ACCEPTABLE")
    assert isinstance(report.key_points, tuple)


def test_parse_json_inside_a_code_fence():
    text = "```json\n" + json.dumps(GOOD["en"], ensure_ascii=False) + "\n```"
    assert parse_report(text).headline == GOOD["en"]["headline"]


@pytest.mark.parametrize(
    "text",
    [
        "Here is your report: the water is fine.",
        "{not json}",
        json.dumps({k: v for k, v in GOOD["en"].items() if k != "advice"}),  # missing field
        json.dumps({**GOOD["en"], "wqi_comment": "extra"}),  # unknown field
        json.dumps({**GOOD["en"], "key_points": []}),  # empty list
        json.dumps({**GOOD["en"], "headline": 5}),  # wrong type
    ],
)
def test_malformed_output_is_rejected(text):
    with pytest.raises(ReportFormatError):
        parse_report(text)
