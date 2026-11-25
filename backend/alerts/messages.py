"""Alert and status messages in English, Hindi and Punjabi (F10, blueprint §9.4).

    [CRITICAL] Water quality alert - Area: {area_name}      {time}
    Status: {verdict_sentence}                  <- from the deterministic engine
    Readings: pH {pH}, TDS {tds}, turbidity {turb} (relative)
    What to do: {advice}
    Note: automated advisory from a single sensor node (pilot); not a substitute for laboratory
    testing.                                   <- §9.4 note, reworded by the team (P-28)
    Reply /status for latest values or /ask to ask a question.

Alerts are fixed templates (§9.4 allows "fixed templates"; decisions.md D-082): the verdict
sentence, numbers and advice are the ones the G1 templates use, built from the same display JSON,
so every channel says the same thing. Messages for admins (MAINTENANCE) are English only.
The Hindi and Punjabi wording was native-speaker reviewed (HT-23, 2026-11-25).
"""

from __future__ import annotations

from typing import Any

from backend.alerts.rules import AlertDecision, Severity
from backend.genai.prompts import DISCLAIMER, ist_text, prompt_payload
from backend.genai.templates import TEXT, VERDICT_MEANING, format_limit
from backend.ml.attribution.rules import (
    ACIDIC,
    ALKALINE,
    DRIFT,
    RUNOFF,
    SALT,
    SENSOR_FAULT,
    THERMAL,
)
from backend.structured_result import StructuredResult
from backend.terms import alert_severity, localize_dates, verdict_word
from backend.wqi.index import WQI_NOTE

MSG: dict[str, dict[str, Any]] = {
    "en": {
        "title": {
            Severity.CRITICAL: "Water quality alert",
            Severity.WARNING: "Water quality warning",
            "recovery": "Back to normal",
            "health": "Sensor check",
            "anomaly": "Unusual change",
            "forecast": "Early warning (forecast)",
        },
        "area": "Area",
        "status": "Status",
        "readings": "Readings",
        "what_to_do": "What to do",
        "exceeded_run": (
            "{param} {value}{unit} is beyond the IS 10500 limit ({limit}{unit}) on {n} readings "
            "in a row."
        ),
        "exceeded_corroborated": (
            "{param} {value}{unit} is beyond the IS 10500 limit ({limit}{unit}), and {other} is "
            "also above its acceptable limit."
        ),
        "permissible": (
            "{param} {value}{unit} has been above the acceptable limit ({acceptable}{unit}) but "
            "within the permissible limit ({permissible}{unit}) for at least {minutes} minutes."
        ),
        "recovered": (
            "{param} has been back inside the IS 10500 acceptable limit for at least {minutes} "
            "minutes."
        ),
        "recovered_now": "{param} is back inside the IS 10500 acceptable limit.",
        "health": (
            "The {sensor} sensor was flagged as faulty in {percent} % of today's readings, so its "
            "values may be unreliable. The project team has been told."
        ),
        "anomaly": (
            "An unusual change was found in {params} since {since}. {cause_sentence} This is not "
            "a certain diagnosis."
        ),
        "cause": "Likely cause: {cause} ({confidence} confidence).",
        "forecast": (
            "The forecast says {param} may go outside the IS 10500 acceptable limit "
            "({limit}{unit}) within about {hours} hours (forecast {value}{unit}). This is a "
            "prediction, not a measurement."
        ),
        "no_cause": "No likely cause could be named.",
        "relative": "(relative)",
        "temperature": "temperature",
        # §9.4 said "confirm with laboratory testing"; reworded at the team's request (P-28).
        "note": (
            "Automated advisory from a single sensor node (pilot); not a substitute for "
            "laboratory testing."
        ),
        "footer": "Reply /status for the latest values or /ask to ask a question.",
        "status_head": "{area}: data from {time}, single sensor node",
        "wqi": "WQI {value} ({cls}). {note}",
        "wqi_none": "WQI: not computable for this reading. {note}",
        "wqi_note": WQI_NOTE,
    },
    "hi": {
        "title": {
            Severity.CRITICAL: "जल गुणवत्ता अलर्ट",
            Severity.WARNING: "जल गुणवत्ता चेतावनी",
            "recovery": "स्थिति सामान्य",
            "health": "सेंसर जाँच",
            "anomaly": "असामान्य बदलाव",
            "forecast": "पूर्व चेतावनी (पूर्वानुमान)",
        },
        "area": "क्षेत्र",
        "status": "स्थिति",
        "readings": "रीडिंग",
        "what_to_do": "क्या करें",
        "exceeded_run": (
            "{param} {value}{unit} लगातार {n} रीडिंग में IS 10500 की सीमा ({limit}{unit}) से " "बाहर है।"
        ),
        "exceeded_corroborated": (
            "{param} {value}{unit} IS 10500 की सीमा ({limit}{unit}) से बाहर है, और {other} भी "
            "अपनी स्वीकार्य सीमा से ऊपर है।"
        ),
        "permissible": (
            "{param} {value}{unit} कम से कम {minutes} मिनट से स्वीकार्य सीमा ({acceptable}{unit}) "
            "से ऊपर है, लेकिन अनुमेय सीमा ({permissible}{unit}) के भीतर है।"
        ),
        "recovered": "{param} कम से कम {minutes} मिनट से IS 10500 की स्वीकार्य सीमा के भीतर है।",
        "recovered_now": "{param} फिर से IS 10500 की स्वीकार्य सीमा के भीतर है।",
        "health": (
            "आज की {percent} % रीडिंग में {sensor} सेंसर में खराबी का संकेत मिला, इसलिए इसके "
            "मान भरोसेमंद नहीं हो सकते। प्रोजेक्ट टीम को सूचित कर दिया गया है।"
        ),
        "anomaly": (
            "{since} से {params} में असामान्य बदलाव मिला है। {cause_sentence} " "यह पक्का निदान नहीं है।"
        ),
        "cause": "संभावित कारण: {cause} ({confidence} भरोसा)।",
        "forecast": (
            "पूर्वानुमान के अनुसार लगभग {hours} घंटों में {param} IS 10500 की स्वीकार्य सीमा "
            "({limit}{unit}) से बाहर जा सकता है (पूर्वानुमान {value}{unit})। यह एक अनुमान है, माप "
            "नहीं।"
        ),
        "no_cause": "कोई संभावित कारण पहचाना नहीं जा सका।",
        "relative": "(सापेक्ष)",
        "temperature": "तापमान",
        "note": "यह एक ही सेंसर नोड (पायलट) पर आधारित स्वचालित सलाह है, प्रयोगशाला जाँच का विकल्प नहीं।",
        "footer": "ताज़ा मानों के लिए /status भेजें, या सवाल पूछने के लिए /ask।",
        "status_head": "{area}: {time} का डेटा, एक ही सेंसर नोड",
        "wqi": "WQI {value} ({cls})। {note}",
        "wqi_none": "WQI: इस रीडिंग के लिए गणना नहीं हो सकती। {note}",
        "wqi_note": (
            "यह कम-मापदंड वाला WQI (केवल pH, TDS, गंदलापन) IS 10500 के निर्णय की जगह नहीं "
            "लेता, जो पहले दिखाया गया है।"
        ),
    },
    "pa": {
        "title": {
            Severity.CRITICAL: "ਪਾਣੀ ਗੁਣਵੱਤਾ ਅਲਰਟ",
            Severity.WARNING: "ਪਾਣੀ ਗੁਣਵੱਤਾ ਚੇਤਾਵਨੀ",
            "recovery": "ਹਾਲਤ ਆਮ",
            "health": "ਸੈਂਸਰ ਜਾਂਚ",
            "anomaly": "ਅਸਧਾਰਨ ਬਦਲਾਅ",
            "forecast": "ਅਗੇਤੀ ਚੇਤਾਵਨੀ (ਪੂਰਵ-ਅਨੁਮਾਨ)",
        },
        "area": "ਖੇਤਰ",
        "status": "ਹਾਲਤ",
        "readings": "ਰੀਡਿੰਗ",
        "what_to_do": "ਕੀ ਕਰੀਏ",
        "exceeded_run": (
            "{param} {value}{unit} ਲਗਾਤਾਰ {n} ਰੀਡਿੰਗਾਂ ਵਿੱਚ IS 10500 ਦੀ ਸੀਮਾ ({limit}{unit}) ਤੋਂ "
            "ਬਾਹਰ ਹੈ।"
        ),
        "exceeded_corroborated": (
            "{param} {value}{unit} IS 10500 ਦੀ ਸੀਮਾ ({limit}{unit}) ਤੋਂ ਬਾਹਰ ਹੈ, ਅਤੇ {other} ਵੀ "
            "ਆਪਣੀ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ ਤੋਂ ਉੱਪਰ ਹੈ।"
        ),
        "permissible": (
            "{param} {value}{unit} ਘੱਟੋ-ਘੱਟ {minutes} ਮਿੰਟਾਂ ਤੋਂ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ "
            "({acceptable}{unit}) ਤੋਂ ਉੱਪਰ ਹੈ, ਪਰ ਮਨਜ਼ੂਰਸ਼ੁਦਾ ਸੀਮਾ ({permissible}{unit}) ਦੇ ਅੰਦਰ ਹੈ।"
        ),
        "recovered": "{param} ਘੱਟੋ-ਘੱਟ {minutes} ਮਿੰਟਾਂ ਤੋਂ IS 10500 ਦੀ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ ਦੇ ਅੰਦਰ ਹੈ।",
        "recovered_now": "{param} ਮੁੜ IS 10500 ਦੀ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ ਦੇ ਅੰਦਰ ਹੈ।",
        "health": (
            "ਅੱਜ ਦੀਆਂ {percent} % ਰੀਡਿੰਗਾਂ ਵਿੱਚ {sensor} ਸੈਂਸਰ ਵਿੱਚ ਖ਼ਰਾਬੀ ਦਾ ਸੰਕੇਤ ਮਿਲਿਆ, ਇਸ ਲਈ "
            "ਇਸਦੇ ਮੁੱਲ ਭਰੋਸੇਯੋਗ ਨਹੀਂ ਹੋ ਸਕਦੇ। ਪ੍ਰੋਜੈਕਟ ਟੀਮ ਨੂੰ ਸੂਚਿਤ ਕਰ ਦਿੱਤਾ ਗਿਆ ਹੈ।"
        ),
        "anomaly": (
            "{since} ਤੋਂ {params} ਵਿੱਚ ਅਸਧਾਰਨ ਬਦਲਾਅ ਮਿਲਿਆ ਹੈ। {cause_sentence} " "ਇਹ ਪੱਕਾ ਨਿਦਾਨ ਨਹੀਂ ਹੈ।"
        ),
        "cause": "ਸੰਭਾਵਿਤ ਕਾਰਨ: {cause} ({confidence} ਭਰੋਸਾ)।",
        "forecast": (
            "ਪੂਰਵ-ਅਨੁਮਾਨ ਅਨੁਸਾਰ ਲਗਭਗ {hours} ਘੰਟਿਆਂ ਵਿੱਚ {param} IS 10500 ਦੀ ਸਵੀਕਾਰਯੋਗ ਸੀਮਾ "
            "({limit}{unit}) ਤੋਂ ਬਾਹਰ ਜਾ ਸਕਦਾ ਹੈ (ਪੂਰਵ-ਅਨੁਮਾਨ {value}{unit})। ਇਹ ਇੱਕ ਅਨੁਮਾਨ ਹੈ, "
            "ਮਾਪ ਨਹੀਂ।"
        ),
        "no_cause": "ਕੋਈ ਸੰਭਾਵਿਤ ਕਾਰਨ ਪਛਾਣਿਆ ਨਹੀਂ ਜਾ ਸਕਿਆ।",
        "relative": "(ਸਾਪੇਖ)",
        "temperature": "ਤਾਪਮਾਨ",
        "note": "ਇਹ ਇੱਕੋ ਸੈਂਸਰ ਨੋਡ (ਪਾਇਲਟ) ਉੱਤੇ ਆਧਾਰਿਤ ਸਵੈਚਾਲਿਤ ਸਲਾਹ ਹੈ, ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਦਾ ਬਦਲ ਨਹੀਂ।",
        "footer": "ਤਾਜ਼ਾ ਮੁੱਲਾਂ ਲਈ /status ਭੇਜੋ, ਜਾਂ ਸਵਾਲ ਪੁੱਛਣ ਲਈ /ask।",
        "status_head": "{area}: {time} ਦਾ ਡੇਟਾ, ਇੱਕੋ ਸੈਂਸਰ ਨੋਡ",
        "wqi": "WQI {value} ({cls})। {note}",
        "wqi_none": "WQI: ਇਸ ਰੀਡਿੰਗ ਲਈ ਗਣਨਾ ਨਹੀਂ ਹੋ ਸਕਦੀ। {note}",
        "wqi_note": (
            "ਇਹ ਘੱਟ-ਮਾਪਦੰਡ ਵਾਲਾ WQI (ਸਿਰਫ਼ pH, TDS, ਗੰਧਲਾਪਨ) IS 10500 ਦੇ ਫ਼ੈਸਲੇ ਦੀ ਥਾਂ ਨਹੀਂ ਲੈਂਦਾ, "
            "ਜੋ ਪਹਿਲਾਂ ਦਿਖਾਇਆ ਗਿਆ ਹੈ।"
        ),
    },
}

_ROW_NAME = {"ph": "pH", "tds": "TDS", "turbidity": "turbidity"}  # keys of the display JSON
# Reading fields of F11 events -> the parameter names used for labels.
_FIELD = {"ph": "ph", "tds_ppm": "tds", "turb_rel": "turbidity", "temp_c": "temperature"}

# §7.3 cause categories (F12) and confidence words. Hindi and Punjabi: native-speaker reviewed
# (HT-23).
CAUSE_TEXT: dict[str, dict[str, str]] = {
    "hi": {
        SALT: "घुले हुए नमक का प्रवेश (खारा या औद्योगिक बहाव, भूजल का मिलना)",
        RUNOFF: "सतही बहाव या गाद",
        ACIDIC: "अम्लीय बहाव या जैविक सड़न",
        ALKALINE: "क्षारीय या डिटर्जेंट जैसा बहाव",
        THERMAL: "गर्म पानी का बहाव या सेंसर की जगह का असर",
        SENSOR_FAULT: "सेंसर की खराबी, प्रदूषण नहीं",
        DRIFT: "संभावित सेंसर ड्रिफ्ट (कैलिब्रेशन जाँचें)",
    },
    "pa": {
        SALT: "ਘੁਲੇ ਹੋਏ ਲੂਣ ਦਾ ਦਾਖ਼ਲਾ (ਖਾਰਾ ਜਾਂ ਉਦਯੋਗਿਕ ਵਹਾਅ, ਧਰਤੀ ਹੇਠਲੇ ਪਾਣੀ ਦਾ ਰਲਣਾ)",
        RUNOFF: "ਸਤਹੀ ਵਹਾਅ ਜਾਂ ਗਾਰ",
        ACIDIC: "ਤੇਜ਼ਾਬੀ ਵਹਾਅ ਜਾਂ ਜੈਵਿਕ ਸੜਨ",
        ALKALINE: "ਖਾਰੀ ਜਾਂ ਡਿਟਰਜੈਂਟ ਵਰਗਾ ਵਹਾਅ",
        THERMAL: "ਗਰਮ ਪਾਣੀ ਦਾ ਵਹਾਅ ਜਾਂ ਸੈਂਸਰ ਦੀ ਥਾਂ ਦਾ ਅਸਰ",
        SENSOR_FAULT: "ਸੈਂਸਰ ਦੀ ਖ਼ਰਾਬੀ, ਪ੍ਰਦੂਸ਼ਣ ਨਹੀਂ",
        DRIFT: "ਸੰਭਾਵਿਤ ਸੈਂਸਰ ਡ੍ਰਿਫ਼ਟ (ਕੈਲੀਬ੍ਰੇਸ਼ਨ ਜਾਂਚੋ)",
    },
}
CONFIDENCE_TEXT: dict[str, dict[str, str]] = {
    "hi": {"low": "कम", "low to medium": "कम से मध्यम", "medium": "मध्यम", "high": "अधिक"},
    "pa": {"low": "ਘੱਟ", "low to medium": "ਘੱਟ ਤੋਂ ਦਰਮਿਆਨਾ", "medium": "ਦਰਮਿਆਨਾ", "high": "ਜ਼ਿਆਦਾ"},
}
# WQI class names (§6.2). English stays as the engine writes it (S-36).
WQI_CLASS_TEXT: dict[str, dict[str, str]] = {
    "hi": {
        "Excellent": "उत्कृष्ट",
        "Good": "अच्छा",
        "Poor": "खराब",
        "Very poor": "बहुत खराब",
        "Unfit for drinking": "पीने योग्य नहीं",
    },
    "pa": {
        "Excellent": "ਸ਼ਾਨਦਾਰ",
        "Good": "ਚੰਗਾ",
        "Poor": "ਮਾੜਾ",
        "Very poor": "ਬਹੁਤ ਮਾੜਾ",
        "Unfit for drinking": "ਪੀਣ ਯੋਗ ਨਹੀਂ",
    },
}


def class_text(cls: str, lang: str) -> str:
    return WQI_CLASS_TEXT.get(lang, {}).get(cls, cls)


def _anomaly(d: AlertDecision, lang: str, explanation: str | None = None) -> str:
    m = MSG[lang]
    params = ", ".join(_label(_FIELD[f], lang) for f in d.detail.get("parameters", []))
    cause, confidence = d.detail.get("cause"), d.detail.get("confidence")
    if explanation:  # G3 (F18): the checked explanation names the same cause
        cause_sentence = explanation
    elif cause:
        cause_sentence = m["cause"].format(
            cause=CAUSE_TEXT.get(lang, {}).get(cause, cause.lower() if lang == "en" else cause),
            confidence=CONFIDENCE_TEXT.get(lang, {}).get(confidence, confidence),
        )
    else:
        cause_sentence = m["no_cause"]
    since = localize_dates(ist_text(d.detail["since_ts"]), lang) if "since_ts" in d.detail else "-"
    return m["anomaly"].format(params=params, since=since, cause_sentence=cause_sentence)


def _label(parameter: str, lang: str) -> str:
    if parameter == "temperature":
        return MSG[lang]["temperature"]
    return TEXT[lang]["labels"][parameter]


def _unit(row: dict[str, Any]) -> str:
    return f" {row['unit']}" if row["unit"] else ""


def readings_line(payload: dict[str, Any], lang: str) -> str:
    """pH, TDS, turbidity and temperature, rounded exactly as in the G1 display JSON."""
    rows = {r["parameter"]: r for r in payload["compliance"]}
    labels = TEXT[lang]["labels"]
    parts = []
    for key in ("ph", "tds"):
        row = rows[_ROW_NAME[key]]
        value = "–" if row["value"] is None else f"{row['value']}{_unit(row)}"
        parts.append(f"{labels[key]} {value}")
    turbidity = rows["turbidity"]
    if turbidity["value"] is not None:
        parts.append(f"{labels['turbidity']} {turbidity['value']} NTU")
    elif "turbidity_relative_percent" in payload:
        relative = payload["turbidity_relative_percent"]
        parts.append(f"{labels['turbidity']} {relative} % {MSG[lang]['relative']}")
    if payload["temperature_c"] is not None:
        parts.append(f"{payload['temperature_c']} °C")
    return " · ".join(parts)


def _what_happened(
    d: AlertDecision, payload: dict[str, Any], lang: str, explanation: str | None = None
) -> tuple[str, str]:
    """(title, sentence) for a resident-facing decision."""
    m, t = MSG[lang], TEXT[lang]
    if d.kind == "recovery":
        param = _label(d.parameter, lang)
        if "minutes" in d.detail:
            return m["title"]["recovery"], m["recovered"].format(
                param=param, minutes=d.detail["minutes"]
            )
        return m["title"]["recovery"], m["recovered_now"].format(param=param)
    if d.rule_id == "anomaly":
        return m["title"]["anomaly"], _anomaly(d, lang, explanation)
    if d.rule_id.startswith("forecast:"):  # F14 early alert (§7.4: WARNING only)
        row = {r["parameter"]: r for r in payload["compliance"]}[_ROW_NAME[d.parameter]]
        return m["title"]["forecast"], m["forecast"].format(
            param=_label(d.parameter, lang),
            limit=format_limit(row["acceptable_limit"], t),
            unit=_unit(row),
            hours=f"{d.detail.get('hours', '?'):g}",
            value=d.detail.get("value", "?"),
        )
    if d.rule_id.startswith("sensor_health:"):
        return m["title"]["health"], m["health"].format(
            sensor=_label(d.parameter, lang), percent=d.detail.get("percent", "?")
        )
    row = {r["parameter"]: r for r in payload["compliance"]}[_ROW_NAME[d.parameter]]
    common = dict(param=_label(d.parameter, lang), value=row["value"], unit=_unit(row))
    if d.severity == Severity.CRITICAL:
        permissible = row["permissible_limit"]
        limit = format_limit(
            permissible if isinstance(permissible, dict) else row["acceptable_limit"], t
        )
        if "corroborated_by" in d.detail:
            sentence = m["exceeded_corroborated"].format(
                limit=limit, other=_label(d.detail["corroborated_by"], lang), **common
            )
        else:
            sentence = m["exceeded_run"].format(
                limit=limit, n=d.detail.get("readings_in_a_row", 2), **common
            )
        return m["title"][Severity.CRITICAL], sentence
    return m["title"][Severity.WARNING], m["permissible"].format(
        acceptable=format_limit(row["acceptable_limit"], t),
        permissible=format_limit(row["permissible_limit"], t),
        minutes=d.detail.get("minutes", "?"),
        **common,
    )


def _maintenance(d: AlertDecision, result: StructuredResult, explanation: str | None = None) -> str:
    """Admin messages (§9.3 MAINTENANCE: admins only), in English."""
    if explanation:  # G3 (F18), e.g. for a drift event
        return f"{_maintenance(d, result)}\nWhat the data shows: {explanation}"
    when = ist_text(d.reading_ts or result.reading.ts)
    minutes = d.detail.get("minutes")
    for_how_long = f" for {minutes} minutes" if minutes is not None else ""
    return {
        "data_gap": (
            f"[MAINTENANCE] {d.device_id}: no data{for_how_long} (last reading {when}). Check the "
            "node's power and Wi-Fi, and that the ingestion worker is running."
        ),
        "not_assessable": (
            f"[MAINTENANCE] {d.device_id}: no parameter could be assessed{for_how_long} (latest "
            f"reading {when}). Check the probes, their connections and the power supply."
        ),
        "drift": (
            f"[MAINTENANCE] {d.device_id}: a slow, steady change in "
            f"{', '.join(d.detail.get('parameters', [])) or 'a sensor'} over several days, typical "
            f"of sensor drift. Check the calibration (latest reading {when})."
        ),
        "recovered:data_gap": f"[INFO] {d.device_id}: data is arriving again (latest {when}).",
        "recovered:not_assessable": (
            f"[INFO] {d.device_id}: readings can be assessed again (latest {when})."
        ),
    }.get(d.rule_id, f"[MAINTENANCE] {d.device_id}: {d.rule_id} (latest {when}).")


def compose_alert(
    decision: AlertDecision,
    result: StructuredResult,
    lang: str,
    area_name: str,
    explanation: str | None = None,
) -> str:
    """The §9.4 message for one decision, in one language. `explanation` is the checked G3 text
    (F18) for an anomaly or drift alert, in `lang`."""
    if decision.audience == Severity.MAINTENANCE:
        return _maintenance(decision, result, explanation)
    m, t = MSG[lang], TEXT[lang]
    payload = prompt_payload(result, area_name)
    title, sentence = _what_happened(decision, payload, lang, explanation)
    verdict = result.verdict
    when = ist_text(decision.reading_ts or result.reading.ts)
    return "\n".join(
        [
            f"[{alert_severity(decision.severity, lang)}] {title} - {m['area']}: {area_name}"
            f"   {localize_dates(when, lang)}",
            sentence,
            f"{m['status']}: {verdict_word(verdict, lang)} - {VERDICT_MEANING[lang][verdict]}",
            f"{m['readings']}: {readings_line(payload, lang)}",
            f"{m['what_to_do']}: {' '.join(t['advice'][verdict])}",
            m["note"],
            m["footer"],
        ]
    )


def status_text(result: StructuredResult, lang: str, area_name: str) -> str:
    """/status (§9.2): the verdict first, then readings, then the WQI with its note."""
    m = MSG[lang]
    payload = prompt_payload(result, area_name)
    wqi = payload["wqi"]
    if wqi.get("computable", True) and "value" in wqi:
        wqi_line = m["wqi"].format(
            value=wqi["value"], cls=class_text(wqi["class"], lang), note=m["wqi_note"]
        )
    else:
        wqi_line = m["wqi_none"].format(note=m["wqi_note"])
    verdict = result.verdict
    return "\n".join(
        [
            m["status_head"].format(
                area=area_name, time=localize_dates(ist_text(result.reading.ts), lang)
            ),
            f"IS 10500: {verdict_word(verdict, lang)} - {VERDICT_MEANING[lang][verdict]}",
            f"{m['readings']}: {readings_line(payload, lang)}",
            wqi_line,
            DISCLAIMER[lang],
        ]
    )
