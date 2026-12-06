# Story 0286 — Technical review record

## Repository state and governance

- Worktree: `/tmp/opencode/devlog-story-0286`; branch: `story/0286-context-lookup-execution-modes`.
- Base and branch HEAD: `d64019492b25ca29c32cb4a539428e529ebb510b`.
- Story `a490608a-51ad-459d-9faa-54e3fad539a4` was independently read as `IN_PROGRESS` on that base before application changes. No target revision has been assigned by this work.
- [ADR-088](../../decisions/ADR-088.md) records the authorized decision. ADR-006/063/066/067/087 and historical Stories are unchanged.
- [Documentary preflight and policy proposal](implementation-plan.md): only deterministic Story resolution and pinned Git inspection; no EngineeringContext or Story Agent call. No current DevLog freshness or coverage is claimed. The proposed preflight rules are not in force.
- A later lifecycle reread was unavailable after the DevLog MCP connection closed; the last successful read was the independent pre-implementation verification above. No further lifecycle writes were made.

## Contract and trust boundary

MCP requests use `get_documentary_engineering_context` and explicitly pass `executionMode=DOCUMENTARY_STRICT`. The MCP HTTP client and native REST callers use `GET /api/v1/projects/{projectSlug}/engineering-context/documentary-v1`, with the same mode. No legacy request acts as a capability probe. The client does not follow redirects. Core must attest the applied mode and all six non-invocations; absent or inconsistent attestations fail independently of the pre-execution route isolation.

Core opens a local, detached managed checkout; the exact revision must already be available there. With no requested SHA, the Story target, if present, or the local checkout revision is used. Lookup does not establish remote freshness, fetch content, or advance ingestion. Core admits exact audited collector types and requires the project, structure and document collectors to be available. The project semantic collector is outside that allowlist. The nested ADR semantic path is skipped even with a question. Content and symbol enrichment use only the authorized checkout. Ranking, selection and budgets use the existing implementation, without retrieval capture writes in strict mode. Historical requests use their existing paths.

Core `selectedCount` and `contextDigest` keep their historical meaning. MCP uses a single occurrence of each proof plus section references. It reports distinct projected, returned, omitted and partially returned evidence counts. It tries later proofs when a proof cannot fit, keeps passages and qualifications intact, and marks omitted optional enrichment on the affected proof. Freshness and transport insufficiency are separate from trust and from knowledge absence.

## Changed files

- `devlog-contracts/src/main/java/com/hopeful117/devlogai/contracts/engineeringcontext/DocumentaryEngineeringContext.java`: strict route/response and execution attestation.
- Under `backend/src/main/java/com/hopeful117/devlogai/`:
  - `engineeringcontext/EngineeringContextFacade.java`, `engineeringcontext/EngineeringContextFacadeImpl.java`, `engineeringcontext/controller/EngineeringContextController.java`, `engineeringcontext/mapper/EngineeringContextContractMapper.java`: strict dispatch, scope and ordered public projection.
  - `collection/workspace/GitWorkspaceManager.java`, `collection/workspace/WorkspaceManager.java`, `projectcontext/RepositoryContextAdapter.java`: local-only pinned checkout.
  - `repositorycontext/ContextRequest.java`, `repositorycontext/RepositoryContextEngine.java`, `repositorycontext/RepositoryContextService.java`: strict propagation and collector admission.
  - `repositorycontext/collector/DocumentBodyCollector.java`, `repositorycontext/collector/RepositoryStructureCollector.java`, `repositorycontext/enrichment/SelectedFileContentEnricher.java`, `repositorycontext/enrichment/SelectedJavaSymbolEnricher.java`, `retrieval/collector/SemanticRetrievalContextCollector.java`: authorized reads and semantic barriers.
- Under `mcp-server/src/main/java/hopefull117/devlogai_mcp/mcp_server/`: `client/DevlogDocumentaryContextClient.java`, `config/DevlogBackendClientConfiguration.java`, `tool/EngineeringContextTool.java`, `tool/DocumentaryContextDelivery.java`: strict HTTP route, distinct MCP operation and bounded delivery.
- Under `mcp-server/src/test/java/hopefull117/devlogai_mcp/mcp_server/`: `config/DocumentaryContextCompatibilityTest.java`, `config/DocumentaryContextCoreHttpIntegrationTest.java`, `tool/DocumentaryContextDeliveryTest.java`, `ServerInfoResourceTest.java`: HTTP incompatibility, real Core integration, independent delivery fixtures and the registered tool catalog.
- `TOOLS.md`, `docs/decisions/ADR-088.md`, and the Story-local `story.md`, `implementation-plan.md`, `provider-free-oracles.md`, and `acceptance-report.md`: contract, unapplied preflight proposal, validation plan and results.

## Validation evidence

These technical fixtures do not evaluate real-model semantic quality or Product Value Validation; both remain `NOT_RUN` / `NOT_EVALUATED`.

### Commands

```bash
# Repository root
./backend/mvnw -B -o -pl backend,mcp-server -am clean test \
  -Dtest=DocumentaryContextDeliveryTest,DocumentaryContextCompatibilityTest,DocumentaryContextCoreHttpIntegrationTest,EngineeringContextToolUnitTest,EngineeringContextControllerWebMvcTest \
  -Dsurefire.failIfNoSpecifiedTests=false

UV_OFFLINE=true ./backend/mvnw -B -o -pl backend,mcp-server -am clean verify \
  -Dstory0282.python="$PWD/ai-engine/.venv/bin/python" \
  -Dq1.core.fullPython=true \
  '-Dq1.core.technicalBudgets={"maxModelTurns":8,"maxProviderCalls":8,"maxToolOrActionOperations":8,"maxReadBytesPerOperation":64000,"maxReadTokensPerOperation":8000,"maxWallClockSeconds":120,"maxOutputTokensPerResponse":32768}'

./backend/mvnw -B -o -pl mcp-server -am '-Dtest=hopefull117/devlogai_mcp/mcp_server/**/*Test.java' \
  -Dsurefire.failIfNoSpecifiedTests=false -Dstory-context.output-token-ceiling=2500 test

# ai-engine, with its locked environment
uv sync --offline --locked --extra dev
.venv/bin/python -m pytest -o addopts= -q tests/test_story_context_analysis_prompt.py \
  tests/test_story_context_analysis_wire_contract.py tests/test_story_context_response_quality.py \
  tests/test_evaluation_harness.py
.venv/bin/python -m evaluations.runner engineering-story-context-analysis-v1
.venv/bin/python -m pytest -o addopts= -q
```

### Focused results

- Java focused run: 21 passed, 0 failures, 0 errors, 0 skips.
- The MCP operation was invoked against the actual Core HTTP listener with real Core project/repository selection, evidence collectors, document discovery and projection; PostgreSQL and a Git checkout were isolated fixtures. This exercises the MCP tool entry method and the HTTP client, not MCP JSON-RPC wire framing.
- Both semantic channels enabled, each enabled separately, and both disabled: with a question, 1 proof at 3,419 UTF-16 code units; without a question, 2 proofs at 3,987 units in each configuration. Vector space, embedding model and matching ADR coverage were present. The configured generation and embedding ports were instrumented test doubles. Their invocation counts were 0, as were analysis submission, investigation, ingestion and indexing. No task or indexing queue row was added.
- The integration fixture distinguished no baseline, stale baseline, current baseline and unavailable local SHA. An undeclared collector's invocation count remained 0.
- Under the oversized transport fixture, the historical algorithm removed both evidence arrays. The strict result retained the second and third proofs with qualifications in 2,411 units, with 1 omitted proof, selected count 60 and unchanged Core digest. The mandatory-envelope error, escape-heavy Unicode, duplicate evidence occurrences, and three distinct insufficiency diagnostics passed separately.
- The old-Core HTTP fixture produced 404, redirect, missing and inconsistent attestations, and service unavailability. The strict route received 5 requests; the embedding-capable legacy route received 0.
- Related Python tests: 168 passed. Archived Story Context replay: deterministic grounding and gate `PASSED`.
- The sequential Java verification ran the historical Core and Story 0282 integrations: 12 and 3 passed respectively, with zero skips, including the two Q1-C Python bindings and the unchanged Story 0282 ceiling.

### Global verification and remaining limits

- Backend: 2,328 passed, zero failures, errors or skips. JaCoCo passed the repository's 80% line threshold; the report records 22,681 of 26,866 lines covered (84.42%).
- AI Engine: 1,207 passed in the full sequential run after Maven exited. An earlier concurrent attempt reached a partial Q1 result; the isolated rerun passed the same scenario. No test fixture or budget was changed for the rerun.
- The first broad MCP run reported two failures: the catalog test needed the newly registered tool and the legacy HTTP test's embedded Core had no configured output ceiling. The catalog assertion now includes the new name; the MCP rerun supplies the documented value `2500` only to the test process. No runtime configuration or historical budget was edited.
- MCP: all 197 tests passed across the two runs, with no remaining failures or skips: 196 passed on the corrective rerun (`BUILD SUCCESS`); the application bootstrap test `McpServerApplicationTests` passed in the full run and was outside the rerun's `*Test.java` filter. Both the strict and historical MCP → Core HTTP integrations passed on the rerun.
- SonarQube was not run: neither `SONAR_TOKEN` nor a repository-root `.env` was available in the dedicated worktree. No external analysis was submitted.
- No production runtime was deployed or tested. The strict route reads an existing checkout rather than checking remote state. A required unavailable checkout produces a structured error; partial coverage does not prove a proposition or its current applicability.

### Technical acceptance matrix

| Criteria | Evidence |
|---|---|
| AC-01, AC-02 | Integrated MCP/HTTP matrix: question present/absent across all four channel combinations. |
| AC-03, AC-04 | Configured local test ports and isolation; zero invocations or new task/queue rows. |
| AC-05, AC-06, AC-07 | Strict-only routes, missing/inconsistent attestation tests and typed refusal for unavailable checkout. |
| AC-08 | Integrated project identity, exact pinned revision, separate baseline and freshness states. |
| AC-09 | Integrated document body with `HUMAN_AUTHORED` trust and revision; projection fixture retains provenance and qualification. |
| AC-10, AC-15 | Final structured JSON lengths in normal/oversized cases and bounded minimum-envelope error. |
| AC-11, AC-12 | Distinct identity counts and section-reference coherence, visible transport omissions. |
| AC-13 | Independent empty projection, insufficient body and oversize diagnostics. |
| AC-14, AC-25 | First proof omitted; both subsequent qualified proofs delivered in relative order. |
| AC-16 | Historical tool and REST tests exercise the legacy overloads unchanged. |
| AC-17 | Historical replay and focused Python checks; Java compatibility checks in global verification. |
| AC-18 | Digest and selected count assertions in transport fixtures; no legacy digest change. |
| AC-19 | Diff scope review; no historical fixture, oracle, allowance or ceiling edits. |
| AC-20 | Real HTTP integration with actual selection and projections, not a lookup stub. |
| AC-21 | Only technical and documentary results are claimed; semantic quality and value remain unevaluated. |
| AC-22 | Proposed preflight only; no rule applied. |
| AC-23, AC-26 | Old-Core and stale/unavailable path simulation; no legacy request or followed redirect. A pre-0286 MCP server has no strict tool name. |
| AC-24 | Strict allowlist checked before invoking a collector; undeclared fixture count 0. |

## Readiness

`READY_FOR_HUMAN_REVIEW`. All 26 criteria have technical evidence or a scope check as listed above. `git diff --check` passed. No project commit, push, merge, PR, deployment or lifecycle completion was performed. Story 0286 remains at the last confirmed `IN_PROGRESS` state.
