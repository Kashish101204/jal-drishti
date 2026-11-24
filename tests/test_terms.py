"""Display words in Hindi and Punjabi shared by the dashboard, PDFs, alerts and assistant (S-41).
Written before the code. The translators must keep every number and never drop a sentence they do
not know (it is shown in English rather than lost).
"""

import re

import pytest

from backend import terms
from backend.alerts.rules import Severity
from backend.compliance.limits import load_limits
from backend.ml.classify.rules import NOT_CLASSIFIED, PollutionClass
from backend.reports.texts import public_text
from backend.structured_result import EventType, ParameterStatus, QualityFlag, Verdict
from tests.genai_helpers import SCENARIOS, make_result

LATIN = re.compile(r"[A-Za-z][A-Za-z.]*")
# Kept in Latin letters on purpose: units, acronyms and symbols of a formula.
KEEP = {
    "pH",
    "TDS",
    "NTU",
    "EC",
    "k",
    "IS",
    "atm",
    "ADC",
    "SD",
    "WQI",
    "mg",
    "L",
    "uS",
    "cm",
    "ppt",
    "C",
}
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def english_left(text: str) -> set[str]:
    return {w for w in LATIN.findall(text) if w.rstrip(".") not in KEEP}


@pytest.mark.parametrize("lang", ["hi", "pa"])
def test_every_engine_word_has_a_translation(lang):
    for v in Verdict:
        assert terms.verdict_word(v, lang) != v.value
    for s in ParameterStatus:
        assert terms.status_word(s, lang) != s.value
    for f in QualityFlag:
        assert not english_left(terms.flag_text(f.name, lang)), f.name
    for e in EventType:
        assert not english_left(terms.event_type(e.value, lang)), e.value
    for sev in ("low", "moderate", "high"):
        assert not english_left(terms.severity_text(sev, lang))
    for c in [*PollutionClass, NOT_CLASSIFIED]:
        assert not english_left(terms.class_name(str(c), lang)), c
    for sev in Severity:
        assert not english_left(terms.alert_severity(sev, lang)), sev


@pytest.mark.parametrize("lang", ["hi", "pa"])
def test_every_laboratory_parameter_is_translated(lang):
    for group, names in load_limits().not_assessed.items():
        assert not english_left(terms.lab_group(group, lang)), group
        for name in names:
            assert not english_left(terms.lab_name(name, lang)), name


def test_english_stays_as_it_is():
    assert terms.verdict_word(Verdict.EXCEEDED, "en") == "EXCEEDED"
    assert terms.flag_text("PH_SPIKE, TDS_FLATLINE", "en") == "PH_SPIKE, TDS_FLATLINE"
    assert terms.localize_dates("02 Nov 2026, 13:07 IST", "en") == "02 Nov 2026, 13:07 IST"
    assert terms.translate_note("No valid reading.", "en") == "No valid reading."


@pytest.mark.parametrize("lang,month", [("hi", "नवंबर"), ("pa", "ਨਵੰਬਰ")])
def test_month_names_are_translated_and_digits_kept(lang, month):
    text = terms.localize_dates("01 Nov 2026, 13:08 IST to 02 Nov 2026, 13:07 IST", lang)
    assert "Nov" not in text and text.count(month) == 2
    assert NUMBER.findall(text) == ["01", "2026", "13", "08", "02", "2026", "13", "07"]


def _results():
    flags = [0, int(QualityFlag.PH_SPIKE), int(QualityFlag.TDS_UNCORRECTED)]
    flags.append(int(QualityFlag.TURBIDITY_NTU_EXTRAPOLATED))
    out = [make_result(**kw) for kw in SCENARIOS.values()]
    out += [make_result(quality_flag=f, turb_ntu_est=0.8, turb_rel=None) for f in flags]
    out.append(make_result(turb_ntu_est=60.0, turb_rel=None))
    return out


@pytest.mark.parametrize("lang", ["hi", "pa"])
def test_engine_sentences_are_translated_with_their_numbers(lang):
    seen = 0
    for result in _results():
        texts = [row.note for row in result.compliance if row.note]
        texts_out = [terms.translate_note(t, lang) for t in texts]
        for d in result.derived:
            texts.append(public_text(d.basis))
            texts_out.append(terms.translate_basis(public_text(d.basis), lang))
            texts.append(d.limitation)
            texts_out.append(terms.translate_limitation(d.limitation, lang))
        if result.wqi and result.wqi.reason:
            texts.append(result.wqi.reason)
            texts_out.append(terms.translate_wqi_reason(result.wqi.reason, lang))
        for original, translated in zip(texts, texts_out, strict=True):
            seen += 1
            assert not english_left(translated), (original, translated)
            assert NUMBER.findall(translated) == NUMBER.findall(original), (original, translated)
    assert seen >= 20


def test_an_unknown_sentence_is_kept_rather_than_lost():
    note = "No valid reading. Something new the engine says."
    out = terms.translate_note(note, "hi")
    assert "Something new the engine says." in out and "No valid reading." not in out
