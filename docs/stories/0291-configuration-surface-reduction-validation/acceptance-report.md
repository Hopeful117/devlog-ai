# Story 0291 — Final acceptance consolidation

**FINAL_CONFIGURATION_ARCHITECTURE_READY_FOR_HUMAN_REVIEW**

Story remains canonically `IN_PROGRESS`; this consolidation is not human
acceptance or closure. ADR-089 remains `DRAFT`.

```text
STORY_UUID: 0eb57ecf-f091-4a9a-865c-05fb9a76597a
BASE: 1c0c2773ef55da891603ba386ff51958595e893b
BRANCH: story/0291-configuration-surface-reduction-validation
WORKTREE: /tmp/opencode/devlog-story-0291
DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION
STORY_AGENT_EXECUTED: false
SCOPE: FINAL_CONFIGURATION_ARCHITECTURE_IMPLEMENTATION
```

## AC01–AC10 results

| Criterion | Result | Consolidated evidence |
|---|---|---|
| AC01 — Provider-independent bootstrap | **PASS — inherited evidence** | Story 0289 acceptance report documents isolated standard startup without provider credentials and reports capabilities as `NOT_CONFIGURED`; no provider or credential was used for 0291. |
| AC02 — Critical authorities | **PASS** | Bounded owners, consumers, requiredness, existing validation, absence/invalidity, consequences, gaps, and dispositions are in `critical-configuration-matrix.md`. |
| AC03 — Proportionate reduction | **PASS** | No further configuration removal was justified in the bounded review. The prior 0290 local-port simplification stands. `analysisPollingIntervalMs` and overrides remain unchanged: development 2,000 ms; default 5,000 ms. |
| AC04 — Local validation | **PASS, qualified** | Existing component/framework checks are reused: AI public-origin validation; OIDC decoder/audience validation; datasource, connection, schema and migration checks; operation-scoped authentication and credential-store checks; explicit provider configuration. No duplicate or cross-service startup validator was added. Gaps are recorded in the matrix. |
| AC05 — Absence and invalidity | **PASS — inherited/documented** | Optional provider absence remains distinct from explicit invalid configuration and provider unavailability. Operation-specific credentials remain operation-scoped. Explicit invalid public origins are not rewritten. |
| AC06 — Actionable diagnostics | **PASS for changed endpoint** | Embeddings provider-unavailable response has stable category/code and corrective action; not-configured remains separately identified. |
| AC07 — Sensitive-data protection | **PASS for changed endpoint** | The endpoint no longer returns arbitrary exception text. The focused synthetic-exception test asserts the exact structured response, with no exception message, credential, or token. No broad audit of every service diagnostic is claimed. |
| AC08 — Compatibility | **PASS — bounded change** | No identity, credential ownership, provider-selection, budgets, ranking, `DOCUMENTARY_STRICT`, profile, or polling configuration was changed. Focused settings regression tests pass. |
| AC09 — Installation contract | **PASS** | `standard-installation-contract.md` covers human decisions, derived/current versus future generated values, secrets, internal parameters, advanced overrides, and deferred owners. |
| AC10 — Architecture readiness | **PASS** | For the selected bounded scope, no unarbitrated critical defect was identified that prevents Release Engineering preparation. Deferred lifecycle work and its future owners are explicit below. Further reduction of the historical catalog is not an AC10 condition or defect. |

## Exact application changes

1. `ai-engine/app/api/embeddings.py`: normalize the generic
   `EmbeddingProviderUnavailable` 503 response. It now returns
   `category=PROVIDER_UNAVAILABLE`, `code=EMBEDDING_PROVIDER_UNAVAILABLE`,
   and a corrective `action`, rather than propagating `str(error)`.
   The separate `EmbeddingCapabilityNotConfigured` response is unchanged.
2. `ai-engine/tests/test_embeddings.py`: update the unavailable-provider
   endpoint test to assert the stable structured response and remediation
   action, rather than the synthetic exception message.

No Core or frontend application source was changed.

## Critical parameters examined

The bounded set, owners, consumers, current validation, missing/invalid
behavior, impact, and disposition are detailed in
`critical-configuration-matrix.md`:

- `AI_ENGINE_PUBLIC_BASE_URL`
- `AI_ENGINE_BASE_URL` and `CORE_BASE_URL`
- OIDC issuer and audience
- `DB_URL`, `DB_USERNAME`, `DB_PASSWORD`
- `DEVLOG_SERVICE_AUTH_SECRET`
- `DEVLOG_CREDENTIAL_ENCRYPTION_KEY`
- `LLM_PROVIDER` and provider credentials
- `analysisPollingIntervalMs`

This is not a renewed Story 0288 inventory.

## Validation and diagnostics

**Added/changed validation:** one API boundary normalization for arbitrary
provider-unavailable exception text, with a focused regression assertion for
the safe response shape and action. No new configuration validator was
introduced.

**Existing validation reused:** AI Engine HTTP(S) public-origin settings check;
Spring Security OIDC issuer/JWT audience handling; Spring datasource,
connection, Hibernate schema and Flyway checks; HMAC authentication and
credential-store checks at operation boundaries; explicit provider/adapter
configuration. Their boundaries and limitations are recorded in the matrix.
No new reachability probes, identity checks, cross-service startup comparison,
or overlay validation were added.

**Diagnostic improvement:** the changed endpoint no longer discloses arbitrary
underlying exception content. It retains the distinction between unconfigured
capability and configured-but-unavailable provider and supplies a corrective
action. Focused test evidence uses a synthetic exception. This is not a claim
that every diagnostic surface in the repository received a new audit.

## Simplification and preserved configuration

- **Effective in this Story:** no additional parameter was removed; none in
  the bounded set had a demonstrated safe immediate reduction.
- **Previously effective and retained:** Story 0290's local-port simplification
  reduced the relevant local port configuration from two to one.
- **Intentionally retained:** `analysisPollingIntervalMs` (development 2,000 ms,
  default 5,000 ms, including test overrides), explicit valid settings,
  profiles, provider selection, credentials and identities, budgets, ranking,
  and `DOCUMENTARY_STRICT`.
- No arbitrary numerical reduction target was applied. Lack of another
  reduction is not a blocker or defect.

## Validation results and boundaries

- Focused AI Engine tests:
  `uv run --frozen --extra dev python -m pytest tests/test_embeddings.py tests/test_config.py -q`
  — **27 passed**.
- Full AI Engine suite:
  `uv run --frozen --extra dev python -m pytest -q`
  — **suite completed successfully; total test count unavailable**. The user
  accepted this result. The suite will not be rerun just to obtain a count.
- `git diff --check` — passed.
- **Core:** no Core source changed; no Core test suite was run for this
  consolidation.
- **Frontend:** no frontend source changed; no frontend test suite was run.
  Existing development/default polling values and test-injection contract were
  retained; no new frontend validation is claimed.
- **Provider-free startup:** preserved and supported by Story 0289's existing
  isolated runtime evidence; not re-exercised here.
- No active installation, external provider, live identity, real credential,
  migration, or deployment was exercised.

## Minimal installation contract

`standard-installation-contract.md` is the consolidated human-readable
preparation contract for future Release Engineering and Standalone
Distribution. It separates choices (durable storage/recovery, initial identity,
exposure/topology), current derived local origins/routes from future generated
installation identity, protected secrets, technical/internal parameters, and
advanced overrides. It explicitly does not claim an installer, executable
schema, packaged identity, secret lifecycle, or distribution mechanism exists.

## Deferred responsibilities and owners

| Deferred responsibility | Future owner | Current status |
|---|---|---|
| Cross-overlay/cross-service validation | Deployment Management | Deferred; no general overlay validator or implicit startup comparison |
| Installation identity and generated installation values | Release Engineering / Standalone Distribution | Not implemented |
| Packaged database migration and upgrade sequencing | Release Engineering | Runtime migration exists; packaged upgrade lifecycle is not established |
| Credential rotation, data protection, backup and recovery | Deployment Management / Release Engineering | Operational lifecycle is not established |
| MCP server packaging, distribution and lifecycle | Standalone Distribution | Not implemented |
| Provider onboarding and capability activation | Product/service owners with Release Engineering | Existing capability-specific setup remains explicit |

These are known future responsibilities, not defects that prevent beginning
Release Engineering preparation. No critical blocker was found in the bounded
AC10 scope.

## Isolated resources and repository state

- Worktree is the dedicated Story 0291 checkout above, on the dedicated branch
  at the stated base.
- No Compose project, container, test volume, external service, or active
  installation was created or modified for this increment. Thus there are no
  Story 0291 runtime resources to clean up or retain.
- The main worktree's 39 pre-existing status entries were left unchanged.
- Canonical Story 0291 remains `IN_PROGRESS`; ADR-089 remains `DRAFT`.
  Operational validation of Story 0287 remains suspended.

## Final diff

Tracked application diff:

```text
ai-engine/app/api/embeddings.py       | 9 lines changed (8 insertions, 1 deletion)
ai-engine/tests/test_embeddings.py    | 6 lines changed (5 insertions, 1 deletion)
2 files changed, 13 insertions(+), 2 deletions(-)
```

Story deliverables (new, untracked pending human integration):

```text
docs/stories/0291-configuration-surface-reduction-validation/story.md
docs/stories/0291-configuration-surface-reduction-validation/critical-configuration-matrix.md
docs/stories/0291-configuration-surface-reduction-validation/standard-installation-contract.md
docs/stories/0291-configuration-surface-reduction-validation/acceptance-report.md
```

No other Story 0291 worktree changes are present. No commit, push, merge, or
canonical completion transition was performed.

**Conclusion:** AC01–AC10 are satisfied within the stated inherited-evidence
and bounded-validation qualifications. **FINAL_CONFIGURATION_ARCHITECTURE_READY_FOR_HUMAN_REVIEW.**
Await human validation before any Git integration.
