# Runtime Validation Harness V1

This package is a deterministic, Node-built-in-only harness foundation for
isolated OpenCode validation. OpenCode is the only implemented adapter.

## Status and safety boundary

The deterministic harness unit tests are runnable with:

```sh
node --test runtime-tests/opencode/tests/*.test.mjs
```

Runtime execution is **not enabled by this revision**. The pinned OpenCode
version and its supported observation/configuration surfaces have not yet been
verified, and the Story requires separate explicit runtime authorization.
Do not launch OpenCode, install a plugin, or run scenarios A–E using these
modules. In particular, the current adapter does not claim to observe the
effective registry, hook lifecycle, compaction, or session inventory. Those
values must remain `UNKNOWN` until supported observation surfaces are pinned.
Linux cleanup uses a dedicated bubblewrap PID namespace. The direct-child-only
`runOwnedProcess` helper deliberately reports cleanup as `UNKNOWN` after a
spawned process closes. Only `runInPidNamespace` can report process cleanup as
`COMPLETE`, and only after the namespace init/bubblewrap child closes and two
host `/proc` scans confirm the separately identified run namespace is empty.
Bubblewrap builds a tmpfs root and binds only explicit read-only regular files;
the host root is not exposed. This is not a runtime certification; end-to-end
runner wiring and authorized validation remain outstanding.

No Story 0249 artifact is modified or accepted here. Its negative runtime PASS
and positive/probe INCONCLUSIVE records remain independent.

## Layout

- `shared/result-contract/`: small, host-independent result vocabulary.
- `opencode/fixtures/`: deterministic local model HTTP and MCP stdio fixtures.
- `opencode/runner/`: config generation, sanitized evidence, profile ownership,
  Linux isolation arguments, and owned-process identity primitives.
- `opencode/scenarios/`: declared A–E scenario inputs; D/E are separately
  gated by Story 0249 authorization.
- `opencode/tests/`: deterministic tests only.

No global OpenCode configuration is read or modified. Profile and evidence
helpers require explicit caller-supplied roots; profile deletion is marker
checked and leaves sibling evidence in place. Sanitized evidence is local and
must be explicitly retained or purged by its owner. Do not copy runtime
databases, prompt text, tool arguments, credentials, or raw provider output
into version control.

## Deferred before runtime use

1. Pin an OpenCode CLI build and verify CLI invocation/configuration from its
   current, version-specific documentation and source.
2. Define a supported observer for effective session registry, plugin hooks,
   compaction, dispatch decisions, and session inventory; unsupported surfaces
   stay `UNKNOWN`.
3. Complete the executable runner, startup/readiness supervision, manifest
   reconstruction, bounded cleanup, and marker-owned retention/purge command.
4. Verify the config keys and synthetic provider protocol against the pinned
   runtime without weakening network isolation.
5. Obtain separate written authorization for each runtime scenario before
   execution. D/E additionally require Story 0249 authorization and its
   explicitly selected Gate candidate.

The present test suite validates only the deterministic pieces listed above;
it is not evidence of OpenCode runtime compatibility or Story acceptance.

## Linux process cleanup design

The OpenCode adapter uses a fresh `bwrap --unshare-pid` PID namespace and a
tmpfs filesystem root, in addition to (not as a substitute for) `--unshare-net`, a new session,
`--die-with-parent`, and a private `/proc`. One trusted `pidns-init.mjs` process
is PID 1. It starts the harness worker; that worker starts the model fixture,
OpenCode, and any MCP fixture so every owned process is created inside the same
namespace. Do not start a fixture in the host namespace and then report it as
covered.

The tmpfs root receives only explicit read-only regular files: executable
Node/runtime binaries, trusted JavaScript source under the harness's fixed code
root, and shared libraries under system library directories. Validation rejects
arbitrary directories/files and noncanonical paths. Dependencies have not yet
been enumerated for an authorized end-to-end run.

On normal completion or a timeout request, PID 1 sends SIGTERM to all other
processes visible in its dedicated namespace, waits the configured grace
period, escalates to SIGKILL, and checks `/proc` again. This namespace-wide
signal is safe only because the namespace is newly created for this run and
contains only run-created processes; the init refuses to be used as a
cross-platform or general-purpose process manager. If PID 1 exits unexpectedly,
Linux kills the remaining processes in that PID namespace. `--die-with-parent`
ties the namespace init to the harness/bubblewrap parent.

After bubblewrap closes, the host enumerates `/proc` twice and matches namespace
identity, not command names or recycled PIDs. `COMPLETE` requires both the
bubblewrap child to close and two complete, consecutive scans to find the
owned namespace empty.
Inspection errors yield `UNKNOWN`; visible remaining namespace members yield
`FAILED`. The older direct-child helper never claims `COMPLETE` after a
successful spawn. The cgroup v2 mount is present in the development
environment, but delegated per-run cgroup control was not established and no
cgroup writes were attempted; cgroups are not used.

This guarantee applies only to the Linux adapter. It is not a shared process
contract for Claude or another platform. Runner death can cause kernel cleanup
without leaving a final result, so a later observer must report `UNKNOWN` unless
it can independently verify namespace emptiness from the retained marker.
PID-namespace init exit is the kernel-backed last-resort containment boundary;
the exact end-to-end bubblewrap behavior remains unvalidated until the separate
synthetic runtime protocol is authorized.
