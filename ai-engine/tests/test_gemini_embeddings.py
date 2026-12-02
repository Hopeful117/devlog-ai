from __future__ import annotations

import json

import httpx
import pytest

from app.providers.gemini_embeddings import (
    GEMINI_EMBED_CONTENT_URL,
    MAX_PROVIDER_RESPONSE_BYTES,
    GeminiEmbeddingProvider,
)
from app.schemas.embedding import EmbeddingRequest, EmbeddingRole
from app.services.embedding_service import EmbeddingProviderError, EmbeddingService

API_KEY = "test-gemini-key"


def _success_payload(value: float = 0.25, token_count: int = 17) -> dict[str, object]:
    return {
        "embedding": {"values": [value] * 1536},
        "usageMetadata": {"promptTokenCount": token_count},
    }


def _provider(handler) -> tuple[GeminiEmbeddingProvider, httpx.AsyncClient]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return (
        GeminiEmbeddingProvider(
            api_key=API_KEY,
            timeout_seconds=1,
            http_client=client,
        ),
        client,
    )


@pytest.mark.asyncio
async def test_gemini_document_and_query_roles_use_distinct_rest_format_and_vectors() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        index = len(requests)
        return httpx.Response(200, json=_success_payload(float(index) / 10))

    provider, client = _provider(handler)
    service = EmbeddingService(provider)
    try:
        documents = await service.embed(
            EmbeddingRequest(
                texts=["ADR title and body", "Second ADR"],
                model="gemini-embedding-2",
                role=EmbeddingRole.DOCUMENT,
            )
        )
        query = await service.embed(
            EmbeddingRequest(
                texts=["why is the retrieval contract bounded?"],
                model="gemini-embedding-2",
                role=EmbeddingRole.QUERY,
            )
        )
    finally:
        await client.aclose()

    assert len(requests) == 3
    assert all(request.method == "POST" for request in requests)
    assert all(str(request.url) == GEMINI_EMBED_CONTENT_URL for request in requests)
    assert all(request.headers["x-goog-api-key"] == API_KEY for request in requests)
    bodies = [json.loads(request.content) for request in requests]
    assert bodies[0]["model"] == "models/gemini-embedding-2"
    assert bodies[0]["content"]["parts"][0]["text"] == (
        "title: none | text: ADR title and body"
    )
    assert bodies[1]["content"]["parts"][0]["text"] == "title: none | text: Second ADR"
    assert bodies[2]["content"]["parts"][0]["text"] == (
        "task: search result | query: why is the retrieval contract bounded?"
    )
    assert all(
        body["embedContentConfig"] == {
            "outputDimensionality": 1536,
            "autoTruncate": False,
        }
        for body in bodies
    )
    assert len(documents.embeddings) == 2
    assert documents.embeddings[0] != documents.embeddings[1]
    assert len(query.embeddings) == 1
    assert documents.configured_provider == "gemini"
    assert documents.requested_model == "gemini-embedding-2"
    assert documents.resolved_model == "models/gemini-embedding-2"
    assert documents.provider_declared_model is None
    assert documents.identity_provenance == "REQUEST_TARGET"
    assert documents.dimensions == 1536
    assert documents.vector_space_id == (
        "gemini:models/gemini-embedding-2:1536:asymmetric-search-text-v1"
    )
    assert documents.vector_space_profile == "asymmetric-search-text-v1"
    assert query.vector_space_profile == documents.vector_space_profile
    assert query.configured_provider == documents.configured_provider
    assert query.resolved_model == documents.resolved_model


# Golden pin (Story 0268, D2): the role transformations below define the
# vector-space profile. Changing a transformation without bumping
# GEMINI_VECTOR_SPACE_PROFILE silently mixes incompatible vectors; update the
# expected profile and the transformations together, never one alone.
_GOLDEN_PROFILE_TRANSFORMATIONS = {
    "asymmetric-search-text-v1": {
        EmbeddingRole.DOCUMENT: "title: none | text: {text}",
        EmbeddingRole.QUERY: "task: search result | query: {text}",
    },
}


def test_gemini_role_transformations_are_pinned_to_vector_space_profile() -> None:
    from app.providers.gemini_embeddings import GEMINI_VECTOR_SPACE_PROFILE, _prepare_text

    assert GEMINI_VECTOR_SPACE_PROFILE in _GOLDEN_PROFILE_TRANSFORMATIONS
    expected = _GOLDEN_PROFILE_TRANSFORMATIONS[GEMINI_VECTOR_SPACE_PROFILE]
    assert set(expected) == set(EmbeddingRole)
    for role, template in expected.items():
        assert _prepare_text("sample", role) == template.format(text="sample")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model", "role", "code"),
    [
        ("not-gemini-embedding-2", EmbeddingRole.DOCUMENT, "REQUESTED_MODEL_NOT_SUPPORTED"),
        ("gemini-embedding-2", None, "EXPLICIT_RETRIEVAL_ROLE_REQUIRED"),
    ],
)
async def test_invalid_model_or_missing_role_fails_before_http(
    model: str, role: EmbeddingRole | None, code: str
) -> None:
    requests = 0

    async def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(500)

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(["text"], model, role)
    finally:
        await client.aclose()
    assert error.value.code == code
    assert requests == 0


@pytest.mark.asyncio
async def test_oversized_provider_token_usage_is_rejected() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_success_payload(token_count=8193))

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(
                ["large input"], "gemini-embedding-2", EmbeddingRole.DOCUMENT
            )
    finally:
        await client.aclose()
    assert error.value.category == "INVALID_PROVIDER_RESPONSE"
    assert error.value.code == "INPUT_LIMIT_EXCEEDED"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({}, "MISSING_EMBEDDING"),
        ({"embedding": {"values": [0.1]}}, "INVALID_EMBEDDING_DIMENSIONS"),
        (
            {"embedding": {"values": [float("nan")] * 1536}},
            "INVALID_EMBEDDING_VALUES",
        ),
        (
            {"embedding": {"values": [0.1] * 1536}, "usageMetadata": {"promptTokenCount": -1}},
            "INVALID_PROMPT_TOKEN_COUNT",
        ),
    ],
)
async def test_invalid_provider_responses_fail_closed(payload: dict[str, object], code: str) -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps(payload, allow_nan=True).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(
                ["text"], "gemini-embedding-2", EmbeddingRole.QUERY
            )
    finally:
        await client.aclose()
    assert error.value.category == "INVALID_PROVIDER_RESPONSE"
    assert error.value.code == code


@pytest.mark.asyncio
async def test_malformed_provider_json_is_normalized_without_echoing_body() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=f"invalid payload containing {API_KEY} and private text".encode(),
            headers={"Content-Type": "application/json"},
        )

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(
                ["private text"], "gemini-embedding-2", EmbeddingRole.QUERY
            )
    finally:
        await client.aclose()
    assert error.value.code == "MALFORMED_PROVIDER_JSON"
    assert API_KEY not in str(error.value)
    assert "private text" not in str(error.value)


@pytest.mark.asyncio
async def test_oversized_provider_response_is_rejected_with_bounded_read() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"x" * (MAX_PROVIDER_RESPONSE_BYTES + 1),
        )

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(
                ["text"], "gemini-embedding-2", EmbeddingRole.QUERY
            )
    finally:
        await client.aclose()
    assert error.value.code == "PROVIDER_RESPONSE_TOO_LARGE"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "google_status", "category", "safe_code"),
    [
        (429, "RESOURCE_EXHAUSTED", "QUOTA_RATE_LIMIT", "RESOURCE_EXHAUSTED"),
        (401, "UNAUTHENTICATED", "AUTHENTICATION", "UNAUTHENTICATED"),
        (403, "PERMISSION_DENIED", "AUTHENTICATION", "PERMISSION_DENIED"),
        (400, "INVALID_ARGUMENT", "INVALID_INPUT", "INVALID_ARGUMENT"),
        (503, "UNAVAILABLE", "TRANSIENT", "UNAVAILABLE"),
    ],
)
async def test_google_structured_errors_are_normalized_without_raw_body(
    status: int, google_status: str, category: str, safe_code: str
) -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status,
            headers={"Retry-After": "12"},
            json={
                "error": {
                    "code": status,
                    "status": google_status,
                    "message": f"unsafe request text {API_KEY}",
                }
            },
        )

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(
                ["private text"], "gemini-embedding-2", EmbeddingRole.DOCUMENT
            )
    finally:
        await client.aclose()
    assert error.value.category == category
    assert error.value.code == safe_code
    assert API_KEY not in str(error.value)
    assert "private text" not in str(error.value)
    if category in {"QUOTA_RATE_LIMIT", "TRANSIENT"}:
        assert error.value.retry_after_seconds == 12


@pytest.mark.asyncio
@pytest.mark.parametrize("retry_after", ["-1", "86401", "NaN", "inf", "malformed"])
async def test_invalid_retry_after_is_not_clamped_or_treated_as_provider_timing(
    retry_after: str,
) -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"Retry-After": retry_after},
            json={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}},
        )

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(
                ["text"], "gemini-embedding-2", EmbeddingRole.QUERY
            )
    finally:
        await client.aclose()
    assert error.value.category == "QUOTA_RATE_LIMIT"
    assert error.value.retry_after_seconds is None


@pytest.mark.asyncio
async def test_provider_timeout_is_normalized_as_transient() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout includes private text", request=request)

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(
                ["private text"], "gemini-embedding-2", EmbeddingRole.DOCUMENT
            )
    finally:
        await client.aclose()
    assert error.value.category == "TRANSIENT"
    assert error.value.code == "PROVIDER_TIMEOUT"
    assert "private text" not in str(error.value)


@pytest.mark.asyncio
async def test_embedding_service_rejects_cardinality_and_non_finite_vectors() -> None:
    class InvalidProvider:
        provider_name = "test"

        async def embed(self, texts: list[str], model: str) -> list[list[float]]:
            return [[float("inf")] * 1536]

    service = EmbeddingService(InvalidProvider())
    with pytest.raises(EmbeddingProviderError, match="INVALID_PROVIDER_RESPONSE"):
        await service.embed(
            EmbeddingRequest(
                texts=["one", "two"], model="test-model", role=EmbeddingRole.DOCUMENT
            )
        )


# --- Story 0270 Phase A5-D1: retry delay from the 429 body (google.rpc.RetryInfo) ---

def _quota_body(retry_delay: object) -> dict[str, object]:
    return {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": []},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay},
    ]}}


async def _quota_error(headers: dict[str, str], body: dict[str, object]) -> EmbeddingProviderError:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers=headers, json=body)

    provider, client = _provider(handler)
    try:
        with pytest.raises(EmbeddingProviderError) as error:
            await provider.embed_with_metadata(["text"], "gemini-embedding-2", EmbeddingRole.DOCUMENT)
    finally:
        await client.aclose()
    assert error.value.category == "QUOTA_RATE_LIMIT"
    return error.value


@pytest.mark.asyncio
@pytest.mark.parametrize(("delay", "expected"), [("33s", 33.0), ("0.5s", 0.5), ("0s", 0.0), ("86400s", 86400.0)])
async def test_body_retry_info_supplies_the_retry_delay(delay: str, expected: float) -> None:
    error = await _quota_error({}, _quota_body(delay))
    assert error.retry_after_seconds == pytest.approx(expected)


@pytest.mark.asyncio
async def test_retry_after_header_takes_precedence_over_body() -> None:
    error = await _quota_error({"Retry-After": "12"}, _quota_body("33s"))
    assert error.retry_after_seconds == 12


@pytest.mark.asyncio
@pytest.mark.parametrize("delay", ["-5s", "86401s", "33", "abc", "1.2.3s", 33, None, ""])
async def test_malformed_or_out_of_range_body_delay_is_ignored(delay: object) -> None:
    error = await _quota_error({}, _quota_body(delay))
    assert error.retry_after_seconds is None


@pytest.mark.asyncio
async def test_missing_retry_info_keeps_no_delay() -> None:
    error = await _quota_error({}, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
                                              "details": [{"@type": "type.googleapis.com/google.rpc.Help"}]}})
    assert error.retry_after_seconds is None


@pytest.mark.asyncio
async def test_body_retry_info_is_ignored_when_header_is_invalid_but_body_valid() -> None:
    error = await _quota_error({"Retry-After": "not-a-number"}, _quota_body("7s"))
    assert error.retry_after_seconds == 7
