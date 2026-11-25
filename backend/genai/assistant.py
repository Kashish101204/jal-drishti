"""G2: the conversational assistant with tool calling (F17, blueprint §8.3).

    question -> [medical? fixed refusal]  [drinking question? the engine's verdict FIRST]
             -> model chooses tools -> backend runs them (validated) -> results back to the model
             -> answer checked: numbers only from tool results, no "safe" unless ACCEPTABLE,
                the right language -> retry once with the errors -> otherwise a fixed fallback

The model never decides the verdict: for "can I drink it?"-type questions the deterministic
verdict sentence is put first by code, whatever the model writes (§8.3). Every LLM call is
logged to llm_log (task "G2:<lang>"). Callers apply the per-user rate limit (`RateLimiter`).
"""

from __future__ import annotations

import json
import re
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from backend.genai.client import (
    AssistantSettings,
    LLMClient,
    LLMError,
    ToolTurn,
    load_llm_config,
)
from backend.genai.llm_log import log_llm_call
from backend.genai.prompts import DISCLAIMER, LANGUAGES, prompt_payload
from backend.genai.templates import TEXT as G1_TEXT
from backend.genai.templates import VERDICT_MEANING, template_report
from backend.genai.tools import ToolContext, run_tool, tool_specs
from backend.genai.validator import (
    STANDARD_NUMBERS,
    extract_numbers,
    language_problem,
    safe_claim_problem,
)
from backend.results import NoDataError, build_structured_result
from backend.structured_result import Verdict
from backend.terms import verdict_word

# §8.3: "unsafe-sounding questions ('can I drink it?') always get the deterministic verdict first".
# Hindi "पीएच" (pH) must not count as "पी" (drink). Word lists native-speaker reviewed (HT-23).
_DRINKING = re.compile(
    r"\b(?:drink\w*|potable|safe\w*|cook\w*)\b"
    r"|पी(?:ने|ना|नी|या|एं|एँ|यें|ऊं|ऊँ)|पी सक|सुरक्षित"
    r"|ਪੀ(?:ਣ|ਣਾ|ਂਦੇ|ਤਾ)|ਪੀ ਸਕ|ਸੁਰੱਖਿਅਤ",
    re.IGNORECASE,
)
# §8.3: "a refusal for ... medical-treatment questions with a pointer to a doctor".
_MEDICAL = re.compile(
    r"\b(?:medicines?|medication|tablets?|dose|cure|symptoms?|diarrh\w*|vomit\w*|fever|"
    r"stomach|illness|sick|disease|doctor)\b"
    r"|दवा|दवाई|इलाज|बीमार|बुखार|दस्त|उल्टी|पेट दर्द|डॉक्टर"
    r"|ਦਵਾਈ|ਇਲਾਜ|ਬੀਮਾਰ|ਬੁਖ਼ਾਰ|ਬੁਖਾਰ|ਦਸਤ|ਉਲਟੀ|ਡਾਕਟਰ",
    re.IGNORECASE,
)

REFUSAL = {
    "en": "I can only answer questions about this water's measurements. For health problems, "
    "please see a doctor; for the water supply, contact the local water authority.",
    "hi": "मैं केवल इस पानी के मापों के बारे में सवालों के जवाब दे सकता हूँ। स्वास्थ्य समस्या के लिए "
    "कृपया डॉक्टर से मिलें; जल आपूर्ति के लिए स्थानीय जल प्राधिकरण से संपर्क करें।",
    "pa": "ਮੈਂ ਸਿਰਫ਼ ਇਸ ਪਾਣੀ ਦੇ ਮਾਪਾਂ ਬਾਰੇ ਸਵਾਲਾਂ ਦੇ ਜਵਾਬ ਦੇ ਸਕਦਾ ਹਾਂ। ਸਿਹਤ ਸਮੱਸਿਆ ਲਈ ਕਿਰਪਾ ਕਰਕੇ "
    "ਡਾਕਟਰ ਨੂੰ ਮਿਲੋ; ਪਾਣੀ ਦੀ ਸਪਲਾਈ ਲਈ ਸਥਾਨਕ ਜਲ ਅਥਾਰਟੀ ਨਾਲ ਸੰਪਰਕ ਕਰੋ।",
}
# §8.5: "answer 'not covered in the guidelines I have' instead of guessing".
NOT_COVERED = {
    "en": "This is not covered in the guidelines I have.",
    "hi": "यह जानकारी मेरे पास मौजूद दिशानिर्देशों में नहीं है।",
    "pa": "ਇਹ ਜਾਣਕਾਰੀ ਮੇਰੇ ਕੋਲ ਮੌਜੂਦ ਦਿਸ਼ਾ-ਨਿਰਦੇਸ਼ਾਂ ਵਿੱਚ ਨਹੀਂ ਹੈ।",
}
FALLBACK = {
    "en": "I could not answer this reliably. Use /status for the latest values and /report for a "
    "summary.",
    "hi": "मैं इसका भरोसेमंद जवाब नहीं दे सका। ताज़ा मानों के लिए /status और सारांश के लिए /report " "भेजें।",
    "pa": "ਮੈਂ ਇਸਦਾ ਭਰੋਸੇਯੋਗ ਜਵਾਬ ਨਹੀਂ ਦੇ ਸਕਿਆ। ਤਾਜ਼ਾ ਮੁੱਲਾਂ ਲਈ /status ਅਤੇ ਸਾਰ ਲਈ /report ਭੇਜੋ।",
}
RATE_LIMITED = {
    "en": "You have asked many questions in a short time. Please try again in a few minutes.",
    "hi": "आपने थोड़े समय में कई सवाल पूछे हैं। कृपया कुछ मिनट बाद फिर कोशिश करें।",
    "pa": "ਤੁਸੀਂ ਥੋੜ੍ਹੇ ਸਮੇਂ ਵਿੱਚ ਕਈ ਸਵਾਲ ਪੁੱਛੇ ਹਨ। ਕਿਰਪਾ ਕਰਕੇ ਕੁਝ ਮਿੰਟਾਂ ਬਾਅਦ ਮੁੜ ਕੋਸ਼ਿਸ਼ ਕਰੋ।",
}

SYSTEM = """You answer questions about the water at "{area}" (sensor node {device}), measured by
one sensor node for pH, TDS, turbidity and temperature. Rules:
1. You cannot read the database. Get facts only by calling the tools, and use only what they return.
2. Never guess or invent a number. Write numbers exactly as the tools return them. If no tool
   result supports a claim, say that you do not have that information.
3. The IS 10500 verdict comes only from get_latest or check_compliance. Unless that verdict is
   ACCEPTABLE, do not use the word "safe" or similar words at all; when it is ACCEPTABLE, add that
   bacteria and many other parameters still need laboratory testing.
4. For questions about medicine, illness or treatment, or questions not about this water and its
   monitoring, do not answer them: say you can only answer about this water's measurements, and
   suggest a doctor or the local water authority.
5. Answer in {language}, in simple words, in at most {n} sentences of plain text.{script}
6. For what a parameter means, its limits, its effects or what to do about it, call
   search_guidelines. Answer only from the passages it returns, never from memory, and name the
   source and clause exactly as given, in Latin letters, even when answering in another language.
   If the passages do not answer the question, say it is not covered in the guidelines you have."""
SCRIPT = {"en": "", "hi": " Use the Devanagari script.", "pa": " Use the Gurmukhi script."}


@dataclass(frozen=True)
class AssistantAnswer:
    text: str  # what the person sees: verdict first when relevant, disclaimer last
    source: Literal["llm", "refusal", "fallback"]
    tools_used: tuple[str, ...]
    errors: tuple[str, ...]
    model: str | None


class RateLimiter:
    """§8.3 per-user rate limit: at most `limit` questions per `window_s` seconds per user."""

    def __init__(self, limit: int, window_s: float, clock: Callable[[], float] = time.time):
        self.limit, self.window_s, self.clock = limit, window_s, clock
        self._asked: dict[str, deque[float]] = {}

    def allow(self, user_id: str) -> bool:
        now = self.clock()
        asked = self._asked.setdefault(str(user_id), deque())
        while asked and now - asked[0] >= self.window_s:
            asked.popleft()
        if len(asked) >= self.limit:
            return False
        asked.append(now)
        return True


def is_drinking_question(question: str) -> bool:
    return bool(_DRINKING.search(question))


def is_medical_question(question: str) -> bool:
    return bool(_MEDICAL.search(question))


def _verdict(ctx: ToolContext) -> Verdict | None:
    try:
        return build_structured_result(
            ctx.conn, ctx.device_id, source=ctx.source, area_id=ctx.area.area_id
        ).verdict
    except NoDataError:
        return None


# The model's reply when the facts block already answers the whole question (S-41).
NOTHING_MORE = "NOTHING_MORE"
_AFTER_FACTS = (
    "\n\n(Already shown to the person above your answer, from the system: the IS 10500 verdict, "
    "each reading against its limit, and what to do. Do not repeat any of it. Answer only what the "
    "question asks beyond that. If nothing remains, reply with exactly: " + NOTHING_MORE + ")"
)


def _drinking_facts(ctx: ToolContext, language: str) -> str:
    """For "can I drink it?" (§8.3): the verdict, each reading against its limit and the fixed
    advice for that verdict, all from code, in the person's language. A clear answer even when the
    model is unavailable; the model only adds what the question asks beyond it."""
    try:
        result = build_structured_result(
            ctx.conn, ctx.device_id, source=ctx.source, area_id=ctx.area.area_id
        )
    except NoDataError:
        return FALLBACK[language]
    verdict = result.verdict
    word = verdict_word(verdict, language)
    if language == "en":
        word = word.replace("_", " ")
    report = template_report(result, prompt_payload(result, ctx.area.name), language)
    t = G1_TEXT[language]
    lines = [t["verdict_sentence"].format(verdict=word, meaning=VERDICT_MEANING[language][verdict])]
    lines += [f"• {point}".replace("_", " ") for point in report.key_points]
    lines += [t["advice_heading"], *(f"• {item}" for item in report.advice)]
    return "\n".join(lines)


def _compose(parts: list[str], language: str) -> str:
    text = "\n\n".join(p for p in parts if p)
    return text if DISCLAIMER[language] in text else f"{text}\n\n{DISCLAIMER[language]}"


class _NotCovered(Exception):
    """The only tool used was the document search, and it found nothing confident (§8.5)."""


def _guideline_sources(results) -> tuple[set[str], bool]:
    """From search_guidelines results: the source names returned, and whether any search came back
    with nothing confident."""
    names: set[str] = set()
    empty = False
    for r in results:
        if r.name != "search_guidelines" or r.is_error:
            continue
        data = json.loads(r.content)
        names |= {p["source"] for p in data.get("passages", ())}
        empty = empty or data.get("found") is False
    return names, empty


def _attempt(question, user, system, client, ctx, s, language, now_ts, tools_used):
    """One run of the tool loop. Returns (answer text or None, problems, model)."""
    specs = tool_specs(ctx.devices)
    turns: list[ToolTurn] = []
    calls = 0
    sources = [question, system]
    cited: set[str] = set()
    for _ in range(s.max_tool_rounds):
        result = client.generate(system, user, tools=specs, turns=turns)
        if not result.tool_calls and result.text.strip().strip(".") == NOTHING_MORE:
            log_llm_call(
                ctx.conn,
                ts=now_ts,
                task=f"G2:{language}",
                system=system,
                user=user,
                output=result.text,
                validation_passed=True,
                latency_ms=result.latency_ms,
                model=result.model,
            )
            return "", [], result.model  # the facts block already answers it
        if not result.tool_calls:
            allowed = STANDARD_NUMBERS.union(*(extract_numbers(t) for t in sources))
            problems = []
            invented = extract_numbers(result.text) - allowed
            if invented:
                listed = ", ".join(format(n.normalize(), "f") for n in sorted(invented))
                problems.append(
                    f"Numbers not returned by any tool: {listed}. Use only tool results."
                )
            for problem in (
                safe_claim_problem(result.text, _verdict(ctx)),
                language_problem(result.text, language),
            ):
                if problem:
                    problems.append(problem)
            if cited and not any(name in result.text for name in cited):  # §8.5 "cite the source"
                listed = ", ".join(sorted(cited))
                problems.append(f"Cite the source and clause, naming one of: {listed}.")
            log_llm_call(
                ctx.conn,
                ts=now_ts,
                task=f"G2:{language}",
                system=system,
                user=user,
                output=result.text,
                validation_passed=not problems,
                latency_ms=result.latency_ms,
                model=result.model,
            )
            return (None if problems else result.text), problems, result.model
        log_llm_call(
            ctx.conn,
            ts=now_ts,
            task=f"G2:{language}",
            system=system,
            user=user,
            output=None,
            validation_passed=None,
            latency_ms=result.latency_ms,
            model=result.model,
        )
        calls += len(result.tool_calls)
        if calls > s.max_tool_calls:
            return None, [f"more than {s.max_tool_calls} tool calls"], result.model
        results = tuple(run_tool(c, ctx) for c in result.tool_calls)
        tools_used.extend(c.name for c in result.tool_calls)
        sources.extend(r.content for r in results)
        names, empty = _guideline_sources(results)
        cited |= names
        if empty and set(tools_used) == {"search_guidelines"} and not cited:
            raise _NotCovered
        turns.append(ToolTurn(result.raw, results))
    return None, [f"more than {s.max_tool_rounds} tool rounds without an answer"], None


def system_prompt(ctx: ToolContext, language: str, s: AssistantSettings) -> str:
    """The §8.3 system prompt (shared with scripts/evaluate_assistant.py)."""
    return SYSTEM.format(
        area=ctx.area.name,
        device=ctx.device_id,
        language=LANGUAGES[language],
        n=s.max_sentences,
        script=SCRIPT[language],
    )


def answer_question(
    question: str,
    *,
    language: str,
    client: LLMClient | None,
    ctx: ToolContext,
    settings: AssistantSettings | None = None,
    now_ts: int | None = None,
) -> AssistantAnswer:
    """Answer one question (§8.3). The caller has already applied the rate limit."""
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {sorted(LANGUAGES)}, not {language!r}")
    s = settings or load_llm_config().assistant
    now_ts = now_ts if now_ts is not None else int(time.time())
    drinking = is_drinking_question(question)
    first = _drinking_facts(ctx, language) if drinking else ""

    if is_medical_question(question):
        return AssistantAnswer(
            _compose([first, REFUSAL[language]], language), "refusal", (), (), None
        )
    fallback = AssistantAnswer(
        _compose([first, FALLBACK[language]], language), "fallback", (), (), None
    )
    if client is None:
        return fallback

    system = system_prompt(ctx, language, s)
    errors: list[str] = []
    tools_used: list[str] = []
    user = question + _AFTER_FACTS if drinking else question
    for _ in range(1 + s.retries_after_validation_failure):
        try:
            text, problems, model = _attempt(
                question, user, system, client, ctx, s, language, now_ts, tools_used
            )
        except _NotCovered:
            return AssistantAnswer(
                _compose([first, NOT_COVERED[language]], language),
                "refusal",
                tuple(tools_used),
                tuple(errors),
                None,
            )
        except LLMError as exc:  # §8.8: the API failed -> fixed text at once
            log_llm_call(
                ctx.conn,
                ts=now_ts,
                task=f"G2:{language}",
                system=system,
                user=user,
                output=None,
                validation_passed=None,
                latency_ms=exc.latency_ms,
                model=exc.model,
            )
            errors.append(f"LLM call failed ({exc})")
            break
        if text is not None:
            return AssistantAnswer(
                _compose([first, text], language), "llm", tuple(tools_used), tuple(errors), model
            )
        errors.extend(problems)
        listed = "\n".join(f"- {p}" for p in problems)
        user = f"{question}\n\nYour previous answer failed these checks:\n{listed}\nAnswer again."
        if drinking:
            user += _AFTER_FACTS
    return AssistantAnswer(fallback.text, "fallback", tuple(tools_used), tuple(errors), None)
