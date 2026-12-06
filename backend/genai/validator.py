"""Mandatory post-generation validator for G1 reports (F16, blueprint §8.2, §8.8).

Deterministic code decides whether an LLM answer may be shown (project rules §2). The blueprint's
four checks:

    nums_out <= allowed                  every number must appear in the input JSON
                                         (plus "10500" and "2012"; compared by value, so 6.4 = 6.40)
    verdict_sentence matches verdict    the exact verdict word, and no other verdict word
    no forbidden claims                  no "safe"-type words unless the verdict is ACCEPTABLE
    mentions not_assessed                "limitations" says other parameters need laboratory testing

plus two format checks: valid JSON with exactly the five §8.2 fields (parse_report), and the
requested language (§8.2 rule 4). Digits written in Devanagari (०-९) or Gurmukhi (੦-੯) are read as
numbers too, so an invented number cannot hide in Hindi or Punjabi digits.

The Hindi and Punjabi word lists were native-speaker reviewed (HT-23, 2026-11-25).
"""

from __future__ import annotations

import json
import re
import unicodedata
from decimal import Decimal

from pydantic import ValidationError

from backend.genai.prompts import LANGUAGES, G1Report
from backend.structured_result import StructuredResult, Verdict

# Always allowed: the standard's own name, "IS 10500:2012" (§8.2 validator).
STANDARD_NUMBERS = frozenset({Decimal("10500"), Decimal("2012")})

# A number with thousands separators (4,320) or a plain/decimal number (7.52). A full stop that is
# not followed by a digit ends a sentence and is not a decimal point.
_NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", re.ASCII)

# Verdict words as whole words: "UNACCEPTABLE" does not count as "ACCEPTABLE".
_VERDICT_WORD = {v: re.compile(rf"(?<![A-Za-z_]){v.value}(?![A-Za-z_])") for v in Verdict}

# §8.2 rule 3: words that claim or imply the water is safe. Checked in every language whatever
# language was requested. ("असुरक्षित" / "ਅਸੁਰੱਖਿਅਤ" = unsafe, so those are excluded.)
_SAFE_CLAIMS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bsafe(?:ly)?\b",
        r"\b(?:potable|drinkable|harmless)\b",
        r"\bfit (?:for|to) (?:drink|drinking|consumption)\b",
        r"\b(?:fine|okay|ok|good) (?:for|to) (?:drink|drinking)\b",
        r"(?<!अ)सुरक्षित",
        r"पीने (?:के )?(?:योग्य|लायक|काबिल)",
        r"पीने के लिए (?:ठीक|सही)",
        r"हानिरहित",
        # S-36, from an AI-assisted (Gemini) review of this list. Nukta letters both ways.
        r"सेवन (?:के )?योग्य",
        r"(?:पानी|जल) शुद्ध",
        r"कोई (?:\u0959|\u0916\u093c?)तरा नहीं",
        r"(?:नुकसानदेह|नुकसानदायक|हानिकारक) नहीं",
        r"(?:पूरी तरह|बिल्कुल|बिलकुल) ठीक",
        r"(?<!ਅ)ਸੁਰੱਖਿਅਤ",
        r"(?<!ਅ)ਸੁਰਖਿਅਤ",
        r"ਪੀਣ (?:ਦੇ )?(?:ਯੋਗ|ਲਾਇਕ|ਕਾਬਲ)",
        r"ਪੀਣ (?:ਲਈ|ਵਾਸਤੇ) (?:ਠੀਕ|ਸਹੀ)",
        r"ਕੋਈ (?:\u0a59|\u0a16\u0a3c?)ਤਰਾ ਨਹੀਂ",
        r"(?:ਨੁਕਸਾਨਦੇਹ|ਹਾਨੀਕਾਰਕ) ਨਹੀਂ",
        r"(?:ਬਿਲਕੁਲ|ਪੂਰੀ ਤਰ੍ਹਾਂ) ਠੀਕ",
    )
]

# "need laboratory testing" in English, Hindi or Punjabi.
_LAB_WORDS = re.compile(r"laborator|\blab\b|प्रयोगशाला|लैब|ਪ੍ਰਯੋਗਸ਼ਾਲਾ|ਲੈਬ", re.IGNORECASE)

# Unicode blocks of the scripts (§8.2 rule 4: "Write in {language}").
_SCRIPT = {
    "en": ("Latin", lambda c: c.isascii()),
    "hi": ("Devanagari", lambda c: "ऀ" <= c <= "ॿ"),
    "pa": ("Gurmukhi", lambda c: "਀" <= c <= "੿"),
}
MIN_SCRIPT_SHARE = 0.5  # at least half of the letters (English terms like pH, TDS are allowed)


class ReportFormatError(ValueError):
    """The answer is not the §8.2 JSON object."""


def _ascii_digits(text: str) -> str:
    """Turn every decimal digit (Devanagari, Gurmukhi, ...) into 0-9."""
    return "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() and not c.isascii() else c for c in text
    )


def extract_numbers(text: str) -> set[Decimal]:
    """Every number written in the text, as a value (sign ignored, so 6.5-8.5 gives 6.5 and 8.5)."""
    return {Decimal(m.replace(",", "")) for m in _NUMBER.findall(_ascii_digits(text))}


def allowed_numbers(source_json: str) -> set[Decimal]:
    """The §8.2 collect_numbers(): numbers in the JSON the LLM received, plus 10500 and 2012."""
    return extract_numbers(source_json) | STANDARD_NUMBERS


def _show(number: Decimal) -> str:
    return format(number.normalize(), "f")


def parse_report(text: str) -> G1Report:
    """The JSON object in the answer (a ```json fence around it is tolerated)."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ReportFormatError("The answer is not valid JSON (no JSON object found).")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ReportFormatError(f"The answer is not valid JSON ({exc.msg}).") from exc
    try:
        return G1Report.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'answer'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ReportFormatError(
            "The JSON must have exactly the fields headline, verdict_sentence, key_points[], "
            f"advice[] and limitations ({problems})."
        ) from exc


def validate(
    report: G1Report, result: StructuredResult, source_json: str, language: str
) -> list[str]:
    """All problems found (an empty list means the report may be shown)."""
    errors: list[str] = []
    text = report.all_text()

    invented = extract_numbers(text) - allowed_numbers(source_json)
    if invented:
        listed = ", ".join(_show(n) for n in sorted(invented))
        errors.append(
            f"Numbers not in the JSON: {listed}. Write only numbers that appear in the JSON, "
            "exactly as they appear there."
        )

    verdict = result.verdict
    found = [v.value for v, word in _VERDICT_WORD.items() if word.search(report.verdict_sentence)]
    if found != [verdict.value]:
        errors.append(
            f'"verdict_sentence" must contain the verdict word {verdict.value} exactly, and no '
            f"other verdict word (found: {', '.join(found) or 'none'})."
        )

    claim = safe_claim_problem(text, verdict)
    if claim:
        errors.append(claim)

    # Checked in "limitations": a lab test in the advice ("confirm with a lab") is not enough.
    if not _LAB_WORDS.search(report.limitations):
        errors.append(
            '"limitations" must say that the parameters in "not_assessed" need laboratory testing.'
        )

    language_error = language_problem(text, language)
    if language_error:
        errors.append(language_error)
    return errors


def safe_claim_problem(text: str, verdict: Verdict | None) -> str | None:
    """§8.2 rule 3, also used by the assistant (F17): no "safe"-type word unless ACCEPTABLE.
    `None` as verdict (no data) counts as not ACCEPTABLE."""
    if verdict == Verdict.ACCEPTABLE:
        return None
    for pattern in _SAFE_CLAIMS:
        match = pattern.search(text)
        if match:
            shown = verdict.value if verdict else "not available"
            return (
                f'The text uses "{match.group(0)}", which says or implies the water is safe, '
                f"but the verdict is {shown}. Do not use such words for this verdict."
            )
    return None


def language_problem(text: str, language: str) -> str | None:
    """§8.2 rule 4: at least half of the letters in the requested script."""
    script, in_script = _SCRIPT[language]
    letters = [c for c in text if c.isalpha()]
    share = sum(map(in_script, letters)) / len(letters) if letters else 0.0
    if share < MIN_SCRIPT_SHARE:
        return (
            f"The text must be written in {LANGUAGES[language]} ({script} script); only "
            f"{share:.0%} of its letters are."
        )
    return None
