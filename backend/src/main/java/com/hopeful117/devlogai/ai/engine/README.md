# AI Engine REST Client

## Purpose

This package implements the outbound submission boundary from ADR-019. Core
application services depend on `AIEngineClient`; only `RestAIEngineClient`
contains HTTP-specific behavior.

The Core submits an immutable request to:

```text
POST /api/v1/ai/tasks
```

The payload contains the Core correlation identifier, AI task type, analysis
identifier and the complete deterministic `AnalysisContext`. The AI Engine is
not expected to retrieve additional project knowledge.

Only a valid `202 Accepted` acknowledgement with the same correlation
identifier advances the Core task from `CREATED` to `SUBMITTED`. Rejection,
invalid acknowledgement or transport failure advances it to `FAILED` through
the AI task service. A task that remains `SUBMITTED` or `PROCESSING` beyond its
Core-owned deadline is terminalized as `TIMED_OUT` by the Core recovery
watchdog.

## Configuration

```properties
ai-engine.base-url=${AI_ENGINE_BASE_URL:http://localhost:18081}
ai-engine.connect-timeout=${AI_ENGINE_CONNECT_TIMEOUT:2s}
ai-engine.read-timeout=${AI_ENGINE_READ_TIMEOUT:5s}
```

Result callbacks are accepted by the Core at:

```text
POST /api/v1/ai/tasks/{correlationId}/result
```

This route requires the human project owner (Story 0307). The AI Engine does not
use it: it sends its results to the signed
`/api/v1/story-context-agent/tasks/{aiTaskId}/callback`.

The callback creates only `ValidatableProposal` records and atomically moves
the task to a terminal state. Automatic retries, cancellation, real AI
processing and knowledge promotion remain outside this increment. The AI
Engine still uses process-lifetime background dispatch; Core timeout recovery
therefore guarantees a terminal Core outcome but does not guarantee provider
cancellation or process-restart replay.
