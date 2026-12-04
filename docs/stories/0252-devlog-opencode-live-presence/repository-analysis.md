# Story 0252 — Repository and Reuse Analysis

## Workflow status

**Prepared for owner review — no implementation or runtime authorization.**
This analysis is grounded in the current repository and the available pinned
SDK declarations. It does not certify live Desktop behavior.

## Repository state and Story number

- Worktree: `/tmp/opencode/devlog-ai-story-0251`
- Branch: `story/0251-devlog-companion-dynamic-presence`
- HEAD: `0414bd390ebaa267c39a7e97b27c371eda95f84a`
- The worktree was clean before these preparation artifacts were added.
- The tree matches the merged PR #250 content described in the prior handoff;
  this is not a Story 0252 implementation branch.
- Numeric Story directories stop at 0251. `0252` is therefore the next
  repository Story number. No 0252 artifact existed before this preparation.
- The separate `/home/ludo/workspace/devlog-ai-story-0248` worktree contains
  pre-existing 0248/0251 modifications and untracked 0250/runtime-test work.
  It was inspected read-only where SDK declarations were needed and must remain
  untouched. Stories 0249 and 0250 remain suspended.

## DevLog context and limits

The earlier DevLog preflight, recorded in the handoff, returned bounded,
stale/partially-fresh and truncated context with low confidence and omitted
relevant source/ADR content. It contributes no authoritative implementation
decision for this Story. Current repository sources and ADR-084 govern physical
state and architectural constraints; no unsupported DevLog synthesis is relied
upon. Story 0251 is the latest registered Story per the earlier project-story
lookup; repository numbering independently confirms 0252 as the next local ID.

## Governing evidence

- `docs/decisions/ADR-084.md`: accepted architecture and presence semantics.
  It requires server-boundary authorization and says IDs/paths are selectors,
  not authority. It also recommends a Claude regression-baseline Story as the
  next sequence item and places OpenCode observer/presence delivery later in its
  adoption sequence.
- `docs/stories/0248-devlog-opencode-native-compatibility-spike/`: source and
  runtime evidence explicitly do not certify the RPC/session authorization
  boundary or a supported Desktop/sidecar pairing.
- `docs/stories/0251-devlog-companion-dynamic-presence/`: establishes the
  completed simulated UI milestone and the current GUI-only package boundary.
- `opencode-mod/devlog-companion/src/server.js`, `model.js`, `rpc.js`,
  `ui-state.js`, `gui.tsx`, and `tests/`: current implementation and test
  baseline.
- `claude-mod/devlog-companion/hooks/register.tsx`: inspect-only behavioral and
  visual reference. It is not a reusable OpenCode adapter and is not modified.
- Pinned `@opencode/plugin@2.4.0` declaration files found in the separate
  existing worktree's installed dependency tree; declarations are SDK evidence,
  not runtime proof.
- Exact tagged SDK source checked read-only at OpenCode tag `v2.4.0`:
  [`packages/plugin/src/gui/core.ts`](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/plugin/src/gui/core.ts),
  [`packages/plugin/src/gui/host-apis.ts`](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/plugin/src/gui/host-apis.ts),
  [`packages/plugin/src/gui/registries.ts`](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/plugin/src/gui/registries.ts),
  and [`packages/plugin/src/promise/rpc.ts`](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/plugin/src/promise/rpc.ts).
  The tagged RPC source confirms that its handler context contains `signal`
  and `error`, not caller identity. The tagged GUI source confirms the IPC
  `Caller.window` and the routed `MountedSession` passed to panel rendering.
- Current OpenCode GUI/RPC documentation was also checked as secondary context.
  It describes the GUI process split and notes that RPC event subscribers
  receive events across locations; it is not treated as a version-pinned
  runtime guarantee.

## Current OpenCode implementation and reuse

### Observer and projection

`src/server.js` installs `execute.before`/`execute.after` hooks, records matching
DevLog tools through `createProjectionStore`, and registers `snapshot`. The
observer is isolated from tool results with catch blocks. `model.js` has
bounded session history/active calls and retention, identifies a small explicit
set of DevLog tool names, decodes bounded task/operation identifiers and
statuses, and derives a basic presence. Existing semantics correctly preserve
attempt versus reported result, incomplete calls, and `UNKNOWN` connectivity.
These are strong reuse candidates, subject to adding tests for authorization,
lifecycle gaps, and the full ADR-084 reducer semantics.

The server handler accepts `sessionID` from the RPC input, fetches that session,
and checks project, directory, and workspace equality with the plugin location.
This is useful scope filtering but does not prove that the requesting Desktop
window is authorized to read that session. IDs/paths are not authorization.

### RPC and Desktop UI

`rpc.js` defines a snapshot request carrying only a client-provided `sessionID`.
The standard RPC handler context in the pinned declarations exposes only
`signal` and an error factory; it has no caller/window/session identity.
`gui.tsx` currently renders a static `IDLE` panel. The production package
exports only the experimental GUI entry; its allowlist excludes server/RPC
files. Live communication must preserve package boundaries and use a documented
host-native mechanism rather than importing the server observer into the GUI.

`ui-state.js` already provides a composite session scope, abortable requests,
and stale-response guards. These are reusable client-side correctness
mechanisms, but they do not authorize a server read.

### OpenCode GUI IPC alternative

Current OpenCode GUI documentation and the installed 2.4.0 declarations describe
main-to-window IPC. IPC `Caller` identifies the calling Electron window, and
state/events can be delivered to one window. The main context can enumerate
windows and server endpoints.

The same pinned declarations also provide a host-routed `MountedSession` to
session panel render callbacks (`PanelProps.session`) and expose
`ctx.sessions.current()` in the GUI window. The mounted session object follows
the host's current route and has a stable per-visit key/session/server identity.
Thus, the GUI adapter has a native way to learn which session its panel is
currently rendering; this is stronger than an arbitrary text field supplied by
the user.

This does **not** establish server-side authorization. The server-plugin RPC
handler still receives no caller/window/session identity, and an IPC `Caller`
contains a window ID but no session identity. Passing `MountedSession.id` over
RPC or IPC does not let the server independently verify that this is the
requesting caller's authorized session. An IPC broker could keep per-window
state, but the declarations do not establish a trusted, server-verifiable
binding from that broker state to the server RPC request or event recipient.
Therefore the client-side route binding is a useful implementation input, not
an authorization proof. **At the time of this investigation**, the draft's
server-authorization criterion blocked this option. The owner has since
approved the narrower trusted-GUI presentation model in principle; the proposed
ADR-084 amendment records that exception without claiming server authorization.

### Claude reference and reuse boundary

Claude's Companion has operation tracking and a presentation model, but its
atoms/hooks and host APIs are platform-specific; its current trace credential
path is expressly not a model to reproduce. ADR-084 permits sharing only
demonstrated semantics. No shared executable artifact is necessary for this
increment, and changing Claude would expand risk and violate scope. Reuse the
OpenCode projection and pure reducers, and use Claude only as a read-only
behavioral reference.

## Architecture and governance finding

The owner has formally accepted the focused dated amendment to ADR-084 and
approved the revised Story/plan on 2026-11-27, including GUI-only native
observation and the trusted OpenCode GUI plugin model for this limited
presentation feature. This resolves the architectural interpretation and
sequencing gates, but does not itself authorize production implementation.

The owner has also resolved sequencing for this narrow work: OpenCode-only
development may proceed before full Claude runtime qualification if Claude
files/behavior, shared runtime, backend, and integration contracts remain
unchanged. Claude qualification remains required before claiming full
cross-platform compatibility.

## Native GUI observation investigation (OpenCode v2.4.0)

This investigation is source/declaration based. It did not enable RPC, launch
Desktop, reload a profile, or exercise the protocol at runtime. The pinned
`@opencode/plugin@2.4.0` declarations in the isolated audit dependency tree and
the exact OpenCode `v2.4.0` source were inspected read-only.

### Native capabilities confirmed

- `PanelProps.session` is a reactive `MountedSession`; `session.id`, `key`,
  `server`, and `directory` are host-routed values. The panel remains mounted
  across route changes, so it must read the current `props.session` rather than
  capture it. `MountedSession` carries identity/data, not actions.
- `MountedSession.server` is a `ServerRef`; it exposes that server's
  `OpenCodeClient` and reactive `Data` cache. `Data.session.message.list(id)`
  and `.get(id, messageID)` expose loaded transcript rows. The client supports
  loading/syncing messages, but a Companion need not make an additional
  DevLog/MCP call and should not fetch more transcript solely for presence.
- Assistant tool parts expose `name`, `id`, optional `executed`, `time.ran`,
  `time.completed`, and states `streaming`, `running`, `completed`, or `error`.
  `running` is positive evidence of host dispatch; `streaming` alone is only a
  pre-dispatch/input attempt. Completed/error states give terminal platform
  outcomes, not necessarily successful DevLog business outcomes.
- The native `Data` API offers typed `on(type, handler)` and `listen(handler)`;
  subscriptions return an unsubscribe function. Server events include
  `session.tool.called`, `.success`, `.failed`, execution started/succeeded/
  failed/interrupted, `session.idle`, and `mcp.status.changed`. Tool events
  carry `sessionID`, assistant message ID and call ID; session status and MCP
  status are separate evidence, not interchangeable connectivity claims.
- Direct MCP calls appear as ordinary host tool parts/events with normalized
  tool names. The existing observer allowlist recognizes direct DevLog aliases
  and the `mcp__devlog__` namespace form; matching should remain explicit and
  version-tested.
- Code Mode's model-facing call is the outer `execute` tool. Its output
  metadata/progress carries `toolCalls` rows (`tool`, `status: running |
  completed | error`), while nested calls use the host tool executor with
  `codemode: true`. The existing Story 0248 isolated protocol observed nested
  DevLog-named calls in server hooks. GUI transcript evidence can recognize
  nested calls when those rows are present in outer `execute` metadata. It
  cannot claim a nested call before that progress row arrives, and outer
  `execute` completion is not proof that each nested DevLog call succeeded.
- The GUI host owns panel route updates and window lifetime. Reactive getters
  and Solid cleanup can follow session switches, detach subscriptions on
  teardown, and avoid stale local updates. On panel reopen, previously loaded
  transcript/cache state can be re-read; if absent, stale, or loading, use a
  neutral/unavailable presentation, not a claimed terminal result.

### Authorization and data-distribution boundary

The host creates the session route and server connection; this is stronger
than accepting an arbitrary text selector. The app's authenticated OpenCode
client and GUI cache are the native source already used to render the
conversation. A GUI-only consumer can avoid adding a Companion RPC read or
event-delivery channel and keep derived avatar state in the current window.

This is **not** a host-enforced per-window/per-session authorization guarantee:

- `ServerRef.data` is a server/location cache, not a `MountedSession`-limited
  view. Its API takes a session ID for message reads; `ServerRef.client` also
  exposes server API calls. Reviewed declarations/source do not prove that a
  plugin cannot query another session available to that connection.
- The native event store is driven by the server event stream and events carry
  `sessionID`; `Data.on` is a subscription API, not an authorization filter
  binding an event to the panel's current route. Filtering to the current route
  is necessary for correct presentation, but client-side filtering is not
  authorization.
- GUI IPC `Caller.window` identifies a window and supports window-targeted
  messages, but supplies no session identity. `MountedSession` supplies the
  route but no server-verifiable window binding. Native IPC therefore does not
  turn an arbitrary server RPC selector into authorization proof.
- The Desktop plugin host source describes a loaded plugin GUI bundle as
  trusted as the server that runs the app; the reviewed model is not a
  per-plugin data sandbox. This supports treating native GUI observation as a
  trusted local presentation integration, but not as a security boundary
  against another enabled plugin.
- `@opencode/plugin@2.4.0` RPC handlers receive only `signal` and an error
  factory; no caller/window/session identity is provided. RPC host
  authentication is user/client-level, not this Companion's caller-to-session
  association.

Thus GUI-only observation is feasible as a **trusted in-process presentation
adapter consuming the host's already exposed GUI data**, with no new Companion
RPC disclosure. The owner explicitly accepts this trust model for the limited
feature; the GUI route remains neither server authorization nor a security
boundary against another trusted plugin. The accepted ADR amendment makes this
narrow exception formal while preserving backend authorization rules and
requiring separate guarantees for future additional data access. Until the
amendment is accepted, the existing ADR remains authoritative and
implementation remains blocked.

### Presence evidence supported by GUI observation

| Evidence/state | Feasibility and honest limit |
|---|---|
| `IDLE` | No currently observed recognized DevLog activity for the current route when its native session view is available. It does not assert MCP health. |
| `WORKING` | Supported for a direct DevLog tool part in `running`, or an explicit nested Code Mode row in `running`. `streaming`/input alone is not confirmed dispatch. |
| `READY` | Only a direct call with a confirmed terminal result and explicitly decoded successful DevLog task status. Host/tool completion alone is insufficient; Code Mode nested success cannot be correlated to a business result. |
| `ERROR` | Supported for a recognized direct tool error or explicit MCP/task failure. Code Mode row `error` supports only a tool-level error; no business-task failure is inferred. |
| `DISCONNECTED` | Omit in the first implementation. `ServerRef.connected` concerns OpenCode server connection and `mcp.status.changed` gives a server name, not a status; neither alone proves DevLog MCP disconnection. |
| Session switching | Reactive route and `session.key` can keep panel state aligned; this is UI scoping, not authorization. |
| Concurrent operations | Direct tool parts have IDs and can be tracked separately. Code Mode rows have no nested call ID; only aggregate active/error evidence per outer execute part is supportable. |
| Interrupted/incomplete | Execution interruption is observable, but not necessarily terminal for every tool call. Missing terminal part/event, shutdown or stale transcript means `UNKNOWN`/incomplete, never inferred success/error. |
| Reopen panel | Reconstruct from already loaded native transcript/cache. If relevant history is not loaded, show `UNKNOWN` until observed; do not fetch arbitrary history to manufacture certainty. |

The GUI `Data` store can contain raw tool inputs/results for conversation
rendering. Presence must inspect only allowlisted names, extract bounded status
fields, avoid retaining/logging raw payloads, and never copy the transcript into
a new persistent store.

### Option comparison

| Option | SDK support and authorization | Activity / MCP / Code Mode | States, reuse, complexity, limits |
|---|---|---|---|
| **A. GUI-only native observation** | Confirmed routed `MountedSession`, `ServerRef.data`, typed event subscriptions and transcript cache. Uses the app's authenticated client and data already used by GUI. No server-enforced route-to-caller authorization is documented; route filtering is client-side and the cache/client can address session IDs. This is accepted only as a trusted GUI presentation model, not authorization. | Direct tool parts/events expose normalized names and lifecycle. Code Mode exposes nested `toolCalls` metadata; Story 0248 gives isolated server-hook evidence, not GUI runtime proof. | **Approved direction**, pending explicit implementation authorization. Reuse GUI package plus pure decoder/reducer helpers. Supports evidence-backed states within the minimal contract; no general `DISCONNECTED`. No per-session authorization, plugin isolation, or runtime support claim. |
| **B. Native server observer + authorized event delivery** | Server hooks/RPC exist; RPC handler lacks window/session identity. GUI IPC identifies window and route supplies session, but no trusted binding joins them. RPC events have no reviewed per-window/session authorization contract. | Server hooks see direct and nested Code Mode calls; stronger nested activity detail than GUI metadata. Existing decoder/store reusable. | Higher complexity (observer, lifecycle, transport, reconnect/reconciliation) and same authorization gap. Global event delivery plus GUI filtering is prohibited. No-go absent host-enforced scoped delivery. |
| **C. Existing RPC + independent authorization** | Typed RPC exists, but no independent authorized caller/session mechanism appears in reviewed SDK/runtime. Host authentication is user/client-level. | Full projection available from observer if RPC can authorize; direct and nested Code Mode supported in server hooks. | Reuses current code but cannot meet criteria without new auth infrastructure or a different host capability. Do not implement or add custom tokens/auth services in this Story. |

### Recommendation and owner decision

For the narrow product objective, **Option A is the owner-approved direction
in principle**: a window-local, in-memory GUI presentation adapter consuming
only native data already exposed for the current route. No Companion RPC,
server observer, extra request, transcript fetch, persistence, external
transmission, session enumeration, or cross-window broadcast is in scope.

The amendment and revised plan are formally approved, but production
implementation still requires explicit implementation authorization. The
narrow exception does not prove per-session authorization, isolation against
another trusted plugin, or TUI/remote support. Options B/C remain out of scope;
no custom auth infrastructure is proposed.

### Version-matched source references

- [`MountedSession`/`SessionRef`/`ServerRef` declarations](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/plugin/src/gui/host-apis.ts)
- [`PanelProps.session`](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/plugin/src/gui/registries.ts)
- [`Data` cache and message/event API](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/client/src/solid/data.ts)
- [Generated event and tool-part contracts](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/client/src/promise/generated/types.ts)
- [RPC handler context](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/plugin/src/promise/rpc.ts)
- [Desktop `MountedSession` construction](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/app/src/runtime/plugin/mounted-session.ts)
- [Desktop plugin host trust model](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/app/src/runtime/plugin/host.tsx)
- [Code Mode execution and progress projection](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/core/src/codemode/tool.ts)
- [Code Mode nested tool hooks](https://github.com/anomalyco/opencode/blob/v2.4.0/packages/codemode/src/codemode/tool-runtime.ts)
- [Story 0248 isolated protocol evidence](../0248-devlog-opencode-native-compatibility-spike/runtime-validation-protocol.md)

## Minimal next-step recommendation

1. Obtain explicit implementation authorization.
2. If authorized, implement only the GUI-local observer/projection, lifecycle,
   focused tests, and existing package checks described in the plan.
3. Owner performs or separately authorizes the real DevLog operation for manual
   Desktop validation. No Desktop/configuration operation occurred in this
   preparation.

This analysis did not execute implementation or Desktop runtime tests. The owner
later authorized the scoped implementation on 2026-11-27. Context7 resolution
was attempted but unavailable because its monthly quota was exceeded;
version-matched upstream source and pinned SDK declarations were used instead.
DevLog preflight tasks `343b25a5-2c8b-4049-b81d-95ba19399109` and
`10aba0a9-2344-4044-b1c4-bba6fd19f112` completed with partial freshness,
stale/truncated context and LOW confidence; current repository/ADR/source
evidence governs the findings above.
