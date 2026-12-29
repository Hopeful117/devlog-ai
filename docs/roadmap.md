# Roadmap

## V1 Development Roadmap

The first version of DevLog AI focuses on proving the value of maintaining a living technical memory of software projects.

The objective is not to build every possible feature, but to validate the complete knowledge lifecycle.

## Phase 0 — Technical Foundation

Objective:

Establish the technical foundation of the platform.

Scope:

- initialize project repositories,
- implement service architecture,
- configure Docker environment,
- establish CI/CD foundations,
- prepare communication between services.

## Phase 1 — Repository Memory

Objective:

Allow DevLog AI to understand and preserve repository evolution.

Scope:

- connect Git repositories,
- collect repository activity (first commit-history import slice implemented),
- store Raw Activity (commit metadata, parents, changed files and diff statistics implemented),
- build bounded deterministic commit-diff contexts (implemented),
- assemble layered, traceable and budgeted Repository Context during knowledge selection
  (ADR-037 implemented),
- execute context construction through modular collectors, context profiles, deterministic
  ranking, diversity-aware selection and a token budget (ADR-038 implemented),
- compose versioned Context Profiles and calculate explainable multi-criteria Evidence scores
  through deterministic Context Intelligence (ADR-039 implemented),
- enrich selected source/test evidence with bounded revision-traceable content while preserving
  token budgets and configuration exclusion (ADR-044 implemented),
- expose bounded deterministic Java declaration symbols for selected source/test evidence before
  content allocation, without semantic or dependency inference (ADR-045 implemented),
- initialize or refresh repository understanding explicitly on demand (implemented through the
  single-source `describe-project-v1` workflow).
- check default-revision freshness explicitly and provide deterministic manual refresh guidance
  without passive monitoring or automatic analysis (implemented).

Current boundary:

- AI commit interpretation, validated historical events, multi-parent comparison, non-Java symbol
  extraction, symbol resolution and dependency relationships remain deferred.

Output:

DevLog AI can understand the history and current state of a project.

## Phase 2 — Intelligent Analysis

Objective:

Transform technical activity into knowledge proposals.

Scope:

- deterministic analysis,
- signal detection,
- AI analysis service,
- Engineering Event proposals,
- human validation workflow.

Output:

DevLog AI can identify meaningful project evolutions.

## Phase 3 — Knowledge Model

Objective:

Build the project's technical memory.

Scope:

- Engineering Events (single-commit, first-parent, explicitly launched validated vertical slice delivered),
- Challenges,
- Engineering Decisions,
- Project Snapshot,
- knowledge relationships.

Output:

DevLog AI maintains an evolving understanding of the project.

## Phase 4 — Documentation Outputs

Objective:

Transform knowledge into useful documentation.

Scope:

- Markdown generation,
- technical article generation,
- ADR generation,
- architecture documentation.

Output:

DevLog AI can generate documentation from validated project knowledge.

## Installation & Lifecycle (ADR-089)

The approved installation progression and its ordering are governed by
[ADR-089](decisions/ADR-089.md). Story 0294 (Phase 06, MCP Distribution &
Lifecycle) delivers verified non-activating artifact preparation; activation
remains explicit and fail-closed. Its OpenCode effective-path, compatibility,
adoption, supervisor-observation, and reconnection evidence is **deferred, not
passed**, to:

### Phase 07 — Data Protection & Recovery

[Story 0295 — Data Protection & Recovery](stories/0295-data-protection-and-recovery/story.md)
is **COMPLETED** at integrated revision
`3212a073a608eb0c598d441862fee9dab9f00777` (PR #314). Its eleven acceptance
criteria passed, including authenticated age-encrypted backups, recovery-key
custody, failure handling, and representative isolated restoration. The
operator-invoked workflow covers the standalone PostgreSQL cluster, AI Engine
stores and their encryption key, Keycloak identity data, workspaces, and
required installation configuration. Scheduled/cloud backup, destructive
restore, automatic activation, and a new orchestration platform remain out of
scope.

### Phase 08 — Deployment Management

[Story 0296 — Standalone Deployment Management](stories/0296-standalone-deployment-management/story.md)
is **COMPLETED** at integrated revision
`f8b3c3b6d29c567c02d5df19042bbd0bc9bd91cc` (PR #316). Its
[acceptance report](stories/0296-standalone-deployment-management/acceptance-report.md)
preserves the original AC01–AC16 definitions, evidence
levels, partial criteria, and deferred official provenance. It defines a bounded
operator-invoked update workflow only for installations created through the
supported standalone distribution flow, reusing verified release selection,
Compose controls, MCP safeguards, and Story 0295 backup/recovery. Compatibility
must be established for the exact release, configuration, secret, and database
migration state; unknown compatibility blocks deployment. The same-schema
functional transition does not establish a schema-changing migration path.
The release tooling can derive an exact-pair declaration from an isolated
candidate upgrade before report and manifest attestation. During the next
legitimate applicable release campaign, verify genuine attestations for the
exact v3 target manifest, complete deployment-manager package, exact
compatibility report, and corresponding immutable artifacts. Keep the current
release candidate's pair list empty absent genuine evidence; publication alone
does not authorize deployment. A shared Docker daemon restart remains untested;
the restart-policy restoration tests covered process interruptions and partial
policy application. The historical DevLog installation remains Phase 09.
Phase 09 repository analysis may propose the necessary migration operations;
any actual operation
requires explicit, appropriately scoped human authorization, without requiring
Phase 09 completion first.

### Phase 09 — Existing Installation Migration

[Proposed Story 0297 — Existing Installation Migration](stories/0297-existing-installation-migration/story.md)
is registered and **IN_PROGRESS** under human implementation authorization from
the authorized read-only assessment at
reference revision `9171c4efcd608fe98f0bfe073f54ee874d080593`. It classifies
the active installation as a historical, worktree-composed deployment rather
than a Story 0293-supported standalone installation. Operational authorizations
remain separate and are not granted by implementation authorization.

The migration is planned sequentially on the existing host, with a verified
backup and separate destination storage. Before activating or replacing an
existing MCP entry, use an isolated test client and establish the intended
client identity, effective configuration and artifact path, release/JAR
identity, supervisor instance and terminal
loaded-artifact observation, and active-session safety. Verify an operator-led
reconnection only after the intended client is stopped or disconnected. Preserve
explicit overrides and unrelated clients; do not terminate, rewrite, or force
reconnect active or unassociated instances. Record evidence separately for
client adoption, supervisor observation, and reconnection; any unavailable
identity or observation remains `UNKNOWN`.

The current Story 0294 runbook is the supporting verification record, including
the tested OpenCode 2.4.2 limitation and the AC03 / AC04 / AC11 evidence
disposition. Its isolated protocol probe is not proof of client compatibility.
These obligations remain open until Phase 09 evidence is collected; this
roadmap entry does not change Story 0294 acceptance-criteria wording or statuses.


### Phase 10 — Operational Acceptance (architectural quality gate)

Successful migration or release is not sufficient to close the Installation &
Lifecycle epic. Repeated migration and release failure cycles showed that
individually reasonable safeguards can combine into an inefficient and tightly
coupled process. Operational acceptance therefore explicitly requires:

- **Separation of responsibilities:** development, validation, distribution and
  operational actions are separate, with no step that is both producer and
  sole verifier of its own output.
- **Fast local feedback:** diagnostic iterations run locally or in disposable
  environments and never require a public release.
- **Proportionate validation:** the depth of validation follows the change's
  scope and risk, without duplicating checks across stages.
- **Fail-fast prerequisites:** every operationally detectable prerequisite is
  checked before any service interruption or authorization is requested.
- **Idempotent operations** where applicable, so a repeated step converges on
  the same state instead of failing or duplicating effects.
- **Safe recovery from partial completion:** an interrupted operation has a
  defined, verifiable recovery path that neither rebuilds nor overwrites
  completed, verified work.
- **Durable, actionable, secret-safe diagnostics:** failure evidence survives
  process termination, agent handoff and host restart, and never contains
  secret material.
- **Persistent, reproducible dependencies:** tooling and artifacts are bound to
  verified identities rather than to ambient state.
- **Maintainability:** unnecessary complexity, coupling and duplicated
  validation are removed rather than accumulated.
- **Preserved guarantees:** security, provenance, backup and explicit human
  authorization are never weakened to gain speed or simplicity.

**Validation architecture evidence (Story 0297, 2026-12-10).** The rc.10 backup
stage stopped the historical source and then failed with a `NameError` in the
backup payload plan. Operational validation had let the defect reach production:
the backup tests replaced the plan with a mock, and the Fast Validation Gate
neither checked undefined names nor ran the `tools/standalone` suite. Resolution:
the payload plan uses its own argument and is executed by a regression test; the
Fast Validation Gate now runs a pinned, hash-locked pyflakes undefined-name check
over operational tooling and the full standalone suite; CLI parser construction is
tested for every subcommand; and the real stream helpers are tested against real
subprocess and tar streams. Remaining gaps are explicit: the real preflight,
target-validation, target-Flyway and CLI dispatch bodies are not executed by the
suite and depend on live Docker, PostgreSQL and recovery state. Those paths are
exercised only by their stage evidence, and their undefined names are covered by
the static check.

**Epic closure gate.** Before the Installation & Lifecycle epic is closed, a
focused architectural assessment of the complete process must identify
unnecessary coupling, duplicated validation, circular dependencies, fragile
state transitions and avoidable operational costs. Material architectural
defects found there are corrected before closure. Minor improvements may be
deferred only with a documented justification. This gate adds no approval
gates; it is a quality requirement on the existing process.

### Human-approved suspension — 2026-12-21

The human approved suspension of the **entire Installation & Lifecycle epic**
after reviewing the remaining-work assessment in
[`hd-il-13-permanent-installation-and-claude-desktop-adoption.md`](investigations/hd-il-13-permanent-installation-and-claude-desktop-adoption.md).
The rationale is substantial remaining effort, low estimation confidence,
unresolved integration and commissioning risks, and the opportunity cost to
product development. Agent Response Reliability is now the primary development
priority.

This is a documentary suspension, not completion, operational acceptance,
cancellation, or a waiver of any criterion. No new lifecycle status is inferred.
Phases 06–08 retain their existing **scope-limited accepted/completed**
dispositions and their documented exceptions; Phase 09 / Story 0297 remains
`IN_PROGRESS`; Phase 10 and the epic closure gate remain outstanding. Global
Operational Acceptance remains suspended.

HD-IL-13 remains provisional and unaccepted. PR #418 remains open and unmerged
at `6c2ae136bc8a3e31e7b80da2183d9a7fa44d446b`; its nine successful checks are
CI evidence only. AC33 remains an unresolved merge blocker: consumers must
prove current applicability and authenticated successor continuity. AC34
remains an unresolved publication blocker: a compatible authenticated
successor must consume the baseline before publication. No successor
consumption, publication, commissioning, or operational acceptance is claimed.
The isolated operation remains `UNKNOWN` at `TARGET_SELECTED`; the independently
verified encrypted backup and all source, data, identity, configuration,
artifact, fixture, journal, and unrelated worktree evidence are to be preserved.

Canonical DevLog registry reconciliation for the provisional HD-IL-13 record
remains unresolved because bounded Story Agent requests returned execution
errors. No canonical identifier or lifecycle transition is asserted. The
2026-12-21 assessment gives planning ranges of 4–7 active days optimistically
(2–4 weeks realistically) for a minimum useful workflow on the existing
installation, 8–15 days (3–6 weeks) for HD-IL-13, and 20–35 days (6–12 weeks)
for epic closure. These are low-confidence estimates, not commitments; external
artifact/CI and human-gate elapsed time is additional. The assessment also
identifies a fresh standalone route only as a possible, non-equivalent
alternative that does not establish continuity with existing data or identity.

When operational work is later proposed for resumption, reassess actual product
needs across personal development/daily use, reliable installation/update,
historical installation recovery/migration, and external-user distribution/
production-grade acceptance. This is a future reassessment requirement, not
authorization to remove or weaken current requirements. No such reassessment
or operational implementation is authorized by this suspension.

### Human-approved resumption — 2026-12-21 (supersedes the suspension above)

The human resumed and completes the Installation & Lifecycle epic. The
suspension above is preserved as historical record and is superseded by this
resumption. Claude is the primary implementation agent for the epic. The
objective is operational reliability and sustainable development productivity,
not operational perfection; completion may take several weeks.

Priorities: resume HD-IL-13 from its existing checkpoint (not restarted);
preserve applicable architectural decisions and security requirements; keep
Answer Reliability and Relevance product work paused and Product Value
Validation suspended. Recent frontend 401 and MCP 404 observations remain
unresolved operational observations; their verification belongs to the existing
operational acceptance scope and is not resolved by HD-IL-13 completion.

This is a documentary resumption record. It claims no completion, acceptance,
merge, publication, activation, or operational acceptance. HD-IL-13 remains
provisional and unaccepted. PR #418 remains open and unmerged. Phase 09 /
Story 0297 remains `IN_PROGRESS`; Phase 10 and the epic closure gate remain
outstanding; global Operational Acceptance remains suspended. The canonical
DevLog registry status of HD-IL-13 remains UNKNOWN.

### HD-IL-13 closed by the human — 2026-12-24

This supersedes the statement above that HD-IL-13 remains provisional and
unaccepted. The human accepted AC34, AC35, AC36 and the prospective baseline of
the retained installation, then closed HD-IL-13 with the limits listed in the
[Story](stories/HD-IL-13-ADDITIVE-OWNERSHIP/story.md). Its canonical DevLog
registry status remains UNKNOWN. PR #418, open in the statement above, was
merged on 2026-12-21.

### Frontend 401 and MCP 404 diagnosed — 2026-12-28

This supersedes "remain unresolved operational observations" above. The MCP 404
matches defect D-8, corrected by PR #445. The frontend 401 came from opening the
site on `localhost`; its correction and the evidence for both are in the
[corrective Story](stories/bugfix-frontend-sign-in-401/story.md).

This closure does not change the status of Phase 09 / Story 0297, Phase 10 or
the epic closure gate. Global Operational Acceptance remains suspended.

### Product development resumed — human-approved 2026-12-24

The human reviewed the Installation & Lifecycle epic and resumed product
development, with the remaining obligations deferred. This supersedes the
2026-12-21 statement that Answer Reliability and Relevance work is paused.

- **D1 — Priority:** Agent Response Reliability is the primary development
  priority again.
- **D2 — Phase 09:** Claude Desktop is accepted as the reference client for the
  personal operational scope. The evidence and open criteria are recorded in
  [Story 0297](stories/0297-existing-installation-migration/story.md#phase-09-reconciliation--2026-12-24).
- **D3 — Phase 10:** the remaining architectural and operational acceptance
  obligations are deferred, not met.
- **D4 — Updates:** several product increments are grouped before the retained
  installation is updated.
- **D5 — Distribution:** all permanent publication controls stay in place.
  External distribution work is deferred.

Phase 10 obligations deferred by D3:

- no command cleans up an interrupted `PREPARING` operation;
- online signature failures are neither retried nor explained, and validation
  is slow;
- local validation of the application candidate is not established;
- the architecture gate is not established: authorization that depends on
  process command lines, duplicated `env_values`, the size of
  `historical_migration.py`, and exact application/Operations coupling.

Permanent distribution also remains blocked: the succession registry is empty,
there is no succession rehearsal workflow, ADR-089 is a draft and ADR-090 is
proposed.

Personal readiness is not global Operational Acceptance. The retained
installation is accepted for personal use within the limits recorded for
HD-IL-13. Global Operational Acceptance remains suspended, and the Installation
& Lifecycle epic is not closed. Product Value Validation remains suspended and
`NOT_EVALUATED`.

### Agent Response Reliability — technical scope closed, human-approved 2026-12-26

This supersedes D1 of the 2026-12-24 decisions above. The technical development
of the [epic](epics/agent-response-reliability/epic.md#cloture-du-perimetre-technique--2026-12-26)
is closed with declared limits, including Project Memory Consolidation.

- The general quality of DevLog answers is **not demonstrated**. Story 0280 remains
  `INCONCLUSIVE`.
- The remaining evaluation obligations are transferred to Product Value Validation,
  which remains suspended and `NOT_EVALUATED`. The 72-observation campaign is
  deferred and not authorized. The `PRODUCT_ASSISTED` pilot remains suspended.
- The DevLog registry and the deferred Installation & Lifecycle obligations do not
  change.
- The next product development epic is still to be chosen by the human.

### Interrupted preparation cleanup — accepted 2026-12-28

The human accepted [Story 0316](stories/0316-interrupted-preparation-abandonment/story.md).
`bootstrap.sh abandon-preparation` closes the first Phase 10 obligation deferred by D3 on 2026-12-24: no
command cleaned up an interrupted `PREPARING` operation. The command is merged but not published, so no
installation has it yet.

The other deferred obligations do not change. Phase 10 is not accepted, and global Operational Acceptance
remains suspended.

### Reliable online signature checks — accepted 2026-12-28

The human accepted [Story 0317](stories/0317-reliable-online-signature-checks/story.md). It closes the second
Phase 10 obligation deferred by D3 on 2026-12-24: online signature failures were neither retried nor explained,
and validation was slow. The change is merged but not published, so no installation has it yet. No complete
genuine update was tried with it.

The two remaining deferred obligations do not change. Phase 10 is not accepted, and global Operational
Acceptance remains suspended.

### Retained installation updated — 2026-12-28

This supersedes the statements above that Stories 0316 and 0317 are not published and that no installation has them.
With the human's authorization, ops-40 and the application built from `40cd6048` were published in Development mode
and installed on the retained installation, now at schema V114. A complete genuine update therefore ran with
Story 0317. The identities, evidence and limits are in the
[update record](investigations/mise-a-jour-v114-ops-40.md).

Semantic Story search stays off. The two remaining deferred obligations do not change. Phase 10 is not accepted,
and global Operational Acceptance remains suspended.

### Next product epic chosen — 2026-12-28

This supersedes the statement above that the next product development epic is still to be chosen. The human chose
[Mémoire toujours à jour](epics/living-project-memory/epic.md): DevLog follows the repository, recovers from failures and
states how current it is. The human validated its design the same day and authorized its first Story,
[0318](stories/0318-explicit-import-catch-up/story.md), which was implemented and accepted on 2026-12-28. Nothing is released
or activated. The design of the second Story, [0319](stories/0319-visible-failures-bounded-retry/story.md), and the
ADR-062 amendment were accepted on 2026-12-28. The Story was accepted on 2026-12-29.
[Story 0320](stories/0320-one-freshness-state/story.md) is S3, one freshness state shared by the agent and the
interface. Its design and a second ADR-062 amendment were accepted on 2026-12-29. The Story was accepted the same day.
[Story 0321](stories/0321-automatic-follow-up-on-installation/story.md) is S4: update the kept installation, enable
the follow-up, and measure it. Its design was validated on 2026-12-29 and the installation was updated to V115 the same
day. Activation is authorized without `test-ee-validation`, an obsolete project that must be removed first.
[Story 0322](stories/0322-project-administration-from-claude/story.md) lets the owner do so from Claude or the shell
([ADR-095](decisions/ADR-095.md), accepted on 2026-12-29). It is installed
and enabled on the kept installation, and was accepted the same day. The obsolete project is deleted and the seven-day trial of the
follow-up started on 2026-12-29.
[Story 0323](stories/0323-add-a-project-from-claude/story.md), adding a project from Claude, was designed and validated on
2026-12-29 with [ADR-096](decisions/ADR-096.md), accepted the same day. It is merged and published
as V117, installed on 2026-12-29, and awaits acceptance.
[Story 0324](stories/0324-safe-interrupted-updates/story.md), making an interrupted update safe to restart, was designed and
validated on 2026-12-29. It is merged and published in ops-43, installed on 2026-12-29, and awaits acceptance.
Both were [rehearsed on a disposable copy](investigations/repetition-v117-ops-43.md).

The two remaining deferred Phase 10 obligations do not change.

## Future Evolution

Potential future capabilities include:

- project assistant,
- technical debt analysis,
- advanced RAG capabilities,
- collaboration tools integration,
- OpenCode Companion Code Mode context inspection, deferred until a reliable,
  proportionate native interface exposes the exact nested result with identity
  and provenance,
- autonomous documentation workflows.

The V1 priority remains building a trustworthy project memory system.
