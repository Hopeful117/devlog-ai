# Story 0288 — Documentary acceptance report

**CONFIGURATION_RATIONALIZATION_ACCEPTED_READY_FOR_INTEGRATION.** The human
accepted the bounded documentary investigation and design. This report does
not attest runtime behavior, implementation, or an achieved reduction in
configuration complexity. The approved documentary artifacts were integrated
in PR #296 at merge commit
`3ef77898391f311bc1c0a8ada14c750e9b22aa61`. Story 0288 is canonically
`COMPLETED` at that target commit. ADR-089 remains documentary and canonical
`DRAFT`; its content is human-approved, but no canonical ADR acceptance has
been recorded.

```text
DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION
STORY_AGENT_EXECUTED: false
SCOPE: CONFIGURATION_RATIONALIZATION_DOCUMENTARY_ACCEPTANCE
REFERENCE_REVISION: 29515198a7eb910b497390d130accdce13b68828
```

## Status and scope

- **At the pre-integration review**, Story 0288
  (`89b65a64-35e8-4c1d-86bf-a1e2eac9e34e`) was `IN_PROGRESS`, with no target
  commit. Following PR #296 integration, its canonical status is
  `COMPLETED`, target
  `3ef77898391f311bc1c0a8ada14c750e9b22aa61`.
- **[ADR-089](../../decisions/ADR-089.md)** has human-approved content, remains
  `DRAFT`, and is integrated alongside this Story. No canonical Decision
  acceptance was recorded. At integration, no collision was found on the
  visible remote branch, local branch/tag/tracking refs, open PR list or
  registered worktrees apart from this draft. Git is the documentary numbering
  authority; the PR head and `origin/main` were rechecked at merge.
- Stories 0286 and 0287 were reread as `COMPLETED`. The pinned document
  [ADR-088](../../decisions/ADR-088.md) remains `ACCEPTED`; its strict
  guarantees and the suspension of operational validation for Story 0287
  are unchanged. No operational or EngineeringContext lookup was performed.

## Final review

[The catalog](configuration-catalog.json) still reproduces byte for byte
against the Git reference and the ten retained manual reviews. Its schema
version and required fields, unique logical IDs, scoped binding
assignments, relationships, counters and pinned source references were
checked. The baseline remains **707 scoped keys**, **444 logical candidate
groups**, **378 groups with a static binding or manual review**, and **66
declaration/routing-only groups**. These denominators measure different
populations; they are not counts of live operator decisions. Missing
effective values, owners and consumers remain qualified in the
[rationalization review][review]. Changes to the 66 groups still require
adequate evidence; this is not a blocker to accepting the investigation.

The final review found a portability defect: a checkout subdirectory
restricted Git's source selection. The [reproducer](catalog-static.py) now
anchors its Git reads to the repository containing the script. `--check`
passes from the checkout, a nested directory, and outside the checkout
with a minimal environment. It uses local Git objects and the Story-local
catalog; it does not depend on temporary machine paths, active `.env`,
secret stores or runtime services. The secret-value shape check, manual review
of retained entries and source allowlist did not find a sensitive value
in the acceptance artifacts.

### Criteria

| AC | Documentary disposition and reference |
|---|---|
| 01 | Accepted within the bounded coverage: `bindingEvidence` traces consumers or declarations; [coverage][coverage] identifies unresolved inputs. |
| 02 | Accepted: [resolution matrix][precedence] distinguishes source contracts from the previous offline Compose experiment and unobserved values. |
| 03 | Accepted: catalog separates `responsibility`, `action` and evidence, including `UNKNOWN`. |
| 04 | Accepted at proposal level: [eight candidates below](#individual-recommendations) specify consumers, compatibility and needed proof. None is approved for implementation. |
| 05 | Accepted as design: [standard installation and feature matrix][standard] cover bootstrap without a real provider and existing-installation concerns; no runtime validation. |
| 06 | Accepted as design: [preservation strategy][migration] retains preferences, identity, associations, encrypted stores and keys under ADR-074/075/076/077. |
| 07 | Accepted: [precedence][precedence] and [shared contracts][shared] keep limits, ranking and ADR-088 safeguards distinct and unchanged. |
| 08 | Accepted: pinned-source-only reproduction and redaction checks; no secret values inspected in active configuration. |
| 09 | Accepted: [review][review] separates code and render evidence, proposed behavior and unknowns. |
| 10 | Accepted for the reported denominator: catalog `baseline`, `--check` and [counting rules][coverage]; no unmeasured surface counted as observed. |
| 11 | Accepted as design: [installation contract][standard] distinguishes required decisions, safe defaults, derivations, secrets and post-startup preferences. |
| 12 | Accepted as design: [feature × state matrix][standard] separates absence, mock, unavailability, denial and authorized use. |
| 13 | Accepted: [epic boundary][migration] reuses existing Core/AI Engine contracts and the user journey; no second model. |
| 14 | Accepted for the identified scope: [shared contracts][shared] state authority or open decision, mismatch behavior, and preservation/check strategy. No live agreement claimed. |

## Individual recommendations

The selection below preserves the catalog proposals and their evidence.
For the next implementation design, the human prioritized removing the need
to set `LLM_PROVIDER` for standard bootstrap. The public AI Engine origin,
frontend OIDC origin, frontend backend base URL, and polling interval
changes are deferred. `DEVLOG_MCP_JAR` is deferred to MCP Distribution &
Lifecycle. Keep `sca.callback.secret` and
`devlog.mcp.human-confirmation.secret`; their historical investigation notes
do not authorize deprecation. None of the other surface reductions belongs in
the first application increment. The proofs below are prerequisites for
future changes, not additional acceptance criteria for Story 0288.

| Recommendation / parameter | Current behavior and consumers | Destination and rationale | Compatibility, risk and proof required before change |
|---|---|---|---|
| Derive `network.ai.public-base-url` / `AI_ENGINE_PUBLIC_BASE_URL` | Core builds OAuth/enrollment links; AI Engine uses the public scheme to set cookie security (`OAuthConnectionIntentService`, `ApiKeyConnectionIntentService`, `ai-engine/app/api/chatgpt_auth.py`). | Installation networking owns one validated public origin distributed to both; distinct from internal Engine address. | Preserve explicit overrides; test browser enrollment, authorized redirects, cookie behavior and reverse proxies before reuse. |
| Derive `frontend.auth.endpoint` / `oidc.url` | Build-time `environment*.ts`, consumed by frontend OIDC in `app.config.ts`. | Installation identity owner derives the browser-visible origin from known topology; issuer, realm and client registration stay distinct. | Prove local/custom-host login, redirect validation and preserved issuer/principal identity. An origin change can otherwise break authentication. |
| Derive `frontend.ts.backendbaseurl` / `backendBaseUrl` | Frontend REST services use its compiled value; empty uses same origin, with nginx `/api` or the separate dev proxy. | Standard installation keeps same-origin frontend routing under installation networking; explicit custom topology remains possible. | Verify API path, browser origin and reverse proxy behavior in standard and development setups. Do not silently rewrite an explicit endpoint. |
| Derive `mcp.artifact.path` / `DEVLOG_MCP_JAR` | Supervisor defaults to a source-tree JAR; deploy `--target` is a separate argument that defaults to the same configured path. | Resolve the artifact from the selected installed release; preserve a deliberate override for compatible clients. | Verify loaded checksum, affected client scope, compatibility, idle/reload/reconnect and divergence between watched and deploy paths. No client cutover from a successful probe alone. |
| Internalize `frontend.ts.analysispollingintervalms` / `analysisPollingIntervalMs` | Build profiles supply separate dev and production cadences to analyses, workspace and MCP activity through `APP_ENVIRONMENT`. | Frontend maintainer keeps the existing profile defaults as internal settings rather than a standard operator knob. | Preserve test overrides and per-profile values; compare requests, polling load and updated states before narrowing exposure. No cadence change proposed. |
| Move the need to set `ai.execution.default-provider` / `LLM_PROVIDER` | AI Engine validates the process setting; direct default is `mock`, base Compose selects `openai_chatgpt` with OAuth and additional setup requirements. | Installation owns capability defaults; real per-user provider/model selection occurs after bootstrap in the existing Core-backed journey. The proposal does not remove the process input. | Keep old profiles and explicit mock/real configurations. Prove an inactive state, explicit guards and accurate diagnostics without silent fallback or credential changes. |
| Investigate deprecation of `core.spring.sca.callback.secret` / `sca.callback.secret` | Legacy callback property and Engine `SCA_CALLBACK_SECRET` fallback are not interchangeable with dedicated auth on every path. Core's defined but blank primary can affect nested fallback. | Installation security authority examines convergence on dedicated interservice auth; no removal proposed. | Trace all callback callers and both auth directions, test blank/conflicting inputs and legacy compatibility, and coordinate secret rotation separately. |
| Investigate deprecation of `mcp-server.spring.devlog.mcp.human-confirmation.secret` | `McpHumanConfirmationSigner` reads its own property/fallback; absence of a demonstrated live caller is not proof of no consumer. | Open: owner of the MCP confirmation security contract to establish signer/verifier/client scope. | Prove all supported client and server paths, including refusal behavior, before any removal proposal. Keep separate from service auth and human delegation. |

## Next increment proposed: Provider-independent Bootstrap

One first slice, not four separate Stories:

1. **Bootstrap.** AI Engine settings/startup and service factories, Core
   dispatch/authorization, the versioned standard Compose path and the
   frontend health/settings experience. Represent an inactive generation
   capability without requiring real credentials or instantiating mock as a
   fallback. Evaluation/development may still select mock explicitly.
2. **Ownership and defaults.** Keep installation topology and identity at
   installation scope, use Core's existing provider catalog, preferences,
   readiness state and task-scoped bindings, and keep encrypted credentials
   and provider execution in the Engine. Reuse the existing Simple/Advanced
   relationship and enrollment flows from the provider configuration epic.
   MCP stays a transport adapter; strict lookup stays on its existing route.
3. **Surface reduction.** Remove mandatory knowledge of provider inputs from
   *new* standard bootstrap; preserve explicit legacy inputs and defaults in
   supported existing launch modes. Leave endpoint derivations, polling
   internalization and alias retirement for separately reviewed changes.
4. **Validation and diagnostics.** Distinguish process health, usable
   documentary/user workflows, configuration status, and task authorization
   in redacted responses. Check the execution boundary even if the UI reports
   a configured provider. No new configuration service or storage model.

The first implementation analysis needs to trace work selection and effects
for fresh and restored data: repository observation and Git probes
(`ScheduledRepositoryChangeDetector`), startup sync recovery and pending jobs
(`RepositorySyncJobStateService`, `RepositorySyncJobExecutor`), both
`ApplicationReadyEvent` retrieval backfills, ingestion/knowledge indexing
listeners, and the scheduled indexing queue including retained ADR jobs.
Also inspect Query Understanding and AI task recovery plus credential
revocation outbox separately: local bookkeeping and security revocations
are not generation defaults; do not blanket-disable required recovery or
revocation. Classify state writes, network dispatch and authorization before
selecting a gate. A settings flag or `/health` is not a proof of quiescence.

**Initial verification proposed for that slice:** (1) isolated new standard
starts without provider credentials and an authenticated user can log in and
use scoped non-generative views; strict access remains conditional on a
compatible release and valid source/revision, with no fallback; (2) absent,
explicit mock, unavailable and unauthorized states remain distinguishable;
authorization/binding remains required to execute; (3) fresh and retained-job
fixtures show no implicit provider, embedding, sync or indexing dispatch in
standard bootstrap; (4) an explicit existing configuration and stored
preferences/associations retain their behavior without migration or silent
model substitution; (5) diagnostics disclose no secret. These are proposed
implementation checks, not findings of the documentary acceptance.

[review]: rationalization-review.md
[coverage]: rationalization-review.md#catalog-scope-and-baseline
[precedence]: rationalization-review.md#precedence-and-defaults
[shared]: rationalization-review.md#shared-parameters-and-contracts-ac14
[standard]: rationalization-review.md#standard-installation-contract-proposal
[migration]: rationalization-review.md#migration-provider-epic-and-first-application-changes
