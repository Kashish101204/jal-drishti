"""Tool-call correctness of the assistant (F17 "Done when"; blueprint §8.9 "Test questions with
known correct tool and arguments").

    python -m scripts.evaluate_assistant              # shows what the run would cost, stops
    python -m scripts.evaluate_assistant --yes        # runs it: one paid API call per question
    python -m scripts.evaluate_assistant --yes --write   # and adds it to docs/evaluation.md

For each question in data/labelled/assistant_questions.json, the model gets the assistant's own
system prompt and tools, and only its FIRST turn is scored: did it call the expected tool, and with
the expected arguments? Project rules §7: bulk paid calls only with the team's approval (--yes).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from backend import store
from backend.genai.assistant import system_prompt
from backend.genai.client import LLMClient, LLMError, client_from_env, load_llm_config
from backend.genai.llm_log import log_llm_call
from backend.genai.prompts import IST
from backend.genai.tools import ToolContext, tool_specs
from backend.qc.thresholds import load_thresholds
from backend.results import Area, area_for_device, load_areas

REPO_ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_PATH = REPO_ROOT / "data" / "labelled" / "assistant_questions.json"
EVALUATION_PATH = REPO_ROOT / "docs" / "evaluation.md"


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["questions"]


def evaluate(questions: list[dict], client: LLMClient, ctx: ToolContext) -> dict[str, Any]:
    """Score the model's first turn for every question."""
    settings = load_llm_config().assistant
    specs = tool_specs(ctx.devices)
    tool_ok = args_ok = 0
    per_tool: Counter = Counter()
    per_tool_ok: Counter = Counter()
    wrong: list[str] = []
    errors: list[str] = []  # no answer from the API (S-39): listed apart from wrong choices
    for q in questions:
        system = system_prompt(ctx, q["language"], settings)
        per_tool[q["expected_tool"]] += 1
        try:
            result = client.generate(system, q["question"], tools=specs)
            calls = result.tool_calls
            log_llm_call(
                ctx.conn,
                ts=int(datetime.now().timestamp()),
                task=f"G2-eval:{q['language']}",
                system=system,
                user=q["question"],
                output=json.dumps([[c.name, c.arguments] for c in calls]),
                validation_passed=None,
                latency_ms=result.latency_ms,
                model=result.model,
            )
        except LLMError:
            calls = ()
            errors.append(q["id"])
        matching = [c for c in calls if c.name == q["expected_tool"]]
        if matching:
            tool_ok += 1
            per_tool_ok[q["expected_tool"]] += 1
        if any(
            all(c.arguments.get(k) == v for k, v in q["expected_args"].items()) for c in matching
        ):
            args_ok += 1
        else:
            wrong.append(q["id"])
    n = len(questions)
    return {
        "questions": n,
        "tool_correct": tool_ok,
        "args_correct": args_ok,
        "tool_accuracy": tool_ok / n,
        "args_accuracy": args_ok / n,
        "per_tool": {t: f"{per_tool_ok[t]}/{per_tool[t]}" for t in sorted(per_tool)},
        "wrong": wrong,
        "errors": errors,
    }


def write_results(path: Path, result: dict[str, Any], description: str) -> None:
    today = datetime.now(IST).strftime("%Y-%m-%d")
    lines = [
        "",
        f"### Assistant tool-call correctness, {today} ({description})",
        "",
        f"- Questions: {result['questions']} (data/labelled/assistant_questions.json)",
        f"- Right tool: {result['tool_correct']} ({100 * result['tool_accuracy']:.0f} %)",
        f"- Right tool and arguments: {result['args_correct']} "
        f"({100 * result['args_accuracy']:.0f} %)",
        "- Per tool (right tool / questions): "
        + ", ".join(f"{t} {v}" for t, v in result["per_tool"].items()),
        f"- Wrong: {', '.join(result['wrong']) or 'none'}",
        f"- No answer from the API: {', '.join(result['errors']) or 'none'} "
        "(counted as wrong above)",
    ]
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="F17 tool-call correctness (paid API calls).")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    parser.add_argument("--yes", action="store_true", help="make the paid API calls")
    parser.add_argument("--write", action="store_true", help="append to docs/evaluation.md")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    questions = load_questions()
    print(
        f"This run makes {len(questions)} paid API calls (one per question, to the model that "
        "LLM_PROVIDER in .env chooses)."
    )
    if not args.yes:
        print("Nothing was sent. Add --yes to run it (needs team approval, project rules §7).")
        return 2

    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    client = client_from_env()
    if client is None:
        print("LLM_PROVIDER is not set in .env; cannot run.")
        return 1
    model = client.settings.model  # S-39: the model actually used, whatever the provider
    db_path = args.db or store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    conn = store.connect(db_path)
    area = area_for_device(args.device, load_areas()) or Area(
        "unassigned", args.device, (args.device,)
    )
    ctx = ToolContext(
        conn=conn,
        device_id=args.device,
        devices=area.devices,
        area=area,
        source="real",
        thresholds=load_thresholds(),
    )
    try:
        result = evaluate(questions, client, ctx)
    finally:
        conn.close()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.write:
        write_results(EVALUATION_PATH, result, f"{result['questions']} questions, model {model}")
        print(f"appended to {EVALUATION_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
