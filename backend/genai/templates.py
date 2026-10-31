"""Fixed-template G1 reports in English, Hindi and Punjabi (F16, blueprint §8.2, §8.8).

Used when no LLM is configured, when the API fails or times out, and when an LLM answer fails the
validator twice (§8.8 "Fallback"). Every sentence is fixed text with numbers filled in from the
same display JSON the LLM receives, so a template report always passes the validator (tested for
every verdict and language).

The Hindi and Punjabi wording awaits native-speaker review (HT-23).
"""

from __future__ import annotations

from typing import Any

from backend.compliance.engine import VERDICT_TEXT
from backend.genai.prompts import DISCLAIMER, G1Report
from backend.structured_result import (
    Parameter,
    ParameterStatus,
    QualityFlag,
    StructuredResult,
    Verdict,
)

# The verdict sentences of the F07 engine (D-048), written natively in Hindi and Punjabi.
VERDICT_MEANING: dict[str, dict[Verdict, str]] = {
    "en": dict(VERDICT_TEXT),
    "hi": {
        Verdict.ACCEPTABLE: (
            "जिन मापदंडों को मापा जा सका, वे IS 10500:2012 की स्वीकार्य सीमा के भीतर हैं। "
            "बैक्टीरिया सहित कई अन्य मापदंडों की प्रयोगशाला जाँच अभी भी ज़रूरी है।"
        ),
        Verdict.PERMISSIBLE_ONLY: (
            "कम से कम एक मापदंड IS 10500:2012 की स्वीकार्य सीमा से ऊपर है, लेकिन अनुमेय सीमा के "
            "भीतर है, जो केवल तब लागू होती है जब कोई दूसरा जल स्रोत उपलब्ध न हो; प्रयोगशाला से "
            "पुष्टि की सलाह दी जाती है।"
        ),
        Verdict.EXCEEDED: (
            "IS 10500:2012 के अनुरूप नहीं: कम से कम एक मापदंड अपनी अनुमेय सीमा से बाहर है; "
            "प्रयोगशाला से पुष्टि आवश्यक है।"
        ),
        Verdict.NOT_ASSESSABLE: (
            "किसी भी मापदंड की वैध रीडिंग नहीं मिली, इसलिए IS 10500:2012 के अनुसार आकलन नहीं किया "
            "जा सकता; प्रयोगशाला जाँच आवश्यक है।"
        ),
    },
    "pa": {
        Verdict.ACCEPTABLE: (
            "ਜਿਹੜੇ ਮਾਪਦੰਡ ਮਾਪੇ ਜਾ ਸਕੇ, ਉਹ IS 10500:2012 ਦੀ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ ਦੇ ਅੰਦਰ ਹਨ। "
            "ਬੈਕਟੀਰੀਆ ਸਮੇਤ ਕਈ ਹੋਰ ਮਾਪਦੰਡਾਂ ਦੀ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਅਜੇ ਵੀ ਜ਼ਰੂਰੀ ਹੈ।"
        ),
        Verdict.PERMISSIBLE_ONLY: (
            "ਘੱਟੋ-ਘੱਟ ਇੱਕ ਮਾਪਦੰਡ IS 10500:2012 ਦੀ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ ਤੋਂ ਉੱਪਰ ਹੈ, ਪਰ ਮਨਜ਼ੂਰਸ਼ੁਦਾ ਸੀਮਾ "
            "ਦੇ ਅੰਦਰ ਹੈ, ਜੋ ਸਿਰਫ਼ ਉਦੋਂ ਲਾਗੂ ਹੁੰਦੀ ਹੈ ਜਦੋਂ ਕੋਈ ਹੋਰ ਪਾਣੀ ਦਾ ਸਰੋਤ ਨਾ ਹੋਵੇ; "
            "ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਤੋਂ ਪੁਸ਼ਟੀ ਦੀ ਸਲਾਹ ਦਿੱਤੀ ਜਾਂਦੀ ਹੈ।"
        ),
        Verdict.EXCEEDED: (
            "IS 10500:2012 ਦੇ ਅਨੁਸਾਰ ਨਹੀਂ: ਘੱਟੋ-ਘੱਟ ਇੱਕ ਮਾਪਦੰਡ ਆਪਣੀ ਮਨਜ਼ੂਰਸ਼ੁਦਾ ਸੀਮਾ ਤੋਂ ਬਾਹਰ "
            "ਹੈ; ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਤੋਂ ਪੁਸ਼ਟੀ ਜ਼ਰੂਰੀ ਹੈ।"
        ),
        Verdict.NOT_ASSESSABLE: (
            "ਕਿਸੇ ਵੀ ਮਾਪਦੰਡ ਦੀ ਸਹੀ ਰੀਡਿੰਗ ਨਹੀਂ ਮਿਲੀ, ਇਸ ਲਈ IS 10500:2012 ਅਨੁਸਾਰ ਮੁਲਾਂਕਣ ਨਹੀਂ ਹੋ "
            "ਸਕਦਾ; ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਜ਼ਰੂਰੀ ਹੈ।"
        ),
    },
}

TEXT: dict[str, dict[str, Any]] = {
    "en": {
        "headline": "Water quality check: {verdict}",
        "verdict_sentence": "IS 10500 verdict: {verdict}. {meaning}",
        "row": "{label} {value}{unit}: {status} (acceptable limit {limit}{unit}).",
        "row_cannot": "{label}: cannot be judged against IS 10500 ({reason}).",
        "reason_relative": "relative scale, not calibrated to NTU",
        "reason_invalid": "no valid reading",
        "temperature": "Water temperature: {value} °C.",
        "tds_uncorrected": (
            "The TDS value is indicative until the sensor is checked against reference solutions."
        ),
        "labels": {"ph": "pH", "tds": "TDS", "turbidity": "Turbidity"},
        "range": "{min} to {max}",
        "max": "up to {max}",
        "min": "at least {min}",
        "limitations": (
            "Only pH, TDS, turbidity and temperature are measured by this sensor node. Many other "
            "parameters, including bacteria, need laboratory testing."
        ),
        "advice_heading": "What to do:",
        "advice": {
            Verdict.ACCEPTABLE: [
                "Keep monitoring, and get the water tested in a laboratory from time to time, "
                "especially for bacteria."
            ],
            Verdict.PERMISSIBLE_ONLY: [
                "If another water source is available, prefer it for drinking.",
                "Get a laboratory test to confirm the result.",
            ],
            Verdict.EXCEEDED: [
                "Use another water source for drinking until a laboratory test confirms the "
                "water quality.",
                "Inform the people responsible for this water supply.",
            ],
            Verdict.NOT_ASSESSABLE: [
                "Ask the team to check the sensor node (power, probes and connection).",
                "Get a laboratory test before relying on this water.",
            ],
        },
    },
    "hi": {
        "headline": "पानी की गुणवत्ता जाँच: {verdict}",
        "verdict_sentence": "IS 10500 निर्णय: {verdict}। {meaning}",
        "row": "{label} {value}{unit}: {status} (स्वीकार्य सीमा {limit}{unit})।",
        "row_cannot": "{label}: IS 10500 के अनुसार आकलन नहीं हो सकता ({reason})।",
        "reason_relative": "सापेक्ष पैमाना, NTU में कैलिब्रेट नहीं",
        "reason_invalid": "कोई वैध रीडिंग नहीं",
        "temperature": "पानी का तापमान: {value} °C।",
        "tds_uncorrected": ("जब तक सेंसर को मानक घोलों से जाँचा नहीं जाता, TDS का मान केवल अनुमानित है।"),
        "labels": {"ph": "pH", "tds": "TDS", "turbidity": "गंदलापन (टर्बिडिटी)"},
        "range": "{min} से {max}",
        "max": "अधिकतम {max}",
        "min": "कम से कम {min}",
        "limitations": (
            "यह सेंसर केवल pH, TDS, गंदलापन (टर्बिडिटी) और तापमान मापता है। बैक्टीरिया सहित कई "
            "अन्य मापदंडों के लिए प्रयोगशाला जाँच ज़रूरी है।"
        ),
        "advice_heading": "क्या करें:",
        "advice": {
            Verdict.ACCEPTABLE: [
                "निगरानी जारी रखें, और समय-समय पर पानी की प्रयोगशाला जाँच कराएँ, खासकर बैक्टीरिया "
                "के लिए।"
            ],
            Verdict.PERMISSIBLE_ONLY: [
                "यदि कोई दूसरा जल स्रोत उपलब्ध है, तो पीने के लिए उसे प्राथमिकता दें।",
                "परिणाम की पुष्टि के लिए प्रयोगशाला जाँच कराएँ।",
            ],
            Verdict.EXCEEDED: [
                "जब तक प्रयोगशाला जाँच से पानी की गुणवत्ता की पुष्टि न हो, पीने के लिए दूसरे जल "
                "स्रोत का उपयोग करें।",
                "इस जल आपूर्ति के ज़िम्मेदार लोगों को सूचित करें।",
            ],
            Verdict.NOT_ASSESSABLE: [
                "टीम से सेंसर नोड (बिजली, प्रोब और कनेक्शन) की जाँच करवाएँ।",
                "इस पानी पर भरोसा करने से पहले प्रयोगशाला जाँच कराएँ।",
            ],
        },
    },
    "pa": {
        "headline": "ਪਾਣੀ ਦੀ ਗੁਣਵੱਤਾ ਜਾਂਚ: {verdict}",
        "verdict_sentence": "IS 10500 ਫ਼ੈਸਲਾ: {verdict}। {meaning}",
        "row": "{label} {value}{unit}: {status} (ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ {limit}{unit})।",
        "row_cannot": "{label}: IS 10500 ਅਨੁਸਾਰ ਮੁਲਾਂਕਣ ਨਹੀਂ ਹੋ ਸਕਦਾ ({reason})।",
        "reason_relative": "ਸਾਪੇਖ ਪੈਮਾਨਾ, NTU ਵਿੱਚ ਕੈਲੀਬ੍ਰੇਟ ਨਹੀਂ",
        "reason_invalid": "ਕੋਈ ਸਹੀ ਰੀਡਿੰਗ ਨਹੀਂ",
        "temperature": "ਪਾਣੀ ਦਾ ਤਾਪਮਾਨ: {value} °C।",
        "tds_uncorrected": ("ਜਦੋਂ ਤੱਕ ਸੈਂਸਰ ਨੂੰ ਮਿਆਰੀ ਘੋਲਾਂ ਨਾਲ ਜਾਂਚਿਆ ਨਹੀਂ ਜਾਂਦਾ, TDS ਦਾ ਮੁੱਲ ਸਿਰਫ਼ ਅੰਦਾਜ਼ਨ ਹੈ।"),
        "labels": {"ph": "pH", "tds": "TDS", "turbidity": "ਗੰਧਲਾਪਨ (ਟਰਬਿਡਿਟੀ)"},
        "range": "{min} ਤੋਂ {max}",
        "max": "ਵੱਧ ਤੋਂ ਵੱਧ {max}",
        "min": "ਘੱਟੋ-ਘੱਟ {min}",
        "limitations": (
            "ਇਹ ਸੈਂਸਰ ਸਿਰਫ਼ pH, TDS, ਗੰਧਲਾਪਨ (ਟਰਬਿਡਿਟੀ) ਅਤੇ ਤਾਪਮਾਨ ਮਾਪਦਾ ਹੈ। ਬੈਕਟੀਰੀਆ ਸਮੇਤ ਕਈ "
            "ਹੋਰ ਮਾਪਦੰਡਾਂ ਲਈ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਜ਼ਰੂਰੀ ਹੈ।"
        ),
        "advice_heading": "ਕੀ ਕਰੀਏ:",
        "advice": {
            Verdict.ACCEPTABLE: [
                "ਨਿਗਰਾਨੀ ਜਾਰੀ ਰੱਖੋ, ਅਤੇ ਸਮੇਂ-ਸਮੇਂ ਤੇ ਪਾਣੀ ਦੀ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਕਰਵਾਓ, ਖ਼ਾਸ ਕਰਕੇ " "ਬੈਕਟੀਰੀਆ ਲਈ।"
            ],
            Verdict.PERMISSIBLE_ONLY: [
                "ਜੇ ਕੋਈ ਹੋਰ ਪਾਣੀ ਦਾ ਸਰੋਤ ਉਪਲਬਧ ਹੈ, ਤਾਂ ਪੀਣ ਲਈ ਉਸ ਨੂੰ ਤਰਜੀਹ ਦਿਓ।",
                "ਨਤੀਜੇ ਦੀ ਪੁਸ਼ਟੀ ਲਈ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਕਰਵਾਓ।",
            ],
            Verdict.EXCEEDED: [
                "ਜਦੋਂ ਤੱਕ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਨਾਲ ਪਾਣੀ ਦੀ ਗੁਣਵੱਤਾ ਦੀ ਪੁਸ਼ਟੀ ਨਾ ਹੋਵੇ, ਪੀਣ ਲਈ ਕਿਸੇ ਹੋਰ "
                "ਪਾਣੀ ਦੇ ਸਰੋਤ ਦੀ ਵਰਤੋਂ ਕਰੋ।",
                "ਇਸ ਪਾਣੀ ਦੀ ਸਪਲਾਈ ਦੇ ਜ਼ਿੰਮੇਵਾਰ ਲੋਕਾਂ ਨੂੰ ਸੂਚਿਤ ਕਰੋ।",
            ],
            Verdict.NOT_ASSESSABLE: [
                "ਟੀਮ ਤੋਂ ਸੈਂਸਰ ਨੋਡ (ਬਿਜਲੀ, ਪ੍ਰੋਬ ਅਤੇ ਕੁਨੈਕਸ਼ਨ) ਦੀ ਜਾਂਚ ਕਰਵਾਓ।",
                "ਇਸ ਪਾਣੀ ਉੱਤੇ ਭਰੋਸਾ ਕਰਨ ਤੋਂ ਪਹਿਲਾਂ ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਕਰਵਾਓ।",
            ],
        },
    },
}


def format_limit(limit: dict[str, Any] | str, t: dict[str, Any]) -> str:
    if "min" in limit and "max" in limit:
        return t["range"].format(min=limit["min"], max=limit["max"])
    if "max" in limit:
        return t["max"].format(max=limit["max"])
    return t["min"].format(min=limit["min"])


def template_report(result: StructuredResult, payload: dict[str, Any], language: str) -> G1Report:
    """The fixed report for this result, using the numbers of the display JSON (`payload`)."""
    t = TEXT[language]
    verdict = result.verdict
    key_points = []
    for row in payload["compliance"]:
        param = {"pH": "ph", "TDS": "tds", "turbidity": "turbidity"}[row["parameter"]]
        label = t["labels"][param]
        if row["status"] == ParameterStatus.CANNOT_ASSESS:
            relative = (
                param == Parameter.TURBIDITY.value and "turbidity_relative_percent" in payload
            )
            reason = t["reason_relative"] if relative else t["reason_invalid"]
            key_points.append(t["row_cannot"].format(label=label, reason=reason))
        else:
            unit = f" {row['unit']}" if row["unit"] else ""
            key_points.append(
                t["row"].format(
                    label=label,
                    value=row["value"],
                    unit=unit,
                    status=row["status"],
                    limit=format_limit(row["acceptable_limit"], t),
                )
            )
    if payload["temperature_c"] is not None:
        key_points.append(t["temperature"].format(value=payload["temperature_c"]))
    if result.reading.quality_flag & QualityFlag.TDS_UNCORRECTED:
        key_points.append(t["tds_uncorrected"])

    return G1Report(
        headline=t["headline"].format(verdict=verdict.value),
        verdict_sentence=t["verdict_sentence"].format(
            verdict=verdict.value, meaning=VERDICT_MEANING[language][verdict]
        ),
        key_points=tuple(key_points),
        advice=tuple(t["advice"][verdict]),
        limitations=f"{t['limitations']} {DISCLAIMER[language]}",
    )
