# Story 0249 — OpenCode V2 Preflight Gate Hardening

## Status

**Implementation and deterministic checks complete. The owner authorized and
the isolated V2 2.4.1 negative runtime scenario passed on 2026-11-26; the
remaining runtime matrix and human acceptance are pending.**

This Story addresses the confirmed OpenCode V2 governance gap recorded by Story
0248. Its scope is the OpenCode Preflight Gate only. It does not implement or
extend the DevLog Companion and does not claim compatibility beyond explicitly
validated host/version tuples.

The owner approved the Repository Analysis and Implementation Plan and explicitly
authorized implementation. Runtime experiments, global-profile installation,
human Story acceptance, and Git delivery remain separate stages.

## Origin and evidence boundary

- Story 0248's isolated OpenCode V2 2.4.1 probe observed a native `subagent`
  event with inputs `agent`, `description`, and `prompt`. With the installed
  Gate unchanged, a missing-handoff `agent: "explore"` delegation produced no
  `DEVLOG_PREFLIGHT_REQUIRED`, completed, and created a child session.
- The same Gate's synthetic helper test rejected a missing handoff expressed
  through its recognized legacy aliases. The positive test was helper-level;
  no positive native host delegation was exercised.
- The currently inspected installed Gate has SHA-256
  `5022ae33ab17f1057587efd1a0bf771e058b20d9542424d59f309524f85c4250`.
- Current remote baseline: `origin/main` at
  `94fdd24c19189c6f9fb633511a04eb667ee5efe5`, including merged Stories 0247
  and 0248 and ADR-084.
- The canonical Story catalog currently ends at 0248. 0249 is therefore the
  next available identifier on this baseline; this is not inferred from the
  supplied prompt alone.
- DevLog preflight was attempted against the current revision. Both observed
  task snapshots ended `FAILED` with `GROUNDING_REQUESTED_FILE_SCOPE`; the
  projection was `PARTIALLY_FRESH` / `STALE`, truncated (60 selected of 1,148
  candidates), and warned about stale project context and truncated evidence.
  Repeating the exact request/key returned a different task ID rather than
  resuming the first observed task. No historical conclusions rely on that
  result; repository artifacts and code are the evidence for this Story.
- The Gate source is presently only in the installed user configuration, not
  in the repository. Its canonical repository location and installation
  contract remain a design question for the approved Implementation Plan.

## Objective

Restore deterministic enforcement of the existing DevLog preflight requirement
for supported OpenCode delegation paths while preserving legacy behavior and
avoiding changes to Claude integrations, DevLog MCP/REST contracts, Core
authorization, or Companion implementation.

The implementation must first establish the native contracts for each claimed
OpenCode version. It must not infer compatibility from similar aliases, shared
SDK declarations, current documentation, or another version's runtime result.

## Scope

- Diagnose the Gate's native hook events and supported delegation paths.
- Add an explicit, deterministic normalization boundary for verified legacy
  and V2 delegation inputs if repository analysis and the approved plan confirm
  that approach.
- Keep platform input interpretation separate from the existing governance
  policy decision.
- Validate preflight lifecycle evidence and handoff scope sufficiently to
  prevent absent, malformed, pending, failed, expired, cross-session, or
  cross-project evidence from authorizing governed delegation. Preserve the
  source context's observed freshness separately; do not relabel it.
- Preserve unrelated-tool behavior and the already established policy for
  which agents/operations are governed.
- Establish version-controlled Gate ownership, deterministic tests, and a
  reproducible, reversible installation/update/removal path without silently
  changing the normal user profile.
- Validate the correction in explicitly authorized isolated runtime
  environments, including negative and positive V2 scenarios.
- Document the OpenCode-only dependency boundary and the evidence needed to
  claim legacy compatibility.

## Out of scope

- DevLog Companion features or changes to `opencode-mod/devlog-companion/`.
- Desktop panel, ComposerPill, avatar, Context Inspector, or TUI Companion work.
- RPC caller-to-session authorization changes.
- Shared Companion Core extraction or a generic cross-platform plugin
  framework.
- Claude Companion code, Claude agents/hooks/installers, or Claude runtime
  behavior changes.
- DevLog backend, MCP/REST contract, authentication, authorization, or task
  lifecycle changes.
- Repairing the DevLog `STRUCTURAL_CONTRACT_ERROR`; this Story records the
  limitation and consumes only verified existing response contracts.
- Changing which agents or operations require preflight unless a specific
  policy change is proposed and separately approved.
- Global plugin deployment, npm dependency installation, platform
  upgrade/downgrade, runtime experiment, commit, push, merge, or profile cleanup
  without the corresponding explicit authorization.
- Deleting or modifying the historical partial profile
  `/tmp/opencode/devlog-companion-0248-runtime-20261126`.

## Constraints

1. ADR-084 is normative: OpenCode and Claude remain independent native
   integrations; compatibility claims are tuple-specific and evidence-based.
2. The Gate remains independent from the Companion and must operate with the
   Companion both absent and present.
3. Java/Core remains the authority for DevLog identity, project authorization,
   context, lifecycle, and trust. The Gate cannot create authorization that
   DevLog has not supplied.
4. Only a structurally valid, terminal, successful, properly scoped preflight
   may qualify as positive authorization evidence. A tool call returning
   successfully is not by itself a successful DevLog task or valid handoff.
5. Missing, non-terminal, unsuccessful, malformed, stale, or mismatched
   evidence must not silently authorize a governed operation.
6. Preserve fail-closed behavior for governed operations and current
   allow/deny scope. Do not block unrelated tools unnecessarily.
7. Never persist raw prompts, tool payloads, credentials, or unnecessary
   repository content. Diagnostics must be bounded and sanitized.
8. No result from an untested OpenCode version or execution path is represented
   as passing.
9. Runtime experiments require separate authorization and disposable,
   network-isolated fixtures; no real DevLog credential or external provider is
   needed for core enforcement evidence.
10. The historical partial 0248 profile is preserved unless its owner
    separately authorizes inspection or cleanup.

## Proposed acceptance criteria

1. The exact Story 0248 V2 `subagent` / `agent: "explore"` missing-handoff
   failure is reproduced in a deterministic regression test and understood
   against the tagged/native runtime contract.
2. The confirmed V2 2.4.1 delegation contract is normalized deterministically
   and tested. Legacy aliases may be retained as existing-policy inputs, but
   legacy host compatibility remains `NOT_EVALUATED` and is not claimed.
3. Missing identity, unknown governed identity where policy requires
   classification, malformed values, conflicting aliases, and unexpected
   types cannot bypass governance; unrelated tools retain prior behavior.
4. A valid terminal successful preflight and correctly scoped handoff can
   authorize the governed V2 delegation; platform tool success alone cannot.
   Legacy runtime compatibility is not claimed.
5. Pending/processing, failed, timed-out, structural-contract-error,
   malformed, incomplete, expired-handoff, or completed results missing both
   task and snapshot identity
   cannot authorize a governed delegation. A terminal `COMPLETED` result may
   retain `STALE` or `PARTIALLY_FRESH` source-context metadata as the existing
   Gate permits; that metadata must not be relabeled. The explicit
   `FAILED_NON_BLOCKING` handoff exception below may omit a task ID only when
   the observed DevLog response itself had no task ID.
6. Handoffs from another session or project cannot authorize; concurrent
   independent sessions cannot share authorization; replay and expiry behavior
   is deterministic and documented.
7. Owner-approved `FAILED_NON_BLOCKING` policy (2026-11-26): this is a
   workflow/handoff outcome, not an `AiTaskStatus` and not successful preflight
   evidence. A governed delegation may proceed only when a structurally valid
   handoff explicitly reports DevLog failure/unavailability, includes the task
   ID when one exists, preserves the observed failure code and known
   limitations, and explicitly states that context is unavailable/unvalidated.
   Missing facts must not be invented. The handoff must match the same session
   and project.
8. A handoff is reusable for multiple distinct governed calls only in the same
   session and project, for at most five minutes from issuance. Replays do not
   extend the TTL; cross-session/project use is denied.
9. Ambiguous or malformed identity on a recognized delegation candidate is
   denied; unrelated tools and valid non-governed agents retain existing
   behavior.
10. Deterministic tests cover each applicable matrix row in
   `repository-analysis.md` and the subsequently approved Implementation Plan.
11. An isolated V2 negative runtime scenario observes the active Gate and actual
   native delegation attempt, rejects it, creates no child session, and
   performs no unauthorized child exploration.
12. An isolated V2 positive runtime scenario supplies synthetic contract-valid
    preflight and handoff evidence, permits the same delegation, and observes
    the expected child session without weakening unrelated policy.
13. Direct, Code Mode, nested, legacy, and other paths are each validated only
    where the native host supports them; unsupported or untested paths are
    explicitly reported.
14. Gate source has a canonical repository-managed location, deterministic
    tests, version/support documentation, and reproducible install, update,
    rollback, and removal instructions. Installation into the normal profile
    remains a separate authorized action.
15. The Gate runs without the Companion and with it present. No Companion,
    Claude, shared contract, MCP/REST, backend authorization, or Core behavior
    changes are introduced.
16. Claude runtime regression is not claimed unless actually executed. If
    implementation remains OpenCode-only, the dependency boundary and
    repository-level non-regression evidence are recorded.
17. Runtime protocol records exact platform/SDK versions, disposable HOME/XDG,
    synthetic project/config/credentials, loopback-only fixtures, process
    ownership, time bounds, termination, cleanup, sanitized evidence, and
    verification that the normal profile is unchanged.
18. The 0248 historical partial profile is not altered by this Story; any
    inability to satisfy cleanup/restoration criteria is reported without
    claiming restoration.
19. Automated checks, deterministic tests, runtime validation, independent
    review, human acceptance, and Git delivery are reported as distinct states.
    Merge alone is not evidence of runtime compatibility.

## Decisions requiring explicit human approval

- Implementation target is the confirmed V2 2.4.1 `subagent` event with
  the event observation and hook API source checked against OpenCode
  `@opencode/plugin@2.4.0`. The plugin exports the plain V2 `{ id, setup }`
  shape and does not require that SDK as a runtime dependency. This is a
  source-level target only until separately authorized runtime validation.
  Legacy 1.18.11 and V2 2.4.0 compatibility are not claimed or evaluated.
- The owner resolved `FAILED_NON_BLOCKING`, handoff reuse/TTL, and ambiguous
  identity handling as recorded in acceptance criteria above.
- Approve the canonical repository source/package location and per-version
  installation strategy after their contracts are verified.
- Approve runtime experiments and the disposable environment before execution.
- Repository Analysis and Implementation Plan were approved on 2026-11-26.

## Workflow gates

1. Story and Repository Analysis prepared and approved.
2. Implementation Plan prepared and approved on 2026-11-26; implementation
   explicitly authorized.
3. Runtime validation only after separate runtime authorization.
4. Independent review, human Story acceptance, and Git delivery remain
   separate later stages.
