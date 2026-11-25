"""Fixed texts of the PDF reports in English, Hindi and Punjabi (F22, blueprint §10.2).

Only labels and fixed sentences are here; every number comes from the structured result. Hindi and
Punjabi were native-speaker reviewed (HT-23). Technical notes from the engine (QC flag names,
derived-value bases and limitations) are translated through backend/terms.py (S-41, D-144).
No digits appear in these texts except "IS 10500:2012" and the section numbers, so the test that
every number traces back to the structured result stays exact.
"""

from __future__ import annotations

import re

from backend.wqi.index import WQI_NOTE

_BLUEPRINT_REFERENCE = re.compile(r"\s*\(blueprint §[^)]*\)")


def public_text(text: str) -> str:
    """Engine text without the project's own section references: the code comments and viva notes
    keep those, a resident reading a report does not need them. The formula itself stays."""
    return _BLUEPRINT_REFERENCE.sub("", text)


TEXT: dict[str, dict] = {
    "en": {
        "title": {"daily": "Daily water-quality report", "weekly": "Weekly water-quality report"},
        "headings": (
            "1. Measured inputs",
            "2. Derived chemistry",
            "3. IS 10500 compliance and verdict",
            "4. Water Quality Index (reduced-parameter)",
            "5. Events and forecasts",
            "6. Requires laboratory testing or additional sensors",
            "7. Plain-language summary",
        ),
        "area": "Area",
        "device": "Sensor node",
        "period": "Period",
        "window": "{start} to {end}",
        "latest": "Latest reading",
        "generated": "Generated",
        "data": "Data",
        "data_real": "real measurements from a single sensor node",
        "data_synthetic": "SYNTHETIC demo data, not a real measurement",
        "banner": "SYNTHETIC DEMO DATA - not a real measurement",
        "inputs_intro": (
            "The latest reading and the range over the period. Turbidity is relative (%) unless "
            "it has been calibrated to NTU."
        ),
        "fields": {
            "ph": "pH",
            "tds_ppm": "TDS (mg/L)",
            "turb_rel": "Turbidity (relative %)",
            "turb_ntu_est": "Turbidity (estimated NTU)",
            "temp_c": "Temperature (°C)",
        },
        "cols_inputs": ("Parameter", "Latest", "Min", "Mean", "Max", "Readings"),
        "flags": "Quality flags on the latest reading: {flags}.",
        "no_flags": "No quality flags on the latest reading.",
        "derived_intro": (
            "Calculated from the measurements, not measured. Each value with its basis."
        ),
        "derived": {
            "ec_us_cm": "Electrical conductivity",
            "salinity_ppt": "Salinity (coarse)",
            "do_saturation_mg_l": "Dissolved oxygen at saturation (theoretical maximum)",
            "ph_temp_compensated": "pH, temperature-compensated",
        },
        "cols_derived": ("Quantity", "Value", "Basis", "Limitation"),
        "verdict": "IS 10500 verdict: {verdict} - {meaning}",
        "cols_compliance": ("Parameter", "Value", "Status", "Acceptable", "Permissible", "Note"),
        "no_relaxation": "no relaxation",
        "not_assessable": "cannot be assessed",
        "limits_version": "Limits: {version}.",
        "wqi": "WQI {value} ({cls}).",
        "wqi_avg": "Average over the last 24 h: {avg}.",
        "wqi_none": "WQI not computable for this reading: {reason}",
        "wqi_note": WQI_NOTE,
        "no_events": "No events detected in this period.",
        "cols_events": ("From", "To", "Type", "Parameters", "Likely cause", "Confidence"),
        "events_note": "Likely causes come from a fixed signature table and are never a "
        "certain diagnosis.",
        "forecasts": "Forecasts are not available (forecasting needs several weeks of logged "
        "data).",
        "forecast_line": "Forecast for {param} (model {version}): {items}.",
        "forecast_item": "in {h} h {value} (band {low} to {high})",
        "forecast_note": "Forecasts made {made} are model predictions, not measurements, and never "
        "change the IS 10500 verdict.",
        "lab_intro": "These IS 10500:2012 parameters are not measured by this sensor node and need "
        "laboratory testing (or additional sensors):",
        "summary_llm": (
            "Source: written by {model} from the numbers above, checked by the validator."
        ),
        "summary_template": "Source: fixed template ({why}).",
        "why_no_llm": "no AI text used",
        "why_failed": "the AI text was not used",
    },
    "hi": {
        "title": {"daily": "दैनिक जल-गुणवत्ता रिपोर्ट", "weekly": "साप्ताहिक जल-गुणवत्ता रिपोर्ट"},
        "headings": (
            "1. मापे गए मान",
            "2. गणना से प्राप्त रसायन मान",
            "3. IS 10500 अनुपालन और निर्णय",
            "4. जल गुणवत्ता सूचकांक (कम मापदंडों वाला)",
            "5. घटनाएँ और पूर्वानुमान",
            "6. प्रयोगशाला जाँच या अतिरिक्त सेंसर की ज़रूरत",
            "7. सरल भाषा में सारांश",
        ),
        "area": "क्षेत्र",
        "device": "सेंसर नोड",
        "period": "अवधि",
        "window": "{start} से {end}",
        "latest": "ताज़ा रीडिंग",
        "generated": "बनाई गई",
        "data": "डेटा",
        "data_real": "एक ही सेंसर नोड के वास्तविक माप",
        "data_synthetic": "सिंथेटिक डेमो डेटा, वास्तविक माप नहीं",
        "banner": "सिंथेटिक डेमो डेटा - वास्तविक माप नहीं",
        "inputs_intro": (
            "ताज़ा रीडिंग और अवधि में मानों की सीमा। जब तक NTU में कैलिब्रेशन न हो, गंदलापन " "सापेक्ष (%) है।"
        ),
        "fields": {
            "ph": "pH",
            "tds_ppm": "TDS (mg/L)",
            "turb_rel": "गंदलापन (सापेक्ष %)",
            "turb_ntu_est": "गंदलापन (अनुमानित NTU)",
            "temp_c": "तापमान (°C)",
        },
        "cols_inputs": ("मापदंड", "ताज़ा", "न्यूनतम", "औसत", "अधिकतम", "रीडिंग"),
        "flags": "ताज़ा रीडिंग पर गुणवत्ता संकेत: {flags}।",
        "no_flags": "ताज़ा रीडिंग पर कोई गुणवत्ता संकेत नहीं।",
        "derived_intro": (
            "ये मान मापे नहीं गए, बल्कि मापों के आधार पर गणना किए गए हैं; हर मान का आधार साथ दिया " "गया है।"
        ),
        "derived": {
            "ec_us_cm": "विद्युत चालकता",
            "salinity_ppt": "लवणता (मोटा अनुमान)",
            "do_saturation_mg_l": "संतृप्ति पर घुली ऑक्सीजन (सैद्धांतिक अधिकतम)",
            "ph_temp_compensated": "pH, तापमान-संशोधित",
        },
        "cols_derived": ("मापदंड", "मान", "आधार", "सीमा"),
        "verdict": "IS 10500 निर्णय: {verdict} - {meaning}",
        "cols_compliance": ("मापदंड", "मान", "स्थिति", "स्वीकार्य", "अनुमेय", "टिप्पणी"),
        "no_relaxation": "कोई छूट नहीं",
        "not_assessable": "आकलन नहीं हो सकता",
        "limits_version": "सीमाएँ: {version}।",
        "wqi": "WQI {value} ({cls})।",
        "wqi_avg": "पिछले 24 घंटे का औसत: {avg}।",
        "wqi_none": "इस रीडिंग के लिए WQI की गणना नहीं हो सकती: {reason}",
        "wqi_note": "यह कम-मापदंड वाला WQI (केवल pH, TDS, गंदलापन) IS 10500 के निर्णय की जगह "
        "नहीं लेता; निर्णय पहले दिखाया गया है।",
        "no_events": "इस अवधि में कोई घटना नहीं मिली।",
        "cols_events": ("से", "तक", "प्रकार", "मापदंड", "संभावित कारण", "भरोसा"),
        "events_note": "संभावित कारण एक निश्चित संकेत तालिका से हैं और कभी पक्का निदान नहीं होते।",
        "forecasts": "पूर्वानुमान उपलब्ध नहीं हैं (पूर्वानुमान के लिए कई हफ़्तों का डेटा चाहिए)।",
        "forecast_line": "{param} का पूर्वानुमान (मॉडल {version}): {items}।",
        "forecast_item": "{h} घंटे में {value} (दायरा {low} से {high})",
        "forecast_note": (
            "{made} को तैयार किए गए पूर्वानुमान मॉडल के अनुमान हैं, माप नहीं; ये IS 10500 के "
            "निर्णय को कभी नहीं बदलते।"
        ),
        "lab_intro": "IS 10500:2012 के ये मापदंड यह सेंसर नोड नहीं मापता; इनके लिए प्रयोगशाला "
        "जाँच (या अतिरिक्त सेंसर) ज़रूरी है:",
        "summary_llm": (
            "स्रोत: {model} द्वारा ऊपर दिए गए आँकड़ों के आधार पर लिखा गया और वैलिडेटर द्वारा जाँचा " "गया।"
        ),
        "summary_template": "स्रोत: निश्चित टेम्पलेट ({why})।",
        "why_no_llm": "AI पाठ का उपयोग नहीं हुआ",
        "why_failed": "AI पाठ का उपयोग नहीं किया गया",
    },
    "pa": {
        "title": {"daily": "ਰੋਜ਼ਾਨਾ ਪਾਣੀ-ਗੁਣਵੱਤਾ ਰਿਪੋਰਟ", "weekly": "ਹਫ਼ਤਾਵਾਰੀ ਪਾਣੀ-ਗੁਣਵੱਤਾ ਰਿਪੋਰਟ"},
        "headings": (
            "1. ਮਾਪੇ ਗਏ ਮੁੱਲ",
            "2. ਗਣਨਾ ਨਾਲ ਪ੍ਰਾਪਤ ਰਸਾਇਣਕ ਮੁੱਲ",
            "3. IS 10500 ਪਾਲਣਾ ਅਤੇ ਫ਼ੈਸਲਾ",
            "4. ਪਾਣੀ ਗੁਣਵੱਤਾ ਸੂਚਕਾਂਕ (ਘੱਟ ਮਾਪਦੰਡਾਂ ਵਾਲਾ)",
            "5. ਘਟਨਾਵਾਂ ਅਤੇ ਪੂਰਵ-ਅਨੁਮਾਨ",
            "6. ਪ੍ਰਯੋਗਸ਼ਾਲਾ ਜਾਂਚ ਜਾਂ ਵਾਧੂ ਸੈਂਸਰਾਂ ਦੀ ਲੋੜ",
            "7. ਸੌਖੀ ਭਾਸ਼ਾ ਵਿੱਚ ਸਾਰ",
        ),
        "area": "ਖੇਤਰ",
        "device": "ਸੈਂਸਰ ਨੋਡ",
        "period": "ਸਮਾਂ-ਅਵਧੀ",
        "window": "{start} ਤੋਂ {end}",
        "latest": "ਤਾਜ਼ਾ ਰੀਡਿੰਗ",
        "generated": "ਬਣਾਈ ਗਈ",
        "data": "ਡੇਟਾ",
        "data_real": "ਇੱਕੋ ਸੈਂਸਰ ਨੋਡ ਦੇ ਅਸਲ ਮਾਪ",
        "data_synthetic": "ਸਿੰਥੈਟਿਕ ਡੈਮੋ ਡੇਟਾ, ਅਸਲ ਮਾਪ ਨਹੀਂ",
        "banner": "ਸਿੰਥੈਟਿਕ ਡੈਮੋ ਡੇਟਾ - ਅਸਲ ਮਾਪ ਨਹੀਂ",
        "inputs_intro": (
            "ਤਾਜ਼ਾ ਰੀਡਿੰਗ ਅਤੇ ਸਮਾਂ-ਅਵਧੀ ਵਿੱਚ ਮੁੱਲਾਂ ਦੀ ਸੀਮਾ। ਜਦੋਂ ਤੱਕ NTU ਵਿੱਚ ਕੈਲੀਬ੍ਰੇਸ਼ਨ ਨਾ ਹੋਵੇ, "
            "ਗੰਧਲਾਪਨ ਸਾਪੇਖ (%) ਹੈ।"
        ),
        "fields": {
            "ph": "pH",
            "tds_ppm": "TDS (mg/L)",
            "turb_rel": "ਗੰਧਲਾਪਨ (ਸਾਪੇਖ %)",
            "turb_ntu_est": "ਗੰਧਲਾਪਨ (ਅੰਦਾਜ਼ਨ NTU)",
            "temp_c": "ਤਾਪਮਾਨ (°C)",
        },
        "cols_inputs": ("ਮਾਪਦੰਡ", "ਤਾਜ਼ਾ", "ਘੱਟੋ-ਘੱਟ", "ਔਸਤ", "ਵੱਧ ਤੋਂ ਵੱਧ", "ਰੀਡਿੰਗਾਂ"),
        "flags": "ਤਾਜ਼ਾ ਰੀਡਿੰਗ ਉੱਤੇ ਗੁਣਵੱਤਾ ਸੰਕੇਤ: {flags}।",
        "no_flags": "ਤਾਜ਼ਾ ਰੀਡਿੰਗ ਉੱਤੇ ਕੋਈ ਗੁਣਵੱਤਾ ਸੰਕੇਤ ਨਹੀਂ।",
        "derived_intro": (
            "ਇਹ ਮੁੱਲ ਮਾਪੇ ਨਹੀਂ ਗਏ, ਸਗੋਂ ਮਾਪਾਂ ਦੇ ਆਧਾਰ ਉੱਤੇ ਗਣਨਾ ਕੀਤੇ ਗਏ ਹਨ; ਹਰ ਮੁੱਲ ਦਾ ਆਧਾਰ ਨਾਲ " "ਦਿੱਤਾ ਗਿਆ ਹੈ।"
        ),
        "derived": {
            "ec_us_cm": "ਬਿਜਲਈ ਚਾਲਕਤਾ",
            "salinity_ppt": "ਖਾਰਾਪਣ (ਮੋਟਾ ਅੰਦਾਜ਼ਾ)",
            "do_saturation_mg_l": "ਸੰਤ੍ਰਿਪਤੀ ਉੱਤੇ ਘੁਲੀ ਆਕਸੀਜਨ (ਸਿਧਾਂਤਕ ਵੱਧ ਤੋਂ ਵੱਧ)",
            "ph_temp_compensated": "pH, ਤਾਪਮਾਨ-ਸੋਧਿਆ",
        },
        "cols_derived": ("ਮਾਪਦੰਡ", "ਮੁੱਲ", "ਆਧਾਰ", "ਸੀਮਾ"),
        "verdict": "IS 10500 ਫ਼ੈਸਲਾ: {verdict} - {meaning}",
        "cols_compliance": ("ਮਾਪਦੰਡ", "ਮੁੱਲ", "ਹਾਲਤ", "ਸਵੀਕਾਰਯੋਗ", "ਮਨਜ਼ੂਰਸ਼ੁਦਾ", "ਟਿੱਪਣੀ"),
        "no_relaxation": "ਕੋਈ ਛੋਟ ਨਹੀਂ",
        "not_assessable": "ਮੁਲਾਂਕਣ ਨਹੀਂ ਹੋ ਸਕਦਾ",
        "limits_version": "ਸੀਮਾਵਾਂ: {version}।",
        "wqi": "WQI {value} ({cls})।",
        "wqi_avg": "ਪਿਛਲੇ 24 ਘੰਟਿਆਂ ਦਾ ਔਸਤ: {avg}।",
        "wqi_none": "ਇਸ ਰੀਡਿੰਗ ਲਈ WQI ਦੀ ਗਣਨਾ ਨਹੀਂ ਹੋ ਸਕਦੀ: {reason}",
        "wqi_note": "ਇਹ ਘੱਟ-ਮਾਪਦੰਡ ਵਾਲਾ WQI (ਸਿਰਫ਼ pH, TDS, ਗੰਧਲਾਪਨ) IS 10500 ਦੇ ਫ਼ੈਸਲੇ ਦੀ ਥਾਂ ਨਹੀਂ "
        "ਲੈਂਦਾ; ਫ਼ੈਸਲਾ ਪਹਿਲਾਂ ਦਿਖਾਇਆ ਗਿਆ ਹੈ।",
        "no_events": "ਇਸ ਸਮਾਂ-ਅਵਧੀ ਵਿੱਚ ਕੋਈ ਘਟਨਾ ਨਹੀਂ ਮਿਲੀ।",
        "cols_events": ("ਤੋਂ", "ਤੱਕ", "ਕਿਸਮ", "ਮਾਪਦੰਡ", "ਸੰਭਾਵਿਤ ਕਾਰਨ", "ਭਰੋਸਾ"),
        "events_note": "ਸੰਭਾਵਿਤ ਕਾਰਨ ਇੱਕ ਨਿਸ਼ਚਿਤ ਸੰਕੇਤ ਸਾਰਣੀ ਤੋਂ ਹਨ ਅਤੇ ਕਦੇ ਵੀ ਪੱਕਾ ਨਿਦਾਨ ਨਹੀਂ ਹੁੰਦੇ।",
        "forecasts": "ਪੂਰਵ-ਅਨੁਮਾਨ ਉਪਲਬਧ ਨਹੀਂ ਹਨ (ਪੂਰਵ-ਅਨੁਮਾਨ ਲਈ ਕਈ ਹਫ਼ਤਿਆਂ ਦਾ ਡੇਟਾ ਚਾਹੀਦਾ ਹੈ)।",
        "forecast_line": "{param} ਦਾ ਪੂਰਵ-ਅਨੁਮਾਨ (ਮਾਡਲ {version}): {items}।",
        "forecast_item": "{h} ਘੰਟਿਆਂ ਵਿੱਚ {value} (ਦਾਇਰਾ {low} ਤੋਂ {high})",
        "forecast_note": (
            "{made} ਨੂੰ ਤਿਆਰ ਕੀਤੇ ਗਏ ਪੂਰਵ-ਅਨੁਮਾਨ ਮਾਡਲ ਦੇ ਅਨੁਮਾਨ ਹਨ, ਮਾਪ ਨਹੀਂ; ਇਹ IS 10500 ਦੇ "
            "ਫ਼ੈਸਲੇ ਨੂੰ ਕਦੇ ਨਹੀਂ ਬਦਲਦੇ।"
        ),
        "lab_intro": "IS 10500:2012 ਦੇ ਇਹ ਮਾਪਦੰਡ ਇਹ ਸੈਂਸਰ ਨੋਡ ਨਹੀਂ ਮਾਪਦਾ; ਇਹਨਾਂ ਲਈ ਪ੍ਰਯੋਗਸ਼ਾਲਾ "
        "ਜਾਂਚ (ਜਾਂ ਵਾਧੂ ਸੈਂਸਰ) ਜ਼ਰੂਰੀ ਹੈ:",
        "summary_llm": "ਸਰੋਤ: {model} ਵੱਲੋਂ ਉੱਪਰ ਦਿੱਤੇ ਅੰਕੜਿਆਂ ਦੇ ਆਧਾਰ ਉੱਤੇ ਲਿਖਿਆ ਗਿਆ ਅਤੇ ਵੈਲੀਡੇਟਰ ਵੱਲੋਂ ਜਾਂਚਿਆ ਗਿਆ।",
        "summary_template": "ਸਰੋਤ: ਨਿਸ਼ਚਿਤ ਟੈਂਪਲੇਟ ({why})।",
        "why_no_llm": "AI ਪਾਠ ਦੀ ਵਰਤੋਂ ਨਹੀਂ ਹੋਈ",
        "why_failed": "AI ਪਾਠ ਦੀ ਵਰਤੋਂ ਨਹੀਂ ਕੀਤੀ ਗਈ",
    },
}
