"""Score the two human evaluations of blueprint §8.9 (F23) from the sheets the team filled in.

    python -m scripts.score_human_ratings            # prints the results
    python -m scripts.score_human_ratings --write    # and appends them to docs/evaluation.md

Translation quality (§8.9 "Report mean"): the mean 1-5 rating per language, how many ratings it
rests on, and how many texts the rater found to say something different from the English
reference. Readability (§8.9 "Rated clearer"): through the form key (form 1: A is the AI-written
report; form 2: B is), how many people found the AI text easier, the template easier, or both the
same, and the mean 1-5 ease of each. Blank cells are not counted; invalid answers are listed.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.genai.prompts import IST
from scripts.make_rating_sheets import LABELLED_DIR, read_rows

REPO_ROOT = Path(__file__).resolve().parents[1]
EVALUATION_PATH = REPO_ROOT / "docs" / "evaluation.md"
LANGUAGE_NAME = {"en": "English", "hi": "Hindi", "pa": "Punjabi"}
SCORES = {"1", "2", "3", "4", "5"}
YES = {"yes", "y"}
FORM_KEY = {"1": {"A": "AI", "B": "template"}, "2": {"A": "template", "B": "AI"}}
SAME = {"same", "both", "both the same", "="}


def score_ratings(rows: list[dict]) -> dict[str, Any]:
    out: dict[str, Any] = {"invalid": []}
    values: dict[str, list[int]] = {}
    wrong: Counter = Counter()
    for row in rows:
        value = (row.get("Rating 1-5") or "").strip()
        if not value:
            continue
        if value not in SCORES:
            out["invalid"].append(f"{row['ID']}: {value!r}")
            continue
        lang = row["Language"]
        values.setdefault(lang, []).append(int(value))
        if (row.get("Meaning wrong? (yes/no)") or "").strip().lower() in YES:
            wrong[lang] += 1
    for lang, scores in values.items():
        out[lang] = {
            "n": len(scores),
            "mean": round(sum(scores) / len(scores), 2),
            "counts": dict(sorted(Counter(scores).items())),
            "meaning_wrong": wrong[lang],
        }
    return out


def _mean(values: list[int]) -> float | None:
    return sum(values) / len(values) if values else None


def score_survey(rows: list[dict]) -> dict[str, Any]:
    preferred = {"AI": 0, "template": 0, "same": 0}
    ease: dict[str, list[int]] = {"AI": [], "template": []}
    invalid: list[str] = []
    n = 0
    for row in rows:
        easier = (row.get("Q1 easier (A/B/same)") or "").strip()
        ease_a = (row.get("Q2 ease of A (1-5)") or "").strip()
        ease_b = (row.get("Q3 ease of B (1-5)") or "").strip()
        if not (easier or ease_a or ease_b):
            continue  # an empty row is not a participant
        form = (row.get("Form (1 or 2)") or "").strip()
        who = row.get("Participant", "?")
        if form not in FORM_KEY:
            invalid.append(f"{who}: form {form!r}")
            continue
        n += 1
        key = FORM_KEY[form]
        if easier.upper() in key:
            preferred[key[easier.upper()]] += 1
        elif easier.lower() in SAME:
            preferred["same"] += 1
        elif easier:
            invalid.append(f"{who}: Q1 {easier!r}")
        for letter, value in (("A", ease_a), ("B", ease_b)):
            if value in SCORES:
                ease[key[letter]].append(int(value))
            elif value:
                invalid.append(f"{who}: ease of {letter} {value!r}")
    if preferred["AI"] > preferred["template"]:
        clearer = "AI"
    elif preferred["template"] > preferred["AI"]:
        clearer = "template"
    else:
        clearer = "neither"
    return {
        "n": n,
        "preferred": preferred,
        "ease_ai": _mean(ease["AI"]),
        "ease_template": _mean(ease["template"]),
        "clearer": clearer,
        "invalid": invalid,
    }


def _ease(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def summary_lines(ratings: dict[str, Any], survey: dict[str, Any]) -> list[str]:
    lines = []
    parts = []
    for lang in ("hi", "pa"):
        r = ratings.get(lang)
        if r:
            counts = ", ".join(f"{k}: {v}" for k, v in r["counts"].items())
            parts.append(
                f"{LANGUAGE_NAME[lang]}: mean {r['mean']:.2f} (n = {r['n']}) [ratings {counts}; "
                f"meaning wrong in {r['meaning_wrong']}]"
            )
    lines.append(
        '- Translation quality (native speaker, 1 to 5; §8.9 "report mean"): '
        + ("; ".join(parts) if parts else "no ratings yet")
        + "."
    )
    n, p = survey["n"], survey["preferred"]
    lines.append(
        f'- Readability against the plain template (§8.9 "rated clearer"): {n} participant'
        f"{'' if n == 1 else 's'}; found easier: AI-written report: {p['AI']}, fixed template: "
        f"{p['template']}, both the same: {p['same']}. Mean ease (1 to 5): AI-written "
        f"{_ease(survey['ease_ai'])}, template {_ease(survey['ease_template'])}."
    )
    invalid = ratings["invalid"] + survey["invalid"]
    if invalid:
        lines.append("- Cells not counted (not a valid answer): " + "; ".join(invalid) + ".")
    lines.append(
        "- Limits: one rater per language; a small convenience sample for the survey, one reading "
        "(SYNTHETIC demo data) and one AI text per language."
    )
    return lines


def write_results(path: Path, ratings: dict[str, Any], survey: dict[str, Any]) -> None:
    today = datetime.now(IST).strftime("%Y-%m-%d")
    lines = ["", f"### Human evaluations (§8.9), {today}", "", *summary_lines(ratings, survey)]
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the §8.9 ratings and survey sheets.")
    parser.add_argument("--ratings", default=str(LABELLED_DIR / "translation_ratings.csv"))
    parser.add_argument("--responses", default=str(LABELLED_DIR / "readability_responses.csv"))
    parser.add_argument("--write", action="store_true", help="append to docs/evaluation.md")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ratings = score_ratings(read_rows(Path(args.ratings)))
    survey = score_survey(read_rows(Path(args.responses)))
    print("\n".join(summary_lines(ratings, survey)))
    if args.write:
        write_results(EVALUATION_PATH, ratings, survey)
        print(f"appended to {EVALUATION_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
