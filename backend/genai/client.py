"""Provider-agnostic LLM client (F16, blueprint §8.1).

    class LLMClient(Protocol):
        def generate(self, system, user, *, json_mode=False, tools=None) -> LLMResult: ...

Implementations: ClaudeClient (the team's choice) and GeminiClient, each through the provider's
official Python library and only behind this interface (P-19, decisions.md D-072). The optional
local Ollama client is not built.

Model name, temperature, max tokens and timeout come from config/llm.yaml, not code (§8.1). The
API key is read by the provider library from .env (ANTHROPIC_API_KEY / GEMINI_API_KEY); this module
never reads, prints or logs it (project rules §7).

Every failure (timeout, HTTP error, refusal, cut-off or empty answer) raises LLMError. The G1 code
then uses the fixed template (§8.8: "Fixed multilingual templates used when the API fails, times
out or validation fails twice"). Logging to llm_log happens in the caller, because the validation
result is only known there (backend/genai/llm_log.py).
"""

from __future__ import annotations

import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

import anthropic
import yaml
from pydantic import BaseModel, ConfigDict, Field

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "llm.yaml"

# §8.1 and project rules §6: "LLM temperature 0-0.3".
MAX_TEMPERATURE = 0.3

# Claude API beta: a declined request is re-run on another Claude model in the same call
# (claude-api reference, "Refusal fallbacks"; decisions.md D-074).
SERVER_FALLBACK_BETA = "server-side-fallback-2026-07-01"


# ---------------------------------------------------------------------------
# Settings (config/llm.yaml)
# ---------------------------------------------------------------------------


class ProviderSettings(BaseModel):
    """One provider's settings. None for temperature means "not sent" (P-20)."""

    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())

    model: str | None
    temperature: float | None = Field(default=None, ge=0, le=MAX_TEMPERATURE)
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    max_tokens: int = Field(gt=0)
    timeout_s: float = Field(gt=0)
    max_retries: int = Field(default=2, ge=0)
    server_fallback: bool = False


class G1Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_sentences: int = Field(gt=0)
    # §8.2: "retry once with the error appended, then fall back to the fixed template report".
    retries_after_validation_failure: int = Field(ge=0, le=1)


class AssistantSettings(BaseModel):
    """G2 (§8.3) limits."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_sentences: int = Field(gt=0)
    max_tool_rounds: int = Field(ge=1)
    max_tool_calls: int = Field(ge=1)
    questions_per_window: int = Field(ge=1)
    window_s: int = Field(gt=0)
    retries_after_validation_failure: int = Field(ge=0, le=1)


class SensorHealthSettings(BaseModel):
    """G5 (§8.6) checklist ordering."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_reason_chars: int = Field(gt=0)
    retries_after_validation_failure: int = Field(ge=0, le=1)


class AnomalyExplainerSettings(BaseModel):
    """G3 (§8.4) explanations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_sentences: int = Field(gt=0)
    retries_after_validation_failure: int = Field(ge=0, le=1)


class RagSettings(BaseModel):
    """G4 (§8.5) document search."""

    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())

    embedding_model: str
    embedding_model_revision: str | None
    index_dir: str
    min_tokens: int = Field(ge=300)  # §8.5 "300 to 500-token chunks"
    max_tokens: int = Field(le=500)
    overlap_tokens: int = Field(ge=0)  # §8.5 "about 50 tokens overlap"
    top_k: int = Field(ge=3, le=5)  # §8.5 "top-k (3 to 5)"
    min_similarity: float = Field(ge=-1, le=1)
    rerank_candidates: int = Field(ge=1)  # §8.5 "optionally re-ranked"
    rerank_weight: float = Field(ge=0)


class LLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    providers: dict[Literal["claude", "gemini"], ProviderSettings]
    g1: G1Settings
    assistant: AssistantSettings
    anomaly_explainer: AnomalyExplainerSettings
    sensor_health: SensorHealthSettings
    rag: RagSettings


def load_llm_config(path: Path = CONFIG_PATH) -> LLMConfig:
    with open(path, encoding="utf-8") as f:
        return LLMConfig.model_validate(yaml.safe_load(f))


# ---------------------------------------------------------------------------
# The interface
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolSpec:
    """A whitelisted function the model may call (§8.3). `parameters` is a JSON Schema."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    content: str  # JSON text
    is_error: bool


@dataclass(frozen=True)
class ToolTurn:
    """One round of the §8.3 loop: the model's reply exactly as received (thinking and tool-use
    blocks are replayed unchanged, as the provider requires) and what the tools returned."""

    assistant_raw: Any
    results: tuple[ToolResult, ...]


@dataclass(frozen=True)
class LLMResult:
    text: str  # the answer text only (no thinking blocks); empty when the model calls tools
    model: str  # the model that actually answered
    latency_ms: int
    stop_reason: str | None
    input_tokens: int | None
    output_tokens: int | None
    tool_calls: tuple[ToolCall, ...] = ()
    raw: Any = None  # the provider's own reply, for the next ToolTurn


class LLMError(RuntimeError):
    """The provider gave no usable answer. `kind` is short and safe to log (never a secret)."""

    def __init__(
        self, kind: str, message: str, *, model: str | None = None, latency_ms: int | None = None
    ):
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.model = model
        self.latency_ms = latency_ms


class LLMClient(Protocol):
    """§8.1 interface. `turns` (decisions.md D-100) carries the earlier tool rounds of the §8.3
    loop, so the model sees what the tools returned."""

    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        tools: list[ToolSpec] | None = None,
        turns: Sequence[ToolTurn] = (),
    ) -> LLMResult: ...


def _elapsed_ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


# ---------------------------------------------------------------------------
# Claude (anthropic library)
# ---------------------------------------------------------------------------


class ClaudeClient:
    """Claude through the official `anthropic` library (P-19)."""

    def __init__(self, settings: ProviderSettings, sdk_client: Any | None = None):
        if not settings.model:
            raise ValueError("config/llm.yaml: providers.claude.model is not set")
        self.settings = settings
        # The library reads ANTHROPIC_API_KEY itself. Tests pass a fake client instead.
        self._sdk = sdk_client or anthropic.Anthropic(
            timeout=settings.timeout_s, max_retries=settings.max_retries
        )

    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        tools: list[ToolSpec] | None = None,
        turns: Sequence[ToolTurn] = (),
    ) -> LLMResult:
        s = self.settings
        # json_mode: Claude has no plain "JSON mode" switch. The G1 prompt asks for JSON only, and
        # the parser and validator reject anything else (then retry, then the fixed template).
        messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
        for turn in turns:
            messages.append({"role": "assistant", "content": turn.assistant_raw})
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": r.call_id,
                            "content": r.content,
                            "is_error": r.is_error,
                        }
                        for r in turn.results
                    ],
                }
            )
        request: dict[str, Any] = {
            "model": s.model,
            "max_tokens": s.max_tokens,
            "system": system,
            "messages": messages,
        }
        if tools:
            # strict: the arguments always match the schema (they are still checked by the tools)
            request["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.parameters,
                    "strict": True,
                }
                for t in tools
            ]
        if s.effort:
            request["output_config"] = {"effort": s.effort}
        if s.temperature is not None:
            # anthropic 1.x has no temperature argument; older models still accept the field.
            request["extra_body"] = {"temperature": s.temperature}

        start = time.perf_counter()
        try:
            if s.server_fallback:
                response = self._sdk.beta.messages.create(
                    betas=[SERVER_FALLBACK_BETA], fallbacks="default", **request
                )
            else:
                response = self._sdk.messages.create(**request)
        # Most specific first: a timeout is also a connection error, a 429 also a status error.
        except anthropic.APITimeoutError as exc:
            raise self._error("timeout", exc, start) from exc
        except anthropic.APIConnectionError as exc:
            raise self._error("connection", exc, start) from exc
        except anthropic.RateLimitError as exc:
            raise self._error("rate_limit", exc, start) from exc
        except anthropic.APIStatusError as exc:
            raise self._error(f"http_{exc.status_code}", exc, start) from exc

        latency_ms = _elapsed_ms(start)
        if response.stop_reason == "refusal":
            raise LLMError("refusal", "the model declined", model=s.model, latency_ms=latency_ms)
        if response.stop_reason == "max_tokens":
            raise LLMError(
                "truncated", "answer cut off at max_tokens", model=s.model, latency_ms=latency_ms
            )
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        calls = tuple(
            ToolCall(b.id, b.name, dict(b.input)) for b in response.content if b.type == "tool_use"
        )
        if not text and not calls:
            raise LLMError("empty", "no text in the answer", model=s.model, latency_ms=latency_ms)
        return LLMResult(
            text=text,
            model=response.model,
            latency_ms=latency_ms,
            stop_reason=response.stop_reason,
            input_tokens=getattr(response.usage, "input_tokens", None),
            output_tokens=getattr(response.usage, "output_tokens", None),
            tool_calls=calls,
            raw=response.content,
        )

    def _error(self, kind: str, exc: Exception, start: float) -> LLMError:
        return LLMError(
            kind, type(exc).__name__, model=self.settings.model, latency_ms=_elapsed_ms(start)
        )


# ---------------------------------------------------------------------------
# Gemini (google-genai library)
# ---------------------------------------------------------------------------


class GeminiClient:
    """Gemini through the official `google-genai` library (P-19). Not the team's default."""

    def __init__(self, settings: ProviderSettings, sdk_client: Any | None = None):
        if not settings.model:
            raise ValueError(
                "config/llm.yaml: providers.gemini.model is not set (choose the current Gemini "
                "model name before using LLM_PROVIDER=gemini)"
            )
        self.settings = settings
        if sdk_client is None:
            # Imported here so the Claude path does not load this library at all.
            from google import genai
            from google.genai import types

            # The library reads GEMINI_API_KEY (or GOOGLE_API_KEY) itself; timeout in milliseconds.
            sdk_client = genai.Client(
                http_options=types.HttpOptions(
                    timeout=int(settings.timeout_s * 1000),
                    retry_options=types.HttpRetryOptions(attempts=settings.max_retries + 1),
                )
            )
        self._sdk = sdk_client

    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        tools: list[ToolSpec] | None = None,
        turns: Sequence[ToolTurn] = (),
    ) -> LLMResult:
        import httpx  # the HTTP library google-genai uses (its own dependency)
        from google.genai import errors, types

        s = self.settings
        extra: dict[str, Any] = {}
        if tools:
            extra["tools"] = [
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=t.name,
                            description=t.description,
                            parameters_json_schema=t.parameters,
                        )
                        for t in tools
                    ]
                )
            ]
            # The library could call Python functions itself; the backend runs the tools instead.
            extra["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(disable=True)
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=s.temperature,
            max_output_tokens=s.max_tokens,
            response_mime_type="application/json" if json_mode else None,
            **extra,
        )
        contents: Any = user
        if turns:
            contents = [types.Content(role="user", parts=[types.Part(text=user)])]
            for turn in turns:
                contents.append(turn.assistant_raw)
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=r.name,
                                response={"error" if r.is_error else "result": r.content},
                            )
                            for r in turn.results
                        ],
                    )
                )
        start = time.perf_counter()
        try:
            response = self._sdk.models.generate_content(
                model=s.model, contents=contents, config=config
            )
        except errors.APIError as exc:
            raise LLMError(
                f"http_{exc.code}", type(exc).__name__, model=s.model, latency_ms=_elapsed_ms(start)
            ) from exc
        except (httpx.HTTPError, OSError) as exc:  # network failures and timeouts
            raise LLMError(
                "connection", type(exc).__name__, model=s.model, latency_ms=_elapsed_ms(start)
            ) from exc

        latency_ms = _elapsed_ms(start)
        calls = tuple(
            ToolCall(fc.id or fc.name, fc.name, dict(fc.args or {}))
            for fc in (getattr(response, "function_calls", None) or [])
        )
        text = "" if calls else (response.text or "").strip()
        if not text and not calls:
            raise LLMError(
                "empty", "no text (blocked or cut off)", model=s.model, latency_ms=latency_ms
            )
        usage = response.usage_metadata
        candidates = getattr(response, "candidates", None) or []
        return LLMResult(
            text=text,
            model=getattr(response, "model_version", None) or s.model,
            latency_ms=latency_ms,
            stop_reason=None,
            input_tokens=getattr(usage, "prompt_token_count", None),
            output_tokens=getattr(usage, "candidates_token_count", None),
            tool_calls=calls,
            raw=candidates[0].content if candidates else None,
        )


# ---------------------------------------------------------------------------
# Choosing the provider
# ---------------------------------------------------------------------------


def client_from_env(config: LLMConfig | None = None) -> LLMClient | None:
    """The client named by LLM_PROVIDER in the environment, or None (then templates are used)."""
    provider = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if not provider:
        return None
    config = config or load_llm_config()
    if provider == "claude":
        return ClaudeClient(config.providers["claude"])
    if provider == "gemini":
        return GeminiClient(config.providers["gemini"])
    if provider == "ollama":
        raise ValueError("LLM_PROVIDER=ollama: the optional local Ollama client is not built")
    raise ValueError(f"LLM_PROVIDER must be 'claude' or 'gemini', not {provider!r}")
