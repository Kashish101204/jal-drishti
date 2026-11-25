"""Bot interface texts in English, Hindi and Punjabi (F10, blueprint §9.2).

Admin replies are English only (the project team). The Hindi and Punjabi wording was
native-speaker reviewed (HT-23, 2026-11-25).
"""

from __future__ import annotations

LANGUAGE_NAMES = {"en": "English", "hi": "हिन्दी", "pa": "ਪੰਜਾਬੀ"}

UI: dict[str, dict[str, str]] = {
    "en": {
        "welcome": (
            "Welcome to JAL-DRISHTI water-quality alerts. A sensor node measures the pH, TDS, "
            "turbidity and temperature of the water at the pilot location, and you get a message "
            "when it does not meet the IS 10500 limits. To subscribe we store only your Telegram "
            "chat ID, your area, your language and the time you agreed; /stop deletes it. Send "
            "/subscribe to start."
        ),
        "consent": (
            "Area: {area}. We will store your Telegram chat ID, this area, your language and the "
            "time you agree, only to send you water-quality alerts. You can delete it at any time "
            "with /stop. Do you agree?"
        ),
        "agree": "I agree",
        "subscribed": (
            "Subscribed to {area}. Choose which alerts you get with /severity; /status shows the "
            "latest values."
        ),
        "not_subscribed": "You are not subscribed. Send /subscribe first.",
        "stopped": (
            "Unsubscribed. Your stored record (chat ID, area, language, consent time) has been "
            "deleted."
        ),
        "language_set": "Language set to English.",
        "choose_severity": "Which alerts do you want?",
        "sev_CRITICAL": "CRITICAL only",
        "sev_WARNING": "WARNING and CRITICAL",
        "sev_INFO": "All, including the daily summary",
        "severity_set": "Saved: {label}.",
        "ask_usage": "Write your question after /ask, for example: /ask How is the water today?",
        "report_wait": "Please wait a few minutes before asking for another report.",
        "no_data": "No sensor data is available for this area yet.",
        "trend_caption": (
            "{area}: last 24 hours up to {time}, from a single sensor node. Red marks are readings "
            "the quality checks flagged; dashed lines are IS 10500 limits."
        ),
        "help": (
            "Commands:\n/subscribe - choose your area and language\n/status - latest verdict and "
            "readings\n/report - plain-language report\n/trend - chart of the last 24 hours\n"
            "/ask - ask a question about the water\n/language - change the language\n"
            "/severity - choose which alerts you get\n/stop - unsubscribe and delete your record\n"
            "/help - this list"
        ),
    },
    "hi": {
        "welcome": (
            "JAL-DRISHTI जल-गुणवत्ता अलर्ट में आपका स्वागत है। एक सेंसर नोड पायलट स्थान पर पानी का "
            "pH, TDS, गंदलापन और तापमान मापता है; जब पानी IS 10500 की सीमाओं को पूरा नहीं करता, तो "
            "आपको संदेश मिलता है। सदस्यता के लिए हम केवल आपकी Telegram चैट ID, क्षेत्र, भाषा और सहमति "
            "का समय रखते हैं; /stop से यह हट जाता है। शुरू करने के लिए /subscribe भेजें।"
        ),
        "consent": (
            "क्षेत्र: {area}। केवल जल-गुणवत्ता अलर्ट भेजने के लिए हम आपकी Telegram चैट ID, यह "
            "क्षेत्र, आपकी भाषा और सहमति का समय रखेंगे। आप कभी भी /stop से इसे हटा सकते हैं। क्या आप "
            "सहमत हैं?"
        ),
        "agree": "मैं सहमत हूँ",
        "subscribed": (
            "{area} के लिए सदस्यता हो गई। /severity से चुनें कि कौन-से अलर्ट मिलें; /status से " "ताज़ा मान देखें।"
        ),
        "not_subscribed": "आपकी सदस्यता नहीं है। पहले /subscribe भेजें।",
        "stopped": "सदस्यता समाप्त। आपका रिकॉर्ड (चैट ID, क्षेत्र, भाषा, सहमति का समय) हटा दिया गया है।",
        "language_set": "भाषा हिन्दी कर दी गई है।",
        "choose_severity": "आप कौन-से अलर्ट चाहते हैं?",
        "sev_CRITICAL": "केवल गंभीर अलर्ट",
        "sev_WARNING": "चेतावनी और गंभीर अलर्ट",
        "sev_INFO": "सभी, दैनिक सारांश सहित",
        "severity_set": "सहेजा गया: {label}।",
        "ask_usage": "अपना सवाल /ask के बाद लिखें, जैसे: /ask आज पानी कैसा है?",
        "report_wait": "अगली रिपोर्ट माँगने से पहले कृपया कुछ मिनट प्रतीक्षा करें।",
        "no_data": "इस क्षेत्र के लिए अभी कोई सेंसर डेटा उपलब्ध नहीं है।",
        "trend_caption": (
            "{area}: पिछले 24 घंटे, {time} तक। एक ही सेंसर नोड; लाल निशान वे रीडिंग हैं जिन्हें "
            "गुणवत्ता जाँच ने चिह्नित किया; डैश वाली रेखाएँ IS 10500 की सीमाएँ हैं।"
        ),
        "help": (
            "कमांड:\n/subscribe - अपना क्षेत्र और भाषा चुनें\n/status - ताज़ा निर्णय और रीडिंग\n"
            "/report - सरल भाषा में रिपोर्ट\n/trend - पिछले 24 घंटे का चार्ट\n"
            "/ask - पानी के बारे में सवाल पूछें\n/language - भाषा बदलें\n"
            "/severity - चुनें कि कौन-से अलर्ट मिलें\n/stop - सदस्यता समाप्त करें और रिकॉर्ड हटाएँ\n"
            "/help - यह सूची"
        ),
    },
    "pa": {
        "welcome": (
            "JAL-DRISHTI ਪਾਣੀ-ਗੁਣਵੱਤਾ ਅਲਰਟ ਵਿੱਚ ਤੁਹਾਡਾ ਸੁਆਗਤ ਹੈ। ਇੱਕ ਸੈਂਸਰ ਨੋਡ ਪਾਇਲਟ ਥਾਂ ਉੱਤੇ ਪਾਣੀ "
            "ਦਾ pH, TDS, ਗੰਧਲਾਪਨ ਅਤੇ ਤਾਪਮਾਨ ਮਾਪਦਾ ਹੈ; ਜਦੋਂ ਪਾਣੀ IS 10500 ਦੀਆਂ ਸੀਮਾਵਾਂ ਪੂਰੀਆਂ ਨਹੀਂ "
            "ਕਰਦਾ, ਤਾਂ ਤੁਹਾਨੂੰ ਸੁਨੇਹਾ ਮਿਲਦਾ ਹੈ। ਗਾਹਕੀ ਲਈ ਅਸੀਂ ਸਿਰਫ਼ ਤੁਹਾਡੀ Telegram ਚੈਟ ID, ਖੇਤਰ, "
            "ਭਾਸ਼ਾ ਅਤੇ ਸਹਿਮਤੀ ਦਾ ਸਮਾਂ ਰੱਖਦੇ ਹਾਂ; /stop ਨਾਲ ਇਹ ਮਿਟ ਜਾਂਦਾ ਹੈ। ਸ਼ੁਰੂ ਕਰਨ ਲਈ /subscribe "
            "ਭੇਜੋ।"
        ),
        "consent": (
            "ਖੇਤਰ: {area}। ਸਿਰਫ਼ ਪਾਣੀ-ਗੁਣਵੱਤਾ ਅਲਰਟ ਭੇਜਣ ਲਈ ਅਸੀਂ ਤੁਹਾਡੀ Telegram ਚੈਟ ID, ਇਹ ਖੇਤਰ, "
            "ਤੁਹਾਡੀ ਭਾਸ਼ਾ ਅਤੇ ਸਹਿਮਤੀ ਦਾ ਸਮਾਂ ਰੱਖਾਂਗੇ। ਤੁਸੀਂ ਕਦੇ ਵੀ /stop ਨਾਲ ਇਸਨੂੰ ਮਿਟਾ ਸਕਦੇ ਹੋ। "
            "ਕੀ ਤੁਸੀਂ ਸਹਿਮਤ ਹੋ?"
        ),
        "agree": "ਮੈਂ ਸਹਿਮਤ ਹਾਂ",
        "subscribed": (
            "{area} ਲਈ ਗਾਹਕੀ ਹੋ ਗਈ। /severity ਨਾਲ ਚੁਣੋ ਕਿ ਕਿਹੜੇ ਅਲਰਟ ਮਿਲਣ; /status ਨਾਲ ਤਾਜ਼ਾ ਮੁੱਲ " "ਵੇਖੋ।"
        ),
        "not_subscribed": "ਤੁਹਾਡੀ ਗਾਹਕੀ ਨਹੀਂ ਹੈ। ਪਹਿਲਾਂ /subscribe ਭੇਜੋ।",
        "stopped": ("ਗਾਹਕੀ ਖ਼ਤਮ। ਤੁਹਾਡਾ ਰਿਕਾਰਡ (ਚੈਟ ID, ਖੇਤਰ, ਭਾਸ਼ਾ, ਸਹਿਮਤੀ ਦਾ ਸਮਾਂ) ਮਿਟਾ ਦਿੱਤਾ ਗਿਆ ਹੈ।"),
        "language_set": "ਭਾਸ਼ਾ ਪੰਜਾਬੀ ਕਰ ਦਿੱਤੀ ਗਈ ਹੈ।",
        "choose_severity": "ਤੁਸੀਂ ਕਿਹੜੇ ਅਲਰਟ ਚਾਹੁੰਦੇ ਹੋ?",
        "sev_CRITICAL": "ਸਿਰਫ਼ ਗੰਭੀਰ ਅਲਰਟ",
        "sev_WARNING": "ਚੇਤਾਵਨੀ ਅਤੇ ਗੰਭੀਰ ਅਲਰਟ",
        "sev_INFO": "ਸਾਰੇ, ਰੋਜ਼ਾਨਾ ਸਾਰ ਸਮੇਤ",
        "severity_set": "ਸੰਭਾਲਿਆ ਗਿਆ: {label}।",
        "ask_usage": "ਆਪਣਾ ਸਵਾਲ /ask ਤੋਂ ਬਾਅਦ ਲਿਖੋ, ਜਿਵੇਂ: /ask ਅੱਜ ਪਾਣੀ ਕਿਹੋ ਜਿਹਾ ਹੈ?",
        "report_wait": "ਅਗਲੀ ਰਿਪੋਰਟ ਮੰਗਣ ਤੋਂ ਪਹਿਲਾਂ ਕਿਰਪਾ ਕਰਕੇ ਕੁਝ ਮਿੰਟ ਉਡੀਕ ਕਰੋ।",
        "no_data": "ਇਸ ਖੇਤਰ ਲਈ ਅਜੇ ਕੋਈ ਸੈਂਸਰ ਡੇਟਾ ਉਪਲਬਧ ਨਹੀਂ ਹੈ।",
        "trend_caption": (
            "{area}: ਪਿਛਲੇ 24 ਘੰਟੇ, {time} ਤੱਕ। ਇੱਕੋ ਸੈਂਸਰ ਨੋਡ; ਲਾਲ ਨਿਸ਼ਾਨ ਉਹ ਰੀਡਿੰਗਾਂ ਹਨ ਜਿਨ੍ਹਾਂ ਨੂੰ "
            "ਗੁਣਵੱਤਾ ਜਾਂਚ ਨੇ ਚਿੰਨ੍ਹਿਤ ਕੀਤਾ; ਡੈਸ਼ ਵਾਲੀਆਂ ਲਕੀਰਾਂ IS 10500 ਦੀਆਂ ਸੀਮਾਵਾਂ ਹਨ।"
        ),
        "help": (
            "ਕਮਾਂਡਾਂ:\n/subscribe - ਆਪਣਾ ਖੇਤਰ ਅਤੇ ਭਾਸ਼ਾ ਚੁਣੋ\n/status - ਤਾਜ਼ਾ ਫ਼ੈਸਲਾ ਅਤੇ ਰੀਡਿੰਗਾਂ\n"
            "/report - ਸੌਖੀ ਭਾਸ਼ਾ ਵਿੱਚ ਰਿਪੋਰਟ\n/trend - ਪਿਛਲੇ 24 ਘੰਟਿਆਂ ਦਾ ਚਾਰਟ\n"
            "/ask - ਪਾਣੀ ਬਾਰੇ ਸਵਾਲ ਪੁੱਛੋ\n/language - ਭਾਸ਼ਾ ਬਦਲੋ\n"
            "/severity - ਚੁਣੋ ਕਿ ਕਿਹੜੇ ਅਲਰਟ ਮਿਲਣ\n/stop - ਗਾਹਕੀ ਖ਼ਤਮ ਕਰੋ ਅਤੇ ਰਿਕਾਰਡ ਮਿਟਾਓ\n"
            "/help - ਇਹ ਸੂਚੀ"
        ),
    },
}

# Shown before the area and language are known (/subscribe), so in all three languages.
CHOOSE_AREA = "Choose your area / अपना क्षेत्र चुनें / ਆਪਣਾ ਖੇਤਰ ਚੁਣੋ"
CHOOSE_LANGUAGE = "Choose your language / अपनी भाषा चुनें / ਆਪਣੀ ਭਾਸ਼ਾ ਚੁਣੋ"
UNKNOWN_CHOICE = "That choice is not valid any more. Send /subscribe again."
NO_RECORD = "There is no stored record for this chat."

# Admin replies (English).
ADMIN_ONLY = "This command is only for the project team."
BROADCAST_USAGE = "Usage: /broadcast <message>"
BROADCAST_QUEUED = "Broadcast queued{mode}."
MUTE_USAGE = "Usage: /mute on | /mute off"
MUTE_ON = "Quiet mode ON: resident alerts are suppressed; admins still get them."
MUTE_OFF = "Quiet mode OFF: resident alerts are sent again."
