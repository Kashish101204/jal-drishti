"""Evaluating the guidance search (F19, blueprint §8.5: "a set of 30 to 50 test questions with
expected source clauses; measure answer groundedness (manual check) and retrieval hit rate").

    python -m scripts.evaluate_rag                 # hit rate and refusals (local, no cost)
    python -m scripts.evaluate_rag --write         # + docs/evaluation.md
    python -m scripts.evaluate_rag --sheet         # + the groundedness sheet (retrieved text only)
    python -m scripts.evaluate_rag --sheet --answers --yes   # + LLM answers (paid: shows the cost)

The hit rate is about retrieval only: does an expected passage come back? It says nothing about
whether a written answer is right, which is what the team's groundedness check on the sheet is for.
The coding assistant wrote the questions and expected pages, and `min_similarity` was chosen by
looking at this same set, so these numbers are optimistic until the team's own questions are added.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from backend.genai.rag.documents import citation

REPO_ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = REPO_ROOT / "data" / "labelled" / "guidance_questions.json"
SHEET = REPO_ROOT / "data" / "labelled" / "groundedness_sheet.csv"
EVALUATION = REPO_ROOT / "docs" / "evaluation.md"
SHEET_COLUMNS = (
    "id",
    "language",
    "question",
    "retrieved_passages",
    "answer",
    "grounded (yes/partly/no)",
    "cites the right source (yes/no)",
    "checked_by",
    "notes",
)


@dataclass(frozen=True)
class Expected:
    source: str
    pages: tuple[int, ...]


@dataclass(frozen=True)
class Question:
    id: str
    language: str
    text: str
    expected: Expected | None  # None: the documents do not cover it, so it should be refused
    also: tuple[Expected, ...] = ()  # other passages that answer it just as well


def _expected(data: dict) -> Expected:
    return Expected(data["source"], tuple(data["pages"]))


def load_questions(path: Path = QUESTIONS) -> list[Question]:
    items = json.loads(Path(path).read_text(encoding="utf-8"))["questions"]
    return [
        Question(
            q["id"],
            q["language"],
            q["text"],
            _expected(q["expected"]) if q["expected"] else None,
            tuple(_expected(a) for a in q.get("also", ())),
        )
        for q in items
    ]


@dataclass(frozen=True)
class Report:
    answerable: int
    hits: int
    unanswerable: int
    correct_refusals: int
    missed: tuple[str, ...]  # answerable, but no expected passage came back
    wrongly_answered: tuple[str, ...]  # not covered, but passages came back
    by_language: dict[str, tuple[int, int]]  # language -> (hits, answerable)

    @property
    def hit_rate(self) -> float:
        return self.hits / self.answerable if self.answerable else 0.0


def _is_hit(q: Question, passages) -> bool:
    wanted = ((q.expected,) if q.expected else ()) + q.also
    return any(
        p.short_name == e.source and any(p.page_from <= page <= p.page_to for page in e.pages)
        for p in passages
        for e in wanted
    )


def score(questions: list[Question], search) -> Report:
    missed, wrong, hits, refusals = [], [], 0, 0
    by_language: dict[str, list[int]] = {}
    for q in questions:
        result = search.search(q.text)
        if q.expected is None:
            if result.found:
                wrong.append(q.id)
            else:
                refusals += 1
            continue
        tally = by_language.setdefault(q.language, [0, 0])
        tally[1] += 1
        if _is_hit(q, result.passages):
            hits += 1
            tally[0] += 1
        else:
            missed.append(q.id)
    answerable = sum(q.expected is not None for q in questions)
    return Report(
        answerable,
        hits,
        len(questions) - answerable,
        refusals,
        tuple(missed),
        tuple(wrong),
        {k: (v[0], v[1]) for k, v in by_language.items()},
    )


def write_groundedness_sheet(
    questions: list[Question], search, path: Path = SHEET, answers: dict[str, str] | None = None
) -> None:
    """One row per question for the team's manual check. utf-8-sig so Excel shows Hindi properly."""
    answers = answers or {}
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, SHEET_COLUMNS)
        writer.writeheader()
        for q in questions:
            result = search.search(q.text)
            passages = "\n\n".join(f"[{citation(p)}] {p.text}" for p in result.passages)
            writer.writerow(
                {
                    "id": q.id,
                    "language": q.language,
                    "question": q.text,
                    "retrieved_passages": passages or "(nothing retrieved: refused)",
                    "answer": answers.get(q.id, ""),
                }
            )


def report_text(r: Report, n_chunks: int, model: str, threshold: float, top_k: int) -> str:
    languages = ", ".join(f"{k} {a}/{b}" for k, (a, b) in sorted(r.by_language.items()))
    return "\n".join(
        [
            f"- Corpus: {n_chunks} chunks; embedding model `{model}`; top {top_k}, minimum "
            f"similarity {threshold:g}.",
            f"- Retrieval hit rate: {r.hits}/{r.answerable} = {r.hit_rate:.0%} ({languages}).",
            f"- Refused when not covered: {r.correct_refusals}/{r.unanswerable}.",
            f"- Missed: {', '.join(r.missed) or 'none'}.",
            f"- Answered although not covered: {', '.join(r.wrongly_answered) or 'none'}.",
            "- Limits: the coding assistant wrote the questions and expected pages, and chose "
            "the threshold on this same set, so this is optimistic. Hit rate is retrieval only; "
            "answer groundedness needs the team's manual check.",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the guidance search (F19).")
    parser.add_argument("--write", action="store_true", help="append to docs/evaluation.md")
    parser.add_argument("--sheet", action="store_true", help="write the groundedness sheet")
    parser.add_argument("--answers", action="store_true", help="add LLM answers to the sheet")
    parser.add_argument("--yes", action="store_true", help="agree to the paid calls of --answers")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    from backend.genai.client import load_llm_config
    from backend.genai.rag.index import default_search

    search = default_search()
    if search is None:
        print("No index yet: run python -m backend.genai.rag.index")
        return 1
    questions = load_questions()
    s = load_llm_config().rag
    report = score(questions, search)
    n_chunks = json.loads((search.path / "index_info.json").read_text(encoding="utf-8"))["chunks"]
    text = report_text(report, n_chunks, s.embedding_model, s.min_similarity, s.top_k)
    print(text)
    answers = {}
    if args.answers:
        if not args.yes:
            print(f"\n--answers makes at least {2 * len(questions)} paid LLM calls. Add --yes.")
            return 1
        answers = _llm_answers(questions, search)
    if args.sheet or args.answers:
        write_groundedness_sheet(questions, search, SHEET, answers)
        print(f"\nWrote {SHEET}")
    if args.write:
        day = datetime.now(UTC).date()
        with open(EVALUATION, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"\n## F19 guidance search: retrieval ({day})\n\n{text}\n")
        print(f"Appended to {EVALUATION}")
    return 0


def _llm_answers(questions: list[Question], search) -> dict[str, str]:
    """Paid: each question through the real assistant, as a resident would ask it."""
    import os

    from dotenv import load_dotenv

    from backend import store
    from backend.genai.assistant import answer_question
    from backend.genai.client import client_from_env
    from backend.genai.tools import ToolContext
    from backend.qc.thresholds import load_thresholds
    from backend.results import load_areas

    load_dotenv(REPO_ROOT / ".env")
    area = load_areas()[0]
    conn = store.connect(store.sqlite_path_from_url(os.environ["DATABASE_URL"]))
    ctx = ToolContext(
        conn=conn,
        device_id=area.devices[0],
        devices=area.devices,
        area=area,
        source="real",
        thresholds=load_thresholds(),
        guidance=search,
    )
    client = client_from_env()
    try:
        return {
            q.id: answer_question(q.text, language=q.language, client=client, ctx=ctx).text
            for q in questions
        }
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
