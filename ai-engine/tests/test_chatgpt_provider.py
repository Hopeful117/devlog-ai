from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
import httpx

from app.prompts.insight import InsightPromptBuilder
from app.providers.chatgpt import ChatGptProviderError, OpenAiChatGptProvider
from app.providers.base import GenerationPolicy, Prompt, PromptTraceability
from app.providers.base import OutputAllowanceError, effective_output_tokens
from app.schemas.insight import InsightGenerationOutput
from app.schemas.story_context_investigation import InvestigationDecisionResponse
from tests.intent_fixtures import prompt_request
from pydantic import BaseModel


@pytest.mark.parametrize("local_ceiling", [0, 255, 32_769, True])
def test_story_context_rejects_invalid_local_output_ceiling(local_ceiling):
    request = SimpleNamespace(
        intent_id="engineering-story-context-analysis",
        generation_parameters={"maxOutputTokens": 8_192},
        traceability=SimpleNamespace(ai_task_id="task-1"),
        evaluation_budget=None,
    )

    with pytest.raises(OutputAllowanceError, match="local output ceiling is invalid"):
        effective_output_tokens(request, local_ceiling)


@pytest.mark.asyncio
async def test_chatgpt_oauth_does_not_masquerade_as_embedding_provider():
    provider = OpenAiChatGptProvider(
        resolver=None, endpoint="https://api.openai.com/v1/responses",
        model="test", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    with pytest.raises(ChatGptProviderError, match="does not provide an embeddings operation"):
        await provider.embed(["text"], "text-embedding-3-small")


class StreamResponse:
    status_code = 200

    def raise_for_status(self):
        return None

    async def aiter_lines(self):
        for line in (
            "event: response.output_text.delta",
            'data: {"delta":"{\\"ok\\":true}"}',
            "",
            "event: response.completed",
            'data: {"type":"response.completed"}',
            "",
        ):
            yield line


class StreamContext:
    async def __aenter__(self):
        return StreamResponse()

    async def __aexit__(self, *_):
        return False


class FakeClient:
    last_headers = None

    def __init__(self, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    def stream(self, method, url, *, headers, json):
        self.last_headers = headers
        FakeClient.last_headers = headers
        return StreamContext()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("authorized_tokens", "local_ceiling", "expected_tokens"),
    [(8_192, 2_500, 2_500), (2_500, 8_192, 2_500)],
)
async def test_story_context_provider_request_uses_the_strictest_limit(
    monkeypatch, caplog, authorized_tokens, local_ceiling, expected_tokens
):
    caplog.set_level("INFO", logger="app.providers.base")
    class Resolver:
        def resolve_for_task(self, _task_id, _provider):
            return SimpleNamespace(
                access_token="fixture-token", access_token_expires_at=None,
                scopes=["openid", "profile", "email"],
            )

    class Output(BaseModel):
        ok: bool

    provider = OpenAiChatGptProvider(
        resolver=Resolver(), endpoint="https://api.openai.com/v1/responses",
        model="fixture-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=local_ceiling,
    )
    captured = {}

    async def fake_stream(_token, body, _prompt, _timeout=None):
        captured["max_output_tokens"] = body["max_output_tokens"]
        provider._last_usage = {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}
        return '{"ok":true}'

    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda _scopes: True)
    monkeypatch.setattr(provider, "_stream", fake_stream)
    prompt = Prompt(
        prompt_id="prompt", prompt_version="v1",
        intent_id="engineering-story-context-analysis", intent_version="v1",
        system_message="system", user_message="user",
        expected_output_schema={"type": "object"},
        generation_policy=GenerationPolicy(1, 100),
        traceability=PromptTraceability(
            request_id="request", correlation_id="correlation", ai_task_id="00000000-0000-0000-0000-000000000001",
            analysis_id="analysis", intent_id="engineering-story-context-analysis", intent_version="v1",
            context_digest="digest", analysis_context_id=None, profile_id=None, profile_version=None,
        ),
        content_digest="digest",
        generation_parameters={"maxOutputTokens": authorized_tokens},
        model_identifier="fixture-model",
    )

    await provider.generate_structured_with_trace(prompt, Output)

    assert captured["max_output_tokens"] == expected_tokens
    resolved = next(
        record for record in caplog.records
        if getattr(record, "event", None) == "story_context_output_allowance_resolved"
    )
    assert resolved.effectiveOutputTokens == expected_tokens
    assert resolved.authorizedOutputTokens == authorized_tokens


@pytest.mark.asyncio
async def test_stream_requires_completed_event(monkeypatch):
    monkeypatch.setattr("app.providers.chatgpt.httpx.AsyncClient", FakeClient)
    provider = OpenAiChatGptProvider(
        resolver=None, endpoint="https://api.openai.com/v1/responses",
        model="test", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    request = InsightPromptBuilder().build(prompt_request())
    assert await provider._stream("fixture-token", {"store": False}, request) == '{"ok":true}'
    assert FakeClient.last_headers["Authorization"] == "Bearer fixture-token"


@pytest.mark.asyncio
async def test_stream_records_completed_usage(monkeypatch):
    class UsageResponse(StreamResponse):
        async def aiter_lines(self):
            for line in (
                'data: {"type":"response.output_text.delta","delta":"{\\"ok\\":true}"}',
                "",
                'data: {"type":"response.completed","response":{"usage":{"input_tokens":12,"output_tokens":7,"total_tokens":19,"output_tokens_details":{"reasoning_tokens":5}}}}',
                "",
            ):
                yield line

    class UsageContext(StreamContext):
        async def __aenter__(self):
            return UsageResponse()

    class UsageClient(FakeClient):
        def stream(self, method, url, *, headers, json):
            return UsageContext()

    monkeypatch.setattr("app.providers.chatgpt.httpx.AsyncClient", UsageClient)
    provider = OpenAiChatGptProvider(
        resolver=None, endpoint="https://api.openai.com/v1/responses",
        model="test", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    request = InsightPromptBuilder().build(prompt_request())
    assert await provider._stream("fixture-token", {"store": False}, request) == '{"ok":true}'
    assert provider._last_usage == {
        "input_tokens": 12,
        "output_tokens": 7,
        "total_tokens": 19,
        "reasoning_tokens": 5,
    }


def test_root_union_schema_is_wrapped_for_responses_api() -> None:
    schema, wrapped = OpenAiChatGptProvider._provider_schema(InvestigationDecisionResponse)

    assert wrapped is True
    assert schema["type"] == "object"
    assert schema["required"] == ["root"]
    assert schema["additionalProperties"] is False
    assert "oneOf" not in json.dumps(schema)


@pytest.mark.asyncio
async def test_stream_reports_bounded_incomplete_reason(monkeypatch):
    class IncompleteResponse(StreamResponse):
        async def aiter_lines(self):
            for line in (
                'data: {"type":"response.incomplete","response":{"incomplete_details":{"reason":"max_output_tokens"}}}',
                "",
            ):
                yield line

    class IncompleteContext(StreamContext):
        async def __aenter__(self):
            return IncompleteResponse()

    class IncompleteClient(FakeClient):
        def stream(self, method, url, *, headers, json):
            return IncompleteContext()

    monkeypatch.setattr("app.providers.chatgpt.httpx.AsyncClient", IncompleteClient)
    provider = OpenAiChatGptProvider(
        resolver=None, endpoint="https://api.openai.com/v1/responses",
        model="test", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    with pytest.raises(ChatGptProviderError, match="reason=max_output_tokens") as captured:
        request = InsightPromptBuilder().build(prompt_request())
        await provider._stream("fixture-token", {"store": False}, request)

    assert captured.value.failure_category == "PROVIDER_INCOMPLETE"
    assert captured.value.failure_code == "PROVIDER_INCOMPLETE_RESPONSE"


def test_provider_failed_event_is_not_classified_as_incomplete():
    error = ChatGptProviderError(
        "ChatGPT provider request failed",
        status="RESPONSE.FAILED",
        reason="server_error",
    )

    assert error.failure_category == "PROVIDER_ERROR"
    assert error.failure_code == "PROVIDER_ERROR"


@pytest.mark.asyncio
async def test_provider_uses_core_authorized_model_and_output_limit(monkeypatch, caplog):
    caplog.set_level("INFO")
    captured: dict[str, object] = {}

    class Resolver:
        def resolve_for_task(self, task_id, provider):
            return SimpleNamespace(
                access_token="fixture-token",
                access_token_expires_at=None,
                scopes=["openid", "profile", "email"],
            )

    provider = OpenAiChatGptProvider(
        resolver=Resolver(), endpoint="https://api.openai.com/v1/responses",
        model="configured-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    async def fake_stream(access_token, body, request, timeout_seconds=None):
        captured.update(body)
        return '{"proposals": []}'

    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda scopes: True)
    monkeypatch.setattr(provider, "_stream", fake_stream)
    request = replace(
        InsightPromptBuilder().build(prompt_request()),
        model_identifier="authorized-model",
        generation_parameters={"maxOutputTokens": 4096},
    )

    await provider.generate_structured(request, InsightGenerationOutput)

    assert captured["model"] == "authorized-model"
    assert captured["max_output_tokens"] == 4096
    allowance_events = [
        record for record in caplog.records
        if getattr(record, "event", None) == "provider_request_output_allowance"
    ]
    assert allowance_events
    assert allowance_events[-1].taskId == request.traceability.ai_task_id
    assert allowance_events[-1].effectiveOutputTokens == 4096


@pytest.mark.asyncio
async def test_story_context_provider_applies_investigation_remaining_output_cap(monkeypatch):
    captured: dict[str, object] = {}

    class Resolver:
        def resolve_for_task(self, task_id, provider):
            return SimpleNamespace(
                access_token="fixture-token",
                access_token_expires_at=None,
                scopes=["openid", "profile", "email"],
            )

    provider = OpenAiChatGptProvider(
        resolver=Resolver(), endpoint="https://api.openai.com/v1/responses",
        model="configured-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    async def fake_stream(access_token, body, request, timeout_seconds=None):
        captured.update(body)
        return '{"proposals": []}'

    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda scopes: True)
    monkeypatch.setattr(provider, "_stream", fake_stream)
    request = replace(
        InsightPromptBuilder().build(prompt_request()),
        intent_id="engineering-story-context-analysis",
        generation_parameters={
            "maxOutputTokens": 8192,
            "investigationRemainingOutputTokens": 900,
        },
    )

    await provider.generate_structured(request, InsightGenerationOutput)

    assert captured["max_output_tokens"] == 900


@pytest.mark.asyncio
async def test_story_context_rejects_missing_core_output_allowance(monkeypatch):
    class Resolver:
        def resolve_for_task(self, task_id, provider):
            return SimpleNamespace(
                access_token="fixture-token",
                access_token_expires_at=None,
                scopes=["openid", "profile", "email"],
            )

    provider = OpenAiChatGptProvider(
        resolver=Resolver(), endpoint="https://api.openai.com/v1/responses",
        model="configured-model", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )
    monkeypatch.setattr("app.providers.chatgpt.required_scopes_granted", lambda scopes: True)
    request = replace(
        InsightPromptBuilder().build(prompt_request()),
        intent_id="engineering-story-context-analysis",
        generation_parameters={},
    )

    with pytest.raises(ValueError, match="not authorized by Core"):
        await provider.generate_structured(request, InsightGenerationOutput)


def test_provider_error_message_is_bounded() -> None:
    response = httpx.Response(
        400,
        json={"error": {"code": "invalid_request_error", "type": "invalid_request"}},
    )

    message = OpenAiChatGptProvider._provider_error_message(400, response)

    assert message == (
        "ChatGPT provider request failed "
        "(HTTP 400; code=invalid_request_error, type=invalid_request)"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(("usage_json", "expected"), [
    (
        ',"usage":{"input_tokens":12,"output_tokens":2500,"total_tokens":2512,'
        '"output_tokens_details":{"reasoning_tokens":400}}',
        {"input_tokens": 12, "output_tokens": 2500, "total_tokens": 2512, "reasoning_tokens": 400},
    ),
    ("", None),
])
async def test_incomplete_response_carries_token_counts_when_sent(monkeypatch, usage_json, expected):
    event = (
        'data: {"type":"response.incomplete","response":'
        '{"incomplete_details":{"reason":"max_output_tokens"}' + usage_json + "}}"
    )

    class IncompleteResponse(StreamResponse):
        async def aiter_lines(self):
            for line in (event, ""):
                yield line

    class IncompleteContext(StreamContext):
        async def __aenter__(self):
            return IncompleteResponse()

    class IncompleteClient(FakeClient):
        def stream(self, method, url, *, headers, json):
            return IncompleteContext()

    monkeypatch.setattr("app.providers.chatgpt.httpx.AsyncClient", IncompleteClient)
    provider = OpenAiChatGptProvider(
        resolver=None, endpoint="https://api.openai.com/v1/responses",
        model="test", timeout_seconds=1, token_endpoint=None,
        client_id=None, resource=None, max_output_tokens=2000,
    )

    with pytest.raises(ChatGptProviderError) as captured:
        request = InsightPromptBuilder().build(prompt_request())
        await provider._stream("fixture-token", {"store": False}, request)

    assert captured.value.usage == expected
    assert captured.value.failure_category == "PROVIDER_INCOMPLETE"


def test_story_context_ceiling_replaces_the_general_ceiling_only_for_story_context():
    from app.providers.base import effective_output_tokens

    def prompt(intent):
        return SimpleNamespace(
            generation_parameters={"maxOutputTokens": 6_000}, intent_id=intent,
            traceability=SimpleNamespace(ai_task_id="task"), evaluation_budget=None,
        )

    story = prompt("engineering-story-context-analysis")
    assert effective_output_tokens(story, 2_500, 32_768) == 6_000
    assert effective_output_tokens(story, 2_500, 4_000) == 4_000
    assert effective_output_tokens(story, 2_500) == 2_500
    other = prompt("another-intent")
    assert effective_output_tokens(other, 2_500, 32_768) == effective_output_tokens(other, 2_500)
