# Story 0250 — Runtime Validation Protocol

## Authorization gate

**OpenCode runtime execution is not authorized.** The owner separately
authorized only the bounded synthetic Bubblewrap/process qualification
described below on 2026-11-27. That authorization does not cover OpenCode,
Desktop, plugins, MCP exposure, Gate/Companion, or Story 0249. A separate
explicit owner authorization is required for every selected OpenCode
executable/version, scenario set, plugin candidate (if applicable), and run
bound. Story 0249 authorization is additionally required for scenarios D/E.
Plan approval and passing deterministic tests do not satisfy those gates.

Before any future run, record: exact OpenCode path, version and SHA-256; OS and
architecture; Node version; pinned SDK/runtime observation surfaces; harness
revision; selected scenario; fixture revisions; artifact root; time bound; and
for D/E, Story 0249 Gate candidate revision/hash and authorization.

## Current execution status

OpenCode execution remains blocked. The repository implementation does not yet
provide a complete runtime invocation path, and version-specific OpenCode
configuration and observation APIs have not been validated. Do not infer
compatibility or fabricate effective-registry, plugin, hook, compaction,
dispatch, or session observations. These phases must be recorded as `UNKNOWN`
until a supported, version-pinned observer is implemented and tested.

The authorized synthetic qualification was attempted twice before the
mount-order correction; both stopped before the namespace-init marker. The
first attempt recorded a nonzero Bubblewrap exit; bounded diagnostic
classification on the second recorded `BWRAP_READ_ONLY_PATH`. Cleanup was
`UNKNOWN`; no fixture started. These historical results are not changed by the
source correction below.

### Mount-order investigation and source correction

Bubblewrap 0.11.0 local help and the tagged upstream source
(`containers/bubblewrap` v0.11.0, `bubblewrap.c`) establish that filesystem
setup operations run in argument order; `--remount-ro DEST` affects only that
mount point and is non-recursive; missing destination parents are created
automatically. The previous sequence remounted `/` read-only and then attempted
to bind the writable per-run directory beneath that root. This explains the
observed read-only-path setup diagnostic.

The builder now establishes `/dev`, `/proc`, all destination directories,
explicit read-only files, and the ownership-verified writable run-root bind
before the final `--remount-ro /`. The non-recursive root remount is intended to
leave that separate writable child mount at its configured permission while
making the tmpfs root read-only. This remains a source-level conclusion only:
the post-correction Bubblewrap run failed before the namespace marker, so it
did not validate effective mounts.
Argument validation enforces the exact mount sequence and exact mount multiset,
including rejection of mount operations after the final remount.

Qualification environment: Linux `pop-os`, kernel `7.2.6-76070206-generic`,
x86_64, Node `v26.10.0`, `/usr/bin/bwrap` version `0.11.0`. Host `ldd` listed
Node dependencies `libatomic.so.1`, `libdl.so.2`, `libm.so.6`,
`libstdc++.so.6`, `libgcc_s.so.1`, `libpthread.so.0`, `libc.so.6`, and
`ld-linux-x86-64.so.2`; `/usr/bin/true` listed `libc.so.6` and the loader.
These dependencies were not verified inside the sandbox. Sanitized evidence
from the two pre-correction attempts is retained under
`/tmp/opencode-story-0250-qualification-uFb8Yq/artifacts/` and
`/tmp/opencode-story-0250-qualification-BtDOLu/artifacts/`.
Each retained `result.json` records `STARTUP_FAILED` / cleanup `UNKNOWN` and
scenario `INCONCLUSIVE`; the initial classification is preserved alongside as
`result.pre-correction.json`. The marker-owned profiles were removed. No
fixture, filesystem sentinel probe, listener probe, or lifecycle scenario ran.

The existing deterministic suite remains available:

```sh
node --test runtime-tests/opencode/tests/*.test.mjs
```

This command does not launch Bubblewrap or OpenCode and does not run scenarios
A–E.

## Required future run controls

When runtime authorization is granted and the execution path is complete:

1. Select a fresh, unique artifact root outside the checkout. Create distinct
   disposable profile and retained sanitized-evidence directories.
2. Verify the explicit executable path/version/hash and Linux isolation
   primitive before runtime launch. Fail closed if isolation is unavailable.
3. Use a cleared allowlist environment, loopback-only synthetic model/MCP
   fixtures, no real credentials, no external network, no Desktop or normal
   profile, and no backend.
4. Persist a manifest and configuration hash before launch; record fixture
   readiness and append bounded sanitized evidence as events occur.
5. Keep scenario, runner, runtime, evidence completeness, cleanup, and
   configuration-integrity outcomes independent. Infrastructure failure alone
   is never a scenario `FAIL`.
6. Enforce a wall-clock deadline. Terminate only process identities started and
   verified as owned by the run. A timeout or ambiguous ownership is a cleanup
   failure, not permission to kill by executable name.
7. Delete only the marker-owned disposable profile. Preserve sanitized
   evidence separately; verify relevant configuration hashes afterward.
8. Report A, B-false, B-true, and C separately. Do not issue model tool calls in
   B. D/E remain separately gated by Story 0249 authorization.

## Synthetic qualification record and remaining protocol

The required deterministic checks and independent source-only security review
passed. The one separately authorized fresh synthetic retry then stopped before
the namespace-init marker: scenario `INCONCLUSIVE`
(`SANDBOX_STARTUP_UNAVAILABLE`), runtime `STARTUP_FAILED`
(`NAMESPACE_MARKER_STARTUP_FAILED`), startup diagnostic category
`BWRAP_STARTUP_FAILED`, and cleanup `UNKNOWN` (`NAMESPACE_ID_UNAVAILABLE`).
No fixture started and no effective mounts, filesystem/network probes, or
process-lifecycle cases were observed. The fail-closed harness did not proceed
to lifecycle scenarios. Retained evidence is at
`/tmp/opencode-story-0250-qualification-AW6A1v/artifacts/`, run
`sandbox-smoke-9259c5c7-a05c-4cb2-af01-d2459cc3f784`. The summary provides no
lower-level diagnostic supporting attribution to the previous read-only-path
failure. No further retry is authorized by this record.

This protocol does not authorize or launch OpenCode, Gate, or Story 0249.

1. Create a unique external artifact root and a fresh bubblewrap PID namespace
   with `--unshare-pid`, private `/proc`, `--die-with-parent`, `--new-session`,
   and `--unshare-net`. Start only the trusted namespace init as PID 1.
2. Have the init start a synthetic Node worker. The worker starts a synthetic
   parent which spawns a child and grandchild; the parent then exits while both
   descendants remain alive. All processes are created after the namespace
   marker is captured.
3. Verify the host-side marker identifies a PID namespace distinct from the
   runner, and that host `/proc` membership reports the run's namespace. Record
   only PID/start identities and namespace membership, never command-line
   contents or environment dumps.
4. Request cleanup over the init's private stdin control channel. The init sends
   SIGTERM to namespace members, waits the configured grace interval, then
   sends SIGKILL to remaining namespace members. A fixture that ignores SIGTERM
   forces the escalation path.
5. Wait for init and bubblewrap closure. Scan host `/proc` by namespace identity.
   `COMPLETE` requires a completed scan with no remaining run-namespace process.
6. Start a separate unrelated sentinel process outside the run namespace.
   Verify its PID/start identity remains unchanged and that it is never a
   target of the namespace-local cleanup. Do not select or signal processes by
   executable name.
7. Repeat the same cleanup request after namespace shutdown; it must be
   idempotent and must not affect the sentinel.
8. Run an inspection-unavailable case (for example, injected procfs read
   failure in the deterministic test harness). The result must be `UNKNOWN`,
   not `COMPLETE`; preserve the preceding sanitized evidence.
9. Test partial startup before the namespace marker, runner-parent termination,
   and a process surviving the bounded SIGKILL observation. Missing identity or
   incomplete post-run inspection yields `UNKNOWN`; confirmed namespace
   survivors yield `FAILED`.

The automated deterministic tests currently inject process inspection and
signal boundaries; they are not a substitute for this separately authorized
kernel/bubblewrap validation. No real user process, Desktop service, normal
profile, external network, or unrelated integration may be involved.

## Prohibited actions

No real provider or DevLog credentials, external network, global/normal
OpenCode profile, Desktop process, Claude, backend, Gate policy modification,
Story 0249 artifact modification, commit, push, merge, deployment, or Story
closure. Runtime evidence, harness self-test results, and human Story
acceptance are separate records.
