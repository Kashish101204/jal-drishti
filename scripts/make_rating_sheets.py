"""Sheets for the two human evaluations of blueprint §8.9 (F23).

    python -m scripts.make_rating_sheets          # says what it would do; no API calls, no files
    python -m scripts.make_rating_sheets --yes    # makes the sheets (about 45 free LLM calls)

§8.9 "Translation quality: Native speaker rates 20 Hindi and 20 Punjabi outputs (1 to 5)."
  data/labelled/translation_ratings.csv: 20 readings (this node's real ones first, then SYNTHETIC
  demo readings covering every verdict), each with an AI-written G1 report in Hindi and in Punjabi
  and the English fixed report as the reference for the meaning. Only texts that passed the
  validator are put up for rating, because only those are ever shown. A row without an AI text is
  filled on the next run; a row that has one is never regenerated, so typed ratings are safe.

§8.9 "Readability: Short survey of 5 to 10 non-technical people vs a plain template."
  data/reports/readability_survey_<lang>_form<1|2>.pdf: one SYNTHETIC demo reading, its AI-written
  report and its fixed template report, shown as "Report A" and "Report B" without saying which
  is which. Form 1 shows the AI text as A, form 2 as B, so the order cannot decide the answer.
  data/labelled/readability_responses.csv: one row per participant (P1 to P10, no names).
  data/labelled/readability_survey_texts.csv: the texts on the forms and the key.

Scoring: python -m scripts.score_human_ratings --write
"""

from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from backend import store
from backend.genai.client import client_from_env
from backend.genai.g1_report import generate_g1_report, render_text
from backend.genai.prompts import prompt_payload
from backend.genai.templates import template_report
from backend.reports.pdf import ReportContent, Section, render_pdf
from backend.reports.texts import TEXT as REPORT_TEXT
from backend.results import area_for_device, build_structured_result, load_areas
from backend.structured_result import StructuredResult, Verdict
from scripts.evaluate_g1 import DEFAULT_GAP_S, Paced, choose_timestamps
from scripts.make_demo_data import DEMO_PATH

REPO_ROOT = Path(__file__).resolve().parents[1]
LABELLED_DIR = REPO_ROOT / "data" / "labelled"
REPORTS_DIR = REPO_ROOT / "data" / "reports"
N_READINGS = 20  # §8.9: "20 Hindi and 20 Punjabi outputs"
RATED_LANGUAGES = ("hi", "pa")
SURVEY_LANGUAGES = ("en", "hi", "pa")
N_PARTICIPANTS = 10  # §8.9: "5 to 10 non-technical people"
ATTEMPTS = 3  # tries for one AI text (a validator fallback or an API error counts as a try)
WAIT_S = 60  # pause between tries, for a free tier that is overloaded
REAL_MAX = 10

RATING_COLUMNS = (
    "ID",
    "Language",
    "Data",
    "Verdict",
    "English reference (fixed template)",
    "AI-written report",
    "Rating 1-5",
    "Meaning wrong? (yes/no)",
    "Comment",
    "Rater",
)
RESPONSE_COLUMNS = (
    "Participant",
    "Language (en/hi/pa)",
    "Form (1 or 2)",
    "Q1 easier (A/B/same)",
    "Q2 ease of A (1-5)",
    "Q3 ease of B (1-5)",
    "Q4 what would you do",
    "Q5 words not understood",
    "Notes",
)
TEXT_COLUMNS = ("Language", "Form 1: Report A", "Form 1: Report B", "AI-written", "Fixed template")

# The survey form. It never says which report is written by AI.
SURVEY: dict[str, dict] = {
    "en": {
        "title": "Water report survey",
        "meta": "Form {form} · Participant number: ______ (please do not write your name)",
        "intro": (
            "Below are two short reports about the same water reading. Please read both, then "
            "answer the questions. There are no wrong answers: we are testing the reports, not you."
        ),
        "a": "Report A",
        "b": "Report B",
        "questions": "Questions",
        "q": (
            "1. Which report is easier to understand?   ( ) A   ( ) B   ( ) Both the same",
            "2. How easy is Report A to understand?   1 (very hard)   2   3   4   5 (very easy)",
            "3. How easy is Report B to understand?   1 (very hard)   2   3   4   5 (very easy)",
            "4. After reading, what would you do with this water? "
            "________________________________",
            "5. Were there any words you did not understand? ________________________________",
        ),
    },
    "hi": {
        "title": "पानी की रिपोर्ट पर सर्वे",
        "meta": "फ़ॉर्म {form} · प्रतिभागी संख्या: ______ (कृपया अपना नाम न लिखें)",
        "intro": (
            "नीचे एक ही पानी की रीडिंग के बारे में दो छोटी रिपोर्ट हैं। कृपया दोनों पढ़ें, फिर सवालों के "
            "जवाब दें। कोई जवाब गलत नहीं है: हम रिपोर्ट को परख रहे हैं, आपको नहीं।"
        ),
        "a": "रिपोर्ट A",
        "b": "रिपोर्ट B",
        "questions": "सवाल",
        "q": (
            "1. कौन सी रिपोर्ट समझने में आसान है?   ( ) A   ( ) B   ( ) दोनों बराबर",
            "2. रिपोर्ट A समझना कितना आसान है?   1 (बहुत कठिन)   2   3   4   5 (बहुत आसान)",
            "3. रिपोर्ट B समझना कितना आसान है?   1 (बहुत कठिन)   2   3   4   5 (बहुत आसान)",
            "4. पढ़ने के बाद, आप इस पानी के साथ क्या करेंगे? ________________________________",
            "5. क्या कोई शब्द ऐसा था जो आपको समझ नहीं आया? ________________________________",
        ),
    },
    "pa": {
        "title": "ਪਾਣੀ ਦੀ ਰਿਪੋਰਟ ਬਾਰੇ ਸਰਵੇਖਣ",
        "meta": "ਫ਼ਾਰਮ {form} · ਭਾਗੀਦਾਰ ਨੰਬਰ: ______ (ਕਿਰਪਾ ਕਰਕੇ ਆਪਣਾ ਨਾਮ ਨਾ ਲਿਖੋ)",
        "intro": (
            "ਹੇਠਾਂ ਇੱਕੋ ਪਾਣੀ ਦੀ ਰੀਡਿੰਗ ਬਾਰੇ ਦੋ ਛੋਟੀਆਂ ਰਿਪੋਰਟਾਂ ਹਨ। ਕਿਰਪਾ ਕਰਕੇ ਦੋਵੇਂ ਪੜ੍ਹੋ, ਫਿਰ ਸਵਾਲਾਂ ਦੇ "
            "ਜਵਾਬ ਦਿਓ। ਕੋਈ ਜਵਾਬ ਗਲਤ ਨਹੀਂ ਹੈ: ਅਸੀਂ ਰਿਪੋਰਟਾਂ ਨੂੰ ਪਰਖ ਰਹੇ ਹਾਂ, ਤੁਹਾਨੂੰ ਨਹੀਂ।"
        ),
        "a": "ਰਿਪੋਰਟ A",
        "b": "ਰਿਪੋਰਟ B",
        "questions": "ਸਵਾਲ",
        "q": (
            "1. ਕਿਹੜੀ ਰਿਪੋਰਟ ਸਮਝਣ ਵਿੱਚ ਸੌਖੀ ਹੈ?   ( ) A   ( ) B   ( ) ਦੋਵੇਂ ਬਰਾਬਰ",
            "2. ਰਿਪੋਰਟ A ਸਮਝਣੀ ਕਿੰਨੀ ਸੌਖੀ ਹੈ?   1 (ਬਹੁਤ ਔਖੀ)   2   3   4   5 (ਬਹੁਤ ਸੌਖੀ)",
            "3. ਰਿਪੋਰਟ B ਸਮਝਣੀ ਕਿੰਨੀ ਸੌਖੀ ਹੈ?   1 (ਬਹੁਤ ਔਖੀ)   2   3   4   5 (ਬਹੁਤ ਸੌਖੀ)",
            "4. ਪੜ੍ਹਨ ਤੋਂ ਬਾਅਦ, ਤੁਸੀਂ ਇਸ ਪਾਣੀ ਨਾਲ ਕੀ ਕਰੋਗੇ? ________________________________",
            "5. ਕੀ ਕੋਈ ਸ਼ਬਦ ਸੀ ਜੋ ਤੁਹਾਨੂੰ ਸਮਝ ਨਹੀਂ ਆਇਆ? ________________________________",
        ),
    },
}

HOWTO = """JAL-DRISHTI - human evaluations of blueprint section 8.9 (HT-35 and HT-36)

TRANSLATION RATINGS: translation_ratings.csv (open in Excel). A native speaker of each language.
- Read the "AI-written report" of each row. The "English reference" says the same facts; use it to
  check the meaning, not the style.
- "Rating 1-5": 5 = natural and correct, as a native speaker would write it; 4 = correct, one or two
  small slips; 3 = understandable but awkward or unnatural; 2 = hard to understand or several wrong
  words; 1 = wrong meaning, or not really Hindi / Punjabi.
- "Meaning wrong?": yes if anything says something different from the English reference (a number,
  the verdict, the advice); otherwise no.
- "Comment": what is wrong (optional). "Rater": your initials.

READABILITY SURVEY: 5 to 10 non-technical people (family, neighbours, campus staff; not the team).
- Print readability_survey_<language>_form1.pdf and ..._form2.pdf from data/reports/.
- Give each person one form in the language they read best. Alternate form 1 and form 2: the
  response sheet lists P1 form 1, P2 form 2, and so on.
- Do not tell them which report is written by AI, and do not help with the answers.
  Key, for the team only: form 1 shows the AI-written report as A; form 2 shows it as B.
- Afterwards type each person's answers into readability_responses.csv (P1, P2, ...; no names).
- The reading on the form is SYNTHETIC demo data, labelled on the form; people judge the wording.

Then tell the coding assistant "ratings done" or "survey done". It runs:
    python -m scripts.score_human_ratings --write
"""


@dataclass(frozen=True)
class Item:
    n: int  # 1..20, the row number in the sheet
    result: StructuredResult
    data: str  # "real" or "synthetic"
    conn: sqlite3.Connection  # where the LLM calls are logged
    area_name: str


def ai_text(
    result: StructuredResult,
    language: str,
    client,
    conn: sqlite3.Connection,
    area_name: str,
    *,
    attempts: int = ATTEMPTS,
    wait_s: float = WAIT_S,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """An AI-written G1 report that passed the validator, or "" after `attempts` tries."""
    for attempt in range(attempts):
        if attempt:
            sleep(wait_s)
        out = generate_g1_report(result, language, client=client, conn=conn, area_name=area_name)
        if out.source == "llm":
            return render_text(out.report, language)
    return ""


def english_reference(result: StructuredResult, area_name: str) -> str:
    payload = prompt_payload(result, area_name)
    return render_text(template_report(result, payload, "en"), "en")


def make_ratings(
    items: Iterable[Item],
    languages: Iterable[str],
    client,
    *,
    existing: dict[str, dict],
    attempts: int = ATTEMPTS,
    wait_s: float = WAIT_S,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict]:
    rows = []
    languages = tuple(languages)
    for item in items:
        for lang in languages:
            row_id = f"{lang}-{item.n:02d}"
            kept = existing.get(row_id)
            if kept and kept.get("AI-written report", "").strip():
                rows.append(kept)  # never regenerated: a rating may already be typed in
                continue
            row = dict.fromkeys(RATING_COLUMNS, "")
            row.update(
                {
                    "ID": row_id,
                    "Language": lang,
                    "Data": item.data,
                    "Verdict": item.result.verdict.value,
                    "English reference (fixed template)": english_reference(
                        item.result, item.area_name
                    ),
                    "AI-written report": ai_text(
                        item.result,
                        lang,
                        client,
                        item.conn,
                        item.area_name,
                        attempts=attempts,
                        wait_s=wait_s,
                        sleep=sleep,
                    ),
                }
            )
            rows.append(row)
    return rows


def _lines(text: str) -> tuple[str, ...]:
    return tuple(line for line in text.splitlines() if line.strip())


def survey_forms(
    result: StructuredResult, data: str, ai: dict[str, str], plain: dict[str, str]
) -> list[tuple[str, ReportContent]]:
    """Two forms per language: form 1 shows the AI text as A, form 2 as B."""
    forms = []
    for lang in SURVEY_LANGUAGES:
        s = SURVEY[lang]
        for form, (first, second) in ((1, (ai, plain)), (2, (plain, ai))):
            content = ReportContent(
                language=lang,
                title=s["title"],
                meta=(s["meta"].format(form=form), s["intro"]),
                banner=REPORT_TEXT[lang]["banner"] if data == "synthetic" else None,
                sections=(
                    Section(s["a"], _lines(first[lang])),
                    Section(s["b"], _lines(second[lang])),
                    Section(s["questions"], s["q"]),
                ),
            )
            forms.append((f"readability_survey_{lang}_form{form}.pdf", content))
    return forms


def response_rows(n: int = N_PARTICIPANTS) -> list[dict]:
    rows = []
    for i in range(1, n + 1):
        row = dict.fromkeys(RESPONSE_COLUMNS, "")
        row.update({"Participant": f"P{i}", "Form (1 or 2)": "1" if i % 2 else "2"})
        rows.append(row)
    return rows


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path: Path, columns: tuple[str, ...], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:  # utf-8-sig: Excel reads Hindi
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)


def survey_reading(conn: sqlite3.Connection, device_id: str) -> int:
    """The newest demo reading that is PERMISSIBLE_ONLY (advice matters there), else the newest."""
    row = conn.execute(
        "SELECT MAX(ts) FROM compliance WHERE device_id = ? AND overall_verdict = ?",
        (device_id, Verdict.PERMISSIBLE_ONLY.value),
    ).fetchone()
    if row[0] is None:
        row = conn.execute(
            "SELECT MAX(ts) FROM compliance WHERE device_id = ?", (device_id,)
        ).fetchone()
    return row[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sheets for the §8.9 ratings and survey.")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--demo-db", default=str(DEMO_PATH), help="the SYNTHETIC demo database")
    parser.add_argument("--real-db", help="the real store (default: DATABASE_URL from .env)")
    parser.add_argument("--gap-s", type=float, default=DEFAULT_GAP_S)
    parser.add_argument("--labelled-dir", default=str(LABELLED_DIR))
    parser.add_argument("--reports-dir", default=str(REPORTS_DIR))
    parser.add_argument("--yes", action="store_true", help="make the API calls and the files")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    calls = N_READINGS * len(RATED_LANGUAGES) + len(SURVEY_LANGUAGES)
    print(
        f"This makes {N_READINGS * len(RATED_LANGUAGES)} AI-written reports for the ratings sheet "
        f"({N_READINGS} readings in Hindi and Punjabi) and {len(SURVEY_LANGUAGES)} for the survey: "
        f"about {calls} API calls, more only when an answer fails the validator or the API fails."
    )
    if not args.yes:
        print("Nothing was sent or written. Add --yes to make the sheets.")
        return 2

    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    client = client_from_env()
    if client is None:
        print("LLM_PROVIDER is not set in .env; cannot run.")
        return 1
    paced = Paced(client, args.gap_s)
    labelled, reports = Path(args.labelled_dir), Path(args.reports_dir)
    area = area_for_device(args.device, load_areas())
    real_path = args.real_db or store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    real_conn, demo_conn = store.connect(real_path), store.connect(args.demo_db)
    try:
        items: list[Item] = []
        for conn, data, wanted in ((real_conn, "real", REAL_MAX), (demo_conn, "synthetic", None)):
            n = wanted if wanted is not None else N_READINGS - len(items)
            for ts in choose_timestamps(conn, args.device, min(n, N_READINGS - len(items))):
                result = build_structured_result(
                    conn, args.device, source=data, area_id=area.area_id, at_ts=ts
                )
                items.append(Item(len(items) + 1, result, data, conn, area.name))

        ratings_path = labelled / "translation_ratings.csv"
        existing = {row["ID"]: row for row in read_rows(ratings_path)}
        rows = make_ratings(items, RATED_LANGUAGES, paced, existing=existing)
        write_rows(ratings_path, RATING_COLUMNS, rows)
        for lang in RATED_LANGUAGES:
            done = sum(1 for r in rows if r["Language"] == lang and r["AI-written report"])
            print(f"ratings sheet, {lang}: {done}/{N_READINGS} AI-written reports")

        ts = survey_reading(demo_conn, args.device)
        result = build_structured_result(
            demo_conn, args.device, source="synthetic", area_id=area.area_id, at_ts=ts
        )
        ai = {lang: ai_text(result, lang, paced, demo_conn, area.name) for lang in SURVEY_LANGUAGES}
        payload = prompt_payload(result, area.name)
        plain = {
            lang: render_text(template_report(result, payload, lang), lang)
            for lang in SURVEY_LANGUAGES
        }
        missing = [lang for lang, text in ai.items() if not text]
        if missing:
            print(f"survey not written: no AI-written report for {missing}; run again later.")
        else:
            reports.mkdir(parents=True, exist_ok=True)
            for name, content in survey_forms(result, "synthetic", ai, plain):
                (reports / name).write_bytes(render_pdf(content))
            write_rows(
                labelled / "readability_survey_texts.csv",
                TEXT_COLUMNS,
                [
                    {
                        "Language": lang,
                        "Form 1: Report A": "AI-written",
                        "Form 1: Report B": "fixed template",
                        "AI-written": ai[lang],
                        "Fixed template": plain[lang],
                    }
                    for lang in SURVEY_LANGUAGES
                ],
            )
            print(f"survey forms written to {reports} (6 PDFs)")
        responses = labelled / "readability_responses.csv"
        if not responses.exists():  # never overwrite answers already typed in
            write_rows(responses, RESPONSE_COLUMNS, response_rows())
        (labelled / "ratings_and_survey_HOWTO.txt").write_text(HOWTO, encoding="utf-8")
        print(f"sheets in {labelled}")
    finally:
        real_conn.close()
        demo_conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
