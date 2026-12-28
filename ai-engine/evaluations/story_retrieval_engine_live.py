"""Story 0314: the real AI Engine for the local measurement, with counted and capped provider calls.

Two modes, and no default:

* ``--simulate`` answers every provider request inside the process. No network is used, vectors are
  bags of words and quota errors can be injected. It proves the mechanics, not the search quality.
* ``--key-file`` calls Gemini. The key is read here and is never printed, logged or stored.

Every outbound request is written to the counter file before it leaves, so a crash never hides a call.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

import httpx

CALL_CEILING = 1_100
DIMENSIONS = 1536


class CallCounter:
    def __init__(self, path: Path, ceiling: int = CALL_CEILING) -> None:
        self._path = path
        self._ceiling = ceiling
        self.state = {"calls": 0, "succeeded": 0, "failed": 0, "promptTokens": 0}
        if path.exists():
            self.state.update(json.loads(path.read_text()))

    def before_call(self) -> bool:
        """Whether one more request may leave the machine."""
        if self.state["calls"] >= self._ceiling:
            return False
        self._add("calls")
        return True

    def succeeded(self, payload: dict) -> None:
        tokens = (payload.get("usageMetadata") or {}).get("promptTokenCount")
        self.state["promptTokens"] += tokens if isinstance(tokens, int) else 0
        self._add("succeeded")

    def failed(self) -> None:
        self._add("failed")

    def _add(self, key: str) -> None:
        self.state[key] += 1
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state) + "\n")
        os.replace(temporary, self._path)


def simulated_vector(text: str) -> list[float]:
    vector = [0.0] * DIMENSIONS
    for word in re.findall(r"[^\W_]{3,}", text.lower()):
        vector[int.from_bytes(hashlib.sha256(word.encode()).digest()[:4]) % DIMENSIONS] += 1.0
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return [1.0] + vector[1:]
    return [value / norm for value in vector]


def simulated_transport(counter: CallCounter, quota_at: set[int], manual_quota_at: set[int]) -> httpx.MockTransport:
    """Refuses the numbered calls: with a short delay, or with none so that a manual resume is needed."""

    def answer(request: httpx.Request) -> httpx.Response:
        number = counter.state["calls"]
        if number in quota_at or number in manual_quota_at:
            details = [] if number in manual_quota_at else [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "2s"}]
            return httpx.Response(429, json={"error": {
                "code": 429, "status": "RESOURCE_EXHAUSTED", "details": details}})
        text = json.loads(request.content)["content"]["parts"][0]["text"]
        text = re.sub(r"^(title: none \| text|task: search result \| query): ", "", text)
        return httpx.Response(200, json={
            "embedding": {"values": simulated_vector(text)},
            "usageMetadata": {"promptTokenCount": len(text) // 4}})

    return httpx.MockTransport(answer)


def counted_provider(counter: CallCounter, transport: httpx.MockTransport | None):
    from app.providers.gemini_embeddings import GeminiEmbeddingProvider
    from app.services.embedding_service import EmbeddingProviderError

    class CountedGeminiEmbeddingProvider(GeminiEmbeddingProvider):
        def __init__(self, *, api_key: str, timeout_seconds: float) -> None:
            super().__init__(api_key=api_key, timeout_seconds=timeout_seconds, http_client=(
                httpx.AsyncClient(transport=transport) if transport else None))

        async def _post_one(self, client, text):
            if not counter.before_call():
                # No delay: Core suspends and waits for a manual resume instead of trying again.
                raise EmbeddingProviderError("QUOTA_RATE_LIMIT", "OUT_OF_RANGE", status_code=429)
            try:
                payload = await super()._post_one(client, text)
            except Exception:
                counter.failed()
                raise
            counter.succeeded(payload)
            return payload

    return CountedGeminiEmbeddingProvider


def read_key(path: Path) -> str:
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise SystemExit("The key file must be readable by its owner only (chmod 600)")
    key = path.read_text().strip()
    if not key or any(character.isspace() for character in key):
        raise SystemExit("The key file must hold the key alone")
    return key


def numbers(value: str) -> set[int]:
    return {int(item) for item in value.split(",") if item}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--simulate", action="store_true")
    mode.add_argument("--key-file", type=Path)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--counter", type=Path, required=True)
    parser.add_argument("--ceiling", type=int, default=CALL_CEILING)
    parser.add_argument("--quota-at", type=numbers, default=set())
    parser.add_argument("--manual-quota-at", type=numbers, default=set())
    arguments = parser.parse_args()
    if not arguments.simulate and (arguments.quota_at or arguments.manual_quota_at):
        parser.error("Quota errors are injected only with --simulate")

    counter = CallCounter(arguments.counter, arguments.ceiling)
    transport = simulated_transport(counter, arguments.quota_at, arguments.manual_quota_at) \
        if arguments.simulate else None
    os.environ["EMBEDDING_PROVIDER"] = "gemini"
    os.environ["EMBEDDING_API_KEY"] = "simulated" if arguments.simulate else read_key(arguments.key_file)

    from app.core import dependencies
    dependencies.GeminiEmbeddingProvider = counted_provider(counter, transport)

    import uvicorn
    from app.main import app
    uvicorn.run(app, host="127.0.0.1", port=arguments.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
