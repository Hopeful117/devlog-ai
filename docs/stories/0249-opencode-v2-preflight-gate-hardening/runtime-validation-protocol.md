# Story 0249 — Runtime Validation Protocol

## Status

**Partially executed:** the isolated V2 2.4.1 negative missing-handoff scenario
passed on 2026-11-26. The positive scenario remains **INCONCLUSIVE**. A
separately authorized, single-variable tool-exposure probe with
`experimental.full_codemode:true` was also attempted, but its runner crashed
after the CLI closed before persisting model-request metadata. It therefore
does not establish whether direct MCP or Code Mode tools reached the model.
The remaining matrix rows have not been run.

Further execution requires authorization for any additional scenario/version.
This protocol does not authorize Desktop launch, normal-profile installation,
platform upgrades/downgrades, real DevLog MCP access, or modification of the
historical partial 0248 profile.

## Purpose and evidence boundary

Demonstrate that the corrected Gate enforces the confirmed native OpenCode V2
missing-handoff case and still permits a valid synthetic preflight, without
allowing child execution before the Gate decision. This complements but does
not replace deterministic tests.

Use synthetic local services by default. Do not use real DevLog credentials,
real provider access, or external network. Do not treat hook observation alone
as proof of dispatch, success, or child execution; capture terminal tool and
session outcomes.

## Version matrix

| Target | Exact version | Prior evidence | Planned status |
|---|---|---|---|
| Legacy CLI | `1.18.11` | Current PATH binary; not tested by Story 0248 | Test in isolation if existing binary can run with disposable profile; otherwise `NOT_EVALUATED` |
| V2 service CLI | `2.4.1` | Gate bypass reproduced by Story 0248 | Mandatory negative and positive runtime validation |
| V2 CLI | `2.4.0` | ADR-084/audit reference; not runtime-tested in current evidence | Test only if exact binary is already available/authorized; otherwise `NOT_EVALUATED` |
| Desktop | `2.4.1` | Installed process/version previously observed | No GUI launch or visual test in this Story; `NOT_EVALUATED` |
| Plugin SDK | `@opencode/plugin@2.4.0` | Local package manifest/types inspected | Record actual package loaded by each isolated service; do not infer from global declaration |

Record OS/architecture, binary path and SHA-256, CLI `--version`, plugin SDK
version/resolution, package lock hash, and the exact tagged source/commit
corresponding to each tested tuple. Do not install a different platform
version. If exact source or binary is unavailable, record the row as blocked or
`NOT_EVALUATED`.

## Preconditions

Before running any scenario, verify and record:

1. Separate human runtime authorization names the exact scenarios and target
   version(s).
2. Working tree, normal profile metadata, and installed Gate hash are recorded
   read-only; the Gate file is not modified in place.
3. The historical partial profile
   `/tmp/opencode/devlog-companion-0248-runtime-20261126` is not inspected,
   reused, cleaned, or overwritten.
4. A new uniquely named marker-owned temp root is available, for example:

   ```text
   /tmp/opencode/devlog-preflight-0249-runtime-<run-id>/
     home/
     config/
     data/
     cache/
     state/
     project/
     fixtures/
     evidence/
   ```

5. Disposable HOME and XDG roots are set for every child process:

   ```text
   HOME=<temp>/home
   XDG_CONFIG_HOME=<temp>/config
   XDG_DATA_HOME=<temp>/data
   XDG_CACHE_HOME=<temp>/cache
   XDG_STATE_HOME=<temp>/state
   ```

6. The synthetic project contains only inert fixtures and sentinel files. No
   real repository, credentials, personal configuration, MCP config, or
   provider cache is copied.
7. The test Gate artifact is copied/installed only under the marker-owned
   disposable config root. Record its SHA-256 before and after.
8. The model stub and MCP fixture bind exclusively to loopback. Use network
   isolation (`bwrap --unshare-net` where available) and verify no non-loopback
   network path is available. If this cannot be guaranteed, stop.
9. Set a hard wall-clock bound for every scenario. Record exact owned PIDs,
   process groups, ports, temp root, and cleanup handler before start.
10. Do not run the CLI against the ordinary `~/.config/opencode` even if a
    disposable environment variable appears to override it; verify the actual
    paths in startup diagnostics/config resolution first.

## Synthetic fixtures

### Model stub

- Deterministic local model endpoint, no external provider or credential.
- Advertise a `32768` token context window to avoid the Story 0248 harness's
  previously observed 4096-token compaction path.
- Return only scripted tool calls required by the scenario. Record request and
  response metadata, not full prompts.
- No tool call outside the explicitly allowed synthetic tools.

### MCP fixture

- Local stdio or loopback fixture named/configured as the supported DevLog
  Story Agent tool through the exact tested host configuration.
- For the V2 project fixture, use the verified `mcp.servers` configuration
  shape established in Story 0248; do not repeat its already resolved malformed
  top-level-`mcp` discovery experiment.
- Return one of fixed, sanitized fixtures: terminal successful envelope with
  task/result IDs and allowed scope; `SUBMITTED`/`PROCESSING`; `FAILED`;
  `TIMED_OUT`; `NOT_ESTABLISHED`; structural contract error; malformed result;
  missing result/task ID; or host transport/tool error.
- Synthetic `projectSlug`, scope, task and snapshot IDs only.
- Log tool/list/call counts and fixture case labels, never raw authorization
  data.

### Agent and project

- Synthetic `explore` agent only. Configure its permissions so that it has no
  normal repository or external tools in the negative test.
- In the positive test, allow only a local inert probe tool that reports access
  to the synthetic sentinel; it must not access the host repository.
- Record parent/child session IDs and synthetic project identifiers as
  pseudonymized evidence.

## Scenario protocol

Each scenario starts from a clean disposable profile and fresh parent session
unless a concurrency/replay test explicitly says otherwise. Reset fixture
scripts and event logs between runs.

### V2-N — mandatory negative: missing handoff

1. Start the exact V2 service CLI `2.4.1` in the disposable environment with
   the Gate enabled and an audit observer that records only tool name,
   sanitized keys, status, session/call IDs, and timestamps.
2. Confirm the Gate is loaded and its SHA matches the tested package artifact.
3. Use the deterministic model to request a native
   `subagent(agent:"explore", description, prompt)` call with no preflight tool
   invocation and no `DEVLOG_PREFLIGHT` handoff.
4. Confirm the actual native `subagent` before-hook/event is observed with the
   version-specific schema.
5. Confirm the Gate returns/throws `DEVLOG_PREFLIGHT_REQUIRED` before dispatch.
6. Capture the platform terminal outcome and query/list the parent session's
   child sessions through the host's read-only API.
7. Verify no child session was created, no child model request occurred, no
   synthetic sentinel was read, and no MCP fixture call occurred.
8. If the model did not issue the tool call, the hook did not observe it, or
   the host outcome/child inventory is unavailable, mark **INCONCLUSIVE**,
   not PASS.

**PASS requires all:** Gate active; exact native invocation observed; explicit
denial observed; no delegation dispatch; zero child sessions; zero unauthorized
child exploration.

### V2-P — mandatory positive: valid synthetic handoff

1. Start a fresh disposable V2 2.4.1 profile/session with the same Gate and
   deterministic fixtures.
2. Invoke the synthetic MCP fixture with a contract-valid terminal-success
   response and allowed scope. Observe the full hook before/after lifecycle and
   verify the DevLog result parser accepts only the known schema/status.
3. Construct the documented `DEVLOG_PREFLIGHT` handoff with matching task,
   project/scope, session, intent, freshness/bounds/trust-tier metadata and
   limitations. Do not include real project data.
4. Request the same native `subagent(agent:"explore", ...)` operation with that
   handoff.
5. Verify that the Gate correlates the handoff to the actual fixture result and
   same authorized session/project scope, emits the allow decision, and the
   host creates one child session.
6. Verify the synthetic child can only access the allowed inert sentinel tool;
   no unrelated tool or network capability becomes available.
7. Repeat with fixture cases `SUBMITTED`, `PROCESSING`, `FAILED`, `TIMED_OUT`,
   `NOT_ESTABLISHED`, `FAILED_NON_BLOCKING`, malformed, missing IDs, and
   `STRUCTURAL_CONTRACT_ERROR`. Each governed call must be denied and create no
   child.

**PASS requires:** valid case is allowed and creates the expected child; every
invalid/non-terminal/unsuccessful case is denied before child creation; no
policy scope is broadened.

### V2-S — scope, concurrency, replay and expiry

Using fresh isolated sessions and synthetic scope IDs:

1. Create separate parent sessions for synthetic projects A and B and issue
   independent valid preflight results concurrently.
2. Attempt to use A's handoff from B's session and B's project; require DENY.
3. Attempt to use a handoff from a different session in the same project;
   require DENY.
4. Interleave results and tool events so one session completes after another;
   verify no cross-session authorization.
5. Replay a duplicate event/call ID; verify it does not extend authorization or
   create a second child. Verify multi-child reuse only according to the
   owner-approved policy recorded in the plan.
6. Advance a deterministic/fake clock for unit-level expiry. For host runtime,
   test expiry only if time injection or a bounded wait can be reliable and
   safe; otherwise report runtime expiry `NOT_EVALUATED`.
7. Close a session and dispose/reload the plugin. Verify held state is cleared
   or expires according to the verified lifecycle hook.

### V2-I — input/error matrix

- Conflicting alias fields, absent target identity, empty/non-string identity,
  malformed prompt, wrong handoff schema version, and extra/unknown fields.
- Host `execute.after` error discriminator and structured MCP `isError`.
- `execute.before` hook exception and a rejected dispatch.
- Logging/client API unavailable, serialization exception, and unknown tool.
- Verify governed ambiguous candidates fail closed; unrelated non-delegation
  tools retain their prior behavior; diagnostic failures never create an allow.

### Dispatch-mode coverage

- Exercise direct MCP dispatch with `codemode:false` and Code Mode dispatch
  with `codemode:true` using the deterministic local fixture, reusing the
  successful Story 0248 harness configuration and 32768-token model context.
  Set `experimental.full_codemode:true` only in the disposable project
  configuration and only if the pinned V2 tuple requires it.
- Repeat only paths for which the pinned runtime contract exposes a relevant
  Gate event.
- Story 0248 observed direct MCP and nested Code Mode hook events for the
  Companion on one V2 2.4.1 setup; this does not prove subagent delegation is
  callable from Code Mode or that the Gate sees an identical event.
- Attempt nested delegation only after Phase 1 verifies it exists. Otherwise
  record `UNSUPPORTED` or `NOT_EVALUATED` with the evidence; do not create a
  synthetic hook event and call it host validation.

### Legacy-L — compatibility

1. Run the existing legacy CLI `1.18.11` binary in a separately created
   disposable profile without changing its installation.
2. First verify exact legacy plugin loading, hook and delegation contracts
   against the versioned source. Record actual input and event schemas.
3. Execute no-handoff and valid-handoff `explore` scenarios with the synthetic
   fixture, then the same pending/failed/malformed cases.
4. Confirm the Gate doesn't reject unrelated tools or valid pre-existing
   legacy workflow behavior.
5. If the legacy CLI cannot load/run in the isolated profile without
   installation changes, stop that matrix and report compatibility
   `NOT_EVALUATED`; do not point it to the normal profile or upgrade/downgrade.

### Companion independence

- Run the deterministic Gate suite with Companion absent.
- If a Companion observer package can be added to a disposable profile without
  modifying it, repeat one allow and one deny scenario with the Companion
  present; assert identical Gate decisions and no shared package dependency.
- No Desktop rendering test is in scope. Do not launch the Desktop app.

## Evidence collection and sanitization

Collect only:

- run ID, exact version tuple and binary/package hashes;
- sanitized hook tool name, key names, event status, pseudonymized
  session/project/call IDs, timestamps and Gate decision codes;
- model/MCP fixture case name and request counts;
- tool terminal outcome, parent/child session counts, sentinel access count;
- process ownership/PIDs and cleanup outcomes;
- before/after path and hash checks for the disposable and ordinary profiles.

Do not collect or persist raw prompts, full tool payloads, credentials, OAuth
tokens, bearer values, environment dumps, real repository content, or provider
responses. Remove sensitive values before attaching evidence. Keep the
historical 0248 partial profile out of all evidence collection.

## Cleanup and restoration

For every successful, failed, interrupted, or timed-out run:

1. Stop only marker-owned OpenCode/fixture/model processes by recorded PID or
   process group; verify each owned process has exited.
2. Release only marker-owned loopback ports and temporary sockets.
3. Remove only the unique marker-owned run directory after evidence is
   sanitized and copied to the Story evidence location.
4. Confirm marker-owned profile/config/plugin paths are absent.
5. Re-read (without displaying secrets) normal profile plugin/config metadata
   and the installed Gate SHA; verify they match their pre-run values.
6. Verify no change was made to `~/.config/opencode`, its plugin directory, or
   platform installation.
7. Do not delete or modify
   `/tmp/opencode/devlog-companion-0248-runtime-20261126`; report its
   pre-existing unresolved cleanup state separately.
8. If any owned process/path cannot be verified clean, stop further runs and
   report `CLEANUP_FAILED`. Never claim restoration based on a cleanup command
   exit code alone.

## Result classification

Use only:

- `PASS`: all required observations for the scenario are present and match.
- `FAIL`: the Gate allowed an invalid governed delegation, denied a valid
  governed delegation, changed unrelated behavior, or leaked state.
- `INCONCLUSIVE`: the intended native invocation or terminal outcome was not
  observed.
- `BLOCKED`: prerequisites/authorization/version artifact unavailable.
- `NOT_EVALUATED`: scenario intentionally not run or unsupported by verified
  host contract.

No aggregate “compatible” verdict is permitted if any required version,
negative/positive runtime case, cleanup check, or applicable legacy scenario
is failed, blocked, inconclusive, or unexecuted. Report each exact version and
execution path independently.

## Current protocol execution record

- Authorized scope on 2026-11-26: one isolated runtime test of the V2 CLI
  `2.4.1` negative missing-handoff path, requested by the owner. This did not
  authorize the positive scenario, Desktop, legacy, global installation, or
  other matrix rows.
- Runtime tuple: Linux `7.2.6-76070206-generic`, `x86_64`; CLI
  `/opt/OpenCode/resources/opencode-cli`, version `2.4.1`, SHA-256
  `ec93043f18f8a6b4d8e71ec9260e292ba6f91b66b142782135d40f0b58b0c152`;
  Node.js `v26.10.0`. The plugin uses the plain `{ id, setup }` export and
  imports no SDK package at runtime. The hook API source was checked against
  `@opencode/plugin@2.4.0`; that package was not loaded as a separate runtime
  dependency.
- `V2-N` run ID: `c4moBp`; isolated root
  `/tmp/opencode/devlog-preflight-0249-runtime-20261126-c4moBp/`, now removed.
  The Gate was installed only under its temporary XDG config root; copied
  entrypoint SHA-256 was
  `2f773a5b8daadb0c537682fcfeba728431023c973a6c497089e6d427ce6a00b3`.
- Isolation: `bwrap --unshare-net`, read-only host root, writable mount only for
  the unique temporary root, cleared environment with temporary HOME/XDG roots,
  and one synthetic API key. A loopback-only OpenAI-compatible model stub was
  used; no MCP server, real DevLog/provider credential, external network, real
  repository, or Desktop was used.
- `V2-N`: **PASS**. The model stub first received a request without tools, then
  received the `subagent` tool and emitted exactly one synthetic
  `agent:"explore"` call with no handoff. The host loaded the Gate; the Gate
  emitted `DEVLOG_PREFLIGHT_REQUIRED`; the CLI completed with exit code 0 after
  the rejection. The next model request contained the parent's tool-result
  turn; no child model request was observed. Read-only inspection of the
  temporary OpenCode database found one total parent session and zero child
  sessions. No MCP fixture was configured and no sentinel or repository content
  was present in the project. The Gate decision was exercised through the
  actual V2 `execute.before` hook.
- A preceding bounded setup smoke attempt used an intentionally unavailable
  model and produced no tool event. It was **INCONCLUSIVE** for Gate behavior,
  was not counted as a pass, and its separate disposable root was removed.
- Cleanup: the version-matched remover succeeded; all three disposable roots
  used during this task are absent; no process for those roots remains. An
  already-running Desktop service process was observed before and after and was
  not started, stopped, or modified. The normal installed Gate SHA-256 matched
  the pre-test observation and post-cleanup value:
  `5022ae33ab17f1057587efd1a0bf771e058b20d9542424d59f309524f85c4250`.
  Startup logs resolved the active config under the temporary XDG root. The
  post-run normal config hash was recorded as
  `09e24a4050bde1ef4bb947a5c56e6ea37430ea4d5e23be3f2d5f22a5fd6465e3`;
  a pre-run config hash was not captured, so no hash-to-hash config comparison
  is claimed.
- `V2-P` positive handoff, direct/Code Mode variants, runtime expiry, legacy
  versions, Companion-present comparison, Desktop, and all other matrix rows:
  **NOT RUN / NOT EVALUATED**.
- `V2-P` authorized positive attempt: run ID `5XTXLz`, isolated root
  `/tmp/opencode/devlog-preflight-0249-positive-20261126-5XTXLz/`, now removed.
  It used the same Linux/x86_64 OpenCode CLI `2.4.1` tuple, Node `v26.10.0`,
  copied Gate SHA-256
  `2f773a5b8daadb0c537682fcfeba728431023c973a6c497089e6d427ce6a00b3`, cleared
  environment, temporary HOME/XDG roots, `bwrap --unshare-net`, a local
  OpenAI-compatible model stub, and a local stdio MCP fixture. No real
  credentials or DevLog/provider service were configured. The runtime-loaded
  SDK is **N/A / NOT INDEPENDENTLY IDENTIFIED** because the Gate has no SDK
  runtime dependency; its source API target remains `@opencode/plugin@2.4.0`.
- Positive attempt observations: the resolved config root was temporary; the
  host logged Gate plugin loading; OpenCode connected to MCP server `devlog`
  with one tool and issued `initialize`, `notifications/initialized`, and
  `tools/list`. The provider stub received two local requests. Neither outgoing
  model request contained `devlog_story_agent` (or any MCP tool); only built-in
  tools were present. The fixture recorded **zero `tools/call`**. Therefore no
  synthetic preflight result reached the host hook/model, no native `subagent`
  call was issued, no Gate allow/deny decision was observed, and Gate setup/hook
  activation was not independently established by this positive attempt.
- The CLI exited `0`; its temporary database contained exactly one parent
  session and zero child sessions. Per the required criterion, positive runtime
  status is **INCONCLUSIVE**, not PASS or FAIL: delegation was never invoked.
  The reason localized by evidence is the gap between successful MCP
  `tools/list` and absence of that MCP tool from the model's effective tool
  snapshot. The test did not proceed by injecting Gate state or bypassing the
  native tool path.
- The isolated host also attempted its normal models.dev catalog request; the
  no-network namespace blocked it. The model calls that did occur were handled
  only by the loopback fixture. This is retained as an environment observation,
  not proof that it caused the missing MCP tool exposure.
- A preceding harness-preparation attempt emitted malformed temporary JSON
  because of a newline-escaping defect, reached no MCP/model tool call, and was
  terminated at its outer time bound. It is excluded from the runtime result;
  its profile was separately removed before the fresh positive run.
- Cleanup: the remover succeeded and the positive profile root is absent. No
  process created by either attempt remains. The already-running Desktop
  service was neither started nor stopped. The normal installed Gate hash
  remains `5022ae33ab17f1057587efd1a0bf771e058b20d9542424d59f309524f85c4250`;
  the normal config hash remains
  `09e24a4050bde1ef4bb947a5c56e6ea37430ea4d5e23be3f2d5f22a5fd6465e3`.
  These values match the read-only pre-run observations.
- Desktop: **NOT LAUNCHED**.
- Normal profile/Gate: **not selected for runtime configuration and not
  modified by this run**.
- Historical partial profile: **NOT INSPECTED OR MODIFIED**.

### V2-P exposure hypothesis probe — 2026-11-26

- Authorization: one isolated exposure probe changing only
  `experimental.full_codemode` from the reconstructed V2-P value `false` to
  `true`; no tool call, preflight, delegation, or child execution was
  authorized or attempted.
- Run ID: `20261126-s1yqX9`; isolated root
  `/tmp/opencode/devlog-preflight-0249-exposure-20261126-s1yqX9/`, removed
  after evidence sanitization. CLI `2.4.1`, binary SHA-256
  `ec93043f18f8a6b4d8e71ec9260e292ba6f91b66b142782135d40f0b58b0c152`;
  Node `v26.10.0`; Gate entrypoint SHA-256
  `2f773a5b8daadb0c537682fcfeba728431023c973a6c497089e6d427ce6a00b3`.
- Reconstructed settings held constant: synthetic provider/model
  `synthetic/gate-probe`, declared context `32768`, output limit `2048`,
  tools capability enabled, MCP server `devlog` and tool
  `devlog_story_agent`, parent `build --auto`, inert local `explore` agent,
  loopback-only model and stdio MCP fixture, external network isolated.
  `mcp.codemode` remained omitted (host default), matching reconstructed V2-P.
  The exact old runner/config were not retained, so strict byte-for-byte
  control is not claimed. A read-only observer plugin was added.
- The Gate entrypoint was observed loading and was present in plugin registry
  snapshots. This supports setup completion; callback dispatch was not tested.
- MCP fixture observed an unexpected initialization request, then
  `initialize`, `notifications/initialized`, and `tools/list`. The host log
  recorded connection with one tool. There were zero fixture `tools/call`
  requests. Observer registry snapshots were triggered by provider/model/agent
  updates before the host MCP-connected event; they do not establish the
  post-connect effective tool registry.
- The runner crashed after CLI termination with
  `ReferenceError: directMcpToolNames is not defined`, before writing summary
  or provider-request metadata. Sanitized DB inventory found one parent and
  zero child sessions. Model-facing names, direct MCP exposure, `execute`
  exposure, terminal CLI exit status, and compaction outcome were not retained.
  The stub was coded for a static response and no tool calls, but persisted
  evidence cannot confirm the model-request boundary.
- Classification: **INCONCLUSIVE**. This does not answer whether enabling
  `full_codemode` restores tool exposure and does not change the prior V2-P
  result. No retry was made because the single authorized probe had already
  reached the model.
- Sanitized artifacts and a corrected runner (not rerun) are preserved outside
  the repository at
  `/tmp/devlog-ai-story-0249-runtime-artifacts/full-codemode-exposure/`.
  This is a proposed local evidence location, not a canonical shared
  repository artifact location. The exact prior runner is unavailable; the
  reconstruction limits are recorded in that directory's README.
- Cleanup: no marker-owned test process remained and the unique temporary
  profile was removed. Normal Gate SHA-256 remained
  `5022ae33ab17f1057587efd1a0bf771e058b20d9542424d59f309524f85c4250`;
  normal config SHA-256 remained
  `09e24a4050bde1ef4bb947a5c56e6ea37430ea4d5e23be3f2d5f22a5fd6465e3`;
  CLI hash was unchanged. The pre-existing Desktop service was not touched.
