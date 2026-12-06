"""G1: plain-language multilingual reports (F16, blueprint §8.2, §8.8).

    structured result -> display JSON -> LLM -> validator --pass--> report (+ disclaimer)
                                               |
                                             fail -> retry once with the errors appended
                                               |
                                             fail again, API error or no LLM -> fixed template

The verdict and every number come from the structured result; the LLM only words them, and the
validator rejects any answer that changes them. Every LLM call is written to llm_log.

Command line (one report per language; each LLM report costs one or two paid API calls):

    python -m backend.genai.g1_report --device jd-node-01 --lang all
    python -m backend.genai.g1_report --lang hi --template-only       # no API call
    python -m backend.genai.g1_report --db data/synthetic/demo.sqlite  # SYNTHETIC demo data
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from backend import store
from backend.genai.client import LLMClient, LLMConfig, LLMError, client_from_env, load_llm_config
from backend.genai.llm_log import log_llm_call
from backend.genai.prompts import (
    DISCLAIMER,
    LANGUAGES,
    G1Report,
    g1_system_prompt,
    g1_user_prompt,
    payload_json,
    prompt_payload,
)
from backend.genai.templates import TEXT, template_report
from backend.genai.validator import ReportFormatError, parse_report, validate
from backend.results import area_for_device, build_structured_result, load_areas
from backend.structured_result import StructuredResult

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class G1Outcome:
    report: G1Report
    language: str
    source: Literal["llm", "template"]
    attempts: int  # LLM calls made for this report (0, 1 or 2)
    model: str | None  # the model that wrote the report; None for the template
    errors: tuple[str, ...]  # problems met on the way (validator errors, API failure)


def with_disclaimer(report: G1Report, language: str) -> G1Report:
    """§8.8: every GenAI message carries the disclaimer; code adds it if the LLM left it out."""
    if DISCLAIMER[language] in report.limitations:
        return report
    return report.model_copy(update={"limitations": f"{report.limitations} {DISCLAIMER[language]}"})


def generate_g1_report(
    result: StructuredResult,
    language: str,
    *,
    client: LLMClient | None,
    conn: sqlite3.Connection,
    config: LLMConfig | None = None,
    area_name: str | None = None,
    now_ts: int | None = None,
) -> G1Outcome:
    """A validated plain-language report, from the LLM if possible, else the fixed template."""
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {sorted(LANGUAGES)}, not {language!r}")
    config = config or load_llm_config()
    payload = prompt_payload(result, area_name)
    source_json = payload_json(payload)
    template = template_report(result, payload, language)
    if client is None:
        return G1Outcome(template, language, "template", 0, None, ())

    task = f"G1:{language}"
    system = g1_system_prompt(language, config.g1.max_sentences)
    errors: list[str] = []
    last_problems: list[str] = []
    max_attempts = 1 + config.g1.retries_after_validation_failure
    for attempt in range(1, max_attempts + 1):
        user = g1_user_prompt(source_json, last_problems)
        ts = now_ts if now_ts is not None else int(time.time())
        try:
            answer = client.generate(system, user, json_mode=True)
        except LLMError as exc:
            # §8.8: the API failed or timed out -> fixed template (the library already retried).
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
            return G1Outcome(template, language, "template", attempt, None, tuple(errors))

        try:
            report = parse_report(answer.text)
            problems = validate(report, result, source_json, language)
        except ReportFormatError as exc:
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
            final = with_disclaimer(report, language)
            return G1Outcome(final, language, "llm", attempt, answer.model, tuple(errors))
        errors.extend(problems)
        last_problems = problems

    # §8.2: "retry once with the error appended, then fall back to the fixed template report".
    return G1Outcome(template, language, "template", max_attempts, None, tuple(errors))


def render_text(report: G1Report, language: str) -> str:
    """Plain text for Telegram, the console or a PDF paragraph: the verdict comes first."""
    lines = [report.headline, "", report.verdict_sentence, ""]
    lines += [f"• {point}" for point in report.key_points]
    lines += ["", TEXT[language]["advice_heading"]]
    lines += [f"• {step}" for step in report.advice]
    lines += ["", report.limitations]
    return "\n".join(lines)


def _status(outcome: G1Outcome, client: LLMClient | None) -> str:
    if outcome.source == "llm":
        return (
            f"[{outcome.language}] written by {outcome.model}, passed the validator "
            f"({outcome.attempts} call(s))"
        )
    if client is None:
        why = "no LLM used"
    elif any(e.startswith("LLM call failed") for e in outcome.errors):
        why = "the LLM call failed"
    else:
        why = "the LLM answer failed the validator twice"
    return f"[{outcome.language}] fixed template ({why})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print G1 plain-language reports (F16).")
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
    source = "synthetic" if "synthetic" in Path(db_path).parts else "real"  # project rules §8

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Hindi and Punjabi on a Windows console
    conn = store.connect(db_path)
    try:
        area = area_for_device(args.device, load_areas())
        result = build_structured_result(
            conn, args.device, source=source, area_id=area.area_id if area else "unassigned"
        )
        client = None if args.template_only else client_from_env()
        languages = list(LANGUAGES) if args.lang == "all" else [args.lang]
        if source == "synthetic":
            print("SYNTHETIC DEMO DATA (not a real measurement)\n")
        for language in languages:
            outcome = generate_g1_report(
                result, language, client=client, conn=conn, area_name=area.name if area else None
            )
            print(render_text(outcome.report, language))
            print(f"\n{_status(outcome, client)}\n" + "-" * 60)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
