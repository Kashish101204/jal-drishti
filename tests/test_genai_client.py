"""LLMClient implementations and their config (F16, blueprint §8.1).

The provider libraries are replaced by small fakes, so these tests make no network calls and cost
nothing (CLAUDE.md §5.1). They check that each request is built from config/llm.yaml and that every
kind of failure becomes an LLMError (which sends G1 to the fixed template).
"""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import ValidationError

from backend.genai.client import (
    SERVER_FALLBACK_BETA,
    ClaudeClient,
    GeminiClient,
    LLMError,
    ProviderSettings,
    client_from_env,
    load_llm_config,
)

# --- config --------------------------------------------------------------------------------------


def test_config_file_loads():
    cfg = load_llm_config()
    claude = cfg.providers["claude"]
    assert claude.model == "claude-opus-5-5"
    assert claude.temperature is None  # not sent (P-20)
    assert claude.max_tokens > 0 and claude.timeout_s > 0
    assert cfg.providers["gemini"].temperature == 0.2
    assert cfg.g1.max_sentences > 0
    assert cfg.g1.retries_after_validation_failure == 1  # §8.2: retry once


@pytest.mark.parametrize("temperature", [-0.1, 0.31, 1.0])
def test_temperature_outside_0_to_0_3_is_rejected(temperature):
    with pytest.raises(ValidationError):
        ProviderSettings(model="m", temperature=temperature, max_tokens=10, timeout_s=1)


def settings(**overrides) -> ProviderSettings:
    base = dict(
        model="claude-opus-5-5",
        temperature=None,
        effort="medium",
        max_tokens=16000,
        timeout_s=120,
        max_retries=2,
        server_fallback=True,
    )
    return ProviderSettings(**{**base, **overrides})


# --- Claude --------------------------------------------------------------------------------------


class FakeMessages:
    def __init__(self, response=None, exc=None):
        self.response, self.exc, self.calls = response, exc, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc is not None:
            raise self.exc
        return self.response


class FakeAnthropic:
    """Stands in for anthropic.Anthropic: .messages and .beta.messages."""

    def __init__(self, response=None, exc=None):
        self.messages = FakeMessages(response, exc)
        self.beta = SimpleNamespace(messages=FakeMessages(response, exc))


def claude_response(text='{"headline": "x"}', stop_reason="end_turn", model="claude-opus-5-5"):
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),  # thinking text is omitted by default
            SimpleNamespace(type="text", text=text),
        ],
        stop_reason=stop_reason,
        model=model,
        usage=SimpleNamespace(input_tokens=1200, output_tokens=300),
    )


def test_claude_request_is_built_from_config():
    fake = FakeAnthropic(claude_response())
    result = ClaudeClient(settings(), sdk_client=fake).generate("SYS", "USER", json_mode=True)

    (call,) = fake.beta.messages.calls  # server fallback on -> beta endpoint
    assert call["model"] == "claude-opus-5-5"
    assert call["max_tokens"] == 16000
    assert call["system"] == "SYS"
    assert call["messages"] == [{"role": "user", "content": "USER"}]
    assert call["output_config"] == {"effort": "medium"}
    assert call["betas"] == [SERVER_FALLBACK_BETA] and call["fallbacks"] == "default"
    assert "temperature" not in call and "extra_body" not in call  # P-20

    assert result.text == '{"headline": "x"}'  # only the text block, not the thinking block
    assert result.model == "claude-opus-5-5"
    assert (result.input_tokens, result.output_tokens) == (1200, 300)
    assert result.latency_ms >= 0


def test_claude_without_server_fallback_uses_the_plain_endpoint():
    fake = FakeAnthropic(claude_response())
    ClaudeClient(settings(server_fallback=False), sdk_client=fake).generate("S", "U")
    assert len(fake.messages.calls) == 1 and not fake.beta.messages.calls
    assert "betas" not in fake.messages.calls[0]


def test_claude_temperature_is_sent_only_when_configured():
    fake = FakeAnthropic(claude_response())
    ClaudeClient(settings(temperature=0.2, server_fallback=False), sdk_client=fake).generate(
        "S", "U"
    )
    assert fake.messages.calls[0]["extra_body"] == {"temperature": 0.2}


def test_claude_reports_the_model_that_answered():
    fake = FakeAnthropic(claude_response(model="claude-opus-4-8"))  # served by the fallback model
    assert ClaudeClient(settings(), sdk_client=fake).generate("S", "U").model == "claude-opus-4-8"


@pytest.mark.parametrize("stop_reason, kind", [("refusal", "refusal"), ("max_tokens", "truncated")])
def test_claude_refusal_and_truncation_are_errors(stop_reason, kind):
    fake = FakeAnthropic(claude_response(stop_reason=stop_reason))
    with pytest.raises(LLMError) as info:
        ClaudeClient(settings(), sdk_client=fake).generate("S", "U")
    assert info.value.kind == kind


def test_claude_empty_answer_is_an_error():
    fake = FakeAnthropic(claude_response(text="   "))
    with pytest.raises(LLMError) as info:
        ClaudeClient(settings(), sdk_client=fake).generate("S", "U")
    assert info.value.kind == "empty"


REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(
    "exc, kind",
    [
        (anthropic.APITimeoutError(request=REQUEST), "timeout"),
        (anthropic.APIConnectionError(request=REQUEST), "connection"),
        (
            anthropic.RateLimitError(
                "rate limited", response=httpx2.Response(429, request=REQUEST), body=None
            ),
            "rate_limit",
        ),
        (
            anthropic.InternalServerError(
                "server error", response=httpx2.Response(500, request=REQUEST), body=None
            ),
            "http_500",
        ),
    ],
)
def test_claude_api_failures_become_llm_errors(exc, kind):
    fake = FakeAnthropic(exc=exc)
    with pytest.raises(LLMError) as info:
        ClaudeClient(settings(), sdk_client=fake).generate("S", "U")
    assert info.value.kind == kind
    assert info.value.model == "claude-opus-5-5"


# --- Gemini --------------------------------------------------------------------------------------


class FakeGenai:
    """Stands in for google.genai.Client: .models.generate_content(...)."""

    def __init__(self, text='{"a": 1}', exc=None):
        self.calls = []
        self._text, self._exc = text, exc
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self._exc is not None:
            raise self._exc
        return SimpleNamespace(
            text=self._text,
            model_version=model,
            usage_metadata=SimpleNamespace(prompt_token_count=900, candidates_token_count=200),
        )


def gemini_settings(**overrides) -> ProviderSettings:
    base = dict(model="gemini-test-model", temperature=0.2, max_tokens=4096, timeout_s=120)
    return ProviderSettings(**{**base, **overrides})


def test_gemini_request_is_built_from_config():
    fake = FakeGenai()
    result = GeminiClient(gemini_settings(), sdk_client=fake).generate(
        "SYS", "USER", json_mode=True
    )
    (call,) = fake.calls
    assert call["model"] == "gemini-test-model" and call["contents"] == "USER"
    config = call["config"]
    assert config.system_instruction == "SYS"
    assert config.temperature == 0.2
    assert config.max_output_tokens == 4096
    assert config.response_mime_type == "application/json"
    assert result.text == '{"a": 1}' and (result.input_tokens, result.output_tokens) == (900, 200)


def test_gemini_needs_a_model_name():
    with pytest.raises(ValueError, match="model"):
        GeminiClient(gemini_settings(model=None), sdk_client=FakeGenai())


def test_gemini_blocked_answer_is_an_error():
    with pytest.raises(LLMError) as info:
        GeminiClient(gemini_settings(), sdk_client=FakeGenai(text=None)).generate("S", "U")
    assert info.value.kind == "empty"


def test_gemini_api_failure_is_an_error():
    from google.genai import errors

    exc = errors.ServerError(503, {"error": {"message": "unavailable"}})
    with pytest.raises(LLMError) as info:
        GeminiClient(gemini_settings(), sdk_client=FakeGenai(exc=exc)).generate("S", "U")
    assert info.value.kind == "http_503"


# --- choosing the provider from LLM_PROVIDER --------------------------------------------------


def test_no_provider_means_no_llm(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert client_from_env() is None
    monkeypatch.setenv("LLM_PROVIDER", "")
    assert client_from_env() is None


def test_claude_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    # The library needs no key to build the client (no request is sent), so none is set here.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert isinstance(client_from_env(), ClaudeClient)


def test_gemini_provider_refuses_without_a_model_name(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    config = load_llm_config()
    gemini = config.providers["gemini"].model_copy(update={"model": None})
    no_model = config.model_copy(update={"providers": {**config.providers, "gemini": gemini}})
    with pytest.raises(ValueError, match="model"):
        client_from_env(no_model)


def test_gemini_has_a_model_name_configured():
    assert load_llm_config().providers["gemini"].model


def test_unknown_provider_is_an_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gpt")
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        client_from_env()


# --- tool calling (F17, §8.3 loop) -------------------------------------------------------------

from backend.genai.client import ToolCall, ToolResult, ToolSpec, ToolTurn  # noqa: E402

SPEC = ToolSpec(
    "get_latest",
    "Most recent reading, verdict and WQI.",
    {
        "type": "object",
        "properties": {"device_id": {"type": "string", "enum": ["jd-node-01"]}},
        "required": ["device_id"],
        "additionalProperties": False,
    },
)


def tool_use_response():
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(
                type="tool_use", id="toolu_1", name="get_latest", input={"device_id": "jd-node-01"}
            ),
        ],
        stop_reason="tool_use",
        model="claude-opus-5-5",
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )


def test_claude_tools_are_strict_and_tool_calls_are_parsed():
    fake = FakeAnthropic(tool_use_response())
    result = ClaudeClient(settings(server_fallback=False), sdk_client=fake).generate(
        "S", "Is the water okay?", tools=[SPEC]
    )
    (call,) = fake.messages.calls
    (tool,) = call["tools"]
    assert tool == {
        "name": "get_latest",
        "description": SPEC.description,
        "input_schema": SPEC.parameters,
        "strict": True,
    }
    assert result.text == "" and result.tool_calls == (
        ToolCall("toolu_1", "get_latest", {"device_id": "jd-node-01"}),
    )
    assert result.raw is fake.messages.response.content  # replayed unchanged next turn


def test_claude_replays_the_assistant_turn_and_sends_tool_results():
    fake = FakeAnthropic(claude_response(text="pH is 7.5."))
    raw = tool_use_response().content
    turn = ToolTurn(raw, (ToolResult("toolu_1", "get_latest", '{"ph": 7.5}', False),))
    ClaudeClient(settings(server_fallback=False), sdk_client=fake).generate(
        "S", "Q", tools=[SPEC], turns=[turn]
    )
    messages = fake.messages.calls[0]["messages"]
    assert messages[0] == {"role": "user", "content": "Q"}
    assert messages[1] == {"role": "assistant", "content": raw}  # thinking blocks kept
    assert messages[2] == {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": "toolu_1",
                "content": '{"ph": 7.5}',
                "is_error": False,
            }
        ],
    }


def test_gemini_function_calling():
    from google.genai import types

    fake = FakeGenai(text=None)
    response = SimpleNamespace(
        text=None,
        function_calls=[
            SimpleNamespace(id="c1", name="get_latest", args={"device_id": "jd-node-01"})
        ],
        candidates=[SimpleNamespace(content="RAW-MODEL-CONTENT")],
        usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1),
        model_version="gemini-test-model",
    )
    fake.models = SimpleNamespace(
        generate_content=lambda **kw: (fake.calls.append(kw), response)[1]
    )
    client = GeminiClient(gemini_settings(), sdk_client=fake)
    result = client.generate("S", "Q", tools=[SPEC])
    config = fake.calls[0]["config"]
    (declaration,) = config.tools[0].function_declarations
    assert (
        declaration.name == "get_latest" and declaration.parameters_json_schema == SPEC.parameters
    )
    assert config.automatic_function_calling.disable is True
    assert result.tool_calls == (ToolCall("c1", "get_latest", {"device_id": "jd-node-01"}),)
    assert result.raw == "RAW-MODEL-CONTENT"

    turn = ToolTurn("RAW-MODEL-CONTENT", (ToolResult("c1", "get_latest", '{"ph": 7.5}', False),))
    client.generate("S", "Q", tools=[SPEC], turns=[turn])
    contents = fake.calls[1]["contents"]
    assert contents[1] == "RAW-MODEL-CONTENT"
    part = contents[2].parts[0]
    assert isinstance(part, types.Part) and part.function_response.name == "get_latest"
