# Story 0292 — Release Engineering Foundation

The human approved the bounded design and authorized implementation. Reference
and implementation base: `075ebba63d2cd9a556d22afec79970b2c96a40ad`.
Canonical DevLog UUID: `025a90ac-0692-4f46-814c-1d8b1c77aee0`;
canonical status: `IN_PROGRESS`.

```text
DEVLOG_PREFLIGHT: DOCUMENTARY_EXCEPTION
STORY_AGENT_EXECUTED: false
SCOPE: RELEASE_ENGINEERING_FOUNDATION_IMPLEMENTATION
REFERENCE_REVISION: 075ebba63d2cd9a556d22afec79970b2c96a40ad
```

ADR-089 remains `DRAFT`. Use its approved foundation and Story 0291's
[minimal installation contract](../0291-configuration-surface-reduction-validation/standard-installation-contract.md).
Configuration Architecture is closed. Operational validation of Story 0287
remains suspended.

## Scope and approved design

Produce a single coherent DevLog release candidate, next `v0.4.0-rc.2`,
from one exact authorized `main` revision. Build Core, AI Engine and Frontend
OCI images for Linux/amd64 and the executable Java MCP Server JAR. Use GitHub
Actions, the existing build definitions and shared CI checks, GHCR, and GitHub
Releases. The workflow is explicitly dispatched with a SemVer and full SHA.
Internal package versions and bit-for-bit reproducibility are outside scope.

Validate version/ref conflicts, serialize release attempts, and make partial
publication recoverable without overwriting existing releases. Push only
after all required builds and checks. Prepare draft assets and finalize only
after the exact remote artifacts, provenance and provider-free runtime pass.
The approved distribution is public, including OCI staging after security
checks and before finalization. Use job-level least privilege and protect
publication writes; exclude credentials, secrets and installation data.
Use no new permanent secret. Prefer GitHub attestations; if
unsupported or inaccessible, block final publication pending human approval
of a proportionate alternative.

Use a versioned, deterministically validated JSON manifest: release version,
source and workflow execution identity, validated platforms, OCI digests, MCP
JAR and SHA-256, provenance evidence, source-pinned configuration/migration
references, and tested compatibility scope. It contains no installation state
or credentials. Available, installed and actually active are distinct states.

Use isolated remote-artifact validation with synthetic inputs, no rebuild,
no live provider, and a minimal MCP STDIO smoke test. Installation/activation
of MCP, Standalone Distribution, Deployment Management, recovery, migration
of an existing installation, and Operational Acceptance are deferred.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC01 | SemVer + exact Git revision identify the release; reject conflicts and silent substitution. |
| AC02 | Explicit dispatch on an authorized revision; ordinary merges cause neither release nor deployment. |
| AC03 | Build and check all four components from the same revision. |
| AC04 | Three digest-identified OCI images and a verifiable SHA-256 for the MCP JAR. |
| AC05 | A validated versioned manifest binds all four artifacts without secrets or invented guarantees. |
| AC06 | Verify provenance under an approved trust policy; disclose and block on unavailable required proof. |
| AC07 | Missing/partial/unverified artifacts never become a complete release; no silent overwrite. |
| AC08 | Retrieve and verify exact remote OCI digests without GHCR credentials and read back the draft assets without rebuilding; verify public Release downloads after finalization. |
| AC09 | Isolated provider-free runtime and existing capability guarantees are preserved. |
| AC10 | Explicit public-distribution authorization, pre-exposure screening with no sensitive data detected, least-privilege write controls, redacted diagnostics, and no publication from untrusted workflows. |
| AC11 | Claim only validated platforms and compatibility; no implied rollback or recovery. |
| AC12 | Separate production, publication, installation and activation; no effect on the active installation. |

## Gates and evidence

Before human review: implement in the dedicated worktree, use deterministic
and negative tests and isolated builds as appropriate, and report exact
results and limits for AC01–AC12. Do not commit, push, merge, dispatch the
release workflow, create remote tags/releases, or publish packages yet.
AC06, AC08 and AC09 require actual remote evidence before final acceptance.
The Story stays `IN_PROGRESS` until the first release candidate is produced
and verified under the separately approved delivery and publication gates.

The [release contract](release-contract.md) documents inputs, provenance,
permissions, manifest structure, verification, publication and retry policy.

No real provider, external generation/embedding, operational ingestion,
synchronization or indexing, migration of an installation, operational V1–V3,
budget or ranking change, or weakening of `DOCUMENTARY_STRICT` is authorized.
