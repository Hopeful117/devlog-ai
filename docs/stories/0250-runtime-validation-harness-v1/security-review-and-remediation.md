# Story 0250 — Process Cleanup Security Finding

## Finding and root cause

The second independent security review found that `runOwnedProcess` reported
cleanup `COMPLETE` when its direct child closed. The helper did not own or
inspect descendants. The root cause was treating a direct-child lifecycle event
as proof of process-tree termination.

**Impact:** a CLI or fixture could spawn descendants, exit, and leave those
processes running while the retained result claimed successful cleanup.

## Selected Linux ownership strategy

Use one fresh bubblewrap PID namespace for each OpenCode adapter worker. A
trusted `pidns-init.mjs` is PID 1, verifies its private proc view initially
contains no other process, writes its namespace identity into the run marker,
and starts the one harness worker that owns fixture and runtime startup. The
bubblewrap argument builder requires:

- `--unshare-pid` and private `/proc`;
- `--unshare-net` (independent network isolation);
- `--new-session`;
- `--die-with-parent`;
- a unique namespace marker in the run's external artifact root.

The target worker must start the model fixture, OpenCode CLI, and MCP fixture
inside that PID namespace. Spawning any of those in the host namespace is
outside the ownership guarantee. The parent confirms the marker names a PID
namespace distinct from its own and identifies PID 1 before treating membership
as run ownership.

The PID namespace is selected because the local bubblewrap help exposes
`--unshare-pid`, and Linux `pid_namespaces(7)` specifies that when the PID
namespace init exits, the kernel sends SIGKILL to the remaining processes in
that namespace. A dedicated namespace also makes `kill(-1, signal)` from its
PID 1 namespace-scoped rather than a host-wide process-name or process-group
operation. Linux process groups/sessions alone were rejected: descendants can
create another session or process group. Network namespaces are unrelated to
process ownership.

The cgroup v2 filesystem is mounted in the inspected environment, but no
per-run delegation or write permission contract was established. No cgroup
write was attempted; cgroup containment is not used.

## Termination and result semantics

`pidns-init.mjs` starts the worker only as PID 1 in the bubblewrap-created
namespace. When the worker exits or the parent requests timeout cleanup, init:

1. sends SIGTERM to all other namespace-visible processes;
2. waits a bounded grace period;
3. escalates to SIGKILL;
4. inspects its private `/proc` for remaining members;
5. atomically records its cleanup observation and exits.

If the harness/bubblewrap parent dies unexpectedly, `--die-with-parent` and
kernel PID namespace init-exit behavior provide the containment fallback. The
crashed runner may be unable to write a final result; absence of the required
post-run evidence is `UNKNOWN`, not `COMPLETE`.

After bubblewrap closes, the parent scans host `/proc` twice, separated by a
short bounded interval, for the run's exact PID namespace identity. The closed
bubblewrap child establishes that PID 1 has exited; Linux then kills the
remaining processes in that PID namespace and no new namespace process can be
created. The repeated scan provides a second observation after that quiescence
boundary. It does not signal PIDs discovered by these post-exit scans. PID reuse
is not used for ownership decisions; namespace membership is the identity. If
either scan is incomplete, the outcome is `UNKNOWN`; if a process belonging to
the run namespace is observed, it is `FAILED`.

`COMPLETE` requires:

- the spawned bubblewrap child has closed;
- a valid marker identifies a new PID namespace distinct from the runner's;
- two consecutive host-side inspections are complete and empty; and
- no host-visible process remains in that namespace; and
- PID 1 did not report a confirmed surviving process after escalation.

The legacy direct-child helper now reports `UNKNOWN` on successful spawned
process completion and `FAILED` only when that direct child is confirmed to
remain after the bounded wait. It never reports process-tree cleanup
`COMPLETE`.

Scenario outcome remains independent. `PASS` with cleanup `UNKNOWN` or `FAILED`
is not a fully successful harness execution; `isFullySuccessfulHarnessExecution`
requires cleanup `COMPLETE` along with the other successful dimensions.

## Deterministic regression evidence

`runtime-tests/opencode/tests/process-containment.test.mjs` covers namespace
membership projection, two-level descendant observation, SIGTERM grace,
SIGKILL escalation, surviving-process `FAILED`, inspection `UNKNOWN`, repeated
cleanup, unrelated namespace exclusion, direct-child-close-with-surviving-
descendant, partial startup, and cleanup inspection failure. Evidence tests
verify that sanitized observations survive cleanup failure.

These are deterministic helper/fixture tests. They do **not** execute bubblewrap
or prove the kernel behavior in this environment.

## Preserved earlier security corrections

- `isolation-linux.mjs`: canonical paths, traversal rejection, and containment
  checks remain.
- `evidence.mjs` and `model-stub.mjs`: allowlisted field projection and bounded
  tool/schema summaries remain.
- `profile.mjs`: exact version-token matching remains.

## Independent review status

The independent review reported `NEEDS CHANGES` with three findings: marker
startup failure did not initiate early bounded cleanup, exported helper
validation permitted non-canonical bubblewrap arguments, and one host `/proc`
scan was accepted as emptiness proof. The current changes add a bounded marker
startup deadline that enters the normal terminate/escalate path, a strict
allowlisted argument parser that rejects duplicate flags, appended commands,
and bind/chdir paths that differ from the caller's explicit run/project roots,
and two consecutive complete empty host scans after bubblewrap closure.

The fresh review accepted those three corrections but found that allowed
environment keys did not constrain their values. The `HOME`/XDG/TMPDIR values
could therefore point to host configuration paths exposed by the read-only
host-root bind. The current correction requires the complete ten-key runtime
environment, pins profile directories beneath the declared disposable profile,
and fixes `PATH`, `LANG`, and the synthetic fixture token to their harness
values. It also requires the fixed run layout (`runRoot/profile/project`) and
requires the namespace marker to remain beneath the run root. The bubblewrap
builder now defaults to the fixed `/usr/bin:/bin` PATH.
Regression tests reject host HOME, external writable binds, duplicate
namespace flags, and appended commands. A new independent security re-review
is pending. Runtime use remains blocked until that review is favorable and the
synthetic runtime protocol is separately authorized and validated.

That review found a further high-severity issue: even with constrained HOME
values, `--ro-bind / /` exposed host-readable credentials to the worker. The
current builder instead creates a `--tmpfs /` root and mounts only explicit
read-only regular files (Node, worker code, selected runtime executable and
required libraries), alongside the writable disposable run root. Trusted source
roots are the runner and fixture directories, derived from module location, not
caller input; additional source binds must be JavaScript files beneath those
roots, while
library binds must be `.so` files beneath system library roots. Node and the
selected runtime executable must be executable regular files. The argument
validator rejects a host-root bind, directory binds, and undeclared file
mounts. The independent source-only re-review passed this filesystem policy.
Runtime dependency enumeration and separately authorized runtime validation
remain outstanding; no runtime use is authorized.

## Limitations

- The end-to-end runtime runner is not yet wired to `runInPidNamespace`.
- Bubblewrap/PID namespace behavior, timeout escalation through its control
  channel, and survivor inspection have not been exercised at runtime.
- The minimal tmpfs root and explicit runtime file dependencies have not been
  exercised with bubblewrap. No claim is made that the current dependency list
  suffices to launch OpenCode.
- Explicit runtime binary selection and source/library file allowlists remain
  trusted configuration inputs; never populate them from runtime output or
  untrusted scenario data.
- A runner crash may prevent a final result write; recovery must remain
  `UNKNOWN` unless process emptiness is subsequently evidenced.
- The guarantee is Linux adapter-specific. It creates no shared process
  lifecycle contract for Claude or other adapters.

## Evidence sources

- Local `bwrap --help` reports `--unshare-pid`, `--proc`,
  `--die-with-parent`, and `--new-session`.
- Local `/sys/fs/cgroup` is cgroup v2, but delegation was not established.
- Linux manual page [`pid_namespaces(7)`](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html)
  documents PID namespace init behavior. No runtime experiment was run to
  validate this harness's bubblewrap wiring.
