"""G3: anomaly explainer (F18, blueprint §8.4).

    event (F11) + nearby readings + QC flags + the rule-based cause (F12)
        -> display JSON in the resident's language -> LLM -> checks --pass--> 1-2 sentences
                                                              |
                                                            fail -> retry once with the problems
                                                              |
                                                            fail again, API error, no LLM, or no
                                                            likely cause -> fixed template

§8.4: "The rule table chooses the category; the model only words it and must mention
uncertainty. The same validator applies." So the checks are the G1 ones (numbers only from the
input, no "safe" claim, the requested language) plus: at most two sentences, the rule-chosen
category is named and no other, and the uncertainty is said.

Explanations are made where an event reaches a person (the anomaly and drift alerts, the
dashboard's Analytics page, this command line), not stored: detection re-runs every 15 minutes
and replaces the window's events (decisions.md D-111).

    python -m backend.genai.anomaly_explainer --device jd-node-01 --lang all --template-only
    python -m backend.genai.anomaly_explainer --db data/synthetic/demo.sqlite --template-only
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import statistics
import sys
import time
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend import store
from backend.alerts.messages import CAUSE_TEXT, CONFIDENCE_TEXT
from backend.genai.client import LLMClient, LLMConfig, LLMError, client_from_env, load_llm_config
from backend.genai.llm_log import log_llm_call
from backend.genai.prompts import LANGUAGES, READING_DP, SCRIPT_HINT, ist_text, shown
from backend.genai.validator import extract_numbers, language_problem, safe_claim_problem
from backend.ml.attribution.rules import (
    ACIDIC,
    ALKALINE,
    DRIFT,
    RUNOFF,
    SALT,
    SENSOR_FAULT,
    THERMAL,
    load_attribution_settings,
)
from backend.qc.flags import fault_flagged
from backend.qc.thresholds import Thresholds, load_thresholds
from backend.structured_result import Event
from backend.structured_result import QualityFlag as Q

REPO_ROOT = Path(__file__).resolve().parents[2]
SENSOR = {"ph": "ph", "tds_ppm": "tds", "turb_rel": "turbidity", "temp_c": "temperature"}
LABEL = {
    "en": {
        "ph": "pH",
        "tds": "TDS",
        "turbidity": "relative turbidity",
        "temperature": "temperature",
    },
    "hi": {"ph": "pH", "tds": "TDS", "turbidity": "सापेक्ष गंदलापन", "temperature": "तापमान"},
    "pa": {"ph": "pH", "tds": "TDS", "turbidity": "ਸਾਪੇਖ ਗੰਧਲਾਪਨ", "temperature": "ਤਾਪਮਾਨ"},
}
UNIT = {"ph": "", "tds": "mg/L", "turbidity": "%", "temperature": "°C"}

# Words that show each §7.3 category is named (and, for the others, that it is not). They follow
# the category texts used in alerts (CAUSE_TEXT); Hindi and Punjabi native-speaker reviewed (HT-23).
CAUSE_WORDS: dict[str, dict[str, tuple[str, ...]]] = {
    SALT: {"en": ("salt", "saline"), "hi": ("नमक", "लवण", "खारा"), "pa": ("ਲੂਣ", "ਨਮਕ", "ਖਾਰਾ")},
    RUNOFF: {"en": ("runoff", "run-off", "sediment"), "hi": ("सतही", "गाद"), "pa": ("ਸਤਹੀ", "ਗਾਰ")},
    ACIDIC: {"en": ("acid",), "hi": ("अम्ल",), "pa": ("ਤੇਜ਼ਾਬ", "ਤੇਜਾਬ")},
    ALKALINE: {
        "en": ("alkaline", "detergent"),
        "hi": ("क्षार", "डिटर्जेंट"),
        "pa": ("ਖਾਰੀ", "ਡਿਟਰਜੈਂਟ"),
    },
    THERMAL: {"en": ("thermal", "hot water", "heated water"), "hi": ("गर्म",), "pa": ("ਗਰਮ",)},
    SENSOR_FAULT: {
        "en": ("sensor fault", "faulty sensor", "sensor error"),
        "hi": ("खराबी", "ख़राबी"),
        "pa": ("ਖ਼ਰਾਬੀ", "ਖਰਾਬੀ"),
    },
    DRIFT: {"en": ("drift",), "hi": ("ड्रिफ्ट", "ड्रिफ़्ट"), "pa": ("ਡ੍ਰਿਫ਼ਟ", "ਡ੍ਰਿਫਟ", "ਡਰਿਫਟ")},
}
UNCERTAIN_WORDS: dict[str, tuple[str, ...]] = {
    "en": ("likely", "may", "might", "could", "possibl", "probabl", "uncertain", "not certain"),
    "hi": ("संभावित", "संभव", "शायद", "हो सकता", "निश्चित नहीं", "पक्का नहीं", "पक्का निदान नहीं"),
    "pa": ("ਸੰਭਾਵਿਤ", "ਸੰਭਵ", "ਸ਼ਾਇਦ", "ਹੋ ਸਕਦਾ", "ਪੱਕਾ ਨਹੀਂ", "ਪੱਕਾ ਨਿਦਾਨ ਨਹੀਂ", "ਯਕੀਨੀ ਨਹੀਂ"),
}

# The fixed template (fallback): what the readings did, then the rule's category with its
# uncertainty. Hindi and Punjabi native-speaker reviewed (HT-23).
TEMPLATE: dict[str, dict[str, str]] = {
    "en": {
        "compared": "Compared with the previous {hours} hours, {changes}.",
        "change": "the typical {label} level went from {before} to {during}{unit}",
        "no_change": "{label} could not be compared (no readings without a quality flag)",
        "join": " and ",
        "none_compared": (
            "The readings during this event could not be compared with the previous {hours} "
            "hours, because the quality checks flagged them."
        ),
        "cause": (
            "The likely cause is {cause}, with {confidence} confidence, but this is not a certain "
            "diagnosis."
        ),
        "no_cause": (
            "It matches no known pattern, so no likely cause can be named; this is not a certain "
            "diagnosis."
        ),
    },
    "hi": {
        "compared": "पिछले {hours} घंटों की तुलना में, {changes}।",
        "change": "{label} का सामान्य स्तर {before} से {during}{unit} हो गया",
        "no_change": "{label} की तुलना नहीं हो सकी (बिना गुणवत्ता संकेत वाली रीडिंग नहीं मिली)",
        "join": ", और ",
        "none_compared": (
            "इस घटना के दौरान की रीडिंग की तुलना पिछले {hours} घंटों से नहीं हो सकी, क्योंकि गुणवत्ता "
            "जाँच ने उन्हें चिह्नित किया।"
        ),
        "cause": "संभावित कारण: {cause}, {confidence} भरोसे के साथ; यह पक्का निदान नहीं है।",
        "no_cause": (
            "यह किसी ज्ञात पैटर्न से मेल नहीं खाता, इसलिए कोई संभावित कारण पहचाना नहीं जा सका; "
            "यह पक्का निदान नहीं है।"
        ),
    },
    "pa": {
        "compared": "ਪਿਛਲੇ {hours} ਘੰਟਿਆਂ ਦੇ ਮੁਕਾਬਲੇ, {changes}।",
        "change": "{label} ਦਾ ਆਮ ਪੱਧਰ {before} ਤੋਂ {during}{unit} ਹੋ ਗਿਆ",
        "no_change": "{label} ਦੀ ਤੁਲਨਾ ਨਹੀਂ ਹੋ ਸਕੀ (ਬਿਨਾਂ ਗੁਣਵੱਤਾ ਸੰਕੇਤ ਵਾਲੀ ਰੀਡਿੰਗ ਨਹੀਂ ਮਿਲੀ)",
        "join": ", ਅਤੇ ",
        "none_compared": (
            "ਇਸ ਘਟਨਾ ਦੌਰਾਨ ਦੀਆਂ ਰੀਡਿੰਗਾਂ ਦੀ ਤੁਲਨਾ ਪਿਛਲੇ {hours} ਘੰਟਿਆਂ ਨਾਲ ਨਹੀਂ ਹੋ ਸਕੀ, ਕਿਉਂਕਿ "
            "ਗੁਣਵੱਤਾ ਜਾਂਚ ਨੇ ਉਨ੍ਹਾਂ ਨੂੰ ਚਿੰਨ੍ਹਿਤ ਕੀਤਾ।"
        ),
        "cause": "ਸੰਭਾਵਿਤ ਕਾਰਨ: {cause}, {confidence} ਭਰੋਸੇ ਨਾਲ; ਇਹ ਪੱਕਾ ਨਿਦਾਨ ਨਹੀਂ ਹੈ।",
        "no_cause": (
            "ਇਹ ਕਿਸੇ ਜਾਣੇ-ਪਛਾਣੇ ਪੈਟਰਨ ਨਾਲ ਮੇਲ ਨਹੀਂ ਖਾਂਦਾ, ਇਸ ਲਈ ਕੋਈ ਸੰਭਾਵਿਤ ਕਾਰਨ ਪਛਾਣਿਆ ਨਹੀਂ "
            "ਜਾ ਸਕਿਆ; ਇਹ ਪੱਕਾ ਨਿਦਾਨ ਨਹੀਂ ਹੈ।"
        ),
    },
}


# ---------------------------------------------------------------------------
# The input: the event, nearby readings, QC flags, the rule's category (§8.4)
# ---------------------------------------------------------------------------


def cause_text(category: str | None, language: str) -> str | None:
    if category is None:
        return None
    if language == "en":
        return category[0].lower() + category[1:]
    return CAUSE_TEXT[language].get(category, category)


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def event_payload(
    conn: sqlite3.Connection,
    device_id: str,
    event: Event,
    language: str,
    thresholds: Thresholds,
) -> dict[str, Any]:
    """What the model sees: display-rounded, in the requested language (labels and cause)."""
    baseline_h = load_attribution_settings(thresholds).baseline_hours
    rows = conn.execute(
        "SELECT * FROM readings_clean WHERE device_id = ? AND ts >= ? AND ts <= ? ORDER BY ts",
        (device_id, event.ts_start - int(baseline_h * 3600), event.ts_end),
    ).fetchall()
    readings, flags = [], 0
    for r in rows:
        if r["ts"] >= event.ts_start:
            flags |= r["quality_flag"]
    for field in event.parameters:
        sensor = SENSOR[field]

        def clean(during: bool, field=field, sensor=sensor) -> list[float]:
            return [
                r[field]
                for r in rows
                if (r["ts"] >= event.ts_start) == during
                and r[field] is not None
                and not fault_flagged(r["quality_flag"], sensor)
            ]

        before, during = clean(False), clean(True)
        dp = READING_DP[field]
        readings.append(
            {
                "parameter": LABEL[language][sensor],
                "unit": UNIT[sensor],
                "before_median": shown(_median(before), dp),
                "during_median": shown(_median(during), dp),
                "during_min": shown(min(during), dp) if during else None,
                "during_max": shown(max(during), dp) if during else None,
            }
        )
    confidence = event.cause_confidence.value if event.cause_confidence else None
    return {
        "event_type": event.type.value,
        "start": ist_text(event.ts_start),
        "end": ist_text(event.ts_end),
        "duration_minutes": (event.ts_end - event.ts_start) // 60,
        "size_in_baseline_sd": event.magnitude,
        "severity": event.severity,
        "compared_with_previous_hours": shown(baseline_h, 0),
        "readings": readings,
        "quality_flags": [f.name for f in Q if flags & f],
        "likely_cause": cause_text(event.cause_category, language),
        "confidence": CONFIDENCE_TEXT.get(language, {}).get(confidence, confidence),
    }


def template_explanation(payload: dict[str, Any], language: str) -> str:
    """The fixed fallback in EN/HI/PA (two sentences; passes the same checks)."""
    t = TEMPLATE[language]
    changes = []
    for r in payload["readings"]:
        if r["before_median"] is None or r["during_median"] is None:
            changes.append(t["no_change"].format(label=r["parameter"]))
        else:
            unit = f" {r['unit']}" if r["unit"] else ""
            changes.append(
                t["change"].format(
                    label=r["parameter"],
                    before=r["before_median"],
                    during=r["during_median"],
                    unit=unit,
                )
            )
    hours = payload["compared_with_previous_hours"]
    if all(r["before_median"] is None or r["during_median"] is None for r in payload["readings"]):
        first = t["none_compared"].format(hours=hours)
    else:
        first = t["compared"].format(hours=hours, changes=t["join"].join(changes))
    if payload["likely_cause"] is None:
        return f"{first} {t['no_cause']}"
    cause = t["cause"].format(cause=payload["likely_cause"], confidence=payload["confidence"])
    return f"{first} {cause}"


# ---------------------------------------------------------------------------
# The checks ("the same validator applies", plus G3's own)
# ---------------------------------------------------------------------------


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def mentions(text: str, words: tuple[str, ...], language: str) -> bool:
    """English matches at a word start ("acid" in "acidic", not in "placid"); Indic as written."""
    text = _norm(text)
    if language == "en":
        return any(re.search(r"\b" + re.escape(_norm(w)), text) for w in words)
    return any(_norm(w) in text for w in words)


def sentence_count(text: str) -> int:
    """Sentences end with . ! ? or the danda; a decimal point (7.5) does not end one."""
    return len([s for s in re.split(r"(?<=[.!?।])\s+", text.strip()) if s])


def check_explanation(
    text: str,
    *,
    allowed: set[Decimal],
    category: str | None,
    language: str,
    max_sentences: int,
) -> list[str]:
    """Problems with one explanation (empty = accepted)."""
    problems = []
    invented = extract_numbers(text) - allowed
    if invented:
        listed = ", ".join(sorted(format(n.normalize(), "f") for n in invented))
        problems.append(f"These numbers are not in the input JSON: {listed}. Use only its numbers.")
    for problem in (safe_claim_problem(text, None), language_problem(text, language)):
        if problem:
            problems.append(problem)
    if sentence_count(text) > max_sentences:
        problems.append(f"Write at most {max_sentences} sentences.")
    if not mentions(text, UNCERTAIN_WORDS[language], language):
        problems.append("Say that this is a likely cause, not a certain diagnosis.")
    if category is not None:
        if not mentions(text, CAUSE_WORDS[category][language], language):
            problems.append('Name the cause given in "likely_cause", in its own words.')
        others = [c for c in CAUSE_WORDS if c != category]
        named = [c for c in others if mentions(text, CAUSE_WORDS[c][language], language)]
        if named:
            problems.append(
                'Do not name any cause other than "likely_cause" (found: '
                + "; ".join(n.lower() for n in named)
                + ")."
            )
    return problems


# ---------------------------------------------------------------------------
# The flow
# ---------------------------------------------------------------------------


SYSTEM_PROMPT = """You explain a change that a water-quality sensor node detected, for residents.
Rules:
1. Write one or two short sentences, natively in {language}, for a non-technical reader.{script}
2. Say what the readings did. Use only numbers from the JSON, copied exactly; you may leave
   numbers out.
3. The rule table has already chosen the likely cause ("likely_cause"). Name exactly that cause,
   in the words given. Never suggest, add or mention any other cause.
4. Say clearly that it is a likely cause, not a certain diagnosis.
5. Never say whether the water is safe or unsafe to drink (the IS 10500 verdict is given
   separately), and give no medical advice.
6. Answer with JSON only: {{"explanation": "..."}}"""


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanation: str = Field(min_length=1)


@dataclass(frozen=True)
class G3Outcome:
    text: str
    language: str
    source: Literal["llm", "template"]
    attempts: int  # LLM calls made (0, 1 or 2)
    model: str | None
    errors: tuple[str, ...]


def _parse(text: str) -> str:
    start, end = text.find("{"), text.rfind("}")
    try:
        return _Answer.model_validate(
            json.loads(text[start : end + 1] if start >= 0 else "")
        ).explanation
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError('The answer is not the JSON object {"explanation": "..."}.') from exc


def explain_event(
    conn: sqlite3.Connection,
    device_id: str,
    event: Event,
    language: str,
    *,
    client: LLMClient | None,
    thresholds: Thresholds | None = None,
    config: LLMConfig | None = None,
    now_ts: int | None = None,
) -> G3Outcome:
    """A checked one- or two-sentence explanation, from the LLM if possible, else the template."""
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {sorted(LANGUAGES)}, not {language!r}")
    payload = event_payload(conn, device_id, event, language, thresholds or load_thresholds())
    template = template_explanation(payload, language)
    if client is None or event.cause_category is None:  # nothing for the model to word
        return G3Outcome(template, language, "template", 0, None, ())

    s = (config or load_llm_config()).anomaly_explainer
    source_json = json.dumps(payload, ensure_ascii=False, indent=1)
    allowed = extract_numbers(source_json)
    system = SYSTEM_PROMPT.format(language=LANGUAGES[language], script=SCRIPT_HINT[language])
    task = f"G3:{language}"
    errors: list[str] = []
    problems: list[str] = []
    attempts = 1 + s.retries_after_validation_failure
    for attempt in range(1, attempts + 1):
        user = "Detected change (JSON):\n" + source_json
        if problems:
            listed = "\n".join(f"- {p}" for p in problems)
            user += f"\n\nYour previous answer was rejected:\n{listed}\nAnswer again, fixing these."
        ts = now_ts if now_ts is not None else int(time.time())
        try:
            answer = client.generate(system, user, json_mode=True)
        except LLMError as exc:
            log_llm_call(
                conn,
                ts=ts,
                task=task,
                system=system,
                user=user,
                output=None,
                validation_passed=None,
                latency_ms=exc.latency_ms,
                model=exc.model,
            )
            errors.append(f"LLM call failed ({exc})")
            return G3Outcome(template, language, "template", attempt, None, tuple(errors))
        try:
            text = _parse(answer.text).strip()
            problems = check_explanation(
                text,
                allowed=allowed,
                category=event.cause_category,
                language=language,
                max_sentences=s.max_sentences,
            )
        except ValueError as exc:
            problems = [str(exc)]
        log_llm_call(
            conn,
            ts=ts,
            task=task,
            system=system,
            user=user,
            output=answer.text,
            validation_passed=not problems,
            latency_ms=answer.latency_ms,
            model=answer.model,
        )
        if not problems:
            return G3Outcome(text, language, "llm", attempt, answer.model, tuple(errors))
        errors.extend(problems)
    return G3Outcome(template, language, "template", attempts, None, tuple(errors))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explain the last day's events (F18, G3).")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--lang", choices=[*LANGUAGES, "all"], default="en")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    parser.add_argument(
        "--template-only", action="store_true", help="do not call the LLM (no cost)"
    )
    args = parser.parse_args(argv)
    if args.db is None or not args.template_only:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")  # LLM_PROVIDER, the API key, DATABASE_URL
    db_path = Path(args.db) if args.db else store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "synthetic" in Path(db_path).parts:  # project rules §8
        print("SYNTHETIC DEMO DATA (not a real measurement)\n")
    conn = store.connect(db_path)
    try:
        latest = conn.execute(
            "SELECT MAX(ts) FROM readings_clean WHERE device_id = ?", (args.device,)
        ).fetchone()[0]
        events = store.events_between(conn, args.device, latest - 86_400, latest) if latest else []
        if not events:
            print(f"No events in the last 24 hours on {args.device}.")
        client = None if args.template_only else client_from_env()
        languages = list(LANGUAGES) if args.lang == "all" else [args.lang]
        for e in events:
            print(f"{ist_text(e.ts_start)}  {e.type.value}  {','.join(e.parameters)}")
            for language in languages:
                out = explain_event(conn, args.device, e, language, client=client)
                print(f"  [{language}, {out.source}] {out.text}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
