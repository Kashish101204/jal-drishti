"""G1 report evaluation (F23; blueprint §8.9): number-consistency pass rate and verdict fidelity.

    python -m scripts.evaluate_g1                    # shows how many calls the run makes, stops
    python -m scripts.evaluate_g1 --yes              # runs it (API calls: team approval first)
    python -m scripts.evaluate_g1 --yes --write      # and adds it to docs/evaluation.md

§8.9: "Run G1 on 100+ synthetic and real results; validator pass on first try. Report the rate;
aim above 95 %." and "Verdict fidelity: automatic check that the verdict keyword matches; 100 %
(enforced by fallback)".
The cases are this node's real readings and SYNTHETIC demo readings chosen to cover
every verdict, each in English, Hindi and Punjabi. A report counts once per language.

API failures are listed apart: a rate limit is not the model writing a wrong number. --gap-s spaces
the calls for a free tier's per-minute limit.
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from backend import store
from backend.genai.client import client_from_env
from backend.genai.g1_report import generate_g1_report
from backend.genai.prompts import IST, LANGUAGES
from backend.results import area_for_device, build_structured_result, load_areas
from backend.structured_result import StructuredResult, Verdict
from scripts.make_demo_data import DEMO_PATH

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALUATION_PATH = REPO_ROOT / "docs" / "evaluation.md"
DEFAULT_SYNTHETIC = 31  # 31 demo + this node's 3 real readings = 34 results, 102 reports
DEFAULT_REAL_MAX = 10
DEFAULT_GAP_S = 4.5  # about 13 calls a minute, under a free tier's per-minute limit
PROBLEM_CHARS = 90  # validator messages are grouped by their start
DEFAULT_API_RETRIES = 1  # a report that got no answer (e.g. 503 overloaded) is asked once more
API_RETRY_WAIT_S = 60  # ... after this pause, once the first pass is over
_VERDICT_WORD = {v: re.compile(rf"(?<![A-Za-z_]){v.value}(?![A-Za-z_])") for v in Verdict}


@dataclass(frozen=True)
class Case:
    label: str
    result: StructuredResult
    language: str
    conn: sqlite3.Connection  # where the LLM calls are logged
    area_name: str
    data: str  # "real" or "synthetic"


@dataclass(frozen=True)
class Row:
    label: str
    language: str
    data: str
    verdict: str
    outcome: str  # first_try | retry | fallback | api_error
    verdict_ok: bool
    problems: tuple[str, ...]
    reasked: bool = False  # asked again after an API error


class Paced:
    """Spaces the calls of a client at least `gap_s` apart."""

    def __init__(self, inner, gap_s: float):
        self.inner, self.gap_s = inner, gap_s
        self.settings = getattr(inner, "settings", None)
        self._last: float | None = None

    def generate(self, *args, **kwargs):
        now = time.monotonic()
        if self._last is not None and now - self._last < self.gap_s:
            time.sleep(self.gap_s - (now - self._last))
        try:
            return self.inner.generate(*args, **kwargs)
        finally:
            self._last = time.monotonic()


def verdict_matches(text: str, verdict: Verdict) -> bool:
    """True when the text names this verdict and no other ("UNACCEPTABLE" is not "ACCEPTABLE")."""
    named = {v for v, pattern in _VERDICT_WORD.items() if pattern.search(text)}
    return named == {verdict}


def _evaluate_one(case: Case, client) -> Row:
    out = generate_g1_report(
        case.result, case.language, client=client, conn=case.conn, area_name=case.area_name
    )
    if out.source == "llm":
        outcome = "first_try" if out.attempts == 1 else "retry"
    elif any(e.startswith("LLM call failed") for e in out.errors):
        outcome = "api_error"
    else:
        outcome = "fallback"
    # The verdict statement only: the body rightly names each parameter's own status.
    statement = f"{out.report.headline} {out.report.verdict_sentence}"
    return Row(
        case.label,
        case.language,
        case.data,
        case.result.verdict.value,
        outcome,
        verdict_matches(statement, case.result.verdict),
        tuple(out.errors),
    )


def evaluate(
    cases: list[Case],
    client,
    *,
    api_retries: int = 0,
    wait_s: float = API_RETRY_WAIT_S,
    sleep=time.sleep,
) -> list[Row]:
    """One report per case. A report that got no answer from the API (not a validator failure) is
    asked again up to `api_retries` times, after a pause, so an overloaded API does not shrink the
    sample. The validator is never relaxed: only "no answer" is re-asked."""
    rows = [_evaluate_one(case, client) for case in cases]
    for _ in range(api_retries):
        failed = [i for i, row in enumerate(rows) if row.outcome == "api_error"]
        if not failed:
            break
        sleep(wait_s)
        for i in failed:
            rows[i] = replace(_evaluate_one(cases[i], client), reasked=True)
    return rows


def summarize(rows: list[Row]) -> dict[str, Any]:
    counts = Counter(r.outcome for r in rows)
    answered = len(rows) - counts["api_error"]
    per_language = {}
    for lang in LANGUAGES:
        mine = [r for r in rows if r.language == lang]
        if mine:
            done = sum(r.outcome == "first_try" for r in mine)
            per_language[lang] = f"{done}/{sum(r.outcome != 'api_error' for r in mine)}"
    problems = Counter(
        p[:PROBLEM_CHARS] for r in rows if r.outcome in ("retry", "fallback") for p in r.problems
    )
    return {
        "runs": len(rows),
        "first_try": counts["first_try"],
        "retry": counts["retry"],
        "fallback": counts["fallback"],
        "api_error": counts["api_error"],
        "first_try_rate": counts["first_try"] / answered if answered else 0.0,
        "verdict_fidelity": sum(r.verdict_ok for r in rows) / len(rows) if rows else 0.0,
        "per_language": per_language,
        "verdicts": dict(Counter(r.verdict for r in rows)),
        "top_problems": problems.most_common(3),
        "reasked": sum(r.reasked for r in rows),
    }


def _spread(items: list[int], m: int) -> list[int]:
    if m <= 0:
        return []
    if m >= len(items):
        return list(items)
    step = len(items) / m
    return [items[int(i * step + step / 2)] for i in range(m)]


def choose_timestamps(conn: sqlite3.Connection, device_id: str, n: int) -> list[int]:
    """`n` reading times spread over the log, an equal share from each verdict first."""
    rows = conn.execute(
        "SELECT ts, overall_verdict FROM compliance WHERE device_id = ? GROUP BY ts ORDER BY ts",
        (device_id,),
    ).fetchall()
    every = [r[0] for r in rows]
    if n >= len(every):
        return every
    groups: dict[str, list[int]] = {}
    for ts, verdict in rows:
        groups.setdefault(verdict, []).append(ts)
    chosen = set()
    for members in groups.values():
        chosen.update(_spread(members, n // len(groups)))
    rest = [ts for ts in every if ts not in chosen]
    chosen.update(_spread(rest, n - len(chosen)))
    return sorted(chosen)


def build_cases(conn, device_id, timestamps, data: str, area) -> list[Case]:
    cases = []
    for ts in timestamps:
        result = build_structured_result(
            conn, device_id, source=data, area_id=area.area_id, at_ts=ts
        )
        for lang in LANGUAGES:
            cases.append(Case(f"{data}-{ts}-{lang}", result, lang, conn, area.name, data))
    return cases


def write_results(
    path: Path, summary: dict[str, Any], model: str, n_real: int, n_synthetic: int
) -> None:
    today = datetime.now(IST).strftime("%Y-%m-%d")
    s = summary
    answered = s["runs"] - s["api_error"]
    problems = "; ".join(f"{text} ({n})" for text, n in s["top_problems"]) or "none"
    lines = [
        "",
        f"### G1 report evaluation, {today} ({s['runs']} reports, model {model})",
        "",
        f"- Results: {n_real} real readings and {n_synthetic} SYNTHETIC demo readings (chosen to "
        "cover every verdict), each in English, Hindi and Punjabi.",
        f"- Number consistency (validator pass on the first try, §8.9): "
        f"{s['first_try']}/{answered} ({100 * s['first_try_rate']:.0f} %); target above 95 %.",
        f"- Passed after the one retry: {s['retry']}; fixed template after two failures: "
        f"{s['fallback']}.",
        f"- No answer from the API: {s['api_error']} (left out of the rate), after "
        f"{s.get('reasked', 0)} reports were asked again once.",
        f"- Verdict fidelity (the shown report names the engine's verdict and no other): "
        f"{100 * s['verdict_fidelity']:.0f} % of {s['runs']}.",
        "- First try by language: "
        + ", ".join(f"{lang} {v}" for lang, v in s["per_language"].items()),
        "- Verdicts: " + ", ".join(f"{v} {n}" for v, n in sorted(s["verdicts"].items())),
        f"- Most common validator problems: {problems}",
        "- Limits: one run of one model; the demo readings are scripted SYNTHETIC data; the rate "
        "measures the validator's checks (numbers, verdict, safe words, laboratory mention, "
        "language), "
        "not readability, which needs the §8.9 survey.",
    ]
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="G1 number consistency and verdict fidelity.")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--demo-db", default=str(DEMO_PATH), help="the SYNTHETIC demo database")
    parser.add_argument("--real-db", help="the real store (default: DATABASE_URL from .env)")
    parser.add_argument("--synthetic", type=int, default=DEFAULT_SYNTHETIC)
    parser.add_argument("--real", type=int, default=DEFAULT_REAL_MAX, help="at most this many")
    parser.add_argument("--gap-s", type=float, default=DEFAULT_GAP_S)
    parser.add_argument("--api-retries", type=int, default=DEFAULT_API_RETRIES)
    parser.add_argument("--yes", action="store_true", help="make the API calls")
    parser.add_argument("--write", action="store_true", help="append to docs/evaluation.md")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    real_path = args.real_db or store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    real_conn, demo_conn = store.connect(real_path), store.connect(args.demo_db)
    try:
        real_ts = choose_timestamps(real_conn, args.device, args.real)
        demo_ts = choose_timestamps(demo_conn, args.device, args.synthetic)
        runs = (len(real_ts) + len(demo_ts)) * len(LANGUAGES)
        print(
            f"This run writes {runs} reports ({len(real_ts)} real and {len(demo_ts)} SYNTHETIC "
            f"readings, each in {len(LANGUAGES)} languages): at most "
            f"{2 * runs * (1 + args.api_retries)} API calls (a second one only when the first "
            "answer fails the validator; a report is asked again only when the API gave no answer)."
        )
        if not args.yes:
            print(
                "Nothing was sent. Add --yes to run it (needs the team's approval, CLAUDE.md §7)."
            )
            return 2
        client = client_from_env()
        if client is None:
            print("LLM_PROVIDER is not set in .env; cannot run.")
            return 1
        model = client.settings.model
        area = area_for_device(args.device, load_areas())
        cases = build_cases(real_conn, args.device, real_ts, "real", area)
        cases += build_cases(demo_conn, args.device, demo_ts, "synthetic", area)
        rows = evaluate(cases, Paced(client, args.gap_s), api_retries=args.api_retries)
    finally:
        real_conn.close()
        demo_conn.close()
    summary = summarize(rows)
    for key in ("runs", "first_try", "retry", "fallback", "api_error", "reasked"):
        print(f"{key:10} {summary[key]}")
    print(f"first-try rate {100 * summary['first_try_rate']:.1f} %")
    print(f"verdict fidelity {100 * summary['verdict_fidelity']:.1f} %")
    print("by language:", summary["per_language"])
    print("top problems:", summary["top_problems"])
    if args.write:
        write_results(EVALUATION_PATH, summary, model, len(real_ts), len(demo_ts))
        print(f"appended to {EVALUATION_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
