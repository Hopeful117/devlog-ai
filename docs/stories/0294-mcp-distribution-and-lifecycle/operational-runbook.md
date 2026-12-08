# Story 0294 — MCP Distribution & Lifecycle Runbook

This runbook supports only the existing OpenCode local STDIO MCP runtime. It
does not authorize an installation cutover, modify a client configuration, or
claim support for other clients.

## Prepare a verified artifact without activation

```sh
python3 -m tools.devlog_mcp.deploy \
  --release-dir /path/to/verified-release \
  --prepare-root /installation-owned/prepared-releases \
  --expect-tool get_engineering_context
```

Preparation verifies the official release, probes the MCP STDIO contract, copies
the manifest, inventory, MCP JAR, and any local standalone bundle into a new
unique `devlog-mcp-prepared-*` directory, then verifies that staged bundle
again. It reports `PREPARED_NOT_ACTIVATED`, selected and staged JAR checksums,
and `activation=NOT_PERFORMED`. This mode accepts no deployment target,
supervisor path, or client config; it does not overwrite an existing artifact,
change client settings, contact a supervisor, or claim OpenCode adoption. The
prepared bundle can later be supplied as `--release-dir` to the activation
command, which re-runs official verification.

The existing supervisor watches its configured JAR file. Preparation writes a
new unique path rather than that configured file; it is distribution evidence,
not activation. Use an isolated preparation root owned by the operator, and do
not repoint a client or supervisor as part of this step.

## Select and install an official release

Download the JAR, inventory, manifest, and required release assets/attestation
material from one published GitHub Release into a dedicated directory. Include
the standalone bundle when the manifest requires one. Do not select a staging
tag or an arbitrary JAR. From a trusted checkout of the release tooling, run:

```sh
python3 -m tools.devlog_mcp.deploy \
  --release-dir /path/to/verified-release \
  --target /installation-owned/devlog-mcp.jar \
  --supervisor-watch /installation-owned/devlog-mcp.jar \
  --client-config /path/to/opencode.json \
  --client-server devlog
```

The command runs the existing `tools/release/release.py verify-artifacts`
policy before probing or replacing anything. It rejects missing or invalid
proof and a manifest/JAR checksum mismatch. The supplied `--client-config` is
only a declared config source, not proof of OpenCode's effective configuration.
Until OpenCode exposes an observable effective server entry and starts that
entry, deployment fails closed with `CLIENT_EFFECTIVE_CONFIGURATION_UNKNOWN`
and does not replace the target. Replacement, when effective path evidence is
available, uses the existing same-directory atomic rename. This command is an
explicit operator action; release publication or download does not activate
anything.

The verified-release deploy command deliberately does not report overall
success after reload alone: its terminal result remains
`RELOAD_COMPLETED_ADOPTION_UNKNOWN` until the intended client is independently
observed using the selected JAR. A nonzero result in this case is not evidence
that installation or reload failed; inspect the separate identity fields.

An explicitly configured client JAR override is never rewritten. Its declared
path and checksum may be reported, but without an effective runtime observation
it remains `UNKNOWN`, even when its bytes match the selected artifact. The
command does not close or reconnect an OpenCode session. If more than one live
supervisor instance is observed, deployment is blocked as
`MULTIPLE_ACTIVE_INSTANCES_UNRESOLVED`: the current runtime does not reliably
associate each instance with a specific client configuration, and a shared
watched artifact could otherwise affect unrelated sessions.

## Read-only identity and lifecycle status

```sh
python3 tools/devlog_mcp/status.py distribution --json \
  --release-dir /path/to/verified-release \
  --target /installation-owned/devlog-mcp.jar \
  --supervisor-watch /installation-owned/devlog-mcp.jar \
  --client-config /path/to/opencode.json \
  --client-server devlog
```

The output keeps the selected release checksum, installed checksum, any
declared client checksum, and each supervisor-observed loaded checksum separate.
OpenCode 2.4.2's config endpoint reports source documents, while its MCP list
and connect APIs report runtime registry state. A source document alone does
not prove effective configuration. Missing or unobservable evidence is
`UNKNOWN`; a checksum is content identity, not proof that a client adopted or
started that artifact. Diagnostics omit raw command arguments and
secret-bearing configuration.

Per-instance outcomes are independent. `COMPLETED` requires every intended
running instance to have a terminal successful reload observation. Zero running
instances, missing events, timeout, failure, and partial completion are not
success. A timeout or partial result requires read-only status inspection and
operator reconciliation; do not retry an installation blindly.

## Client adoption and reconnection

Installation and supervisor reload do not establish client adoption. Verify
the intended OpenCode server entry and observed loaded checksum separately.
Reconnect only after the intended test client has already been stopped or
disconnected, then verify the newly started instance and its loaded checksum.
Never terminate, rewrite, or force-reconnect an active or unrelated client.
This runbook does not automate reconnection. Other clients and configurations
that cannot be observed remain unsupported or `UNKNOWN`.

## Proposed Phase 09 verification scope

This is a scope-reconciliation proposal only; it does not change the approved
AC03, AC04, or AC11 wording or mark unexecuted evidence as passed. The tested
OpenCode 2.4.2 isolated invocation discovered config source documents, but its
live MCP registry was empty and its native connect operation returned
`McpServerNotFoundError`. This is a limitation of that tested invocation; it
does not establish general OpenCode incompatibility.

Current evidence disposition (not an acceptance-criteria rewrite):

| Criterion | Evidence status |
|---|---|
| AC03 | **Incomplete / UNKNOWN** — config source documents were visible; effective MCP runtime entry and JAR path were not. |
| AC04 | **Partial** — synthetic MCP STDIO probe passed; OpenCode adoption/compatibility was not demonstrated. |
| AC11 | **Not proven** — no client-started artifact, matching supervisor observation, or safe reconnect evidence. |

Defer remaining existing-installation checks to Phase 09 — Existing
Installation Migration. Before any activation, use an isolated test client and
collect separately:

1. OpenCode version and invocation, discovered config source list, and native
   effective MCP server/runtime state.
2. Selected official release-manifest identity and prepared JAR checksum.
3. Actual client-started process evidence tying the effective command and JAR
   path to that checksum; include a successful MCP initialize and tools/list
   exchange.
4. The intended supervisor instance identity and its terminal loaded-checksum
   observation for that same artifact.
5. Evidence that the isolated client is stopped or disconnected before an
   operator-initiated reconnect, followed by a new process identity and separate
   artifact-checksum observation.
6. Any explicit override path, ownership, compatibility result, and evidence
   that the override was not rewritten. If an identity or observation cannot
   be obtained, record it as `UNKNOWN`.

Residual risks are effective path/override ambiguity, unproven OpenCode adoption
and reconnect behavior, and unassociated multiple live instances. Phase 09 must
not activate or replace an existing artifact until intended client identity,
effective path, supervisor target, artifact identity, and active-session safety
are established. Preserve the existing multi-instance block; do not terminate,
rewrite, or force-reconnect active or unrelated clients. Protocol-only probe
success does not establish client compatibility.

Authentication, bearer renewal, actor identity, and human delegation remain
owned by the existing supervisor and Core authorization paths. Do not copy
credentials into release directories, client configuration diagnostics, or
support reports.
