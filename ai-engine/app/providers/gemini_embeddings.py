from __future__ import annotations

import json
import math
import re
from typing import Any

import httpx

from app.providers.embedding_result import ProviderEmbeddingResult
from app.schemas.embedding import EmbeddingRole
from app.services.embedding_service import EmbeddingProviderError

GEMINI_EMBEDDING_MODEL = "gemini-embedding-2"
GEMINI_RESOLVED_MODEL = "models/gemini-embedding-2"
GEMINI_DIMENSIONS = 1536
# Names the DOCUMENT/QUERY input transformations in _prepare_text. Any change
# to those transformations must bump this version (Story 0268, D2).
GEMINI_VECTOR_SPACE_PROFILE = "asymmetric-search-text-v1"
GEMINI_MAX_INPUT_TOKENS = 8192
MAX_PROVIDER_RESPONSE_BYTES = 256 * 1024
GEMINI_EMBED_CONTENT_URL = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-embedding-2:embedContent"
)


class GeminiEmbeddingProvider:
    """Stateless REST adapter for Gemini Embedding 2.

    The adapter intentionally does not probe the provider at construction.
    """

    def __init__(
        self,
        *,
        api_key: str,
        timeout_seconds: float,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("A dedicated embedding API key is required")
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._http_client = http_client

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def embedding_model_identifier(self) -> str:
        return GEMINI_EMBEDDING_MODEL

    async def embed(self, texts: list[str], model: str) -> list[list[float]]:
        raise EmbeddingProviderError(
            "INVALID_INPUT", "EXPLICIT_RETRIEVAL_ROLE_REQUIRED", status_code=422
        )

    async def embed_with_metadata(
        self,
        texts: list[str],
        model: str,
        role: EmbeddingRole | None,
    ) -> ProviderEmbeddingResult:
        if model != GEMINI_EMBEDDING_MODEL:
            raise EmbeddingProviderError(
                "INVALID_INPUT", "REQUESTED_MODEL_NOT_SUPPORTED", status_code=422
            )
        if role is None:
            raise EmbeddingProviderError(
                "INVALID_INPUT", "EXPLICIT_RETRIEVAL_ROLE_REQUIRED", status_code=422
            )
        if not texts or any(not isinstance(text, str) or not text.strip() for text in texts):
            raise EmbeddingProviderError(
                "INVALID_INPUT", "EMPTY_OR_INVALID_TEXT", status_code=422
            )

        if self._http_client is not None:
            vectors = await self._embed_all(self._http_client, texts, role)
        else:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                vectors = await self._embed_all(client, texts, role)

        return ProviderEmbeddingResult(
            embeddings=vectors,
            provider=self.provider_name,
            requested_model=model,
            resolved_model=GEMINI_RESOLVED_MODEL,
            provider_declared_model=None,
            identity_provenance="REQUEST_TARGET",
            vector_space_format=GEMINI_VECTOR_SPACE_PROFILE,
        )

    async def _embed_all(
        self,
        client: httpx.AsyncClient,
        texts: list[str],
        role: EmbeddingRole,
    ) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            response = await self._post_one(client, _prepare_text(text, role))
            vectors.append(_parse_embedding_response(response))
        return vectors

    async def _post_one(self, client: httpx.AsyncClient, text: str) -> dict[str, Any]:
        body = {
            "model": GEMINI_RESOLVED_MODEL,
            "content": {"parts": [{"text": text}]},
            "embedContentConfig": {
                "outputDimensionality": GEMINI_DIMENSIONS,
                "autoTruncate": False,
            },
        }
        try:
            async with client.stream(
                    "POST",
                    GEMINI_EMBED_CONTENT_URL,
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self._api_key,
                    },
                    json=body,
            ) as response:
                response_body = await _read_bounded_response(response)
                if response.is_error:
                    raise _provider_http_error(
                        response.status_code, response.headers, response_body
                    )
        except httpx.TimeoutException as error:
            raise EmbeddingProviderError(
                "TRANSIENT", "PROVIDER_TIMEOUT", status_code=503
            ) from error
        except httpx.HTTPError as error:
            raise EmbeddingProviderError(
                "TRANSIENT", "PROVIDER_NETWORK_ERROR", status_code=503
            ) from error

        try:
            payload = json.loads(response_body)
        except (ValueError, TypeError) as error:
            raise EmbeddingProviderError(
                "INVALID_PROVIDER_RESPONSE", "MALFORMED_PROVIDER_JSON",
                status_code=502,
            ) from error
        if not isinstance(payload, dict):
            raise EmbeddingProviderError(
                "INVALID_PROVIDER_RESPONSE", "PROVIDER_RESPONSE_NOT_OBJECT",
                status_code=502,
            )
        return payload


async def _read_bounded_response(response: httpx.Response) -> bytes:
    content_length = response.headers.get("Content-Length")
    if content_length:
        try:
            if int(content_length) > MAX_PROVIDER_RESPONSE_BYTES:
                raise EmbeddingProviderError(
                    "INVALID_PROVIDER_RESPONSE", "PROVIDER_RESPONSE_TOO_LARGE",
                    status_code=502,
                )
        except ValueError:
            pass

    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > MAX_PROVIDER_RESPONSE_BYTES:
            raise EmbeddingProviderError(
                "INVALID_PROVIDER_RESPONSE", "PROVIDER_RESPONSE_TOO_LARGE",
                status_code=502,
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _prepare_text(text: str, role: EmbeddingRole) -> str:
    if role == EmbeddingRole.DOCUMENT:
        return f"title: none | text: {text}"
    if role == EmbeddingRole.QUERY:
        return f"task: search result | query: {text}"
    raise EmbeddingProviderError(
        "INVALID_INPUT", "INVALID_RETRIEVAL_ROLE", status_code=422
    )


def _parse_embedding_response(payload: dict[str, Any]) -> list[float]:
    usage = payload.get("usageMetadata")
    if isinstance(usage, dict):
        token_count = usage.get("promptTokenCount")
        if token_count is not None:
            if isinstance(token_count, bool) or not isinstance(token_count, int) or token_count < 0:
                raise EmbeddingProviderError(
                    "INVALID_PROVIDER_RESPONSE", "INVALID_PROMPT_TOKEN_COUNT",
                    status_code=502,
                )
            if token_count > GEMINI_MAX_INPUT_TOKENS:
                raise EmbeddingProviderError(
                    "INVALID_PROVIDER_RESPONSE", "INPUT_LIMIT_EXCEEDED",
                    status_code=502,
                )

    embedding = payload.get("embedding")
    if not isinstance(embedding, dict):
        raise EmbeddingProviderError(
            "INVALID_PROVIDER_RESPONSE", "MISSING_EMBEDDING", status_code=502
        )
    values = embedding.get("values")
    if not isinstance(values, list) or len(values) != GEMINI_DIMENSIONS:
        raise EmbeddingProviderError(
            "INVALID_PROVIDER_RESPONSE", "INVALID_EMBEDDING_DIMENSIONS",
            status_code=502,
        )
    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        for value in values
    ):
        raise EmbeddingProviderError(
            "INVALID_PROVIDER_RESPONSE", "INVALID_EMBEDDING_VALUES",
            status_code=502,
        )
    return [float(value) for value in values]


_RETRY_DELAY = re.compile(r"^(\d+)(?:\.(\d{1,9}))?s$")


def _body_retry_delay(error: Any) -> float | None:
    """Delay from the first ``google.rpc.RetryInfo`` detail, within [0, 86400] s."""
    details = error.get("details") if isinstance(error, dict) else None
    if not isinstance(details, list):
        return None
    for detail in details:
        if not isinstance(detail, dict):
            continue
        kind = detail.get("@type")
        if not isinstance(kind, str) or not kind.endswith("google.rpc.RetryInfo"):
            continue
        raw = detail.get("retryDelay")
        match = _RETRY_DELAY.match(raw.strip()) if isinstance(raw, str) else None
        if match is None:
            return None
        seconds = int(match.group(1)) + (int(match.group(2).ljust(9, "0")) / 1e9 if match.group(2) else 0.0)
        return seconds if math.isfinite(seconds) and 0 <= seconds <= 86_400 else None
    return None


def _provider_http_error(
    status_code: int,
    headers: httpx.Headers,
    response_body: bytes,
) -> EmbeddingProviderError:
    code = "PROVIDER_HTTP_ERROR"
    error: Any = {}
    try:
        body = json.loads(response_body)
        error = body.get("error", {}) if isinstance(body, dict) else {}
        status = error.get("status")
        if isinstance(status, str) and status:
            code = status[:80]
        else:
            numeric_code = error.get("code")
            if isinstance(numeric_code, int):
                code = f"HTTP_{numeric_code}"
    except (ValueError, TypeError):
        pass

    retry_after: float | None = None
    raw_retry_after = headers.get("Retry-After")
    if raw_retry_after:
        try:
            parsed_retry_after = float(raw_retry_after)
            if math.isfinite(parsed_retry_after) and 0 <= parsed_retry_after <= 86_400:
                retry_after = parsed_retry_after
        except ValueError:
            retry_after = None
    if retry_after is None:
        # Story 0270 A5-D1: Google states the delay in the 429 body
        # (google.rpc.RetryInfo.retryDelay); the header still takes precedence.
        retry_after = _body_retry_delay(error)

    if status_code == 429 or code == "RESOURCE_EXHAUSTED":
        return EmbeddingProviderError(
            "QUOTA_RATE_LIMIT", code, status_code=429,
            retry_after_seconds=retry_after,
        )
    if status_code in {401, 403}:
        return EmbeddingProviderError(
            "AUTHENTICATION", code, status_code=401 if status_code == 401 else 403
        )
    if status_code >= 500:
        return EmbeddingProviderError(
            "TRANSIENT", code, status_code=503, retry_after_seconds=retry_after
        )
    return EmbeddingProviderError("INVALID_INPUT", code, status_code=422)
