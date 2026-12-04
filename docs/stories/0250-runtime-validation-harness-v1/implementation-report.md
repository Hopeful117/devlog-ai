# Story 0250 — Implementation Report

## Repository State

- Branch: `story/0248-opencode-native-compatibility-spike`
- HEAD at implementation start: `13c27737a97f7b86a00a0011b80bd4c92c671f78`
- Worktree: modified by Story 0250 artifacts and implementation; no commit made.

## Governance

- Governing decision: ADR-084.
- Authorized Story: 0250, implementation plan approved and implementation
  authorized on 2026-11-27.
- Runtime authorization: synthetic Bubblewrap/process qualification only,
  granted on 2026-11-27. OpenCode runtime execution remains unauthorized; no
  OpenCode runtime scenario was run.
- DevLog preflight: completed before implementation; returned stale, truncated,
  low-confidence context. The current hardening preflight ended in
  `STRUCTURAL_CONTRACT_ERROR` with no grounded synthesis. Its freshness context
  was stale/truncated and supplied no project decision. Current repository
  artifacts were used for physical state. Context7 lookup was unavailable due
  to quota, so pinned OpenCode API surfaces were not verified.
- DevLog task identity: `cb4ee21e-f688-4ce2-b0ac-f25c1642d5ae` (terminal
  structural-contract failure; no trusted synthesis).

## Files Changed

- `runtime-tests/`: shared result contract, OpenCode configuration/evidence/
  profile/process/isolation primitives, deterministic fixtures, scenario
  declarations, tests, status README, and a guarded synthetic-only
  Bubblewrap qualification runner/fixture.
- `docs/stories/0250-runtime-validation-harness-v1/`: workflow status,
  non-authorizing runtime protocol, security remediation record, and this report.

## Implementation Summary

Implemented result classification, isolated configuration/profile primitives,
incremental sanitized evidence, local fixtures, and Linux PID-namespace process
containment helpers. The end-to-end OpenCode runner and version-pinned
observation surfaces remain incomplete; the README and protocol prohibit
runtime use of this revision.

## Tests

Command:

```sh
node --test runtime-tests/opencode/tests/*.test.mjs
```

Post-hardening result: **34 passed, 0 failed**. Syntax checks for the `.mjs`
files, JSON parsing for harness and Story artifacts, and `git diff --check`
passed before the qualification attempt. Deterministic tests exercise synthetic
process lifecycle and injected namespace inspection; they are not runtime
qualification.

## Mount-Order Investigation and Correction

- Bubblewrap 0.11.0 local help and the tagged upstream source
  (`containers/bubblewrap` v0.11.0, `bubblewrap.c`) establish that filesystem
  setup operations execute in argument order and `--remount-ro DEST` remounts
  only that mount point, not its descendants. Missing destination parents are
  created automatically; this builder also explicitly emits them before binds.
- Historical sequence:

  ```text
  ... --dir destinations --ro-bind trusted-files ...
      --remount-ro / --bind runRoot runRoot ...
  ```

  This made the tmpfs root read-only before Bubblewrap attempted to mount the
  writable run root onto a destination beneath it. That ordering explains the
  recorded `BWRAP_READ_ONLY_PATH` failure.
- Corrected sequence:

  ```text
  ... --dir destinations --ro-bind trusted-files ...
      --bind runRoot runRoot --remount-ro / ...
  ```

  Every destination and explicitly authorized mount is established before the
  final root remount. Because the remount is non-recursive, the root tmpfs
  becomes read-only while the earlier read-only file mounts stay read-only and
  the separately mounted, ownership-verified run root retains its configured
  writable status. `/proc` and `/dev` remain their separately mounted private
  runtime filesystems. No host-root bind, directory bind, allowlist expansion,
  or mount-permission broadening was introduced.
- `validateBubblewrapArgs` now requires this exact filesystem-operation order,
  exact read-only mount multiset, exactly one writable run-root bind, and the
  final root remount. It rejects reordered/missing remounts, mounts after the
  remount, appended commands, host-root binds, unauthorized binds, and duplicate
  mount substitutions. Run-root ownership-marker verification remains required.

## Historical Authorized Synthetic Qualification

- Environment: Linux `pop-os`, kernel `7.2.6-76070206-generic`, x86_64,
  Node `v26.10.0`; `/usr/bin/bwrap` reports **bubblewrap 0.11.0**.
  `unshare -Ur true` returned 0; this does not establish Bubblewrap mount
  capability.
- Host `ldd` enumeration identified Node dependencies
  `libatomic.so.1`, `libdl.so.2`, `libm.so.6`, `libstdc++.so.6`,
  `libgcc_s.so.1`, `libpthread.so.0`, `libc.so.6`, and
  `ld-linux-x86-64.so.2`; `/usr/bin/true` needs `libc.so.6` and the loader.
  This is host-side enumeration only; availability inside Bubblewrap was not
  established.
- Two pre-correction bounded sandbox-smoke attempts failed before PID-namespace marker
  creation. The first Bubblewrap child exited 1; the second recorded the
  sanitized diagnostic category `BWRAP_READ_ONLY_PATH` and exited 1.
  `pidns-init`/fixture did not start. The harness's initial result summaries
  incorrectly labeled missing sandbox observations `FAIL`; retained
  `result.json` summaries were corrected to scenario `INCONCLUSIVE` while
  preserving their original summaries as `result.pre-correction.json`.
  Tmpfs effectiveness, mounts, filesystem access, network isolation, and
  dependency completeness are **NOT EVALUATED**.
- Those two attempts were classified runtime `STARTUP_FAILED`, process cleanup
  `UNKNOWN` (`NAMESPACE_ID_UNAVAILABLE`), never `COMPLETE`. Sanitized
  incremental event logs and partial results remain at:
  `/tmp/opencode-story-0250-qualification-uFb8Yq/artifacts/` and
  `/tmp/opencode-story-0250-qualification-BtDOLu/artifacts/`.
  The marker-owned disposable profiles were removed. Synthetic fake-home/XDG
  sentinels and the host listener were removed/closed. No real credentials,
  normal profile, or OpenCode process were accessed.
- After deterministic checks and the independent source-only security review
  passed, the one separately authorized fresh retry also stopped before the
  namespace-init marker. It recorded scenario `INCONCLUSIVE`
  (`SANDBOX_STARTUP_UNAVAILABLE`), runtime `STARTUP_FAILED`
  (`NAMESPACE_MARKER_STARTUP_FAILED`), startup diagnostic category
  `BWRAP_STARTUP_FAILED`, and cleanup `UNKNOWN`
  (`NAMESPACE_ID_UNAVAILABLE`). No fixture started; the smoke profile was
  removed. Partial evidence is retained at
  `/tmp/opencode-story-0250-qualification-AW6A1v/artifacts/` for run
  `sandbox-smoke-9259c5c7-a05c-4cb2-af01-d2459cc3f784`.
  The harness stopped fail-closed; no lifecycle scenarios were run. The
  sanitized summary contains no lower-level diagnostic that would justify
  attributing this attempt to the previous read-only-path cause.
- Lifecycle scenarios A–F, descendant verification, unrelated-process
  protection under active sandbox cleanup, controlled runner-failure exercise,
  and host environment comparison were **NOT RUN** after fail-closed sandbox
  startup. No scenario is classified PASS.
- The mount-order correction was exercised by one fresh Bubblewrap attempt,
  but startup still failed before namespace identity or fixture readiness. Its
  effective mounts therefore remain unverified; none of the three attempts is
  PASS evidence.
- The first independent review of the correction returned **NEEDS CHANGES**
  because the protocol/report still described the old order. The documentation
  was reconciled, and the fresh re-review returned **PASS**. The post-review
  bounded retry result is recorded above.

## Known Limitations / Blockers

- No executable OpenCode end-to-end scenario runner or version-pinned fixture
  lifecycle supervisor.
- OpenCode version-specific config, invocation and effective-observation
  surfaces remain unverified.
- Plugin candidate selection is represented as metadata only; no plugin is
  loaded.
- The Linux PID-namespace supervisor and host-side namespace membership
  verification were not qualified: the namespace-init process never started.
- The corrected mount order and root-vs-child mount permissions remain
  unqualified: the authorized retry failed before effective mounts could be
  observed.
- The older direct-child-only path returns cleanup `UNKNOWN` after a spawned
  process exits. A PID-namespace run returns `COMPLETE` only when its direct
  bubblewrap child closes and two consecutive complete host `/proc` scans find
  the namespace empty. Confirmed namespace survivors or an init-reported
  survivor return `FAILED`; incomplete inspection returns `UNKNOWN`.
- The second independent review found that direct-child close was incorrectly
  treated as cleanup completion. The direct-child-only helper now returns
  `UNKNOWN` after any successfully spawned process. The PID-namespace path
  requires the unique marker, init PID 1, namespace identity distinct from the
  runner, closed bubblewrap child, and an empty host-side namespace scan before
  it reports process cleanup `COMPLETE`.
- Earlier independent-review fixes for canonical path containment, evidence
  projection, and exact runtime-version matching are preserved and covered by
  deterministic tests.
- The fresh security re-review of marker-startup handling, canonical bubblewrap
  argument validation, and stable namespace emptiness checks found that
  environment values also required pinning. Those values are now constrained
  to the declared profile and fixed harness policy. The next review found the
  host-root read-only mount still exposed host secrets; it is replaced with a
  tmpfs root and explicit read-only file binds. Further constraints limit
  these to executable runtime binaries, harness source files under the fixed
  runner/fixture roots, and shared libraries under system library roots. The
  independent source-only security re-review passed the final filesystem
  policy. Synthetic executable dependencies were enumerated on the host, but
  not validated inside the sandbox.
- OpenCode scenarios A–E were not run; Story 0249 artifacts/results were not
  changed.

## Git Delivery

- Commit created: NO
- Push performed: NO
- OpenCode runtime execution: NO
- Readiness: **BLOCKED — final independent source-only review passed, but the
  one authorized post-correction synthetic retry still failed during Bubblewrap
  startup (`BWRAP_STARTUP_FAILED`); cleanup is `UNKNOWN`. No lifecycle scenarios
  or OpenCode smoke testing ran. OpenCode remains separately unauthorized.**
