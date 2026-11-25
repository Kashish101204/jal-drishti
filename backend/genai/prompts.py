"""G1 prompt (F16, blueprint §8.2): system prompt, JSON input and the fixed output format.

The input is the structured result (F03) in DISPLAY form: every number is rounded here, by code, to
the precision a resident sees, and fields a resident does not need (raw millivolts, flag bit
values, formula constants) are left out. The LLM must copy these numbers exactly (§8.2 rule 1); the
validator allows only numbers that appear in this JSON (decisions.md D-075).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from backend.compliance.engine import VERDICT_TEXT
from backend.structured_result import (
    COMPLIANCE_UNITS,
    DerivedName,
    Limit,
    Parameter,
    StructuredResult,
    Verdict,
    WQIResult,
)
from backend.wqi.index import WQI_NOTE

IST = timezone(timedelta(hours=5, minutes=30))  # CLAUDE.md §6: displayed in IST

# §8.2: English, Hindi and Punjabi, each written natively.
LANGUAGES: dict[str, str] = {"en": "English", "hi": "Hindi", "pa": "Punjabi"}
SCRIPT_HINT: dict[str, str] = {
    "en": "",
    "hi": " Use the Devanagari script.",
    "pa": " Use the Gurmukhi script.",
}

# §8.8 Transparency: "Every GenAI message carries the line: automated advisory, not a substitute
# for laboratory testing". Hindi and Punjabi wording awaits native-speaker review (HT-23).
DISCLAIMER: dict[str, str] = {
    "en": "Automated advisory, not a substitute for laboratory testing.",
    "hi": "यह स्वचालित सलाह है, प्रयोगशाला जाँच का विकल्प नहीं।",
    "pa": "ਇਹ ਸਵੈਚਾਲਿਤ ਸਲਾਹ ਹੈ, ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਦਾ ਬਦਲ ਨਹੀਂ।",
}

PARAMETER_NAME: dict[Parameter, str] = {
    Parameter.PH: "pH",
    Parameter.TDS: "TDS",
    Parameter.TURBIDITY: "turbidity",
}

# Decimal places shown to residents (the dashboard uses the same idea). Rounding happens here only.
READING_DP: dict[str, int] = {"ph": 2, "tds_ppm": 0, "temp_c": 1, "turb_rel": 1, "turb_ntu_est": 1}
# Forecasts (F14) use the reading precision; turbidity forecasts are relative (%).
FORECAST_DP: dict[Parameter, int] = {Parameter.PH: 2, Parameter.TDS: 0, Parameter.TURBIDITY: 1}
COMPLIANCE_DP: dict[Parameter, int] = {Parameter.PH: 2, Parameter.TDS: 0, Parameter.TURBIDITY: 1}
DERIVED_DP: dict[DerivedName, int] = {
    DerivedName.EC: 0,
    DerivedName.SALINITY: 2,
    DerivedName.DO_SATURATION: 2,
    DerivedName.PH_TEMP_COMPENSATED: 2,
}
WQI_DP = 1


# ---------------------------------------------------------------------------
# Output format (§8.2: "JSON with fixed fields")
# ---------------------------------------------------------------------------

Text = Annotated[str, Field(min_length=1)]


class G1Report(BaseModel):
    """headline, verdict_sentence, key_points[], advice[], limitations. Nothing else."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    headline: Text
    verdict_sentence: Text
    key_points: tuple[Text, ...] = Field(min_length=1)
    advice: tuple[Text, ...] = Field(min_length=1)
    limitations: Text

    def all_text(self) -> str:
        return "\n".join(
            [self.headline, self.verdict_sentence, *self.key_points, *self.advice, self.limitations]
        )


# ---------------------------------------------------------------------------
# Input: the structured result in display form
# ---------------------------------------------------------------------------


def ist_text(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).astimezone(IST).strftime("%d %b %Y, %H:%M IST")


def shown(value: float | None, dp: int) -> int | float | None:
    """A number as residents see it: rounded to `dp` places (whole numbers become int)."""
    if value is None:
        return None
    rounded = round(value, dp)
    return int(rounded) if dp == 0 else rounded


def plain(value: float) -> int | float:
    """A limit as written in IS 10500: 500.0 -> 500, 6.5 -> 6.5."""
    return int(value) if float(value).is_integer() else value


def limit_text(limit: Limit | None) -> dict[str, int | float] | str:
    if limit is None:
        return "no relaxation (same as the acceptable limit)"
    bounds = {"min": limit.min, "max": limit.max}
    return {name: plain(v) for name, v in bounds.items() if v is not None}


def _wqi(wqi: WQIResult | None) -> dict[str, Any]:
    if wqi is None:
        return {"computable": False, "reason": "not computed", "note": WQI_NOTE}
    if not wqi.computable:
        return {"label": wqi.label, "computable": False, "reason": wqi.reason, "note": WQI_NOTE}
    return {
        "label": wqi.label,
        "value": shown(wqi.value, WQI_DP),
        "class": wqi.wqi_class.value,
        "parameters_used": [PARAMETER_NAME[p] for p in wqi.parameters_used],
        "rolling_24h_average": shown(wqi.rolling_24h_avg, WQI_DP),
        "note": WQI_NOTE,
    }


def prompt_payload(result: StructuredResult, area_name: str | None) -> dict[str, Any]:
    """The §8.2 input: readings, flags, derived values, compliance, WQI, events, not-assessed."""
    r = result.reading
    payload: dict[str, Any] = {
        "standard": result.standard,
        "data_source": result.source.value,
        "location": area_name or result.area_id,
        "reading_time": ist_text(r.ts),
        "verdict": result.verdict.value,
        "verdict_meaning": VERDICT_TEXT[result.verdict],
        "compliance": [
            {
                "parameter": PARAMETER_NAME[row.parameter],
                "value": shown(row.value, COMPLIANCE_DP[row.parameter]),
                "unit": COMPLIANCE_UNITS[row.parameter],
                "status": row.status.value,
                "acceptable_limit": limit_text(row.limit_acceptable),
                "permissible_limit": limit_text(row.limit_permissible),
                "note": row.note,
            }
            for row in result.compliance
        ],
        "temperature_c": shown(r.temp_c, READING_DP["temp_c"]),
    }
    if r.turb_ntu_est is None and r.turb_rel is not None:
        payload["turbidity_relative_percent"] = shown(r.turb_rel, READING_DP["turb_rel"])
    payload["sensor_flags"] = r.flag_names()  # names only; the bit value is not shown
    payload["derived"] = [
        {
            "name": d.name.value,
            "value": shown(d.value, DERIVED_DP[d.name]),
            "unit": d.unit,
            "limitation": d.limitation,
        }
        for d in result.derived
    ]
    payload["wqi"] = _wqi(result.wqi)
    payload["window"] = f"{ist_text(result.window.start_ts)} to {ist_text(result.window.end_ts)}"
    payload["window_stats"] = [
        {
            "parameter": s.parameter,
            "readings": s.n,
            "min": shown(s.min, READING_DP[s.parameter]),
            "mean": shown(s.mean, READING_DP[s.parameter]),
            "max": shown(s.max, READING_DP[s.parameter]),
        }
        for s in result.window_stats
    ]
    payload["events"] = [
        {
            "type": e.type.value,
            "parameters": list(e.parameters),
            "from": ist_text(e.ts_start),
            "to": ist_text(e.ts_end),
            "likely_cause": e.cause_category,
            "cause_confidence": e.cause_confidence.value if e.cause_confidence else None,
        }
        for e in result.events
    ]
    if result.forecasts:  # F14; only when there are any, so older inputs stay unchanged
        payload["forecasts"] = [
            {
                "parameter": fc.parameter.value,
                "made_at": ist_text(fc.made_at),
                "hours_ahead": (fc.target_ts - fc.made_at) // 3600,
                "forecast": shown(fc.yhat, FORECAST_DP[fc.parameter]),
                "band_low": shown(fc.yhat_lower, FORECAST_DP[fc.parameter]),
                "band_high": shown(fc.yhat_upper, FORECAST_DP[fc.parameter]),
                "model_version": fc.model_version,
            }
            for fc in result.forecasts
        ]
    payload["not_assessed"] = list(result.not_assessed)
    return payload


def payload_json(payload: dict[str, Any]) -> str:
    """Exactly the text the LLM receives (the validator reads its numbers from the same text)."""
    return json.dumps(payload, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

# Blueprint §8.2, word for word; only {language} and {n} are filled in.
BLUEPRINT_SYSTEM = """You explain water-quality results to residents. Rules:
1. Use ONLY facts in the provided JSON. Never add, change or estimate numbers.
2. Copy the field "verdict" exactly as the verdict. Do not soften or strengthen it.
3. Never claim water is safe unless verdict == "ACCEPTABLE". Mention "not_assessed" items
   need laboratory testing.
4. Write in {language}, simple words, max {n} sentences. End with the standard disclaimer.
5. Output valid JSON: {{headline, verdict_sentence, key_points[], advice[], limitations}}"""

# How to apply those rules, so the model knows exactly what the validator checks (D-076).
RULE_DETAILS = """
How to apply these rules:
- Write natively in {language} for a non-technical resident; do not translate from English.{script}
- "verdict_sentence" must contain the verdict word exactly as in the JSON, in English capital
  letters (one of {verdict_words}), and no other of these words.
- Write every number exactly as it appears in the JSON. Do not write any other number: no
  counts, percentages, dates or list numbers that are not in the JSON. "IS 10500:2012" may always
  be written.
- "key_points" and "advice" are lists of short sentences; "advice" gives practical next steps.
- "headline", "verdict_sentence" and "limitations" are each one string, not a list.
- If you mention the WQI, say that it does not replace the verdict.
- "forecasts" (when present) are model predictions, not measurements: if you mention one, say it
  is a forecast; it never changes the verdict.
- The standard disclaimer in {language} is: "{disclaimer}" End "limitations" with it.
- Reply with the JSON object only."""


def g1_system_prompt(language: str, max_sentences: int) -> str:
    name = LANGUAGES[language]
    return BLUEPRINT_SYSTEM.format(language=name, n=max_sentences) + RULE_DETAILS.format(
        language=name,
        script=SCRIPT_HINT[language],
        verdict_words=", ".join(v.value for v in Verdict),
        disclaimer=DISCLAIMER[language],
    )


def g1_user_prompt(source_json: str, errors: Sequence[str] = ()) -> str:
    """The input JSON; on the retry, the validator's errors are appended (§8.2)."""
    text = "Structured result (JSON):\n" + source_json
    if errors:
        listed = "\n".join(f"- {e}" for e in errors)
        text += (
            f"\n\nYour previous answer failed these checks:\n{listed}\n"
            "Write the JSON again and fix every problem."
        )
    return text
