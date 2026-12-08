# Story 0294 — MCP Distribution & Lifecycle

## Status and authority

**COMPLETED — human accepted the approved scope-reconciled Phase 06
deliverable.** This does not claim that every criterion in the original scope
was verified or passed. Canonical Story UUID:
`2bb30134-fccf-4c0d-abe4-c71d30874ad3`.

Canonical DevLog lifecycle transitioned to `COMPLETED` at integrated revision
`deecf809271373e973eac9c40e06ae67ff8e15c3`. PR #312 merged reviewed commit
`b662a0359d875fc988c9c7a636e46f4c67c8a250`; all seven reported protected CI
checks passed. The complete MCP runtime suite passed 134 tests before
integration; the reviewed implementation was unchanged afterward.

This Story is the Phase 06 increment in the roadmap recorded by ADR-089. It
does not accept ADR-089, authorize an installation cutover, or reopen Story
0293. Implementation authorization is the separate human mandate recorded
above. Story 0293's AC evidence and explicit acceptance waiver remain unchanged.

## Human-approved scope reconciliation — 2026-12-08

The deliverable for this increment is verified, non-activating MCP artifact
preparation, with activation kept explicit and fail-closed. The remaining
OpenCode effective-path, compatibility, adoption, supervisor-observation, and
reconnection evidence is deferred to Phase 09 — Existing Installation
Migration, as approved by the human on 2026-12-08. This reconciles delivery
scope only; it does not rewrite or waive AC01–AC11. The actual evidence
disposition remains recorded in the operational runbook: AC03 incomplete /
UNKNOWN, AC04 PARTIAL, and AC11 NOT PROVEN.

The residual risks, mandatory Phase 09 safeguards, and evidence checklist are
recorded in `operational-runbook.md` and the Installation & Lifecycle roadmap
entry in `docs/roadmap.md`. Human approval of this scope-reconciled closure does
not claim full OpenCode compatibility or adoption. The original AC01–AC11
definitions remain unchanged; their actual evidence disposition is recorded
below and in the runbook. In particular, AC03 remains incomplete / UNKNOWN,
AC04 remains PARTIAL, and AC11 remains NOT PROVEN.

## Objective

Make the independently released MCP JAR usable by the existing local STDIO
runtime without requiring a development checkout, while preserving the existing
supervisor, authentication/delegation boundaries, and active MCP sessions.
Ensure that the artifact selected for installation is the artifact actually
resolved by the intended client runtime, and report artifact, compatibility,
and per-instance lifecycle outcomes truthfully.

This is a focused distribution and runtime integration increment, not a new
supervisor, CLI, orchestrator, installation state machine, or client-wide
automatic update mechanism.

## Governing context

- ADR-089, especially invariants I1–I8, I10, I12, I14, and the MCP lifecycle
  section. ADR-089 remains `DRAFT`.
- Story 0292 release contract and Story 0293 accepted distribution evidence:
  reuse the official manifest, trust, and verification mechanisms; do not
  change or republish their historical releases.
- Story 0172: reuse the existing MCP supervisor and its observable instance
  lifecycle.
- Story 0174: preserve bearer renewal, authentication recovery, and reconnection
  safeguards.
- Story 0288: resolve the known mismatch between `DEVLOG_MCP_JAR`, deploy
  `--target`, and client configuration; preserve deliberate compatible
  overrides and verify the loaded artifact rather than assuming it.

## Scope

### In scope

- Resolve the MCP artifact from an explicitly selected, verified official
  release and its manifest identity, independently of the source checkout.
- Define and validate the relationship between the selected artifact,
  installation-owned artifact path, deployment target, supervisor watch path,
  and effective client command/configuration.
- Reuse existing trust verification, deployment probing, atomic replacement,
  and supervisor lifecycle mechanisms where suitable; make only the minimum
  changes needed to integrate them.
- Establish explicit compatibility checks for the released artifact and the
  existing STDIO runtime/client protocol contract. Do not claim support for
  untested clients or combinations.
- Define safe behavior for multiple running instances, including per-instance
  outcome reporting, no silent partial success, and no disruption of active
  sessions without an explicitly authorized procedure.
- Verify that the intended client resolves and starts the selected installed
  artifact, and that the existing supervisor observes that same artifact for
  that client instance. Do not treat successful installation or supervisor
  reload as proof of client adoption.
- Preserve existing client-specific artifact overrides when they are explicit
  and compatible. Detect and report them; do not silently rewrite client
  configuration or redirect unrelated clients.
- Define safe reconnection using the existing client/runtime and supervisor
  behavior. Verify the intended client's reconnect outcome separately from
  artifact installation and supervisor reload, without terminating or forcing
  reconnection of an active session.
- Provide read-only diagnostics that identify selected, installed, and
  supervisor-loaded artifact identities and distinguish unavailable,
  mismatched, stale, and unknown observations. Do not expose bearer tokens,
  secret-bearing configuration, or sensitive command arguments.
- Add isolated tests using synthetic artifacts, fake clients/supervisors, and
  temporary paths. Do not mutate an active user installation as acceptance
  evidence.

### Explicitly out of scope

- Reopening Story 0293 or repeating its waived standalone-installation
  acceptance campaign.
- Changing Story 0293 AC01–AC18 evidence statuses or representing waived,
  unexecuted tests as passed.
- Changing ADR-089 from `DRAFT`, or changing the official release manifest,
  trust policy, release workflow, or published artifacts.
- Workflow action version migrations, Node runtime migration, `punycode`
  warnings, or unrelated CI maintenance.
- A new supervisor, generic CLI, orchestration service, persistent installation
  state machine, or administration UI.
- Automatic updates, client-wide activation, migration of active installations,
  or changes to unrelated client configurations.
- Changes to MCP authentication, human delegation, project authorization, or
  provider credentials except to preserve and test existing guarantees.

## Work packages

### WP1 — Release artifact resolution and identity

Specify how a selected official release resolves to its MCP JAR using the
existing manifest and verification contract. Validate the artifact identity
before installation and keep selected, installed, and observed-loaded identity
distinct. Reject absent, mismatched, unsupported, or unverifiable artifacts
without changing the installed artifact.

### WP2 — Installation/client path ownership

Define one authoritative installation-owned artifact location and deterministic
resolution rules for the deployment target, supervisor watch path, and client
configuration for the existing OpenCode local STDIO runtime. Preserve any
explicit client override as user-owned configuration; do not rewrite it or
redirect an unrelated client. An override is in the supported path only when
its selected artifact identity and compatibility can be verified; otherwise
report it as unsupported or unknown. Detect path divergence before claiming a
deployment or reload succeeded. No support claim is made for other clients
without separate evidence.

### WP3 — Compatibility-safe lifecycle

Integrate with the existing supervisor's probe, atomic replacement, reload,
and event reporting. Specify the behavior for zero, one, and multiple running
instances; partial failures; timeouts; and active sessions. An operation must
not report global success if any intended instance remains unknown, mismatched,
or failed. Do not interrupt an active session absent an authorized procedure.
Verify that each intended client uses the selected artifact and that the
supervisor observes that same artifact. Activation is an explicit operator
action through the existing deployment path, never an automatic consequence of
release publication or artifact availability. Preserve explicit compatible
client overrides, and document any unsupported override as unknown or
unsupported rather than silently changing it. Safe reconnection is limited to
an operator-initiated reconnect after the client is already stopped or
disconnected; never terminate or force-reconnect an active client session, and
never claim client recovery from installation/reload evidence alone.

### WP4 — Diagnostics and verification

Expose redacted, read-only status for selected release/artifact, installed
checksum, effective client/runtime path, loaded checksum where observable,
compatibility result, and per-instance lifecycle status. Test rejection and
failure paths as well as successful isolated resolution/reload.

## Acceptance criteria

- **AC01 — Verified release selection:** The chosen MCP artifact is resolved
  from an official release manifest and passes the existing applicable
  verification policy before installation. Source-checkout paths are not
  required for the selected release artifact.
- **AC02 — Identity consistency:** Selected, installed, and observed-loaded
  artifact identities are separately represented. A missing or unequal
  identity is reported as mismatch/unknown, never inferred to be success from
  a successful download, probe, or atomic copy alone.
- **AC03 — Single effective path:** For the existing OpenCode local STDIO
  runtime, the deployment target, supervisor watch target, and intended
  client's effective JAR path are resolved and checked before activation.
  Divergent paths fail closed or produce an explicit non-success diagnostic
  without modifying unrelated paths. No other client is claimed supported by
  this Story without separate evidence.
- **AC04 — Compatibility evidence:** The artifact is checked against the
  supported MCP STDIO protocol/runtime contract and the declared client scope.
  Unsupported and untested combinations remain explicitly unsupported or
  unknown; no broad client compatibility is inferred.
- **AC05 — Safe replacement:** A rejected candidate leaves the installed
  artifact unchanged. Accepted replacement is atomic and the supervisor
  reports a terminal outcome for each intended instance.
- **AC06 — Active-session safety:** No test or default lifecycle operation
  terminates an active client session. Any operation that could require session
  interruption is blocked until an explicit, reviewed procedure authorizes it.
- **AC07 — Partial and unknown outcomes:** Zero-instance, multi-instance,
  timeout, reload failure, missing observation, and partial completion are
  distinguishable. Aggregate status is not success while an intended instance
  is failed or unobserved.
- **AC08 — Authentication and delegation preserved:** Existing bearer renewal,
  actor identity, and human-delegation behavior remain intact. Diagnostics and
  logs do not disclose credentials or secret-bearing configuration.
- **AC09 — Isolated validation:** Automated tests cover artifact identity and
  verification failures, path divergence, atomic replacement, successful and
  failed reloads, multiple instances, and redacted diagnostics using isolated
  fixtures. No production installation or live client is mutated.
- **AC10 — Operational documentation:** Document artifact selection, path
  ownership, compatibility limits, per-instance status interpretation,
  recovery from failed/partial reload, and the boundary between release
  publication and explicit installation activation.
- **AC11 — Client adoption and safe reconnection:** For the existing OpenCode
  local STDIO runtime, evidence shows that the intended client resolves and
  starts the selected artifact, the supervisor observes that same artifact for
  the intended instance, and a safe operator-initiated reconnect after the
  client is stopped or disconnected uses that artifact. Existing explicit
  client overrides are preserved and individually identified; compatible
  overrides are validated, while unsupported or unobservable overrides remain
  `UNKNOWN` or unsupported. Client adoption, supervisor observation, and
  reconnection are separate outcomes; missing evidence is `UNKNOWN`, not
  success. No active or unrelated client is terminated, rewritten, or forced to
  reconnect.

## Dependencies and ordering

- Story 0292's official release manifest and MCP artifact verification contract.
- Story 0293's accepted public distribution evidence; no repeat of the waived
  installation campaign.
- Existing supervisor/runtime behavior in Story 0172 and authentication/
  reconnection safeguards in Story 0174.
- Story 0288's configuration ownership and artifact-path divergence findings.
- Human review of this proposal and explicit implementation authorization.

## Required validation

- Focused unit tests for artifact resolution, identity comparisons, path
  ownership, failure aggregation, and redaction.
- Runtime tests with fake MCP processes and isolated supervisor state for
  candidate rejection, atomic replacement, reload success/failure, timeout,
  zero instances, and multiple instances.
- A non-mutating compatibility smoke test against the declared STDIO contract.
- An isolated end-to-end test proving that the verified selected artifact is
  the one resolved by the intended test client and observed by the supervisor,
  including supported override resolution and a safe reconnect after an
  authorized transition.
- Review of the complete diff and explicit confirmation that no active
  installation, client configuration, official release, or unrelated workflow
  was modified.

## Fixed implementation constraints

None beyond human review and explicit implementation authorization. The
implementation contract is fixed: the initial claimed client scope is the
existing OpenCode local STDIO runtime; other clients remain unsupported or
unknown absent separate evidence; activation remains explicit and operator
initiated; existing overrides are preserved and never silently rewritten; and
reconnection may be tested only after the intended client is already stopped
or disconnected. No implementation may interrupt an active or unrelated
session.
