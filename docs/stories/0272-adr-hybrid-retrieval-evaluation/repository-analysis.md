# Story 0272 — Repository Analysis

Analysed at `origin/main` `4495af4f02803fc2578f40371edf6cd205abb2a4` on
2026-12-02.

## DevLog preflight

- First call: HTTP 500. I had passed a revision that is not a commit of the
  source (an agent error); the backend answered 500 instead of 400 (recorded
  as a finding in the Story).
- Second call (`story-0272-eval-preflight-2`, revision `4495af4f`, task
  `4a68977a…`): `POLL_TIMEOUT` then **`FAILED`**,
  `GROUNDING_REQUESTED_FILE_SCOPE`. A directory (`ai-engine/evaluations`)
  passed in `files` is the probable cause. The response still showed
  `ADR_SEMANTIC_DISCOVERY_OMITTED:COVERAGE_REVISION_MISMATCH` (scope
  `4495af4f`, coverage `17f437a6`).
- **DevLog contributed no analysis to this Story.** Everything below comes
  from direct repository reading.

## 1. Existing evaluation assets

| Asset | State | Usable for ADR evaluation? |
|---|---|---|
| ADR-066 harness (`ai-engine/evaluations/`) | accepted; replay of reviewed captures | yes, as the storage and replay contract |
| `hybrid_retrieval.py` (Story 0177) | 4 conditions on fixture candidates (`story-0177-hybrid-retrieval-v1`) | logic reusable; fixtures are hand-made |
| Live capture loader (Story 0206, `story-0206-live-capture/v1`) | `load_live_captures`, `evaluate_live_capture` | no: channels split by `sourceType=SEMANTIC_RETRIEVAL` |
| `captures/live/*.json` (3 files) | synthetic (`revision="rev-0206"`, 4–6 candidates) | no |
| DevLog Stories 0177, 0203, 0206 | `REGISTERED` (never completed) | context only |

## 2. Live capture (`RetrievalCaptureService`, `CaptureRecord`)

- Called from `RepositoryContextEngine.compose` with
  `request.intent().objective()` as the "question", not `request.question()`.
- `condition` = `HYBRID_EXPERIMENT` if `devlog.retrieval.semantic.enabled`
  (project-wide flag), else `LEXICAL_CONTROL`. The ADR flag is ignored.
- Candidate fields: reference, kind, trust tier, status, source type, relevance
  score, selected, rejection reason. No extraction metadata, so no
  `discoveryChannels`, and no per-channel ADR ranking.
- Output: `devlog.retrieval.capture.output-dir` (default
  `evaluations/captures/live`), relative to the backend process, so inside
  the container unless mounted. Off by default (`RETRIEVAL_CAPTURE_ENABLED`,
  Compose default `false`).

## 3. ADR discovery path (Story 0271 state)

- `DocumentBodyCollector` holds `lexicalRankedAdrReferences` (lexical index
  order) and `semanticAdrReferences` (semantic order, distance available from
  `AdrCandidate.distance`), fuses them with RRF k=60, and admits at most
  `devlog.repository-context.documents.max-selected=5` documents.
- Semantic bounds: `devlog.retrieval.semantic.max-results=10`,
  `max-distance=0.4` (shared with the project-wide channel).
- `RepositoryContextCollector.collectWithDiagnostics` (Story 0271) already
  carries per-request data from the collector to the engine; it is the
  natural channel for an `adrDiscovery` trace.
- `get_engineering_context(question, revision)` (Story 0271 D4) runs the
  question-driven ADR discovery without LLM generation.

## 4. Operational constraints

- Gemini Free tier, `gemini-embedding-2`, **30K TPM** limit observed in Story
  0270; Story 0267/0270 A5 quota suspension and automatic recovery apply.
- One query embedding per question-driven context request; ADR re-index after
  a merge costs 0 provider calls when ADRs are unchanged.
- ADR coverage is exact-revision: the run must pin the coverage revision.
- Local deploy through `phase-b-compose.sh` and the Phase B overlay; capture
  output needs a bind mount in that overlay.

## 5. Conflicts and risks

- **No ADR conflict.** The evaluation extends ADR-066 assets and adds no
  production behaviour (capture stays opt-in).
- **Oracle bias:** an agent-drafted gold set could favour one channel.
  Mitigation: human validation (P2), paraphrase and keyword classes kept
  separate, the digest frozen before the run.
- **Small sample:** 24 questions give a signal, not a statistical proof; the
  report must state it.
- **Capture privacy:** questions are agent- or owner-written evaluation text;
  captures hold references, ranks and distances only, no document text.
