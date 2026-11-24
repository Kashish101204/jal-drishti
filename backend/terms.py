"""Display words in Hindi and Punjabi shared by every output: the dashboard, PDF reports, Telegram
alerts and the assistant (S-41). English is returned unchanged, so English outputs stay the same.

The engine writes its notes in English (they are part of the structured result). The translators
here only replace known sentences, keep every number, and leave an unknown sentence in English
rather than drop it. Units, acronyms and formula symbols (pH, TDS, NTU, mg/L, IS 10500) stay in
Latin letters. The G1 report keeps the English verdict keyword: the validator checks that exact word
(see decisions.md D-144). The Hindi and Punjabi wording awaits native-speaker review (HT-23).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from backend.structured_result import ParameterStatus, Verdict

VERDICT: dict[str, dict[Verdict, str]] = {
    "hi": {
        Verdict.ACCEPTABLE: "स्वीकार्य",
        Verdict.PERMISSIBLE_ONLY: "केवल अनुमेय",
        Verdict.EXCEEDED: "सीमा से अधिक",
        Verdict.NOT_ASSESSABLE: "आकलन नहीं हो सकता",
    },
    "pa": {
        Verdict.ACCEPTABLE: "ਸਵੀਕਾਰਯੋਗ",
        Verdict.PERMISSIBLE_ONLY: "ਸਿਰਫ਼ ਮਨਜ਼ੂਰਸ਼ੁਦਾ",
        Verdict.EXCEEDED: "ਸੀਮਾ ਤੋਂ ਵੱਧ",
        Verdict.NOT_ASSESSABLE: "ਮੁਲਾਂਕਣ ਨਹੀਂ ਹੋ ਸਕਦਾ",
    },
}
STATUS: dict[str, dict[ParameterStatus, str]] = {
    lang: {
        ParameterStatus.ACCEPTABLE: words[Verdict.ACCEPTABLE],
        ParameterStatus.PERMISSIBLE_ONLY: words[Verdict.PERMISSIBLE_ONLY],
        ParameterStatus.EXCEEDED: words[Verdict.EXCEEDED],
        ParameterStatus.CANNOT_ASSESS: words[Verdict.NOT_ASSESSABLE],
    }
    for lang, words in VERDICT.items()
}
ALERT_SEVERITY = {
    "hi": {"INFO": "सूचना", "WARNING": "चेतावनी", "CRITICAL": "गंभीर", "MAINTENANCE": "रखरखाव"},
    "pa": {"INFO": "ਸੂਚਨਾ", "WARNING": "ਚੇਤਾਵਨੀ", "CRITICAL": "ਗੰਭੀਰ", "MAINTENANCE": "ਰੱਖ-ਰਖਾਅ"},
}
EVENT_TYPE = {
    "hi": {
        "spike": "अचानक उछाल",
        "drift": "धीरे-धीरे खिसकाव",
        "change-point": "स्तर में बदलाव",
        "fault": "सेंसर खराबी",
    },
    "pa": {
        "spike": "ਅਚਾਨਕ ਉਛਾਲ",
        "drift": "ਹੌਲੀ-ਹੌਲੀ ਖਿਸਕਾਅ",
        "change-point": "ਪੱਧਰ ਵਿੱਚ ਬਦਲਾਅ",
        "fault": "ਸੈਂਸਰ ਖ਼ਰਾਬੀ",
    },
}
EVENT_SEVERITY = {
    "hi": {"low": "कम", "moderate": "मध्यम", "high": "अधिक"},
    "pa": {"low": "ਘੱਟ", "moderate": "ਦਰਮਿਆਨਾ", "high": "ਜ਼ਿਆਦਾ"},
}
CLASS = {
    "hi": {
        "Safe": "सुरक्षित",
        "Marginal": "सीमांत",
        "Polluted": "प्रदूषित",
        "Unsafe": "असुरक्षित",
        "not classified": "वर्गीकृत नहीं",
    },
    "pa": {
        "Safe": "ਸੁਰੱਖਿਅਤ",
        "Marginal": "ਹਾਸ਼ੀਏ ਉੱਤੇ",
        "Polluted": "ਪ੍ਰਦੂਸ਼ਿਤ",
        "Unsafe": "ਅਸੁਰੱਖਿਅਤ",
        "not classified": "ਵਰਗੀਕ੍ਰਿਤ ਨਹੀਂ",
    },
}
MONTHS = {
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्तूबर नवंबर दिसंबर".split(),
    "pa": "ਜਨਵਰੀ ਫ਼ਰਵਰੀ ਮਾਰਚ ਅਪ੍ਰੈਲ ਮਈ ਜੂਨ ਜੁਲਾਈ ਅਗਸਤ ਸਤੰਬਰ ਅਕਤੂਬਰ ਨਵੰਬਰ ਦਸੰਬਰ".split(),
}
_MONTH_ABBR = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_DATE = re.compile(r"\b(\d{1,2}) (" + "|".join(_MONTH_ABBR) + r") (\d{4})\b")

# Quality flags: the sensor, then what happened to it.
_SENSOR = {
    "hi": {"PH": "pH", "TDS": "TDS", "TURBIDITY": "गंदलापन", "TEMP": "तापमान"},
    "pa": {"PH": "pH", "TDS": "TDS", "TURBIDITY": "ਗੰਧਲਾਪਨ", "TEMP": "ਤਾਪਮਾਨ"},
}
_FLAG_KIND = {
    "hi": {
        "OUT_OF_RANGE": "भौतिक सीमा से बाहर",
        "SPIKE": "में अचानक उछाल",
        "FLATLINE": "एक ही मान पर अटका",
        "RATE": "में बहुत तेज़ बदलाव",
    },
    "pa": {
        "OUT_OF_RANGE": "ਭੌਤਿਕ ਸੀਮਾ ਤੋਂ ਬਾਹਰ",
        "SPIKE": "ਵਿੱਚ ਅਚਾਨਕ ਉਛਾਲ",
        "FLATLINE": "ਇੱਕੋ ਮੁੱਲ ਉੱਤੇ ਅਟਕਿਆ",
        "RATE": "ਵਿੱਚ ਬਹੁਤ ਤੇਜ਼ ਬਦਲਾਅ",
    },
}
_FLAG_SPECIAL = {
    "hi": {
        "TEMP_SENSOR_ERROR": "तापमान सेंसर में त्रुटि",
        "ADC_SATURATED": "ADC संतृप्त",
        "SD_ERROR_RECOVERED": "SD कार्ड त्रुटि (ठीक हुई)",
        "TDS_UNCORRECTED": "TDS अभी संशोधित नहीं",
        "TURBIDITY_NTU_EXTRAPOLATED": "NTU अनुमान कैलिब्रेशन सीमा से बाहर",
        "TEMP_IMPLAUSIBLE": "तापमान असंभव लगता है",
    },
    "pa": {
        "TEMP_SENSOR_ERROR": "ਤਾਪਮਾਨ ਸੈਂਸਰ ਵਿੱਚ ਗਲਤੀ",
        "ADC_SATURATED": "ADC ਸੰਤ੍ਰਿਪਤ",
        "SD_ERROR_RECOVERED": "SD ਕਾਰਡ ਗਲਤੀ (ਠੀਕ ਹੋਈ)",
        "TDS_UNCORRECTED": "TDS ਅਜੇ ਸੋਧਿਆ ਨਹੀਂ",
        "TURBIDITY_NTU_EXTRAPOLATED": "NTU ਅੰਦਾਜ਼ਾ ਕੈਲੀਬ੍ਰੇਸ਼ਨ ਸੀਮਾ ਤੋਂ ਬਾਹਰ",
        "TEMP_IMPLAUSIBLE": "ਤਾਪਮਾਨ ਅਸੰਭਵ ਲੱਗਦਾ ਹੈ",
    },
}

# The IS 10500 groups and parameters that need laboratory testing (config/limits_is10500.json).
LAB_GROUP = {
    "Table 1 - organoleptic and physical": (
        "तालिका 1 - इंद्रियग्राह्य और भौतिक",
        "ਸਾਰਣੀ 1 - ਇੰਦਰੀਆਂ ਨਾਲ ਪਛਾਣੇ ਜਾਣ ਵਾਲੇ ਅਤੇ ਭੌਤਿਕ",
    ),
    "Table 2 - general parameters": ("तालिका 2 - सामान्य मापदंड", "ਸਾਰਣੀ 2 - ਆਮ ਮਾਪਦੰਡ"),
    "Table 3 - toxic substances": ("तालिका 3 - विषैले पदार्थ", "ਸਾਰਣੀ 3 - ਜ਼ਹਿਰੀਲੇ ਪਦਾਰਥ"),
    "Table 4 - radioactive substances": (
        "तालिका 4 - रेडियोधर्मी पदार्थ",
        "ਸਾਰਣੀ 4 - ਰੇਡੀਓਐਕਟਿਵ ਪਦਾਰਥ",
    ),
    "Table 5 - pesticide residues": ("तालिका 5 - कीटनाशक अवशेष", "ਸਾਰਣੀ 5 - ਕੀਟਨਾਸ਼ਕ ਰਹਿੰਦ-ਖੂੰਹਦ"),
    "Microbiological requirements": ("सूक्ष्मजैविक आवश्यकताएँ", "ਸੂਖਮ ਜੀਵਾਂ ਸੰਬੰਧੀ ਲੋੜਾਂ"),
}
LAB_NAME = {
    "colour": ("रंग", "ਰੰਗ"),
    "odour": ("गंध", "ਗੰਧ"),
    "taste": ("स्वाद", "ਸੁਆਦ"),
    "aluminium": ("एल्युमिनियम", "ਐਲੂਮੀਨੀਅਮ"),
    "ammonia": ("अमोनिया", "ਅਮੋਨੀਆ"),
    "anionic detergents": ("ऋणायनी डिटर्जेंट", "ਐਨੀਓਨਿਕ ਡਿਟਰਜੈਂਟ"),
    "barium": ("बेरियम", "ਬੇਰੀਅਮ"),
    "boron": ("बोरॉन", "ਬੋਰੋਨ"),
    "calcium": ("कैल्शियम", "ਕੈਲਸ਼ੀਅਮ"),
    "chloramines": ("क्लोरामाइन", "ਕਲੋਰਾਮੀਨ"),
    "chloride": ("क्लोराइड", "ਕਲੋਰਾਈਡ"),
    "copper": ("तांबा", "ਤਾਂਬਾ"),
    "fluoride": ("फ्लोराइड", "ਫਲੋਰਾਈਡ"),
    "free residual chlorine": ("मुक्त अवशिष्ट क्लोरीन", "ਮੁਕਤ ਬਾਕੀ ਕਲੋਰੀਨ"),
    "iron": ("लोहा", "ਲੋਹਾ"),
    "magnesium": ("मैग्नीशियम", "ਮੈਗਨੀਸ਼ੀਅਮ"),
    "manganese": ("मैंगनीज़", "ਮੈਂਗਨੀਜ਼"),
    "mineral oil": ("खनिज तेल", "ਖਣਿਜ ਤੇਲ"),
    "nitrate": ("नाइट्रेट", "ਨਾਈਟ੍ਰੇਟ"),
    "phenolic compounds": ("फ़ीनॉलिक यौगिक", "ਫੀਨੋਲਿਕ ਯੋਗਿਕ"),
    "selenium": ("सेलेनियम", "ਸੇਲੇਨੀਅਮ"),
    "silver": ("चाँदी", "ਚਾਂਦੀ"),
    "sulphate": ("सल्फ़ेट", "ਸਲਫੇਟ"),
    "sulphide": ("सल्फ़ाइड", "ਸਲਫਾਈਡ"),
    "total alkalinity": ("कुल क्षारीयता", "ਕੁੱਲ ਖਾਰੀਪਣ"),
    "total hardness": ("कुल कठोरता", "ਕੁੱਲ ਕਠੋਰਤਾ"),
    "zinc": ("जस्ता", "ਜਿਸਤ"),
    "cadmium": ("कैडमियम", "ਕੈਡਮੀਅਮ"),
    "cyanide": ("साइनाइड", "ਸਾਇਨਾਈਡ"),
    "lead": ("सीसा", "ਸਿੱਕਾ"),
    "mercury": ("पारा", "ਪਾਰਾ"),
    "molybdenum": ("मोलिब्डेनम", "ਮੋਲਿਬਡੇਨਮ"),
    "nickel": ("निकल", "ਨਿੱਕਲ"),
    "polychlorinated biphenyls": ("पॉलीक्लोरीनेटेड बाइफिनाइल", "ਪੌਲੀਕਲੋਰੀਨੇਟਿਡ ਬਾਈਫਿਨਾਈਲ"),
    "polynuclear aromatic hydrocarbons": (
        "पॉलीन्यूक्लियर एरोमैटिक हाइड्रोकार्बन",
        "ਪੌਲੀਨਿਊਕਲੀਅਰ ਐਰੋਮੈਟਿਕ ਹਾਈਡ੍ਰੋਕਾਰਬਨ",
    ),
    "total arsenic": ("कुल आर्सेनिक", "ਕੁੱਲ ਆਰਸੈਨਿਕ"),
    "total chromium": ("कुल क्रोमियम", "ਕੁੱਲ ਕ੍ਰੋਮੀਅਮ"),
    "trihalomethanes": ("ट्राइहैलोमीथेन", "ਟ੍ਰਾਈਹੈਲੋਮੀਥੇਨ"),
    "alpha emitters": ("अल्फ़ा उत्सर्जक", "ਅਲਫ਼ਾ ਨਿਕਾਸਕ"),
    "beta emitters": ("बीटा उत्सर्जक", "ਬੀਟਾ ਨਿਕਾਸਕ"),
    "pesticide residues": ("कीटनाशक अवशेष", "ਕੀਟਨਾਸ਼ਕ ਰਹਿੰਦ-ਖੂੰਹਦ"),
    "E. coli": ("ई. कोलाई", "ਈ. ਕੋਲਾਈ"),
    "total coliform bacteria": ("कुल कोलीफ़ॉर्म जीवाणु", "ਕੁੱਲ ਕੋਲੀਫਾਰਮ ਜੀਵਾਣੂ"),
    "viruses and protozoa": ("विषाणु और प्रोटोज़ोआ", "ਵਾਇਰਸ ਅਤੇ ਪ੍ਰੋਟੋਜ਼ੋਆ"),
}
_PAIR = {"hi": 0, "pa": 1}
_NAME = {
    "hi": {"pH": "pH", "TDS": "TDS", "turbidity": "गंदलापन"},
    "pa": {"pH": "pH", "TDS": "TDS", "turbidity": "ਗੰਧਲਾਪਨ"},
}

# Engine sentences: (pattern, Hindi, Punjabi). Groups are numbers or flag lists.
_NOTES = [
    (
        r"No relaxation: outside (?P<a>[\d.]+)-(?P<b>[\d.]+) is exceeded\.",
        "कोई छूट नहीं: {a}-{b} से बाहर होने पर सीमा पार।",
        "ਕੋਈ ਛੋਟ ਨਹੀਂ: {a}-{b} ਤੋਂ ਬਾਹਰ ਹੋਣ ਉੱਤੇ ਸੀਮਾ ਪਾਰ।",
    ),
    (
        r"Applies only to turbidity calibrated to NTU\.",
        "केवल NTU में कैलिब्रेट किए गए गंदलेपन पर लागू।",
        "ਸਿਰਫ਼ NTU ਵਿੱਚ ਕੈਲੀਬ੍ਰੇਟ ਕੀਤੇ ਗੰਧਲੇਪਨ ਉੱਤੇ ਲਾਗੂ।",
    ),
    (
        r"Turbidity is on a relative scale \(not calibrated to NTU\)\.",
        "गंदलापन सापेक्ष पैमाने पर है (NTU में कैलिब्रेट नहीं)।",
        "ਗੰਧਲਾਪਨ ਸਾਪੇਖ ਪੈਮਾਨੇ ਉੱਤੇ ਹੈ (NTU ਵਿੱਚ ਕੈਲੀਬ੍ਰੇਟ ਨਹੀਂ)।",
    ),
    (r"No valid reading\.", "कोई वैध रीडिंग नहीं।", "ਕੋਈ ਸਹੀ ਰੀਡਿੰਗ ਨਹੀਂ।"),
    (
        r"Estimated NTU is outside the calibrated range\.",
        "अनुमानित NTU कैलिब्रेशन सीमा से बाहर है।",
        "ਅੰਦਾਜ਼ਨ NTU ਕੈਲੀਬ੍ਰੇਸ਼ਨ ਸੀਮਾ ਤੋਂ ਬਾਹਰ ਹੈ।",
    ),
    (
        r"Value not usable \((?P<flags>[A-Z_, ]+)\)\.",
        "मान उपयोग योग्य नहीं ({flags})।",
        "ਮੁੱਲ ਵਰਤੋਂ ਯੋਗ ਨਹੀਂ ({flags})।",
    ),
    (r"QC flags: (?P<flags>[A-Z_, ]+)\.", "गुणवत्ता संकेत: {flags}।", "ਗੁਣਵੱਤਾ ਸੰਕੇਤ: {flags}।"),
]
_BASES = [
    (
        r"EC = TDS / k with k = (?P<k>[\d.]+)",
        "EC = TDS / k, जहाँ k = {k}",
        "EC = TDS / k, ਜਿੱਥੇ k = {k}",
    ),
    (r"Salinity = TDS / 1000", "लवणता = TDS / 1000", "ਖਾਰਾਪਣ = TDS / 1000"),
    (
        r"Benson-Krause equation, freshwater, 1 atm, at the measured (?P<t>[\d.]+) C",
        "बेन्सन-क्राउज़ समीकरण, मीठा पानी, 1 atm, मापे गए {t} °C पर",
        "ਬੈਨਸਨ-ਕਰਾਊਜ਼ ਸਮੀਕਰਨ, ਮਿੱਠਾ ਪਾਣੀ, 1 atm, ਮਾਪੇ ਗਏ {t} °C ਉੱਤੇ",
    ),
]
_LIMITATIONS = [
    (
        r"Derived, not measured: k depends on the mix of dissolved ions \(natural waters are often "
        r"(?P<a>[\d.]+)-(?P<b>[\d.]+)\), and EC inherits every uncertainty of the TDS reading\.",
        "गणना से प्राप्त, मापा नहीं गया: k घुले आयनों के मिश्रण पर निर्भर है (प्राकृतिक जल में अक्सर "
        "{a}-{b}), और TDS रीडिंग की हर अनिश्चितता EC में भी आती है।",
        "ਗਣਨਾ ਨਾਲ ਪ੍ਰਾਪਤ, ਮਾਪਿਆ ਨਹੀਂ: k ਘੁਲੇ ਆਇਨਾਂ ਦੇ ਮਿਸ਼ਰਣ ਉੱਤੇ ਨਿਰਭਰ ਹੈ (ਕੁਦਰਤੀ ਪਾਣੀ ਵਿੱਚ ਅਕਸਰ "
        "{a}-{b}), ਅਤੇ TDS ਰੀਡਿੰਗ ਦੀ ਹਰ ਅਨਿਸ਼ਚਿਤਤਾ EC ਵਿੱਚ ਵੀ ਆਉਂਦੀ ਹੈ।",
    ),
    (
        r"Rough estimate only, not a practical-salinity-scale value\.",
        "केवल मोटा अनुमान, व्यावहारिक लवणता पैमाने का मान नहीं।",
        "ਸਿਰਫ਼ ਮੋਟਾ ਅੰਦਾਜ਼ਾ, ਵਿਹਾਰਕ ਖਾਰੇਪਣ ਪੈਮਾਨੇ ਦਾ ਮੁੱਲ ਨਹੀਂ।",
    ),
    (
        r"Theoretical maximum \(saturation\) dissolved oxygen at this temperature, NOT a "
        r"measurement of the oxygen in the water\. Altitude and dissolved salts lower it "
        r"slightly\.",
        "इस तापमान पर घुली ऑक्सीजन की सैद्धांतिक अधिकतम मात्रा (संतृप्ति), पानी में मौजूद ऑक्सीजन का "
        "माप नहीं। ऊँचाई और घुले लवण इसे थोड़ा कम करते हैं।",
        "ਇਸ ਤਾਪਮਾਨ ਉੱਤੇ ਘੁਲੀ ਆਕਸੀਜਨ ਦੀ ਸਿਧਾਂਤਕ ਵੱਧ ਤੋਂ ਵੱਧ ਮਾਤਰਾ (ਸੰਤ੍ਰਿਪਤੀ), ਪਾਣੀ ਵਿੱਚ ਮੌਜੂਦ "
        "ਆਕਸੀਜਨ ਦਾ ਮਾਪ ਨਹੀਂ। ਉਚਾਈ ਅਤੇ ਘੁਲੇ ਲੂਣ ਇਸਨੂੰ ਥੋੜ੍ਹਾ ਘਟਾਉਂਦੇ ਹਨ।",
    ),
    (
        r"TDS is not yet calibrated against reference solutions: indicative only\.",
        "TDS अभी मानक घोलों से कैलिब्रेट नहीं है: केवल संकेतात्मक।",
        "TDS ਅਜੇ ਮਿਆਰੀ ਘੋਲਾਂ ਨਾਲ ਕੈਲੀਬ੍ਰੇਟ ਨਹੀਂ ਹੈ: ਸਿਰਫ਼ ਸੰਕੇਤਕ।",
    ),
]
_WQI = [
    (
        r"fewer than (?P<a>\d+) usable parameters \((?P<b>\d+)\); excluded: ",
        "{a} से कम उपयोग योग्य मापदंड ({b}); छोड़े गए: ",
        "{a} ਤੋਂ ਘੱਟ ਵਰਤੋਂ ਯੋਗ ਮਾਪਦੰਡ ({b}); ਛੱਡੇ ਗਏ: ",
    ),
    (r"turbidity: no NTU calibration", "गंदलापन: NTU कैलिब्रेशन नहीं", "ਗੰਧਲਾਪਨ: NTU ਕੈਲੀਬ੍ਰੇਸ਼ਨ ਨਹੀਂ"),
    (
        r"(?P<name>pH|TDS|turbidity): no valid reading",
        "{name}: कोई वैध रीडिंग नहीं",
        "{name}: ਕੋਈ ਸਹੀ ਰੀਡਿੰਗ ਨਹੀਂ",
    ),
    (
        r"(?P<name>pH|TDS|turbidity): flagged \((?P<flags>[A-Z_, ]+)\)",
        "{name}: गुणवत्ता संकेत ({flags})",
        "{name}: ਗੁਣਵੱਤਾ ਸੰਕੇਤ ({flags})",
    ),
]


def _translated(text: str, lang: str, table: list[tuple[str, str, str]]) -> str:
    if lang not in _PAIR:
        return text

    def one(hindi: str, punjabi: str):
        def replace(m: re.Match) -> str:
            values = {
                k: (
                    flag_text(v, lang)
                    if k == "flags"
                    else _NAME[lang].get(v, v) if k == "name" else v
                )
                for k, v in m.groupdict().items()
            }
            return (hindi, punjabi)[_PAIR[lang]].format(**values)

        return replace

    for pattern, hindi, punjabi in table:
        text = re.sub(pattern, one(hindi, punjabi), text)
    return text


def verdict_word(verdict: Verdict, lang: str) -> str:
    return VERDICT.get(lang, {}).get(verdict, verdict.value)


def status_word(status: ParameterStatus, lang: str) -> str:
    return STATUS.get(lang, {}).get(status, status.value)


def alert_severity(severity: str, lang: str) -> str:
    return ALERT_SEVERITY.get(lang, {}).get(str(severity), str(severity))


def event_type(value: str, lang: str) -> str:
    return EVENT_TYPE.get(lang, {}).get(value, value)


def severity_text(value: str, lang: str) -> str:
    return EVENT_SEVERITY.get(lang, {}).get(value, value)


def class_name(value: str, lang: str) -> str:
    return CLASS.get(lang, {}).get(value, value)


def lab_group(name: str, lang: str) -> str:
    return LAB_GROUP[name][_PAIR[lang]] if lang in _PAIR and name in LAB_GROUP else name


def lab_name(name: str, lang: str) -> str:
    return LAB_NAME[name][_PAIR[lang]] if lang in _PAIR and name in LAB_NAME else name


def _one_flag(name: str, lang: str) -> str:
    if name in _FLAG_SPECIAL[lang]:
        return _FLAG_SPECIAL[lang][name]
    for sensor, word in _SENSOR[lang].items():
        if name.startswith(sensor + "_"):
            kind = name[len(sensor) + 1 :]
            if kind in _FLAG_KIND[lang]:
                return f"{word} {_FLAG_KIND[lang][kind]}"
    return name


def flag_text(names: str | Iterable[str], lang: str) -> str:
    """Quality-flag names ("PH_SPIKE, TDS_FLATLINE" or a list) in plain words."""
    if lang not in _PAIR:
        return names if isinstance(names, str) else ", ".join(names)
    parts = [n.strip() for n in names.split(",")] if isinstance(names, str) else list(names)
    return ", ".join(_one_flag(n, lang) for n in parts if n)


def localize_dates(text: str, lang: str) -> str:
    """ "02 Nov 2026" with the month name in the language; the digits stay as they are."""
    if lang not in MONTHS:
        return text
    return _DATE.sub(lambda m: f"{m[1]} {MONTHS[lang][_MONTH_ABBR.index(m[2])]} {m[3]}", text)


def translate_note(note: str, lang: str) -> str:
    return _translated(note, lang, _NOTES)


def translate_basis(text: str, lang: str) -> str:
    return _translated(text, lang, _BASES)


def translate_limitation(text: str, lang: str) -> str:
    return _translated(text, lang, _LIMITATIONS)


def translate_wqi_reason(reason: str, lang: str) -> str:
    return _translated(reason, lang, _WQI)
